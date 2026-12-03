from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import shutil
import json
from PIL import Image, ImageDraw
from catalog import GAMES
from build_tools import OUT, TOOLS

PACKS=OUT/"模组"
PACKS.mkdir(exist_ok=True)
COVERS=OUT/"界面/封面"
COVERS.mkdir(parents=True,exist_ok=True)
def files(src, prefix=""):
    return {str((Path(prefix)/f.relative_to(src)).as_posix()):f for f in src.rglob("*") if f.is_file()}
index={}
def pack(key, entries):
    sums={}
    with ZipFile(PACKS/(key+".zip"),"w",ZIP_DEFLATED) as z:
        for name,source in sorted(entries.items()):
            data=source.read_bytes()
            z.writestr(name,data)
            sums[name]=sha256(data).hexdigest()
    index[key]=sums

for g in GAMES:
    cache=Path("D:/Steam/appcache/librarycache")/str(g["app"])
    for kind,patterns,width in (("hero",["library_hero_schinese.jpg","library_hero.jpg"],1500),("card",["library_header_schinese.jpg","library_header*.jpg","header*.jpg"],580)):
        src=next((f for p in patterns for f in cache.rglob(p)),None)
        if not src:src=next(cache.rglob("library_hero*.jpg"))
        with Image.open(src) as im:
            im.thumbnail((width,800))
            im.convert("RGB").save(COVERS/(g["id"]+"-"+kind+".jpg"),quality=88,optimize=True)

icon=Image.new("RGBA",(256,256))
d=ImageDraw.Draw(icon)
d.rounded_rectangle((4,4,252,252),radius=58,fill="#5948B7")
for x,y in [(49,54),(134,54),(49,139)]:d.rounded_rectangle((x,y,x+68,y+68),radius=15,fill="#FAF9FF")
d.polygon([(169,132),(210,174),(169,215),(128,174)],fill="#C9C0FF")
icon.save(OUT/"界面/手册.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
for key,src,dst in (("bridge","连接模组","DreamRunEditor"),("training","训练场","TrainingGround"),("chosen","天选之子","ChosenTraveler")):
    base=TOOLS/"梦之形"/src
    pack(key,{**files(base/"about","Mods/"+dst+"/about"), **{"Mods/"+dst+"/"+p.name:p for p in base.glob("*.dll")}})
pbz=TOOLS/"影之刃零"
bell=pbz/"backups/free-teleport-install-20261107-032208"
loader=bell/"loader-1.0.2"
pack("pbzloader",{n:f for n,f in files(loader).items() if n.startswith(("platform/steam/","ProjectPBZ/"))})
ue=pbz/"staging/loader"
basefiles={n:f for n,f in files(ue,"platform/steam").items() if "/Mods/" not in n or "/Mods/shared/" in n or n.endswith(("/mods.json","/mods.txt"))}
pack("ue4ss",basefiles)
pack("map",files(pbz/"mod/PBZ-build26367565/source","ProjectPBZ/PBZModLoader/mods"))
pack("bell",{"ProjectPBZ/PBZModLoader/mods/pbz-free-teleport/"+p.name:p for p in bell.glob("*.js")})
quest=pbz/"staging/PBZQuestGuide-complete-20261107-035441"
pack("quest",{n:f for n,f in files(quest).items() if n.startswith(("platform/","ProjectPBZ/"))})
pack("defense",files(pbz/"staging/PBZ_AutoDefense_v1.1/ue4ss","platform/steam/ue4ss"))
# Hash the original installation sources so the UI can verify native installers too.
meteor=TOOLS/"落星/src"
index["meteor"]={"Game/"+name:sha256((meteor/src).read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest() for name,src in
                 zip(("meteoritefall-trainer.js","meteoritefall-auto-battle.js","meteoritefall-battle-autosave.js","meteoritefall-monster-names.js"),("Bridge.js","AutoBattle.js","BattleAutosave.js","MonsterNames.js"))}
epoch=json.loads((TOOLS/"最后纪元/artifacts/runtime-package/runtime-manifest.json").read_text(encoding="utf-8-sig"))
index["epoch"]={e["Path"]:e["Sha256"].lower() for e in epoch["Files"]}
(PACKS/"清单.json").write_text(json.dumps(index,indent=1,ensure_ascii=False),encoding="utf-8")
for src,folder in [(TOOLS/"不问凡尘/release/不问凡尘实时修改器/licenses","不问凡尘"),(TOOLS/"挂机破坏神/dist/经验药水版/licenses","挂机破坏神"),(TOOLS/"生存日志/licenses","生存日志")]:
    shutil.copytree(src,OUT/"资料"/folder/"licenses",dirs_exist_ok=True)
preset=OUT/"资料/梦之形/配装预设.json"
if not preset.exists():shutil.copy2(TOOLS/"梦之形/配装预设.json",preset)
for src in (loader/"PBZModLoader-安装说明.txt",quest/"README_ZH-EN.txt",pbz/"PBZ_AutoDefense_README.txt",pbz/"mod/PBZ-build26367565/使用与安装说明.txt",bell/"mod-README.md"):
    folder=OUT/"模组/作者说明"
    folder.mkdir(exist_ok=True)
    shutil.copy2(src,folder/src.name)

