from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from datetime import datetime
import uuid
import json
import os
import re
import shutil
import subprocess
from library import valid,is_running,read_acf,atomic_write

DEPENDENCIES={"map":["pbzloader"],"bell":["pbzloader"],"quest":["ue4ss"],"defense":["ue4ss"]}
CONFIGS={"ProjectPBZ/PBZModLoader/mods.ini","platform/steam/ue4ss/Mods/mods.txt","platform/steam/ue4ss/Mods/mods.json","platform/steam/ue4ss/UE4SS-settings.ini","platform/steam/ue4ss/Mods/pbz-auto-defense/auto_defense.txt"}
PROXIES={"platform/steam/version.dll","platform/steam/dwmapi.dll","platform/steam/ue4ss/UE4SS.dll"}
LEGACY_PAK=[f"ProjectPBZ/Content/Paks/~mods/zzz_PBZ{mod}_P.{ext}" for mod in ("MapTracker","ModConfig") for ext in ("pak","utoc","ucas")]
OLD_DEFENSE="platform/steam/ue4ss/Mods/PBZForcePerfectDeflect/enabled.txt"

def digest(file):
    with file.open("rb") as stream:
        import hashlib
        return hashlib.file_digest(stream,"sha256").hexdigest()

def enable_entries(data,pattern):
    text=data.decode("utf-8-sig")
    updated=re.sub(pattern,r"\g<1>1",text,flags=re.I|re.M)
    if text==updated:return data
    return (b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b"")+updated.encode("utf-8")

class Installer:
    def __init__(self,home,platform_file=None):
        self.home=home
        self.platform_file=platform_file or Path.home()/"AppData/LocalLow/Lizard Smoothie/Shape of Dreams/QuickSave/r_platform.json"
        self.pack=home/"模组"
        self.index=json.loads((self.pack/"清单.json").read_text(encoding="utf-8"))
        self.cache={}

    def matches(self,file,expected):
        if not file.is_file():return False
        stat=file.stat()
        key=(stat.st_size,stat.st_mtime_ns)
        cached=self.cache.get(file)
        if not cached or cached[0]!=key:
            cached=(key,digest(file));self.cache[file]=cached
        return cached[1]==expected.lower()

    def installed(self,root,key):
        if not root:return False
        for group in [*DEPENDENCIES.get(key,[]),key]:
            for name,expected in self.index[group].items():
                target=root/name
                if name in CONFIGS:
                    if not target.is_file():return False
                elif not self.matches(target,expected):return False
        if key=="meteor":
            html=(root/"Game/index.html").read_text(encoding="utf-8-sig")
            return all(('<script src="'+Path(name).name+'"></script>') in html for name in self.index[key])
        if key=="map" and any((root/x).exists() for x in LEGACY_PAK):return False
        if key=="defense" and (root/OLD_DEFENSE).exists():return False
        for name,pat in self.enable_rules([key]):
            f=root/name
            if f.is_file():
                b=f.read_bytes()
                if b!=enable_entries(b,pat):return False
        return True

    @staticmethod
    def enable_rules(keys):
        rules=[]
        if "quest" in keys or "defense" in keys:
            mods=[{"quest":"PBZQuestGuide","defense":"pbz-auto-defense"}[k] for k in keys if k in ("quest","defense")]
            rules.append(("platform/steam/ue4ss/Mods/mods.txt",r"^(\s*(?:"+"|".join(mods)+r")\s*:\s*)0\b"))
        if "map" in keys or "bell" in keys:
            mods=["Enabled"]+ (["pbz-map-tracker","pbz-mod-config"] if "map" in keys else [])+(["pbz-free-teleport"] if "bell" in keys else [])
            rules.append(("ProjectPBZ/PBZModLoader/mods.ini",r"^(\s*(?:"+"|".join(mods)+r")\s*=\s*)0\b"))
        return rules

    def apply(self,g,root,keys):
        if not keys or not set(keys)<=set(g.get("mods",())):raise ValueError("请选择此游戏的模组。")
        if not valid(g,root):raise ValueError("请先选择正确的游戏安装目录。")
        if is_running(g):raise ValueError("请先正常退出游戏，再部署模组。")
        if g["id"] in ("meteor","epoch"):
            from game_pages import managed
            managed(self.home).Install(g['id'],str(root))
            if not self.installed(root,keys[0]):raise RuntimeError("部署后的模块与本版文件校验不符。")
            return "连接模块已校验，下次启动游戏时生效。"

        if g["id"]=="blade" and set(keys)&{"map","quest"}:
            manifest=read_acf(root.parent.parent/("appmanifest_"+str(g["app"])+".acf"))
            if manifest.get("buildid") and manifest["buildid"]!="26367565":raise ValueError("地图与任务指引适配 Steam Build 26367565，当前构建为 "+manifest["buildid"]+"。")
        if g["id"]=="dream":
            for group in keys:
                meta=next(n for n in self.index[group] if n.endswith("/metadata.json"))
                with ZipFile(self.pack/(group+".zip")) as z: ident=json.loads(z.read(meta).decode("utf-8-sig"))["id"]
                for f in (root/"Mods").glob("*/about/metadata.json"):
                    if f==root/meta:continue
                    try:other=json.loads(f.read_text(encoding="utf-8-sig"))
                    except (ValueError,OSError):continue
                    if other.get("id")==ident:raise ValueError("已有同 ID 的模组位于 "+str(f.parent.parent)+"，请先将旧副本移出 Mods。")
        deps=list(dict.fromkeys(d for k in keys for d in DEPENDENCIES.get(k,[])))
        writes={}
        for group in deps+list(keys):
            with ZipFile(self.pack/(group+".zip")) as z:
                for name,expected in self.index[group].items():
                    destination=root/name
                    if name in CONFIGS and destination.is_file():continue
                    if self.matches(destination,expected):continue
                    if name in PROXIES and destination.exists():raise ValueError("已有不同版本的加载器，请先核对文件："+str(destination))
                    data=z.read(name)
                    if sha256(data).hexdigest()!=expected:raise ValueError("模组包校验失败："+name)
                    writes[name]=data
        for name,pat in self.enable_rules(keys):
            file=root/name
            prior=writes.get(name)
            if prior is None and file.exists():prior=file.read_bytes()
            if prior is not None:
                after=enable_entries(prior,pat)
                if after!=prior:writes[name]=after
        old=(LEGACY_PAK if "map" in keys else [])+([OLD_DEFENSE] if "defense" in keys else [])
        for name in old:
            if (root/name).exists():writes[name]=None
        settings=None
        manual=""
        if g["id"]=="dream":
            if self.platform_file.is_file():
                before=self.platform_file.read_bytes()
                content=json.loads(before)
                active=content["root"]["activeMods"]
                if not isinstance(active,list) or not all(isinstance(s,str) for s in active):raise ValueError("游戏模组设置格式无法识别。")
                ids={"bridge":"local.dreams.runeditor","training":"local.dreams.trainingground","chosen":"local.dreams.chosentraveler"}
                merged=list(dict.fromkeys([*active,*(ids[k] for k in keys)]))
                if active!=merged:
                    content["root"]["activeMods"]=merged
                    settings=(before,json.dumps(content,ensure_ascii=False,indent=2).encode("utf-8"))
            else:manual=" 首次启动后请在游戏的模组菜单中启用所选项。"
        if not writes and not settings:return "所选模组已是整合包中的版本。"+manual
        for name in writes:
            target=root/name
            if not target.resolve().is_relative_to(root.resolve()):raise ValueError("目标指向游戏目录外的旧模组。请移出旧目录链接后重新部署："+str(target))
            if target.exists() and not target.is_file():raise ValueError("目标位置已有同名文件夹："+str(target))
        backup=self.home/"部署备份"/g["name"]/(datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:6])
        changed=[]
        # Back up everything before replacing the first file.
        for name in writes:
            file=root/name
            if file.is_file():
                dest=backup/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(file,dest)
        try:
            for name,data in writes.items():
                if is_running(g):raise RuntimeError("游戏已启动，已中止部署。")
                dest=root/name
                if data is None:dest.unlink()
                else:atomic_write(dest,data)
                changed.append(name)
            if not all(self.installed(root,key) for key in keys):raise RuntimeError("部署后校验失败。")
            if settings:
                if is_running(g) or self.platform_file.read_bytes()!=settings[0]:raise RuntimeError("游戏设置已经变化，请退出游戏后重试。")
                atomic_write(backup/"平台配置"/"r_platform.json",settings[0])
                atomic_write(self.platform_file,settings[1])
        except BaseException:
            for name in reversed(changed):
                dest=root/name
                saved=backup/name
                if saved.exists():atomic_write(dest,saved.read_bytes())
                else:dest.unlink(missing_ok=True)
            raise
        msg="已部署并核对所选模组。"+(manual or " 下次启动游戏时生效。")
        if backup.exists():msg+=" 旧文件已保存到 "+str(backup)
        return msg

