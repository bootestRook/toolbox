"""One Tk message loop on its owning thread, with frame-based pages hosted by Qt."""
import queue
import threading
import time
from concurrent.futures import Future

_retired_tcl=None

class TkLoop:
    def __init__(self):
        self.events=queue.Queue()
        self.ready=threading.Event()
        self.pages={}
        self.thread=threading.Thread(target=self.run,name="TravelerTk",daemon=True)
        self.thread.start()
        if not self.ready.wait(10):raise RuntimeError("Tk 功能页启动超时。")
    def run(self):
        import customtkinter as ctk
        from handbook_tk import apply
        apply(ctk)
        self.root=ctk.CTk()
        self.root.overrideredirect(True);self.root.attributes("-alpha",0)
        self.root.geometry("1x1+-31000+-31000")
        self.root.after(15,self.drain)
        self.ready.set()
        self.root.mainloop()
        self.release_root()
    def release_root(self):
        global _retired_tcl
        from customtkinter import AppearanceModeTracker,ScalingTracker
        root=self.root
        # A few Tk variables can outlive their widgets. Keep the one interpreter
        # alive until process exit so CPython cannot destroy it on the Qt thread.
        _retired_tcl=root.tk
        root.destroy()
        if root in AppearanceModeTracker.app_list:
            AppearanceModeTracker.app_list.remove(root)
        ScalingTracker.window_dpi_scaling_dict.pop(root,None)
        self.root=None
    def drain(self):
        while True:
            try:fn,future=self.events.get_nowait()
            except queue.Empty:break
            try:future.set_result(fn())
            except Exception as exc:future.set_exception(exc)
        self.root.after(15,self.drain)
    def submit(self,fn):
        f=Future();self.events.put((fn,f));return f
    def mount(self,key,container):
        def build():
            import tkinter as tk
            from game_pages import set_parent,show
            from pages.offline.app import App as Offline
            from pages.effects_page.app import App as Effects
            from pages.attributes.app import App as Attributes
            from pages.endless.app import App as Endless
            from pages.survival.app import SurvivalApp
            frame=tk.Frame(self.root,width=1040,height=700)
            frame.pack_propagate(False)
            frame.place(x=0,y=0,width=1040,height=700)
            app={"desk":Offline,"effects":Effects,"attributes":Attributes,"endless":Endless,"survival":SurvivalApp}[key](master=frame)
            app.pack(fill="both",expand=True)
            self.root.update_idletasks()
            self.pages[key]=(frame,app)
            handle=frame.winfo_id()
            set_parent(handle,container)
            show(handle,5)
            return handle
        return self.submit(build)
    def size(self,key,w,h):
        def update():
            if key in self.pages:
                from game_pages import move
                frame=self.pages[key][0]
                frame.place_configure(width=w,height=h)
                move(frame.winfo_id(),0,0,w,h,True)
        self.submit(update)
    def close(self,key):
        done=Future()
        def begin():
            if key not in self.pages:done.set_result(True);return
            frame,app=self.pages[key]
            method={"desk":"close","effects":"request_close","attributes":"request_close","survival":"on_close","endless":"_close"}[key]
            requested=False
            deadline=time.monotonic()+9
            def check():
                nonlocal requested
                if not app.winfo_exists():
                    frame.destroy();self.pages.pop(key,None);done.set_result(True)
                elif time.monotonic()>deadline:done.set_result(False)
                else:
                    # The offline editor declines a close request while refreshing.
                    # Submit once its worker is free, including when rebinding a moved game.
                    if not requested and (key!="desk" or not app.busy):
                        if not getattr(app,"closing",False):getattr(app,method)()
                        requested=True
                    self.root.after(40,check)
            check()
        future=self.submit(begin)
        def failed(f):
            if f.exception() and not done.done():done.set_exception(f.exception())
        future.add_done_callback(failed)
        return done
    def stop(self):
        self.submit(self.root.quit)
        self.thread.join(8)
        if self.thread.is_alive():raise RuntimeError("功能页仍在关闭。")

