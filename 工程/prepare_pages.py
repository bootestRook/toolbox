from pathlib import Path
import re
import shutil
from build_tools import OUT,TOOLS,PY,copy,edit

MOD=OUT/"组件/pages"
def ready():
    MOD.mkdir(parents=True,exist_ok=True)
    (MOD/"__init__.py").touch()
    parts=["world","effects_page","attributes","offline","survival","endless","dragon"]
    for pkg,row in zip(parts,PY,strict=True):
        game,sub,name,code,assets=row
        target=MOD/pkg
        target.mkdir(parents=True,exist_ok=True)
        (target/"__init__.py").touch()
        for name in (code+" "+assets).split():
            if name=="launcher.py" or name=="workshop.ico" or (pkg=="dragon" and name=="app.py"):continue
            copy(TOOLS/game/sub/name,target/name)
        internal={Path(x).stem for x in code.split() if x.endswith(".py")}
        for f in target.glob("*.py"):
            if f.name=="__init__.py":continue
            t=f.read_text(encoding="utf-8-sig")
            t=re.sub(r"from (\w+) import ",lambda m:("from ."+m[1]+" import ") if m[1] in internal else m[0],t)
            if pkg=="dragon":t=t.replace('DEFAULT_GAME = Path(r"D:\\Steam\\steamapps\\common\\DragonSword  Awakening")','DEFAULT_GAME = Path(__import__("os").environ.get("TRAVELER_dragon",r"D:\\Steam\\steamapps\\common\\DragonSword  Awakening"))')
            t=re.sub(r"^(ASSETS|ASSET_DIR|RESOURCE)\s*=\s*Path\(getattr\(sys,.*$",r"\1 = Path(__file__).resolve().parent",t,flags=re.M)
            t=re.sub(r"^(HOME|APP_DIR)\s*=\s*Path\(sys.executable\).*",lambda m:m[1]+' = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"'+game+'"',t,flags=re.M)
            t=re.sub(r"""Path\((r['"]D:\\Steam\\steamapps\\common\\[^'"]+['"])\)""",lambda m:'Path(__import__("os").environ.get("TRAVELER_'+("desk" if pkg in ("offline","effects_page","attributes") else pkg)+'",'+m[1]+'))',t)
            t=t.replace("Path(self.version['game_dir'])","Path(__import__('os').environ.get('TRAVELER_endless',self.version['game_dir']))")
            if pkg=="endless" and f.name=="app.py":
                t=re.sub(r"def bundled_root\(\):\n    return [^\n]+", "def bundled_root():\n    return Path(__file__).resolve().parent",t)
                t=re.sub(r"def output_root\(\):\n    return [^\n]+", 'def output_root():\n    return Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"无休仙途"',t)
            if pkg=="world" and f.name=="app.py":
                t=t.replace("self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,value)\n        self.show()","from panel_options import set_topmost\n        set_topmost(value)")
            if pkg in ("survival","endless","effects_page","offline","attributes") and f.name=="app.py":
                t=re.sub(r"class (App|SurvivalApp)\(ctk.CTk\):",r"class \1(ctk.CTkFrame):",t)
                i=t.index("ctk.CTkFrame):",t.index("class SurvivalApp(" if pkg=="survival" else "class App("))
                before,t=t[:i],t[i:]
                t=t.replace("def __init__(self","def __init__(self, master",1)
                t=t.replace("super().__init__()","super().__init__(master, corner_radius=0)",1).replace('super().__init__(fg_color=COLORS["bg"])','super().__init__(master,corner_radius=0,fg_color=COLORS["bg"])',1)
                t=re.sub(r"^        self\.(?:title|geometry|minsize|protocol|attributes)\(.*\)\n","",t,flags=re.M)
                t=t.replace("self.attributes(","self.winfo_toplevel().attributes(").replace("self.iconbitmap(","self.winfo_toplevel().iconbitmap(")
                t=before+t
                if pkg=="offline":
                    t=t.replace("tk.BooleanVar(value=True)","tk.BooleanVar(value=False)",1).replace("self.winfo_toplevel().attributes('-topmost', self.topmost.get())","__import__('panel_options').set_topmost(self.topmost.get())")
                t=re.sub(r"ctk.set_appearance_mode\(['\"]dark['\"]\)",'ctk.set_appearance_mode("light")',t)
                t=re.sub(r"^\s*ctk\.set_default_color_theme\([^\n]+\)\s*$","",t,flags=re.M)
            # Desktop-only launchers do not belong in a library page.
            t=re.split(r"^if __name__\s*==\s*['\"]__main__['\"]:",t,flags=re.M)[0]
            f.write_text(t,encoding="utf-8")
            edit(f,theme=True)
        if pkg=="dragon":
            for f in (target/"ui").glob("*.css"):edit(f,theme=True)
            f=target/"ui/index.html";edit(f,[("</body>",'<script src="qrc:///qtwebchannel/qwebchannel.js"></script><script src="channel.js"></script></body>')])
            copy(Path(__file__).with_name("dragon_channel.js"),target/"ui/channel.js")
            copy(Path(__file__).with_name("dragon_handbook.css"),target/"ui/handbook.css")
            edit(f,[('</head>','  <link rel="stylesheet" href="handbook.css" />\n  </head>'),
                    ('          <p class="game">龙之剑 · 觉醒</p>\n','')])
    for g in ("梦之形","生存日志","不问凡尘","无休仙途","挂机破坏神","最后纪元"):
        (OUT/"资料"/g).mkdir(parents=True,exist_ok=True)
    preset=OUT/"资料/梦之形/配装预设.json"
    if not preset.exists():copy(TOOLS/"梦之形/配装预设.json",preset)

if __name__=="__main__":ready()

