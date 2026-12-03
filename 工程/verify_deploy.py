"""Exercise release installers against temporary game directories, never the Steam library."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import hashlib
import json
import os
import shutil
import subprocess
from unittest.mock import patch

from catalog import BY_ID
from deploy import Installer

def verify(home):
    checks=[]
    def passed(s):checks.append(s);print(s,flush=True)
    with TemporaryDirectory(prefix="traveler-deploy-") as tmp:
        work=Path(tmp)
        kit=work/"kit";kit.mkdir()
        # Use the actual release content; put backups in the temporary kit.
        platform=work/"r_platform.json"
        platform.write_text('{"root":{"activeMods":["another.mod"],"other":73}}',encoding="utf-8")
        inst=Installer(home,platform)
        inst.home=kit
        for game,keys in (("dream",["bridge","chosen","training"]),("blade",["map","bell","quest","defense"])):
            g=BY_ID[game]
            root=work/game
            marker=root/g["marker"];marker.parent.mkdir(parents=True);marker.touch()
            unrelated=root/"用户已有模组.txt";unrelated.write_bytes(b"original")
            if game=="blade":
                cfg=root/"ProjectPBZ/PBZModLoader/mods.ini";cfg.parent.mkdir(parents=True)
                cfg.write_text("[Loader]\nEnabled=1\n[Mods]\npbz-map-tracker=0\nkeep-my-mod=0\n",encoding="utf-8")
            inst.apply(g,root,keys)
            assert all(inst.installed(root,k) for k in keys) and unrelated.read_bytes()==b"original"
            assert "已是" in inst.apply(g,root,keys)
            if game=="dream":
                platform_data=json.loads(platform.read_bytes())["root"]
                assert platform_data["other"]==73 and len(platform_data["activeMods"])==4 and "another.mod" in platform_data["activeMods"]
            if game=="blade":
                assert "keep-my-mod=0" in cfg.read_text() and "pbz-map-tracker=1" in cfg.read_text()
                proxy=root/"platform/steam/version.dll";proxy.write_bytes(b"foreign")
                try:inst.apply(g,root,["map"])
                except ValueError:pass
                else:raise AssertionError("unknown loader was overwritten")
                assert proxy.read_bytes()==b"foreign"
            passed(game+" 首装、哈希校验、重复部署及现有文件保留")
        root=work/"rollback";root.mkdir();g=BY_ID["dream"];(root/g["marker"]).touch()
        old=root/"Mods/DreamRunEditor/DreamBridge.dll";old.parent.mkdir(parents=True);old.write_bytes(b"original dll")
        from deploy import atomic_write
        call=[0]
        def fail_once(path,data):
            call[0]+=1
            if call[0]==2:raise OSError("模拟写入中断")
            atomic_write(path,data)
        with patch("deploy.atomic_write",fail_once):
            try:inst.apply(g,root,["bridge"])
            except OSError:pass
            else:raise AssertionError("expected failure")
        assert old.read_bytes()==b"original dll" and not inst.installed(root,"bridge")
        passed("安装中断后恢复原文件")
        inst.home=home
        g=BY_ID["meteor"];root=work/"meteor";folder=root/"Game";folder.mkdir(parents=True)
        for f in ("METEORITEFALL.exe","package.json","script.js"):(folder/f).touch()
        html=folder/"index.html";html.write_text("<html></html>",encoding="utf-8")
        with patch.dict(os.environ,{"LOCALAPPDATA":str(work/"local")}):
            inst.apply(g,root,["meteor"]);first=html.read_bytes();assert inst.installed(root,"meteor")
            inst.apply(g,root,["meteor"]);assert first==html.read_bytes()
            assert (folder/"index.html.before-meteoritefall-trainer").read_text()=="<html></html>"
        passed("落星真实安装入口、脚本回读、HTML 备份与幂等")
        root=work/"epoch";root.mkdir();(root/"Last Epoch.exe").touch()
        (root/"GameAssembly.dll").write_bytes(b"unsupported")
        try:inst.apply(BY_ID["epoch"],root,["epoch"])
        except Exception as e:assert "版本" in str(e)
        else:raise AssertionError("unsupported game accepted")
        assert not (root/"version.dll").exists()
        passed("最后纪元拒绝不匹配构建，游戏目录没有写入加载器")
    return checks

if __name__=="__main__":verify(Path(__file__).resolve().parents[1])

