"""Local named-pipe transport. The native bridge lives until the game exits.

Only the DLL's ordinary LoadLibrary entrypoint runs on a new thread. All game
object access is scheduled by the bridge on Unity's main thread.
"""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import json
import hashlib
import struct
import time
from pathlib import Path

k=C.WinDLL('kernel32',use_last_error=True)
P=C.c_void_p
SIZE=C.c_size_t

def define(name,restype,argtypes):
    f=getattr(k,name)
    f.restype=restype
    f.argtypes=argtypes
    return f

OpenProcess=define('OpenProcess',W.HANDLE,[W.DWORD,W.BOOL,W.DWORD])
CloseHandle=define('CloseHandle',W.BOOL,[W.HANDLE])
VirtualAllocEx=define('VirtualAllocEx',P,[W.HANDLE,P,SIZE,W.DWORD,W.DWORD])
VirtualFreeEx=define('VirtualFreeEx',W.BOOL,[W.HANDLE,P,SIZE,W.DWORD])
WriteProcessMemory=define('WriteProcessMemory',W.BOOL,[W.HANDLE,P,P,SIZE,C.POINTER(SIZE)])
CreateRemoteThread=define('CreateRemoteThread',W.HANDLE,[W.HANDLE,P,SIZE,P,P,W.DWORD,C.POINTER(W.DWORD)])
WaitForSingleObject=define('WaitForSingleObject',W.DWORD,[W.HANDLE,W.DWORD])
GetExitCodeThread=define('GetExitCodeThread',W.BOOL,[W.HANDLE,C.POINTER(W.DWORD)])
GetModuleHandleW=define('GetModuleHandleW',W.HMODULE,[W.LPCWSTR])
GetProcAddress=define('GetProcAddress',P,[W.HMODULE,C.c_char_p])
GetModuleHandleExW=define('GetModuleHandleExW',W.BOOL,[W.DWORD,P,C.POINTER(W.HMODULE)])
GetModuleFileNameW=define('GetModuleFileNameW',W.DWORD,[W.HMODULE,W.LPWSTR,W.DWORD])
CreateToolhelp32Snapshot=define('CreateToolhelp32Snapshot',W.HANDLE,[W.DWORD,W.DWORD])

class MODULEENTRY32W(C.Structure):
    _fields_=[('dwSize',W.DWORD),('th32ModuleID',W.DWORD),('th32ProcessID',W.DWORD),('GlblcntUsage',W.DWORD),('ProccntUsage',W.DWORD),('modBaseAddr',P),('modBaseSize',W.DWORD),('hModule',W.HMODULE),('szModule',W.WCHAR*256),('szExePath',W.WCHAR*260)]

Module32FirstW=define('Module32FirstW',W.BOOL,[W.HANDLE,C.POINTER(MODULEENTRY32W)])
Module32NextW=define('Module32NextW',W.BOOL,[W.HANDLE,C.POINTER(MODULEENTRY32W)])
INVALID=P(-1).value
CreateFileW=define('CreateFileW',W.HANDLE,[W.LPCWSTR,W.DWORD,W.DWORD,P,W.DWORD,W.DWORD,W.HANDLE])
ReadFile=define('ReadFile',W.BOOL,[W.HANDLE,P,W.DWORD,C.POINTER(W.DWORD),P])
WriteFile=define('WriteFile',W.BOOL,[W.HANDLE,P,W.DWORD,C.POINTER(W.DWORD),P])
WaitNamedPipeW=define('WaitNamedPipeW',W.BOOL,[W.LPCWSTR,W.DWORD])

class ConnectionLost(RuntimeError):
    pass

class RestartRequired(RuntimeError):
    pass

def modules(pid):
    snap=CreateToolhelp32Snapshot(0x18,pid)
    if snap==INVALID:
        raise C.WinError(C.get_last_error())
    try:
        entry=MODULEENTRY32W()
        entry.dwSize=C.sizeof(entry)
        ok=Module32FirstW(snap,C.byref(entry))
        result={}
        while ok:
            result[entry.szModule.lower()]=(entry.modBaseAddr,entry.szExePath)
            ok=Module32NextW(snap,C.byref(entry))
        return result
    finally:
        CloseHandle(snap)

def inject(pid,dll):
    dll=Path(dll).resolve(strict=True)
    remote=modules(pid)
    if 'a1bridge.dll' in remote:
        existing=Path(remote['a1bridge.dll'][1])
        with existing.open('rb') as f:
            loaded_digest=hashlib.file_digest(f,'sha256').digest()
        with dll.open('rb') as f:
            current_digest=hashlib.file_digest(f,'sha256').digest()
        if loaded_digest!=current_digest:
            raise RestartRequired('游戏中驻留的是另一版桥接，请重启游戏以载入当前版本')
        return
    local_proc=GetProcAddress(GetModuleHandleW('kernel32.dll'),b'LoadLibraryW')
    local_module=W.HMODULE()
    if not GetModuleHandleExW(0x6,local_proc,C.byref(local_module)):
        raise C.WinError(C.get_last_error())
    buf=C.create_unicode_buffer(32768)
    GetModuleFileNameW(local_module,buf,len(buf))
    module_name=Path(buf.value).name.lower()
    if module_name not in remote:
        raise RuntimeError('目标进程缺少 Windows 加载模块')
    entry=remote[module_name][0]+local_proc-local_module.value
    process=OpenProcess(0x2|0x400|0x8|0x10|0x20,False,pid)
    if not process:
        raise RuntimeError('无法访问游戏进程，请让游戏和修改器以相同权限运行')
    allocation=None
    thread=None
    completed=False
    try:
        path=C.create_unicode_buffer(str(dll))
        allocation=VirtualAllocEx(process,None,C.sizeof(path),0x3000,0x04)
        if not allocation:
            raise C.WinError(C.get_last_error())
        written=SIZE()
        if not WriteProcessMemory(process,allocation,path,C.sizeof(path),C.byref(written)) or written.value!=C.sizeof(path):
            raise C.WinError(C.get_last_error())
        thread=CreateRemoteThread(process,None,0,entry,allocation,0,None)
        if not thread:
            raise C.WinError(C.get_last_error())
        if WaitForSingleObject(thread,10000)!=0:
            raise RestartRequired('桥接加载未完成；为避免重复加载，请重启游戏后再连接')
        completed=True
        if 'a1bridge.dll' not in modules(pid):
            raise RestartRequired('Windows 未能载入桥接组件，请重启游戏后重试')
    finally:
        if allocation and (not thread or completed):
            VirtualFreeEx(process,allocation,0,0x8000)
        if thread:
            CloseHandle(thread)
        CloseHandle(process)

class Bridge:
    def __init__(self,pid,dll):
        self.handle=None
        self.epoch=0
        name=rf'\\.\pipe\A1Trainer-{pid}'
        # Reuse the process's resident bridge; never unload/reinject on GUI restart.
        inject(pid,dll)
        until=time.monotonic()+10
        while time.monotonic()<until:
            handle=CreateFileW(name,0xC0000000,0,None,3,0,None)
            if handle!=INVALID:
                self.handle=handle
                break
            if C.get_last_error() not in (2,231):
                raise C.WinError(C.get_last_error())
            WaitNamedPipeW(name,200)
            time.sleep(0.05)
        if self.handle is None:
            raise RestartRequired('桥接通道尚未就绪，请关闭其他修改器实例或重启游戏')
        try:
            hello=self.request('hello')
            if hello.get('protocol')!=1 or hello.get('bridge')!='native-1' or hello.get('pid')!=pid:
                raise RestartRequired('桥接版本不一致，请重启游戏以载入当前版本')
        except Exception:
            self.close()
            raise

    def _read(self,size):
        chunks=[]
        while size:
            buffer=C.create_string_buffer(min(size,65536))
            got=W.DWORD()
            if not ReadFile(self.handle,buffer,len(buffer),C.byref(got),None) or not got.value:
                raise ConnectionLost('游戏连接已断开')
            chunks.append(buffer.raw[:got.value])
            size-=got.value
        return b''.join(chunks)

    def _write(self,data):
        while data:
            buffer=C.create_string_buffer(data)
            sent=W.DWORD()
            if not WriteFile(self.handle,buffer,len(data),C.byref(sent),None) or not sent.value:
                raise ConnectionLost('游戏连接已断开')
            data=data[sent.value:]

    def request(self,action,*args,epoch=None):
        body=json.dumps({'action':action,'args':args,'epoch':self.epoch if epoch is None else epoch},ensure_ascii=False,allow_nan=False).encode('utf-8')
        self._write(struct.pack('<I',len(body))+body)
        size=struct.unpack('<I',self._read(4))[0]
        if not 0<size<16_000_000:
            raise ConnectionLost('桥接响应长度异常')
        response=json.loads(self._read(size))
        if not response.get('ok'):
            raise RuntimeError(response.get('error','游戏操作失败'))
        data=response.get('data')
        if action=='state':
            self.epoch=data['epoch']
        return data

    def close(self):
        if self.handle is not None:
            CloseHandle(self.handle)
            self.handle=None
