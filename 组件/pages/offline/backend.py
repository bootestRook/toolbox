"""Serialized process connection, build validation and durable local save backups."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import frida
import psutil

ROOT = Path(__file__).resolve().parent
ASSETS = Path(__file__).resolve().parent
APP_DIR = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"挂机破坏神"


class Backend:
    def __init__(self):
        self.lock = threading.RLock()
        self.session = self.script = None
        self.process_id = None
        self.blocked_identity = None
        self.catalog = {}
        self.state = {}
        self.spec = json.loads((ASSETS / 'supported_build.json').read_text(encoding='utf-8'))

    @staticmethod
    def process():
        matches = [p for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower() == 'deskrawl.exe']
        if len(matches) > 1:
            raise RuntimeError('请只保留一个游戏进程。')
        return matches[0] if matches else None

    def log(self, event, data):
        folder = APP_DIR / '记录'
        folder.mkdir(exist_ok=True)
        with (folder / f'{datetime.now():%Y%m%d}.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps({'time': datetime.now().isoformat(), 'event': event, 'data': data}, ensure_ascii=False) + '\n')

    def poll(self):
        with self.lock:
            p = self.process()
            process_id = (p.pid, p.create_time()) if p else None
            if process_id != self.process_id:
                self.drop()
                self.process_id = process_id
                self.blocked_identity = None
            if not p:
                self.state = {'ready': False, 'message': '启动游戏，进入离线角色后自动连接。'}
                return self.state
            if self.script and self.script.is_destroyed:
                self.blocked_identity = process_id
                self.drop()
            if self.blocked_identity == process_id:
                raise RuntimeError('连接已中断，请重启游戏后重新连接。')
            if not self.script:
                game = Path(p.exe()).parent
                for path, key in [(game / 'GameAssembly.dll', 'sha256'), (game / 'Deskrawl_Data/il2cpp_data/Metadata/global-metadata.dat', 'metadata_sha256')]:
                    with path.open('rb') as f:
                        digest = hashlib.file_digest(f, 'sha256').hexdigest()
                    if digest != self.spec[key]:
                        raise RuntimeError('游戏已更新，当前版本不匹配；请重新适配后使用。')
                self.session = frida.attach(p.pid)
                source = '\n'.join((ASSETS / name).read_text(encoding='utf-8') for name in ['native.js', 'runtime.js'])
                self.script = self.session.create_script(source)
                self.script.on('message', lambda message, data: self.log('runtime', message))
                try:
                    self.script.load()
                except Exception:
                    self.drop()
                    raise
            self.state = self.script.exports_sync.snapshot()
            if self.state.get('ready') and not self.catalog:
                self.catalog = self.script.exports_sync.catalog()
            return self.state

    def backup(self, plan):
        raw_source = Path(plan['savePath'])
        source = raw_source.parent.resolve(strict=True) / raw_source.name
        p = psutil.Process(self.process_id[0]) if self.process_id else None
        expected = (Path(p.exe()).parent / 'data').resolve() / 'save.json' if p else None
        if not p or p.create_time() != self.process_id[1] or source != expected:
            raise RuntimeError('存档路径校验失败，未执行修改。')
        folder = APP_DIR / '备份' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        folder.mkdir(parents=True)
        # The game writes its save asynchronously with an exclusive file handle.
        # Wait for one stable read; a backup failure must stop the game mutation.
        data = None
        for attempt in range(25):
            try:
                before = source.stat()
                candidate = source.read_bytes()
                after = source.stat()
                if candidate and (before.st_mtime_ns, before.st_size) == (after.st_mtime_ns, after.st_size):
                    data = candidate
                    break
            except (PermissionError, FileNotFoundError):
                pass
            time.sleep(0.1)
        if data is None:
            raise RuntimeError('游戏正在保存，暂时无法完成备份；本次未执行修改，请稍后重试。')
        with (folder / 'save.json').open('wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        record = {'source': str(source), 'sha256': hashlib.sha256(data).hexdigest(), 'plan': plan, 'build': self.spec['sha256']}
        with (folder / '操作.json').open('w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        return str(folder)

    def write(self, kind, args, identity):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            plan = self.script.exports_sync.preview(kind, args, identity)
            backup = self.backup(plan)
            # Never retry a failed commit: it may already have reached the game.
            try:
                result = self.script.exports_sync.commit(plan['token'])
            except Exception as e:
                self.log('commit_uncertain', {'plan': plan, 'backup': backup, 'error': str(e)})
                raise
            self.state = result['state']
            self.log('committed', {'result': result['result'], 'backup': backup})
            return result

    def rpc(self, name, *args):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            result = getattr(self.script.exports_sync, name)(*args)
            if isinstance(result, dict) and 'ready' in result:
                self.state = result
            return result

    def backups(self):
        folder = APP_DIR / '备份'
        return sorted(folder.glob('*/操作.json'), reverse=True) if folder.exists() else []

    def restore_backup(self, manifest):
        with self.lock:
            if self.process():
                raise RuntimeError('请先退出游戏，再恢复存档，避免被游戏自动保存覆盖。')
            manifest = Path(manifest).resolve()
            if not manifest.is_relative_to((APP_DIR / '备份').resolve()) or manifest not in [x.resolve() for x in self.backups()]:
                raise RuntimeError('请选择本工具创建的备份。')
            record = json.loads(manifest.read_text(encoding='utf-8'))
            data = (manifest.parent / 'save.json').read_bytes()
            if hashlib.sha256(data).hexdigest() != record['sha256']:
                raise RuntimeError('备份校验失败，未恢复。')
            target = Path(record['source'])
            if target.name.lower() != 'save.json' or target.parent.name.lower() != 'data' or not (target.parent.parent / 'Deskrawl.exe').exists():
                raise RuntimeError('备份记录的游戏路径无效。')
            rollback = manifest.parent / f'恢复前-{datetime.now():%H%M%S}.json'
            if target.exists():
                shutil.copy2(target, rollback)
            temp = target.with_suffix('.trainer-tmp')
            with temp.open('wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, target)
            return '已恢复备份；现在可以重新启动游戏。'

    def drop(self):
        if self.session:
            try:
                self.session.detach()
            except frida.InvalidOperationError:
                pass
        self.session = self.script = None
        self.catalog = {}

    def close(self):
        with self.lock:
            if self.script and not self.script.is_destroyed and self.process():
                result = self.script.exports_sync.close()
                if not result.get('ok'):
                    raise RuntimeError('临时功能尚未恢复，请重试。')
            self.drop()


def user_error(e):
    text = str(e).splitlines()[0].removeprefix('Error: ')
    return text if any('\u4e00' <= c <= '\u9fff' for c in text) else '操作未完成；请刷新核对当前状态，详细原因已记录。'
