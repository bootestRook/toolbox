"""Drive the handbook's embedded WPF page using the existing live game client."""
from concurrent.futures import ThreadPoolExecutor
import json
import time

from PySide6.QtCore import QTimer

from game_pages import DotPage
import princess_live


class PrincessPanel(DotPage):
    def mount(self, home, gamepath):
        super().mount(home, gamepath)
        from System import IntPtr
        from System.Windows.Interop import HwndSource

        self.view = HwndSource.FromHwnd(IntPtr(self.handle)).RootVisual
        self.view.Command += self.command
        self.root = gamepath
        self.located = (gamepath / "MagicalPrincess.exe").is_file()
        self.ready = False
        self.installed = None
        self.catalog_loaded = False
        self.next_poll = 0
        self.jobs = {}
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="梦幻魔法公主")
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.tick)
        if not self.located:
            self.view.SetOffline("请先在「游戏目录」中选择安装位置。")
        self.controls()

    def activate(self):
        super().activate()
        if self.located:
            self.next_poll = 0
            self.timer.start()
            self.tick()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "timer"):
            self.timer.stop()

    def controls(self):
        self.view.SetControls(self.located, self.installed is False, self.writing())

    def writing(self):
        return any(op in self.jobs for op in ("set", "add", "install"))

    def submit(self, op, **args):
        if op in self.jobs:
            return
        if op in ("installed", "install"):
            call = self.pool.submit(getattr(princess_live, op), self.root)
        else:
            call = self.pool.submit(princess_live.request, op, game_root=self.root, **args)
        self.jobs[op] = call

    def command(self, op, key, value):
        if not self.located or self.writing():
            return
        if op == "refresh":
            self.next_poll = 0
            self.installed = None
            self.catalog_loaded = False
        elif op == "install":
            self.submit("install")
            self.view.Tell("正在安装连接组件…", False)
        elif self.ready and op in ("set", "add"):
            if op == "set":
                self.submit("set", key=key, value=value)
            else:
                self.submit("add", id=key, quantity=value)
            self.view.Tell("正在写入…", False)
        self.controls()
        self.tick()

    def tick(self):
        for op, call in list(self.jobs.items()):
            if not call.done():
                continue
            del self.jobs[op]
            try:
                result = call.result()
            except Exception as error:
                if op == "state":
                    self.ready = False
                    self.catalog_loaded = False
                    self.view.SetOffline(str(error))
                else:
                    if op == "catalog":
                        self.catalog_loaded = True
                    if op == "installed":
                        self.installed = False
                    self.view.Tell(str(error), True)
                self.controls()
                continue
            if op == "state":
                self.ready = result["ready"]
                if not self.ready:
                    self.catalog_loaded = False
                self.view.ShowSnapshot(json.dumps(result, ensure_ascii=False))
            elif op == "installed":
                self.installed = result
            elif op == "install":
                self.installed = True
                self.view.Tell(result, False)
                self.next_poll = 0
            elif op == "catalog":
                self.catalog_loaded = True
                self.view.ShowCatalog(json.dumps(result["items"], ensure_ascii=False))
            elif op == "set":
                self.view.ValueApplied(result["key"], result["value"])
                self.view.Tell("已应用修改", False)
                self.next_poll = 0
            elif op == "add":
                self.view.ItemAdded(result["id"], result["count"])
                self.view.Tell(f'已添加{result["name"]} × {result["added"]}，现有 {result["count"]} 件。', False)
                self.next_poll = 0
            self.controls()
        if self.jobs:
            return
        if self.installed is None:
            self.submit("installed")
        elif self.ready and self.view.WantsItems and not self.catalog_loaded:
            self.submit("catalog")
        elif time.monotonic() >= self.next_poll:
            self.next_poll = time.monotonic() + 1.25
            self.submit("state")

    def end(self):
        if self.writing():
            # A hidden page may already have the acknowledgement from the game.
            if any(not self.jobs[op].done() for op in ("set", "add", "install") if op in self.jobs):
                return False
        self.timer.stop()
        self.view.Command -= self.command
        self.pool.shutdown(wait=False, cancel_futures=True)
        return super().end()
