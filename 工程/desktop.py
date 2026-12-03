from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import ctypes
from ctypes import wintypes
import json
import os
import sys
import traceback
from threading import Event,Thread
from PySide6.QtCore import QObject,Qt,QUrl,Signal,Slot,QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication,QFileDialog,QMainWindow,QWidget,QVBoxLayout,QMessageBox,QStackedWidget
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from catalog import GAMES,BY_ID,MODS
from library import Settings,is_running,read_acf
from discovery import discover,installed_game
from deploy import Installer
from game_pages import managed
from workspace import Workspace

HOME=Path(sys.executable).parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/"组件"))
os.environ["TRAVELER_HOME"]=str(HOME)
class Api(QObject):
    finished=Signal(str,str)
    locationsChanged=Signal()
    scanResult=Signal(object,bool,str)
    def __init__(self,owner,fixture=None):
        super().__init__(owner)
        self.owner=owner;self.pages=owner.pages
        self.settings=Settings()
        self.fixture=fixture;self.installer=Installer(HOME)
        self.detected={}
        self.scanning=False
        self.scan_error=""
        self.stop_scan=Event()
        self.scanResult.connect(self.receive_scan,Qt.ConnectionType.QueuedConnection)
        self.executor=ThreadPoolExecutor(1)
        self.installing=False
    def rescan(self):
        if self.fixture is not None or self.scanning or self.stop_scan.is_set():return
        cached=self.settings.data.get("detected",{})
        cached=dict(cached) if isinstance(cached,dict) else {}
        for g in GAMES:
            manual=self.settings.data.get("path-"+g["id"])
            if isinstance(manual,str):cached[g["id"]]=manual
        self.scanning=True
        self.scan_error=""
        self.locationsChanged.emit()
        def scan():
            latest=dict(self.detected)
            error=""
            try:
                for latest in discover(GAMES,cached,self.stop_scan,ignored=(HOME,)):
                    if self.stop_scan.is_set():return
                    self.scanResult.emit(latest,False,"")
            except Exception as exc:
                error="部分目录未能检测。"+str(exc)
            if not self.stop_scan.is_set():
                self.scanResult.emit(latest,True,error)
        Thread(target=scan,name="游戏目录检测",daemon=True).start()
    @Slot(object,bool,str)
    def receive_scan(self,paths,done,error):
        if self.stop_scan.is_set():return
        changed=self.detected!=paths
        self.detected=paths
        if done:
            self.scanning=False
            self.scan_error=error
        if not error and paths!=self.settings.data.get("detected",{}):
            try:self.settings.put("detected",paths)
            except OSError:self.scan_error="已识别目录，本次结果无法缓存。"
        if changed or done:self.locationsChanged.emit()
    def path(self,g):
        key=g["id"]
        root=None
        if self.fixture is not None:root=self.fixture.get(key)
        else:
            for raw in (self.settings.data.get("path-"+key),self.detected.get(key)):
                if isinstance(raw,str) and installed_game(g,Path(raw)):
                    root=Path(raw)
                    break
        env_key="TRAVELER_"+key
        if root and os.environ.get(env_key)!=str(root):
            os.environ[env_key]=str(root)
            for pkg,var in {"world":[("world.backend","SOURCE")],"desk":[("effects_page.backend","GAME_DIR")],
                            "survival":[("survival.backend","GAME_DIR")],"dragon":[("dragon.saves","DEFAULT_GAME")]}.get(key,[]):
                module=sys.modules.get("pages."+pkg)
                if module:setattr(module,var,root)
        elif not root:os.environ.pop(env_key,None)
        return root
    @Slot(str,str,result=str)
    def request(self,name,raw):
        try:
            value=self.action(name,json.loads(raw))
            return json.dumps({"ok":True,"value":value},ensure_ascii=False)
        except Exception as e:
            return json.dumps({"ok":False,"message":str(e)},ensure_ascii=False)
    def action(self,name,args):
        if name=="rescan":
            self.rescan()
            return True
        if name=="library":
            return {"games":[{**g,"path":str(self.path(g) or "")} for g in GAMES],"recent":self.settings.data.get("recent",[]),"mods":MODS,
                    "scanning":self.scanning,"scanError":self.scan_error}
        g=BY_ID[args[0]];root=self.path(g)
        if name=="enter":
            QTimer.singleShot(0,lambda:self.owner.workspace.select(g["id"]))
            return
        elif name=="details":return {"path":str(root or ""),"running":is_running(g),"mods":{k:self.installer.installed(root,k) for k in g.get("mods",[])}}
        elif name=="select_folder":
            directory=QFileDialog.getExistingDirectory(self.owner,"选择"+g["name"]+"安装目录",str(root or ""))
            if not directory:return False
            target=Path(directory)
            if g["id"]=="meteor" and target.name.lower()=="game":target=target.parent
            if not installed_game(g,target):raise ValueError("所选目录缺少有效的游戏程序或配套数据。")
            for key in [g["id"],*{"dream":["stars"],"desk":["effects","attributes"]}.get(g["id"],[])]:
                if key in self.pages.instances and not self.pages.discard(key):raise ValueError("当前操作尚未结束，请稍后再切换目录。")
            self.settings.put("path-"+g["id"],str(target));self.path(g)
            self.locationsChanged.emit()
            return True
        elif name=="deploy":
            if self.installing:raise ValueError("上一项部署仍在进行。")
            if g["id"] in ("epoch","meteor"):managed(HOME)
            self.installing=True
            def apply():
                try:message=self.installer.apply(g,root,args[1]);ok=True
                except Exception as e:message=str(e);ok=False
                finally:self.installing=False
                self.finished.emit(args[2],json.dumps({"ok":ok,"value":message,"message":message},ensure_ascii=False))
            self.executor.submit(apply)
        elif name=="play":
            if not root:raise ValueError("请先选择游戏目录。")
            if g["id"]=="epoch":raise ValueError("请在基础功能页启动离线游戏。")
            apps=root.parent.parent
            manifest=read_acf(apps/("appmanifest_"+str(g["app"])+".acf"))
            if root.parent.name.lower()=="common" and manifest.get("installdir","").casefold()==root.name.casefold():
                os.startfile("steam://rungameid/"+str(g["app"]))
            else:
                executable=root/g["marker"]
                os.startfile(executable,cwd=str(executable.parent))
        else:raise ValueError("未知操作。")

class Window(QMainWindow):
    def __init__(self,fixture=None):
        super().__init__()
        self.setWindowTitle("旅人工具箱");self.setWindowIcon(QIcon(str(HOME/"界面/手册.ico")))
        self.resize(1320,900);self.setMinimumSize(810,560)
        os.environ["TRAVELER_WINDOW"]=str(int(self.winId()))
        self.deck=QStackedWidget();self.setCentralWidget(self.deck)
        self.web=QWebEngineView();self.deck.addWidget(self.web)
        self.workspace=Workspace(self,HOME);self.deck.addWidget(self.workspace)
        self.pages=self.workspace.pages;self.api=Api(self,fixture)
        self.api.finished.connect(self.workspace.installed)
        self.api.locationsChanged.connect(self.workspace.locations_changed)
        self.channel=QWebChannel(self);self.channel.registerObject("bridge",self.api);self.web.page().setWebChannel(self.channel)
        self.web.setUrl(QUrl.fromLocalFile(str(HOME/"界面/index.html")))
        QTimer.singleShot(0,self.api.rescan)
    def go_home(self):
        self.pages.hide();self.deck.setCurrentWidget(self.web)
        self.web.page().runJavaScript("refreshHome()")
    def closeEvent(self,event):
        if self.api.installing or not self.pages.end():
            event.ignore();QMessageBox.information(self,"旅人工具箱","当前操作仍在进行，请在完成后关闭。");return
        self.api.executor.shutdown(wait=False)
        self.api.stop_scan.set()
        event.accept()

def main():
    ctypes.windll.ole32.OleInitialize(None)
    if len(sys.argv)==3 and sys.argv[1]=="--verify-pages":
        import contextlib
        from verify_pages import run
        with Path(sys.argv[2]).open("w",encoding="utf-8",buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            try:success=run()
            except Exception:traceback.print_exc();success=False
        return 0 if success else 1
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR];kernel.CreateMutexW.restype=wintypes.HANDLE
    handle=kernel.CreateMutexW(None,False,r"Local\TravelerWorkshop.Desktop")
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:
        u=ctypes.windll.user32;u.FindWindowW.restype=wintypes.HWND
        hwnd=u.FindWindowW(None,"旅人工具箱")
        if hwnd:u.ShowWindow(wintypes.HWND(hwnd),9);u.SetForegroundWindow(wintypes.HWND(hwnd))
        return
    app=QApplication(sys.argv)
    app.setApplicationName("旅人工具箱");app.setQuitOnLastWindowClosed(False)
    window=Window();window.show()
    window.destroyed.connect(app.quit)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    return app.exec()

def finish(status):
    # All pages, workers, and deployment jobs have already closed. Tcl and CLR
    # have different owner threads; Python's finalizer pass cannot honor both.
    # Remove this explicit process exit when the last Tk page moves to Qt.
    for stream in (sys.stdout,sys.stderr):
        if stream is not None:stream.flush()
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.TerminateProcess.argtypes=(wintypes.HANDLE,wintypes.UINT)
    if not kernel.TerminateProcess(kernel.GetCurrentProcess(),status or 0):
        raise ctypes.WinError(ctypes.get_last_error())

if __name__=="__main__":
    try:code=main()
    except Exception:
        path=Path(os.environ["TEMP"])/"TravelerWorkshop-error.log"
        path.write_text(traceback.format_exc(),encoding="utf-8")
        ctypes.windll.user32.MessageBoxW(None,"启动失败，详情见 "+str(path),"旅人工具箱",16)
        code=1
    finish(code)

