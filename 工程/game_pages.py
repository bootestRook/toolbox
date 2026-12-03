from pathlib import Path
import base64
import ctypes as c
from ctypes import wintypes as W
import json
import os
import sys
import time

from PySide6.QtCore import Qt,QTimer,QObject,Slot,QUrl
from PySide6.QtWidgets import QWidget,QVBoxLayout,QScrollArea,QFileDialog,QApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView

u=c.WinDLL("user32",use_last_error=True)
def win(name,result,*args):
    fn=getattr(u,name);fn.argtypes=args;fn.restype=result;return fn
set_parent=win("SetParent",W.HWND,W.HWND,W.HWND)
move=win("MoveWindow",W.BOOL,W.HWND,c.c_int,c.c_int,c.c_int,c.c_int,W.BOOL)
show=win("ShowWindow",W.BOOL,W.HWND,c.c_int)
is_window=win("IsWindow",W.BOOL,W.HWND)

def managed(home):
    from pythonnet import load
    load("coreclr",runtime_config=str(home/"组件/desktop.runtimeconfig.json"))
    import clr
    clr.AddReference(str(home/"组件/TravelerPanels.dll"))
    from Traveler import PanelHost
    PanelHost.Home=str(home)
    return PanelHost

class NativeSurface(QWidget):
    """A real child surface in the shared window; all controls live in this process."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.handle=0
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()
    def fit(self):
        if self.handle:
            ratio=self.devicePixelRatioF()
            move(self.handle,0,0,max(1,round(self.width()*ratio)),max(1,round(self.height()*ratio)),True)
    def activate(self):
        self.fit()
        if self.handle:show(self.handle,5)

class DotPage(NativeSurface):
    def __init__(self,key,parent):
        super().__init__(parent)
        self.key=key
        self.form=None
    def mount(self,home,gamepath):
        key=self.key
        mgr=managed(home)
        if key=="taiwu":
            import clr
            clr.AddReference("System.Windows.Forms")
            clr.AddReference(str(home/"组件/TaiwuPanel.dll"))
            from TaiwuModifier import MainForm
            from System.Windows.Forms import FormBorderStyle
            MainForm.DataDirectory=str(home/"资料/太吾异世劫");MainForm.GameDirectory=str(gamepath)
            self.form=MainForm();self.form.TopLevel=False;self.form.FormBorderStyle=getattr(FormBorderStyle,"None")
            self.handle=self.form.Handle.ToInt64()
            set_parent(self.handle,int(self.winId()));self.form.Show()
        else:self.handle=int(mgr.Mount(key,int(self.winId()),str(gamepath)))
        self.manager=mgr
    def end(self):
        if self.form:
            self.form.Close();self.form.Dispose();return True
        return self.manager.Close(self.key)

from tk_pages import TkLoop

def wait_for_ui(task):
    from PySide6.QtCore import QEventLoop
    deadline=time.monotonic()+12
    while not task.done():
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents,5)
        time.sleep(.005)
        if time.monotonic()>deadline:raise RuntimeError("原生页面响应超时。")
    return task.result()

class TkPage(NativeSurface):
    def __init__(self,key,loop,parent):
        super().__init__(parent)
        self.loop=loop;self.key=key
        self.last_size=None
    def mount(self,home,gamepath):
        self.handle=wait_for_ui(self.loop.mount(self.key,int(self.winId())))
    def fit(self):
        if self.handle:
            ratio=self.devicePixelRatioF()
            size=(max(1,round(self.width()*ratio)),max(1,round(self.height()*ratio)))
            if size!=self.last_size:
                self.last_size=size
                self.loop.size(self.key,*size)
    def activate(self):
        self.fit()
    def end(self):
        ok=wait_for_ui(self.loop.close(self.key))
        if ok:self.handle=0
        return ok

class DragonBridge(QObject):
    def __init__(self,parent):
        super().__init__(parent)
        from pages.dragon.saves import SaveLibrary
        self.lib=SaveLibrary()
        self.owner=parent
    @Slot(str,str,result=str)
    def request(self,name,body):
        from pages.dragon.saves import CATALOG,SLOT
        try:
            args=json.loads(body)
            if name=="bootstrap":result={"slots":self.lib.slots(),"catalog":CATALOG,"initial":None}
            elif name=="choose":
                file,_=QFileDialog.getOpenFileName(self.owner,"选择龙之剑存档","","龙之剑存档 (*.db)")
                result={"key":self.lib.register(Path(file)),"slots":self.lib.slots()} if file else None
            elif name=="read":result=self.lib.snapshot(*args)
            elif name=="save":result=self.lib.apply(*args)
            elif name=="backups":
                path=self.lib.backup_dir(*args);path.mkdir(parents=True,exist_ok=True);os.startfile(path);result=True
            elif name=="thumbnail":
                f=self.lib.paths[args[0]];pic=f.with_name("ScreenShot_"+SLOT.fullmatch(f.name)[2]+".png")
                result="data:image/png;base64,"+base64.b64encode(pic.read_bytes()).decode() if pic.is_file() and pic.stat().st_size<5_000_000 else ""
            else:raise ValueError(name)
            return json.dumps({"ok":True,"value":result},ensure_ascii=False)
        except Exception as e:return json.dumps({"ok":False,"message":str(e)},ensure_ascii=False)

class DragonPage(QWebEngineView):
    def __init__(self,home):
        super().__init__()
        self.channel=QWebChannel(self);self.bridge=DragonBridge(self)
        self.channel.registerObject("bridge",self.bridge);self.page().setWebChannel(self.channel)
        self.setUrl(QUrl.fromLocalFile(str(home/"组件/pages/dragon/ui/index.html")))

MINIMUM={"dream":(670,470),"stars":(455,400),"epoch":(680,490),"taiwu":(650,515),"meteor":(780,540),"world":(1050,680),
         "desk":(1070,730),"effects":(940,800),"attributes":(900,680),"survival":(1040,695),"endless":(1050,695)}

class PageStack:
    def __init__(self,home,owner):
        self.home=home;self.owner=owner;self.instances={};self.tkloop=None;self.active=None
        self.has_managed_page=False
        self.roots={}
    def open(self,key,root):
        if key in self.instances and self.roots[key]!=root and not self.discard(key):
            raise RuntimeError("当前操作尚未结束，请稍后再切换目录。")
        if self.active!=key:self.hide()
        if key not in self.instances:
            if key in ("desk","effects","attributes"):
                for previous in {"desk","effects","attributes"} & self.instances.keys():
                    if not self.discard(previous):raise RuntimeError("上一功能组仍在恢复，请稍后再切换。")
            area=QScrollArea(self.owner);area.setObjectName("gameSurface");area.setFrameShape(QScrollArea.Shape.NoFrame);area.setWidgetResizable(True)
            self.owner.addWidget(area)
            if key in ("dream","stars","epoch","taiwu","meteor"):widget=DotPage(key,area.viewport())
            elif key=="world":
                from pages.world.app import Window,STYLE
                widget=Window();widget.setParent(self.owner,Qt.WindowType.Widget);widget.setStyleSheet(STYLE)
            elif key=="dragon":widget=DragonPage(self.home)
            elif key=="princess":
                from princess_page import PrincessPanel
                widget=PrincessPanel(key,area.viewport())
            else:
                if self.tkloop is None:self.tkloop=TkLoop()
                widget=TkPage(key,self.tkloop,area.viewport())
            if key in MINIMUM:widget.setMinimumSize(*MINIMUM[key])
            area.setWidget(widget)
            self.owner.setCurrentWidget(area)
            area.show()
            widget.show()
            try:
                if isinstance(widget,NativeSurface):widget.mount(self.home,root)
                if isinstance(widget,DotPage) and key!="taiwu":self.has_managed_page=True
            except Exception:
                self.owner.removeWidget(area);area.deleteLater()
                raise
            self.instances[key]=(area,widget)
            self.roots[key]=root
        self.active=key
        area,widget=self.instances[key]
        self.owner.setCurrentWidget(area)
        area.show()
        if isinstance(widget,NativeSurface):widget.activate()
    def hide(self):
        if self.active in self.instances:self.instances[self.active][0].hide()
        self.active=None
    def discard(self,key):
        area,widget=self.instances[key]
        if isinstance(widget,(DotPage,TkPage)):
            if not widget.end():return False
        elif key=="world" and not widget.close():
            if not widget.worker.wait(4500):return False
            widget.close()
        self.owner.removeWidget(area);area.hide();area.deleteLater();del self.instances[key]
        if self.active==key:self.active=None
        return True
    def end(self):
        for key in list(self.instances):
            if not self.discard(key):return False
        if self.tkloop:
            self.tkloop.stop()
            self.tkloop=None
        if self.has_managed_page:
            from System.Windows import Application
            if Application.Current is not None:
                Application.Current.Shutdown()
            self.has_managed_page=False
        return True

