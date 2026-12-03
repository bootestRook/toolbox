from __future__ import annotations
import hashlib
import json
import queue
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
import psutil
from PySide6.QtCore import QThread, Signal
from .transport import Bridge, ConnectionLost, RestartRequired

SOURCE=Path(__import__("os").environ.get("TRAVELER_world",r'D:\Steam\steamapps\common\A1'))
RESOURCE = Path(__file__).resolve().parent
HOME = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"不问凡尘"

def candidates():
    found=[]
    for p in psutil.process_iter(['pid','name','exe','memory_info','create_time']):
        try:
            if p.info['name']=='WorldApart.exe' and Path(p.info['exe']).resolve()==(SOURCE/'WorldApart.exe').resolve():
                if p.info['memory_info'].rss>150_000_000:
                    found.append((p.info['memory_info'].rss,p.pid,p.info['create_time']))
        except (psutil.Error,OSError,TypeError):
            continue
    return [(pid,created) for rss,pid,created in sorted(found,reverse=True)]

class RuntimeWorker(QThread):
    status=Signal(str,str)
    catalog=Signal(dict)
    snapshot=Signal(dict)
    result=Signal(str,object,bool)
    note=Signal(str)

    def __init__(self):
        super().__init__()
        self.commands=queue.Queue()
        self.stop_event=threading.Event()
        self.reconnect_event=threading.Event()
        self.bridge=None
        self.identity=None
        self.blocked=set()
        self.selected_npcs,self.selected_items=[],[]
        self.ready=False
        self.last_status=None
        self.last_poll=0.0
        self.epoch=0

    def submit(self,action,args,label):
        if not self.ready:
            self.result.emit(label,'尚未连接到已载入的存档',False)
            return
        self.commands.put((action,args,label,self.identity,self.epoch))

    def set_status(self,state,message):
        if (state,message)!=self.last_status:
            self.last_status=(state,message)
            self.status.emit(state,message)

    def log(self,action,data):
        try:
            folder=HOME/'logs'
            folder.mkdir(exist_ok=True)
            with (folder/f'{datetime.now():%Y%m%d}.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps({'time':datetime.now().isoformat(timespec='seconds'),'action':action,'data':data},ensure_ascii=False)+'\n')
        except OSError as e:
            self.note.emit(f'操作记录写入失败：{e}')

    def verify_build(self):
        manifest=json.loads((RESOURCE/'build_fingerprint.json').read_text(encoding='utf-8'))
        for name,digest in manifest.items():
            with (SOURCE/name).open('rb') as f:
                actual=hashlib.file_digest(f,'sha256').hexdigest()
            if actual!=digest:
                raise RestartRequired('游戏版本已变化，需要重新适配；已阻止连接')

    def attach(self,identity):
        self.set_status('connecting','检测到游戏，正在连接原生桥接')
        self.verify_build()
        self.identity=identity
        self.bridge=Bridge(identity[0],RESOURCE/'a1bridge.dll')
        self.catalog.emit(self.bridge.request('catalog'))
        self.log('连接',{'pid':identity[0],'bridge':'native'})

    def clear_commands(self):
        while True:
            try:
                _,_,label,_,_=self.commands.get_nowait()
                self.result.emit(label,'连接或存档已变更，待执行操作已取消',False)
            except queue.Empty:
                return

    def disconnect(self):
        self.ready=False
        self.clear_commands()
        clean=True
        if self.bridge:
            try:
                self.bridge.request('cleanup')
            except ConnectionLost:
                pass
            except Exception as e:
                clean=False
                self.blocked.add(self.identity)
                self.log('清理未完成',str(e))
            finally:
                self.bridge.close()
        self.bridge=None
        self.identity=None
        self.epoch=0
        self.snapshot.emit({})
        return clean

    def run(self):
        next_connect=0
        try:
            while not self.stop_event.is_set():
                if self.reconnect_event.is_set():
                    self.reconnect_event.clear()
                    self.disconnect()
                    next_connect=0
                if not self.bridge:
                    if time.monotonic()>=next_connect:
                        options=candidates()
                        if options and options[0] in self.blocked:
                            self.set_status('error','当前进程连接未安全结束，请重启游戏')
                            next_connect=time.monotonic()+1
                        elif options:
                            try:
                                self.attach(options[0])
                            except Exception as e:
                                if isinstance(e,RestartRequired):
                                    self.blocked.add(options[0])
                                self.disconnect()
                                self.set_status('error',str(e).split('\n')[0])
                                self.log('连接失败',str(e))
                                next_connect=time.monotonic()+5
                        else:
                            self.set_status('waiting','等待游戏启动 · 自动检测中')
                            next_connect=time.monotonic()+1
                    self.stop_event.wait(0.1)
                    continue
                try:
                    action,args,label,identity,epoch=self.commands.get_nowait()
                except queue.Empty:
                    action=None
                if action:
                    if identity!=self.identity or epoch!=self.epoch or not self.ready:
                        self.result.emit(label,'存档或连接已变化，操作已取消',False)
                    else:
                        try:
                            result=self.bridge.request(action,*args,epoch=epoch)
                            if action=='catalog':
                                self.catalog.emit(result)
                            values=result if isinstance(result,list) else [result]
                            ok=all(not isinstance(v,dict) or (not v.get('error') and v.get('verified',True)) for v in values)
                            self.log(label,result)
                            self.result.emit(label,result,ok)
                        except Exception as e:
                            self.log(label,{'error':str(e)})
                            self.result.emit(label,str(e).split('\n')[0],False)
                            if isinstance(e,ConnectionLost):
                                self.disconnect()
                                next_connect=time.monotonic()+1
                    self.last_poll=0
                if self.bridge and time.monotonic()-self.last_poll>=0.85:
                    self.last_poll=time.monotonic()
                    try:
                        snap=self.bridge.request('state',self.selected_npcs,self.selected_items)
                        if self.epoch and self.epoch!=snap['epoch']:
                            self.clear_commands()
                            self.note.emit('已切换存档，开关与锁定已清除')
                        self.epoch=snap['epoch']
                        self.ready=True
                        self.snapshot.emit(snap)
                        self.set_status('connected',f'已连接 · {snap["name"]} · 进程 {snap["pid"]}')
                        if snap.get('runtimeError'):
                            self.note.emit('运行时提示：'+snap['runtimeError'])
                    except Exception as e:
                        self.ready=False
                        self.snapshot.emit({})
                        msg=str(e).split('\n')[0]
                        if isinstance(e,ConnectionLost):
                            self.disconnect()
                            self.set_status('waiting','游戏已退出，等待自动重连')
                            next_connect=time.monotonic()+1
                        elif '存档' in msg:
                            self.set_status('menu','游戏已连接，请载入存档')
                        else:
                            self.set_status('error',msg)
                self.stop_event.wait(0.04)
        finally:
            self.disconnect()

    def stop(self):
        self.stop_event.set()
