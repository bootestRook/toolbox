from pathlib import Path
from tempfile import TemporaryDirectory
import ctypes
import json
import os
import sys
import time
import traceback
import psutil
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QApplication
from desktop import Window,HOME
from catalog import GAMES

def run():
    ctypes.windll.ole32.OleInitialize(None)
    import faulthandler
    tracefile=open(Path(os.environ["TEMP"])/"TravelerWorkshop-build/ui-trace.log","w")
    faulthandler.dump_traceback_later(30,repeat=True,file=tracefile)
    app=QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    from verify_discovery import verify
    verify(app)
    with TemporaryDirectory(prefix="TravelerPages-") as tmp:
        base=Path(tmp);fixture={}
        for g in GAMES:
            folder=base/g["id"];f=folder/g["marker"];f.parent.mkdir(parents=True,exist_ok=True);f.touch();fixture[g["id"]]=folder
            if g["id"]=="meteor":
                for n in ("script.js","index.html","package.json"):(folder/"Game"/n).touch()
        window=Window(fixture)
        window.api.settings.file=base/"settings.json";window.api.settings.data={}
        window.show()
        def pump(sec):
            end=time.monotonic()+sec
            while time.monotonic()<end:app.processEvents();time.sleep(.012)
        def js(expr):
            out=[];window.web.page().runJavaScript(expr,0,lambda x:out.append(x))
            for i in range(160):
                if out:return out[0]
                pump(.02)
            raise RuntimeError("JS timeout")
        def wait(pred,sec=15):
            until=time.monotonic()+sec
            while not pred():
                if time.monotonic()>until:raise RuntimeError("timeout")
                pump(.12)
        report={}
        try:
            wait(lambda:js("document.querySelectorAll('.game').length")==len(GAMES))
            pump(.4)
            print(f"游戏库 {len(GAMES)} 张卡片",flush=True)
            js("document.querySelector('#search').value='耗蓝'; document.querySelector('#search').dispatchEvent(new Event('input'));")
            wait(lambda:js("document.querySelectorAll('.game').length")==1)
            js("document.querySelector('.game').click()")
            wait(lambda:window.pages.active=="desk")
            assert window.deck.currentWidget() is window.workspace
            window.go_home()
            wait(lambda:js("document.querySelectorAll('.game').length")==len(GAMES))
            print("功能搜索、卡片进入和返回游戏库通过",flush=True)
            for game,key in [("princess","princess"),("dragon","dragon"),("dream","dream"),("dream","stars"),("meteor","meteor"),("epoch","epoch"),("taiwu","taiwu"),("world","world"),("desk","desk"),("desk","effects"),("desk","attributes"),("survival","survival"),("endless","endless"),("blade","settings")]:
                try:
                    print("检查",key,flush=True)
                    window.workspace.select(game,key)
                    if window.workspace.note.isVisible():raise RuntimeError(window.workspace.note.text())
                    assert key=="settings" or window.pages.active==key
                    pump(.6)
                    if key!="settings":
                        area,panel=window.pages.instances[key]
                        assert area.isVisible() and area.width()>300 and area.height()>200
                        if getattr(panel,"handle",None):
                            from ctypes import wintypes
                            child=ctypes.windll.user32.IsChild
                            child.argtypes=[wintypes.HWND,wintypes.HWND]
                            assert child(int(window.winId()),int(panel.handle)), "功能页未嵌入主窗口"
                        if hasattr(panel,"content"): assert panel.content.winfo_exists()
                        if key=="dragon":
                            result=[];panel.page().runJavaScript("document.body.innerText",0,result.append);pump(.5)
                            if not result or len(result[0])<24:raise AssertionError(result)
                        if key=="world":
                            panel.switch(2);assert panel.stack.currentIndex()==2
                        if key=="princess":
                            from System import IntPtr, Object
                            from System.Windows.Controls import ComboBox,TabItem,TextBox
                            from System.Windows.Interop import HwndSource
                            import clr
                            view=HwndSource.FromHwnd(IntPtr(panel.handle)).RootVisual
                            assert view.GetType().FullName=="Traveler.Princess.PrincessPage"
                            dictionaries=view.Resources.MergedDictionaries
                            theme=next(d for d in dictionaries if d.Source and str(d.Source).endswith("Dream/GuideTheme.xaml"))
                            tabs=view.FindName("Tabs")
                            expected=(("基础","BaseView"),("属性","StatsView"),("道具","ItemsView"),("人物好感","FriendsView"))
                            assert tabs.IsEnabled and tabs.Items.Count==len(expected)
                            tab_style=theme[clr.GetClrType(TabItem)]
                            for index,(title,name) in enumerate(expected):
                                tabs.SelectedIndex=index;pump(.1)
                                tab=tabs.Items[index]
                                active=view.FindName(name)
                                assert str(tab.Header)==title and active.IsVisible
                                assert Object.ReferenceEquals(tab.Style,tab_style)
                                if name=="ItemsView":
                                    assert active.FindName("ItemPicker").GetType().FullName=="RunEditor.Picker"
                                    for field,resource in (("Categories",clr.GetClrType(ComboBox)),
                                                           ("Quantity",clr.GetClrType(TextBox)),("AddButton","Primary")):
                                        assert Object.ReferenceEquals(active.FindName(field).Style,theme[resource]),field
                                    assert not active.FindName("AddButton").IsEnabled
                            tabs.SelectedIndex=0
                        if key=="epoch":
                            from System import IntPtr
                            from System.Windows.Controls import Grid
                            from System.Windows.Interop import HwndSource
                            view=HwndSource.FromHwnd(IntPtr(panel.handle)).RootVisual
                            tabs=view.FindName("Tabs")
                            assert tabs.IsEnabled and tabs.Items.Count==3
                            for index,field in ((1,"ItemPage"),(2,"EquipmentPage"),(0,"FeatureHost")):
                                tabs.SelectedIndex=index;pump(.1)
                                content=view.FindName(field)
                                assert content.IsVisible and not content.IsEnabled
                            old_size=window.size()
                            window.resize(906,660);pump(.2)
                            assert Grid.GetRow(view.FindName("FeatureRight"))==1
                            window.resize(old_size);pump(.2)
                        if key=="taiwu":
                            def buttons(control):
                                for item in control.Controls:
                                    if hasattr(item,"PerformClick"):yield item
                                    yield from buttons(item)
                            controls=list(buttons(panel.form))
                            actions=[b for b in controls if b.Text=="应用"]
                            assert len(actions)==3 and all(b.Width>b.Height and not b.Enabled for b in actions)
                            for title in ("装备词缀","特殊词条","全部词条","基础功能"):
                                target=next(b for b in controls if b.Text==title)
                                assert target.Visible
                                target.PerformClick();pump(.05)
                        if key=="desk":
                            from game_pages import wait_for_ui
                            def exercise():
                                view=panel.loop.pages["desk"][1];view.show_page("装备词条")
                                assert view.page=="装备词条"
                                view.show_page("基础功能")
                            wait_for_ui(panel.loop.submit(exercise))
                    report[key]="通过"
                except Exception as e:
                    report[key]=str(e);print("失败",key,e,flush=True)
            children=[p.name() for p in psutil.Process().children(recursive=True) if p.is_running()]
            print("子进程",children,flush=True)
            assert not any("修改器" in n or "旅人手册" in n for n in children)
            window.go_home();pump(.3)
            if not window.pages.end():raise RuntimeError("有页面拒绝正常关闭")
            window.close();pump(.3)
        finally:
            print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
        faulthandler.cancel_dump_traceback_later();tracefile.close()
        return len(report)==14 and all(v=="通过" for v in report.values())
if __name__=="__main__":
    from desktop import finish
    finish(0 if run() else 1)

