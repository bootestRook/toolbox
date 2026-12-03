"""Connection, durable backups and serialized native operations."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import hashlib
import json
import math
import os
import sys
import threading
import time

import frida
import psutil

ASSETS = Path(__file__).resolve().parent
APP_DIR = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"挂机破坏神"


class Backend:
    def __init__(self):
        self.lock = threading.RLock()
        self.session = self.script = None
        self.identity = self.blocked = None
        self.state = {}
        self.dirty = False
        self.retry_at = 0
        self.spec = json.loads((ASSETS / 'supported_build.json').read_text(encoding='utf-8'))

    def log(self, event, payload):
        try:
            folder = APP_DIR / '记录'
            folder.mkdir(exist_ok=True)
            with (folder / f'{datetime.now():%Y%m%d}.jsonl').open('a', encoding='utf-8') as handle:
                handle.write(json.dumps({'at': datetime.now().isoformat(), 'event': event, 'data': payload}, ensure_ascii=False) + '\n')
        except OSError:
            pass  # Critical pre-write backups are handled separately and may not fail silently.

    @staticmethod
    def find_process():
        matches = [p for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower() == 'deskrawl.exe']
        if len(matches) > 1:
            raise RuntimeError('检测到多个游戏进程，请只保留一个。')
        return matches[0] if matches else None

    def _drop(self):
        session = self.session
        self.session = self.script = None
        if session:
            try:
                session.detach()
            except frida.InvalidOperationError:
                pass

    def waiting(self, message):
        return {'connected': bool(self.script), 'ready': False, 'rows': [], 'message': message,
                'modified': self.state.get('modified', 0), 'can_restore': self.dirty}

    def snapshot(self):
        result = self.script.exports_sync.snapshot()
        result['connected'] = True
        self.state = result
        self.dirty = bool(result['modified'])
        return result

    def watch(self):
        with self.lock:
            process = self.find_process()
            identity = (process.pid, process.create_time()) if process else None
            if identity != self.identity:
                self._drop()
                self.identity, self.blocked = identity, None
                self.state, self.dirty, self.retry_at = {}, False, 0
            if not process:
                return self.waiting('启动 Deskrawl 并进入角色后，自动读取当前装备技能。')
            if self.blocked:
                return self.waiting(self.blocked)
            if self.script and self.script.is_destroyed:
                if self.dirty:
                    self.blocked = '连接中断，无法确认修改已恢复。请先重启游戏。'
                    return self.waiting(self.blocked)
                self._drop()
            if not self.script:
                if time.monotonic() < self.retry_at:
                    return self.waiting('等待重新连接游戏。')
                self.retry_at = time.monotonic() + 6
                binary = Path(process.exe()).parent / 'GameAssembly.dll'
                with binary.open('rb') as handle:
                    digest = hashlib.file_digest(handle, 'sha256').hexdigest()
                if digest != self.spec['sha256']:
                    self.blocked = '游戏版本已变化，已停止修改；需要重新核对当前版本。'
                    return self.waiting(self.blocked)
                metadata = binary.parent / 'Deskrawl_Data/il2cpp_data/Metadata/global-metadata.dat'
                with metadata.open('rb') as handle:
                    metadata_digest = hashlib.file_digest(handle, 'sha256').hexdigest()
                if metadata_digest != self.spec['metadata_sha256']:
                    self.blocked = '游戏元数据版本不匹配，已停止连接；请先确认游戏更新完整。'
                    return self.waiting(self.blocked)
                try:
                    self.session = frida.attach(process.pid)
                    source = '\n'.join((ASSETS / name).read_text(encoding='utf-8') for name in ['solver.js', 'reader.js', 'attributes.js', 'runtime.js'])
                    self.script = self.session.create_script(source)
                    self.script.on('message', lambda message, data: self.log('runtime', message))
                    self.script.load()
                except Exception as exc:
                    self.log('connect_error', str(exc))
                    self._drop()
                    return self.waiting('暂时无法连接，请进入游戏主界面后重试。')
            try:
                return self.snapshot()
            except Exception as exc:
                self.log('read_error', str(exc))
                return self.waiting('读取未完成，请返回游戏窗口后重试；已有修改仍可尝试恢复。')

    def apply(self, slot, skill_id, identity, target):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            if isinstance(target, bool) or not isinstance(target, int) or not 0 <= target <= 1000000:
                raise RuntimeError('目标耗蓝请输入 0 至 1000000 的整数。')
            plan = self.script.exports_sync.preview(slot, skill_id, identity, target)
            return self._apply_plan(plan, self.script.exports_sync.apply)

    def apply_attribute(self, key, identity, target):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target):
                raise RuntimeError('目标基础值请输入有效数字。')
            plan = self.script.exports_sync.previewattribute(key, identity, target)
            return self._apply_plan(plan, self.script.exports_sync.applyattribute)

    def _apply_plan(self, plan, action):
        folder = APP_DIR / '备份'
        folder.mkdir(exist_ok=True)
        path = folder / f'{datetime.now():%Y%m%d-%H%M%S-%f}.json'
        with path.open('w', encoding='utf-8') as handle:
            json.dump({'at': datetime.now().isoformat(), 'process': self.identity, 'build': self.spec['sha256'], 'plan': plan}, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        self.dirty = True  # A failed RPC may have reached the game; never assume it did not.
        result = action(plan['token'])
        self.log('apply', result)
        self.state = {**result['state'], 'connected': True}
        self.dirty = bool(self.state['modified'])
        return self.state

    def restore_attribute(self, key, identity):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            state = self.script.exports_sync.restoreattribute(key, identity)
            self.log('restore_attribute', state)
            self.state = {**state, 'connected': True}
            self.dirty = bool(state['modified'])
            return self.state

    def restore(self, slot=None, skill_id=None, identity=None):
        with self.lock:
            if not self.script:
                raise RuntimeError('尚未连接游戏。')
            state = self.script.exports_sync.restore(slot, skill_id, identity)
            self.log('restore', state)
            self.state = {**state, 'connected': True}
            self.dirty = bool(state['modified'])
            return self.state

    def close(self):
        with self.lock:
            process = self.find_process()
            if not process or (process.pid, process.create_time()) != self.identity:
                self._drop()
                return True
            if not self.dirty:
                self._drop()
                return True
            if self.script:
                if self.script.is_destroyed and self.dirty:
                    raise RuntimeError('连接中断，无法恢复；请先退出游戏，再关闭工具。')
                if not self.script.is_destroyed:
                    result = self.script.exports_sync.close()
                    if not result.get('ok'):
                        raise RuntimeError('游戏尚未确认恢复，请返回游戏后重试。')
                    self.log('close_restored', result)
            self._drop()
            self.dirty = False
            return True


def user_error(error):
    line = str(error).splitlines()[0].removeprefix('Error: ').strip()
    return line if any('\u4e00' <= char <= '\u9fff' for char in line) else '操作未完成，请返回游戏后重试。详细原因已记录。'
