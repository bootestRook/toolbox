"""Build the single toolbox process. The game pages are importable modules and .NET control libraries."""
from pathlib import Path
import os
import shutil
import sys
import subprocess
from build_tools import OUT,TOOLS,WORK,run
from prepare_pages import ready

def main():
    root=WORK/"release"
    root.mkdir(exist_ok=True)
    envdir=WORK/"integration-venv"
    py=envdir/"Scripts/python.exe"
    if not py.exists():subprocess.run([sys.executable,"-m","venv",str(envdir)],check=True)
    dragon=Path(os.environ.get("TRAVELER_DRAGON_ENV",str(WORK.parent/"dsa-upstream-1130/runtime")))
    installed=[TOOLS/"挂机破坏神/.venv",TOOLS/"不问凡尘/.venv",dragon,TOOLS/"生存日志/.venv"]
    (envdir/"Lib/site-packages/projects.pth").write_text("".join(str(x/"Lib/site-packages")+"\n" for x in installed),encoding="utf-8")
    ready()
    env=dict(os.environ,PYTHONUTF8="1",PYTHONIOENCODING="utf-8",PYINSTALLER_CONFIG_DIR=str(root/"cache"))
    windir=Path(os.environ["WINDIR"])
    env["PATH"]=os.pathsep.join(map(str,(py.parent,Path(sys.base_prefix),windir/"System32",windir)))
    run([py,"-m","PyInstaller","--noconfirm","--onedir","--windowed","--contents-directory","运行库",
         "--name","旅人工具箱","--icon",OUT/"界面/手册.ico","--paths",OUT/"组件",
         "--collect-all","customtkinter","--collect-all","pythonnet","--collect-all","clr_loader","--hidden-import","panel_options",
         "--exclude-module","numpy","--exclude-module","matplotlib","--exclude-module","IPython",
         "--distpath",root/"dist","--workpath",root/"build","--specpath",root,OUT/"工程/desktop.py"],root,root/"build.log",env)
    made=root/"dist/旅人工具箱"
    shutil.copytree(made/"运行库",OUT/"运行库",dirs_exist_ok=True)
    shutil.copy2(made/"旅人工具箱.exe",OUT/"旅人工具箱.exe")
    print("已生成",OUT/"旅人工具箱.exe")
if __name__=="__main__":main()

