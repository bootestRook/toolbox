from pathlib import Path
import json
import os
import re
import tempfile
import winreg
import psutil

def read_acf(path):
    try:
        content=path.read_text(encoding="utf-8-sig",errors="replace")
    except OSError:
        return {}
    return dict(re.findall(r'"(\w+)"\s*"([^"]*)"',content))

def valid(g,root):
    if not root or not (root/g["marker"]).is_file():return False
    if g["id"]=="meteor":return all((root/"Game"/s).is_file() for s in ("index.html","script.js","package.json"))
    return True

def is_running(g):
    names={Path(g["marker"]).name.lower()}
    if g["id"]=="dream":names.add("startrackplayer.exe")
    return any((p.info["name"] or "").lower() in names for p in psutil.process_iter(["name"]))

def atomic_write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        temp=Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close();temp.unlink(missing_ok=True);raise
    try:os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)

class Settings:
    def __init__(self):
        self.file=Path(os.environ["LOCALAPPDATA"])/"TravelerWorkshop"/"library.json"
        try:self.data=json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError,ValueError):self.data={}
        if not isinstance(self.data,dict):self.data={}
    def put(self,k,v):
        data={**self.data,k:v}
        atomic_write(self.file,json.dumps(data,ensure_ascii=False,indent=1).encode())
        self.data=data

