"""Exercise startup detection and rescan through the same UI used in the release."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import shutil
import sys
import time

from catalog import BY_ID
from desktop import Window
from PySide6.QtWidgets import QLabel


def verify(app):
    def wait_until(predicate):
        end = time.monotonic() + 15
        while not predicate():
            if time.monotonic() >= end:
                raise AssertionError("等待游戏目录检测超时")
            app.processEvents()
            time.sleep(.01)

    with TemporaryDirectory(prefix="TravelerLocations-") as tmp:
        sandbox = Path(tmp)
        disk = sandbox / "磁盘"
        disk.mkdir()
        client = disk / "Steam"
        (client / "steamapps").mkdir(parents=True)
        library = sandbox / "独立 Steam 库"
        apps = library / "steamapps"
        apps.mkdir(parents=True)
        vdf_path = str(library).replace("\\", "\\\\")
        (client / "steamapps/libraryfolders.vdf").write_text(
            f'"libraryfolders"\n{{\n"1"\n{{\n"path" "{vdf_path}"\n}}\n}}', encoding="utf-8")

        def player(root, game):
            exe = root / game["marker"]
            exe.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(sys.executable, exe)
            return exe

        dream = BY_ID["dream"]
        registered = apps / "common" / "重命名的游戏目录"
        player(registered, dream)
        (registered / "UnityPlayer.dll").touch()
        (apps / f"appmanifest_{dream['app']}.acf").write_text(
            f'"AppState"\n{{\n"installdir" "{registered.name}"\n}}', encoding="utf-8")
        meteor = BY_ID["meteor"]
        portable = disk / "自定义" / "收藏夹" / "落星"
        player(portable, meteor)
        for filename in ("index.html", "script.js", "package.json"):
            (portable / "Game" / filename).touch()
        residue = disk / "卸载残留"
        residue.mkdir()
        (residue / "UnityPlayer.dll").touch()
        (residue / BY_ID["world"]["marker"]).touch()
        (disk / "PBZ.exe").touch()

        with patch("discovery.local_drives", return_value=[disk]), patch("discovery.registry_paths", return_value=[]):
            window = Window()
            api = window.api
            api.settings.file = sandbox / "settings.json"
            api.settings.data = {"path-meteor":str(disk / "失效的旧选择")}
            window.show()

            def js(source):
                result = []
                window.web.page().runJavaScript(source, 0, result.append)
                wait_until(lambda: bool(result))
                return result[0]

            try:
                wait_until(lambda: not api.scanning and len(api.detected) == 2)
                assert api.path(dream) == registered and api.path(meteor) == portable
                assert api.path(BY_ID["world"]) is None
                wait_until(lambda: js("!!document.querySelector('.filters')"))
                js("document.querySelectorAll('.filters button')[1].click()")
                wait_until(lambda: js("document.querySelectorAll('.game').length") == 2)

                moved = disk / "搬迁后"
                portable.rename(moved)
                js("document.querySelector('.filters button:last-child').click()")
                wait_until(lambda: not api.scanning and api.path(meteor) == moved)
                assert api.settings.data["detected"]["meteor"] == str(moved)
                window.workspace.select("meteor", "settings")
                assert any(str(moved) == w.text() for w in window.workspace.meta.findChildren(QLabel))
                (moved / meteor["marker"]).unlink()
                api.rescan()
                wait_until(lambda: not api.scanning and "meteor" not in api.detected)
                assert api.path(meteor) is None
                assert any("尚未找到" in w.text() for w in window.workspace.meta.findChildren(QLabel))
                print("自动识别、跨库安装、便携目录、搬迁、卸载、缓存、首页筛选和详情路径均通过", flush=True)
            finally:
                window.close()
                window.deleteLater()
                app.processEvents()

