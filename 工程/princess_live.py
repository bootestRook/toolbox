import json
import os
import socket
import sys
from pathlib import Path
from zipfile import ZipFile
from uuid import uuid4

import psutil
from library import atomic_write


HOME = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
DLL = "TravelerPrincess.dll"
COMPONENT = HOME / "模组/梦幻魔法公主" / DLL
SESSION = Path(os.environ["LOCALAPPDATA"]) / "TravelerWorkshop/MagicalPrincess/session.json"
CALLBACK = dict(assemblyName="TravelerPrincess", nameSpace="", className="TravelerPrincess",
                methodName="StartBridge", loadTypes=1, isUnityClass=False)


def _manifests(data):
    scripts = data / "ScriptingAssemblies.json"
    startup = data / "RuntimeInitializeOnLoads.json"
    changes = {}
    for file in (scripts, startup):
        original = file.read_bytes()
        doc = json.loads(original)
        if file == scripts:
            names, types = doc["names"], doc["types"]
            if len(names) != len(types):
                raise ValueError("游戏程序集清单不完整。")
            if DLL in names:
                if types[names.index(DLL)] != 16:
                    raise ValueError("连接组件在游戏清单中的类型不符。")
                continue
            names.append(DLL)
            types.append(16)
        else:
            if CALLBACK in doc["root"]:
                continue
            doc["root"].append(CALLBACK)
        changes[file] = (original, json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())
    return changes


def installed(game_root):
    if not game_root:
        return False
    data = Path(game_root) / "MagicalPrincess_Data"
    try:
        return (data / "Managed" / DLL).read_bytes() == COMPONENT.read_bytes() and not _manifests(data)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def install(game_root):
    root = Path(game_root).resolve()
    exe = root / "MagicalPrincess.exe"
    data = root / "MagicalPrincess_Data"
    if not exe.is_file() or not (data / "Managed/Assembly-CSharp.dll").is_file():
        raise RuntimeError("请选择《梦幻魔法公主》的安装目录。")
    if installed(root):
        return "连接组件已安装。"
    for proc in psutil.process_iter(["name", "exe"]):
        if (proc.info["name"] or "").lower() == exe.name.lower():
            if not proc.info["exe"] or Path(proc.info["exe"]) == exe:
                raise RuntimeError("请先退出游戏，再安装连接组件。")
    manifests = _manifests(data)
    dll = data / "Managed" / DLL
    old_dll = dll.read_bytes() if dll.is_file() else None
    changes = {dll: (old_dll, COMPONENT.read_bytes()), **manifests}
    changes = {p: pair for p, pair in changes.items() if pair[0] != pair[1]}
    backup = root / "TravelerPrincess-backups"
    backup.mkdir(exist_ok=True)
    with ZipFile(backup / (uuid4().hex + ".zip"), "x") as archive:
        for path, (before, _) in changes.items():
            if before is not None:
                archive.writestr(path.relative_to(root).as_posix(), before)
    written = []
    try:
        for path, (before, after) in changes.items():
            if (path.read_bytes() if path.exists() else None) != before:
                raise RuntimeError("安装期间游戏文件已更改，请重试。")
            atomic_write(path, after)
            written.append(path)
        if not installed(root):
            raise RuntimeError("连接组件校验失败。")
    except BaseException:
        for path in reversed(written):
            before, after = changes[path]
            if path.read_bytes() == after:
                if before is None:
                    path.unlink()
                else:
                    atomic_write(path, before)
        raise
    return "连接组件已安装，启动游戏后自动连接。"


def request(op, *, game_root=None, **args):
    try:
        info = json.loads(SESSION.read_bytes())
    except (OSError, ValueError):
        raise RuntimeError("等待游戏启动。") from None
    if game_root and Path(info["root"]).resolve() != Path(game_root).resolve():
        raise RuntimeError("请启动当前所选目录中的游戏。")
    payload = json.dumps(dict(op=op, token=info["token"], **args), separators=(",", ":")).encode()
    sent = False
    try:
        with socket.create_connection(("127.0.0.1", info["port"]), timeout=1) as conn:
            conn.settimeout(5)
            conn.sendall(payload + b"\n")
            sent = True
            with conn.makefile("rb") as reader:
                reply = json.loads(reader.readline(1 << 20))
    except (OSError, ValueError):
        if sent and op in ("add", "set"):
            raise RuntimeError("连接中断，请先核对游戏当前数值，再决定是否重试。") from None
        raise RuntimeError("未连接到游戏。") from None
    if not reply["ok"]:
        raise RuntimeError(reply["message"])
    return reply["data"]
