"""Build themed copies of the local releases. Original game logic stays in its owning project."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

OUT = Path(__file__).resolve().parents[1]
TOOLS = OUT.parent
WORK = Path(tempfile.gettempdir()) / "TravelerWorkshop-build"
WORK.mkdir(exist_ok=True)
PALETTE = {}
def colors(old, new):
    for a,b in zip(old.split(),new.split(),strict=True):
        PALETTE[a.upper()] = b.upper()

colors("EEF1F3 172B32 50636A 146B5C 105749 CFD8DC 40545B DEE8E5 BDDCCD C9E4DB", "F3F3F8 191A23 595C70 5948B7 49399F DFE0E9 595C70 EDEEF8 E2DFFF EFEDFD")
colors("F4F2F9 242337 646078 7056B3 5F479F DDD7E9 E3D9F5 ECE7F5", "F3F3F8 191A23 595C70 5948B7 49399F DFE0E9 E1DCFA EFEDFD")
colors("101B18 15231E 192922 0E1915 334A3E EEF4EE AEC2B5 B5E5C8 C9EED6 132B1E 294338 2A4939 F1C981 FFB6AB 82988A", "F3F3F8 EDEEF8 FFFFFF F6F6FA DFE0E9 191A23 595C70 5948B7 49399F FFFFFF EDEEF8 EFEDFD 785018 B22E35 787987")
colors("0D171B 142328 1B3033 345156 EBF2ED A9C0B8 B9DB9A D1E9B9 183027 F4C98C F3A9A1 335344 426E57","F3F3F8 FFFFFF F6F6FA DFE0E9 191A23 595C70 5948B7 49399F FFFFFF 785018 B22E35 EFEDFD E3DFF7")
colors("252236 F5F3FA EEEAF5 DDD6E9 4F397D 7355B5 625E73 63479F EAE3F7 F0EBF9","191A23 F3F3F8 EDEEF8 DFE0E9 5142AD 5948B7 595C70 5142AD EFEDFD EFEDFD")
colors("F5F4F0 233C39 173D39 1B675D DCEDE4 19483D FFFEFA D6DED6 E8EEE7 F9FAF6 E8ECE5 38574B 183D36 123E33 22584F 4E665B 526960 536D60 586F65 61766B D7E0D7 D3E7DD E3EBE3 EEF2ED EFF3EB DEE8E3 B7C8C2 C4D8CF 92A89C","F3F3F8 191A23 32294E 5948B7 EFEDFD 5142AD FFFFFF DFE0E9 EDEEF8 F6F6FA EDEEF8 595C70 33294F 33294F 5142AD 595C70 595C70 595C70 595C70 595C70 DFE0E9 E4E0F7 EDEEF8 F6F6FA F6F6FA EFEDFD DFD9F1 DFD9F1 A7A1B8")
colors("171A1E 20242A 343B45 F3F4F6 B3BAC5 F2A048 697586 15191E 1C2026 252B33 303640 303A47 424B58 4A515C 4B5563 50402E 59432C 637080 77532A D8DEE6 5B4025","F3F3F8 FFFFFF DFE0E9 191A23 595C70 5142AD 9C99AB F6F6FA F6F6FA EDEEF8 EDEEF8 EFEDFD E2DFFA B4B0C2 C8C6D2 EFEDFD E2DFFA A5A1B6 CAC0FF 343344 EFEDFD")
colors("F2F5F1 182A24 53675C 12664D E8F1EB DCE4DD 89DDBA 19221E 222E28 B5C7BB 3A4A40 102F22","F3F3F8 191A23 595C70 5948B7 EFEDFD DFE0E9 BCB3FF 131318 202127 B7B8CA 3B3C48 201449")

def edit(file, edits=(), theme=False):
    original = file.read_text(encoding="utf-8-sig")
    s = original
    if theme:
        s = re.sub(r"#([a-fA-F0-9]{6})(?![a-fA-F0-9])", lambda m: "#"+PALETTE.get(m[1].upper(),m[1]),s)
    for a,b in edits:
        if a not in s: raise ValueError(f"{file}: missing {a}")
        s=s.replace(a,b)
    file.write_text(s,encoding="utf-8")

def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if src.is_dir(): shutil.copytree(src,dst,dirs_exist_ok=True,ignore=shutil.ignore_patterns("bin","obj","__pycache__"))
    else: shutil.copy2(src,dst)

def run(cmd,cwd,log,env=None):
    with log.open("a",encoding="utf-8") as f:
        subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)

PY = [
 ("不问凡尘","src","不问凡尘实时修改器","app.py backend.py launcher.py transport.py","catalog.json build_fingerprint.json icon.ico chevron-up.svg chevron-down.svg a1bridge.dll"),
 ("挂机破坏神","","仆从效果工具","app.py backend.py effects.py presets.py xp_potion.py","runtime.js xp_potion.js supported_build.json"),
 ("挂机破坏神","mana_tool","人物属性与耗蓝工具","app.py backend.py","reader.js solver.js attributes.js runtime.js supported_build.json"),
 ("挂机破坏神","offline_trainer","挂机破坏神离线修改器","app.py backend.py search.py","native.js runtime.js supported_build.json"),
 ("生存日志","","生存日志实时工具","app.py backend.py","runtime.js runtime_read.js runtime_write.js"),
 ("无休仙途","","无休仙途修改器","app.py backend.py catalog.py affix_values.py ui_theme.py ui_choice.py","catalog.json runtime.js affix_values.js game_speed.js version.json"),
 ("龙之剑","src","龙之剑修改器","app.py saves.py workshop.ico","ui"),
]
