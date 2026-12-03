"""Serial game connection and verified, bounded effect replacement."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import hashlib
import json
import os
import sys
import threading
import time

import frida
import psutil
from .xp_potion import parse_bonus

ASSETS = Path(__file__).resolve().parent
APP_DIR = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"挂机破坏神"
GAME_DIR = Path(__import__("os").environ.get("TRAVELER_desk",r'D:\Steam\steamapps\common\Deskrawl'))


class Backend:
    def __init__(self):
        self.lock = threading.RLock()
        self.session = None
        self.script = None
        self.process_identity = None
        self.blocked_identity = None
        self.catalog = []
        self.last_state = {}
        self.last_error = ''
        self.next_attempt = 0
        self.closing = False
        self.xp_dirty = False
        self.spec = json.loads((ASSETS / 'supported_build.json').read_text(encoding='utf-8'))

    def log(self, event, payload):
        folder = APP_DIR / 'logs'
        folder.mkdir(exist_ok=True)
        with (folder / f'{datetime.now():%Y%m%d}.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'time': datetime.now().isoformat(timespec='seconds'), 'event': event, 'data': payload}, ensure_ascii=False) + '\n')

    @staticmethod
    def find_process():
        matches = []
        for process in psutil.process_iter(['name', 'exe', 'create_time']):
            if (process.info['name'] or '').lower() != 'deskrawl.exe':
                continue
            matches.append(process)
        if len(matches) > 1:
            raise RuntimeError('检测到多个游戏进程，请只保留一个游戏窗口。')
        return matches[0] if matches else None

    def _waiting(self, message, status='waiting'):
        return {'connected': False, 'ready': False, 'status': status, 'message': message}

    def _forget_session(self):
        session = self.session
        self.script = self.session = None
        self.catalog = []
        self.last_state = {}
        self.xp_dirty = False
        if session:
            try:
                session.detach()
            except frida.InvalidOperationError:
                pass

    def watch(self):
        with self.lock:
            if self.closing:
                return self._waiting('工具正在关闭')
            process = self.find_process()
            identity = (process.pid, process.create_time()) if process else None
            if identity != self.process_identity:
                if self.session:
                    self._forget_session()  # Old process has exited; never replay writes.
                self.process_identity = identity
                self.blocked_identity = None
                self.last_error = ''
                self.next_attempt = 0
            if not process:
                return self._waiting('等待游戏启动；进入角色后自动读取。')
            if self.blocked_identity == identity:
                return self._waiting(self.last_error, 'blocked')
            if self.script and self.script.is_destroyed:
                if self.has_changes():
                    self.blocked_identity = identity
                    self.last_error = '连接已中断，无法确认原效果已恢复。请重启游戏后再使用。'
                    return self._waiting(self.last_error, 'blocked')
                self._forget_session()
            if not self.script:
                if time.monotonic() < self.next_attempt:
                    return self._waiting(self.last_error or '等待连接游戏', 'connecting')
                self.next_attempt = time.monotonic() + 8
                actual_dir = Path(process.exe()).parent
                binary = actual_dir / 'GameAssembly.dll'
                with binary.open('rb') as handle:
                    digest = hashlib.file_digest(handle, 'sha256').hexdigest()
                if digest != self.spec['sha256']:
                    self.blocked_identity = identity
                    self.last_error = '游戏版本已变化，已停止修改。需要为新版本重新核对效果接口。'
                    return self._waiting(self.last_error, 'blocked')
                try:
                    self.session = frida.attach(process.pid)
                    source = '\n'.join((ASSETS / name).read_text(encoding='utf-8') for name in ('xp_potion.js', 'runtime.js'))
                    self.script = self.session.create_script(source)
                    self.script.on('message', self._on_message)
                    self.script.load()
                    self.log('connected', {'pid': process.pid, 'sha256': digest})
                except Exception as exc:
                    self._forget_session()
                    self.last_error = '暂时无法连接游戏，请确认游戏已进入主界面。'
                    self.log('connection_error', str(exc))
                    return self._waiting(self.last_error, 'connecting')
            try:
                return self.snapshot(full=not self.catalog)
            except Exception as exc:
                self.log('read_error', str(exc))
                self.last_error = '读取未完成，请返回游戏窗口后重试；当前修改不会自动重发。'
                # Keep a live script so a previous edit can still be restored.
                return {**self._waiting(self.last_error, 'error'), 'can_restore': self.has_changes(), 'xp_can_restore': self.xp_dirty}

    def _on_message(self, message, data):
        if message.get('type') == 'error':
            self.log('script_error', message)

    def snapshot(self, full=False):
        if not self.script:
            raise RuntimeError('尚未连接游戏。')
        state = self.script.exports_sync.snapshot(full)
        if 'catalog' in state:
            self.catalog = state.pop('catalog') or []
        state.update(connected=True, status='ready' if state.get('ready') else 'menu', catalog=self.catalog)
        self.last_state = state
        if 'experiencePotion' in state:
            self.xp_dirty = bool(state['experiencePotion'].get('modified'))
        return state

    def has_changes(self):
        return bool(self.last_state.get('modified') or self.xp_dirty)

    def _save_xp_backup(self, plan):
        folder = APP_DIR / '备份'
        folder.mkdir(exist_ok=True)
        path = folder / f'经验药水-{time.time_ns()}.json'
        with path.open('x', encoding='utf-8') as handle:
            json.dump({'build_sha256': self.spec['sha256'], 'process': self.process_identity, **plan}, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        return path

    def apply_xp(self, amount, expected_identity):
        amount = parse_bonus(amount)
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接，请等待自动连接。')
            plan = self.script.exports_sync.xppreview(amount, expected_identity)
            self._save_xp_backup(plan)
            # A lost RPC reply must never trigger automatic reconnect/replay.
            self.xp_dirty = True
            result = self.script.exports_sync.xpapply(plan['token'])
            self.log('xp_apply', result)
            return self.snapshot()

    def restore_xp(self):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            result = self.script.exports_sync.xprestore()
            self.xp_dirty = bool(result.get('modified'))
            self.log('xp_restore', result)
            return self.snapshot()

    def apply(self, source, expected_target, expected_identity):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接，请等待自动连接。')
            if source not in {item['id'] for item in self.catalog}:
                raise RuntimeError('请选择当前版本原生目录中的来源仆从。')
            result = self.script.exports_sync.apply(source, expected_target, expected_identity)
            self.log('apply', result)
            return self.snapshot()

    def restore(self):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接。')
            result = self.script.exports_sync.restore()
            self.log('restore', result)
            return self.snapshot()

    def stack(self, sources, expected_target, expected_identity):
        with self.lock:
            if not self.script:
                raise RuntimeError('游戏尚未连接，请等待自动连接。')
            if not isinstance(sources, list) or not sources or any(
                not isinstance(source, str) or source not in {item['id'] for item in self.catalog}
                for source in sources
            ):
                raise RuntimeError('请选择当前版本原生目录中的叠加来源。')
            unique = list(dict.fromkeys(sources))
            if not any(source != expected_target for source in unique):
                raise RuntimeError('请至少添加一个其他仆从作为叠加来源。')
            result = self.script.exports_sync.stack(unique, expected_target, expected_identity)
            self.log('stack', result)
            return self.snapshot()

    def close(self):
        with self.lock:
            self.closing = True
            process = self.find_process()
            if not process or (process.pid, process.create_time()) != self.process_identity:
                self._forget_session()
                return True
            if self.script:
                try:
                    result = self.script.exports_sync.close()
                    if not result.get('ok'):
                        raise RuntimeError('游戏未确认恢复结果。')
                    self.log('close_restored', result)
                except (frida.InvalidOperationError, frida.ProcessNotFoundError):
                    if self.find_process():
                        self.closing = False
                        raise RuntimeError('连接已中断，无法确认恢复。请先退出游戏再关闭工具。')
                except Exception as exc:
                    self.closing = False
                    self.log('close_error', str(exc))
                    raise RuntimeError('暂时无法确认恢复，请返回游戏后再关闭；也可以先退出游戏。') from exc
            self._forget_session()
            return True
