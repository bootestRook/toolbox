"""本机游戏连接、备份与经过校验的命令边界。"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
import hashlib
import json
import math
import os
import shutil
import sys
import threading
import time
import uuid
import frida
import psutil

GAME_DIR = Path(__import__("os").environ.get("TRAVELER_survival",r'D:\Steam\steamapps\common\Survival Log'))
GAME_HASH = 'd9df14489b59800ebe2287203f56affd25e6cab3aa2d7ef70c68cd4c282c7129'
APP_DIR = Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"生存日志"
ASSET_DIR = Path(__file__).resolve().parent
SAVE_DIR = Path(os.environ['USERPROFILE']) / 'AppData/LocalLow/LLS/SLGame/Saves'


class UnsupportedGameVersion(RuntimeError):
    pass


class Backend:
    def __init__(self):
        self._session = None
        self._script = None
        self._pid = 0
        self._catalog = []
        self._lock = threading.RLock()
        self._backup_identity = None
        self._error = ''
        self._closing = False
        self._observed_identity = None
        self._verified_identity = None
        self._blocked_identity = None
        self._next_attempt = 0.0
        self._attempts = 0
        self._waiting_state = 'waiting'
        self._session_token = None
        self._detached_token = None
        self._runtime_ready = False

    @staticmethod
    def _process():
        found = []
        for p in psutil.process_iter(['pid', 'name']):
            if (p.info['name'] or '').lower() == 'survivallog.exe':
                found.append(p)
        if len(found) > 1:
            raise RuntimeError('检测到多个游戏进程，请只保留一个游戏窗口。')
        return found[0] if found else None

    def launch_game(self):
        if not self._process():
            os.startfile('steam://rungameid/4164790')
        return {'ok': True, 'message': '已请求 Steam 启动游戏，就绪后会自动连接。'}

    def watch(self):
        """串行轮询驱动连接生命周期；仅重试连接和读取，绝不重发修改。"""
        with self._lock:
            if self._closing:
                return self._waiting('waiting', '工具已停止检测。')
            try:
                p = self._process()
                identity = (p.pid, p.create_time()) if p else None
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                p, identity = None, None
            except Exception as exc:
                if self._script:
                    cleanup = self.disconnect()
                    if not cleanup['ok']:
                        self._blocked_identity = self._observed_identity
                        self._waiting_state = 'restart_required'
                        self._error = cleanup['message']
                if self._blocked_identity is not None:
                    return self._waiting(self._waiting_state, self._error, self._blocked_identity[0])
                return self._waiting('retrying', str(exc))

            now = time.monotonic()
            if identity != self._observed_identity:
                self.disconnect(game_exited=self._observed_identity is not None)
                self._observed_identity = identity
                self._verified_identity = self._blocked_identity = None
                self._attempts = 0
                self._next_attempt = now + 1.5 if p else 0
                self._error = ''
                self._waiting_state = 'connecting' if p else 'waiting'
            if not p:
                return self._waiting('waiting', '启动游戏后会自动连接；读档后显示当前角色。')
            if self._blocked_identity == identity:
                return self._waiting(self._waiting_state, self._error, p.pid)
            if self._script:
                try:
                    return self.snapshot()
                except Exception as exc:
                    cleanup = self.disconnect()
                    if not cleanup['ok']:
                        self._blocked_identity = identity
                        self._waiting_state = 'restart_required'
                        self._error = cleanup['message']
                        return self._waiting(self._waiting_state, self._error, p.pid)
                    self._next_attempt = now + 2
                    self._waiting_state = 'retrying'
                    self._error = '读取暂时中断，正在等待游戏就绪并自动重连。'
                    self._record('自动重连', {'error': str(exc), 'process_id': p.pid})
            if now < self._next_attempt:
                return self._waiting(self._waiting_state, self._error or '已检测到游戏，正在等待游戏就绪。', p.pid)
            try:
                result = self._connect(p, identity)
                self._attempts = 0
                return result
            except UnsupportedGameVersion as exc:
                self._blocked_identity = identity
                self._waiting_state = 'incompatible'
                self._error = str(exc)
                self._record('游戏版本不匹配', {'process_id': p.pid})
            except Exception as exc:
                self._attempts += 1
                self._next_attempt = time.monotonic() + min(2 ** min(self._attempts, 3), 8)
                self._waiting_state = 'retrying'
                if self._blocked_identity != identity:
                    self._error = '游戏尚未就绪，工具会自动重试。'
                else:
                    self._waiting_state = 'restart_required'
                if self._attempts == 1:
                    self._record('等待游戏就绪', {'error': str(exc), 'process_id': p.pid})
            return self._waiting(self._waiting_state, self._error, p.pid)

    @staticmethod
    def _waiting(state, message, pid=0):
        return {'connected': False, 'in_game': False, 'connection_state': state, 'process_id': pid,
                'resources': [], 'attributes': [], 'inventory': [], 'skills': [], 'toggles': {},
                'locks': {}, 'message': message}

    def _connect(self, p, identity):
        if self._verified_identity != identity:
            assembly = Path(p.exe()).parent / 'GameAssembly.dll'
            actual = hashlib.sha256(assembly.read_bytes()).hexdigest()
            if actual != GAME_HASH:
                raise UnsupportedGameVersion('游戏版本与已验证版本不一致，需要适配新版本后使用。')
            self._verified_identity = identity
        self._pid = p.pid
        self._backup_identity = None
        self._error = ''
        try:
            session = self._session = frida.attach(p.pid)
            token = self._session_token = object()
            session.on('detached', lambda reason, crash=None: self._on_detached(token, reason, crash))
            source = '\n'.join((ASSET_DIR / f).read_text(encoding='utf-8') for f in ['runtime.js', 'runtime_read.js', 'runtime_write.js'])
            script = self._script = session.create_script(source)
            script.on('message', self._on_message)
            script.load()
            if 'dispose' not in script.list_exports_sync():
                raise RuntimeError('游戏运行时正在初始化。')
            self._runtime_ready = True
            self._catalog = script.exports_sync.catalog()
            if not self._catalog:
                raise RuntimeError('游戏物品配置正在加载。')
            result = self.snapshot()
            if not result['connected']:
                raise RuntimeError('游戏已退出。')
            self._record('自动连接游戏', {'process_id': p.pid, 'catalog_count': len(self._catalog)})
            return result
        except Exception:
            cleanup = self.disconnect()
            if not cleanup['ok']:
                self._blocked_identity = identity
                self._error = cleanup['message']
            raise

    def _on_detached(self, token, reason, crash=None):
        # 延迟到达的旧会话事件不能清空已经建立的新连接。
        if token is not self._session_token:
            return
        # 只发送标记；工作线程持锁处理状态，避免回调和新连接交错。
        self._detached_token = token

    def _on_message(self, message, data):
        if message.get('type') == 'error':
            self._error = '运行时错误：' + message.get('description', '')
            self._record('运行时错误', message)

    def catalog(self):
        return self._catalog.copy()

    def snapshot(self):
        with self._lock:
            if self._session_token is not None and self._detached_token is self._session_token:
                self._session_token = self._detached_token = None
                self._script = self._session = None
                self._runtime_ready = False
                self._pid = 0
                self._catalog = []
                self._backup_identity = None
                self._waiting_state = 'retrying'
                self._error = '连接已中断，正在自动检测并重连。'
            if not self._script:
                return self._waiting(self._waiting_state, self._error or '正在自动检测游戏。')
            state = self._script.exports_sync.snapshot()
            state.update(connected=True, connection_state='connected', process_id=self._pid)
            return state

    def backup(self):
        if not SAVE_DIR.is_dir():
            raise RuntimeError('尚未找到游戏存档，请先在游戏内创建存档。')
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        target = APP_DIR / 'backups' / stamp
        target.mkdir(parents=True, exist_ok=False)
        files = []
        for src in sorted(SAVE_DIR.rglob('*')):
            if not src.is_file():
                continue
            relative = src.relative_to(SAVE_DIR)
            dst = target / relative
            dst.parent.mkdir(parents=True, exist_ok=True)
            # Capture each file once and verify that the game did not change it mid-copy.
            for attempt in range(3):
                before = src.read_bytes()
                dst.write_bytes(before)
                if before == src.read_bytes():
                    break
            else:
                raise RuntimeError('游戏正在写入存档，请暂停游戏后重新备份。')
            digest = hashlib.sha256(before).hexdigest()
            if hashlib.sha256(dst.read_bytes()).hexdigest() != digest:
                raise RuntimeError('备份回读校验失败。')
            files.append({'path': relative.as_posix(), 'size': len(before), 'sha256': digest})
        if not files:
            raise RuntimeError('存档目录中没有文件。')
        (target / '备份清单.json').write_text(json.dumps({'time': stamp, 'source': str(SAVE_DIR), 'files': files}, ensure_ascii=False, indent=2), encoding='utf-8')
        self._backup_identity = self.snapshot().get('save_id') if self._script else None
        self._record('完成存档备份', {'path': str(target), 'files': len(files)})
        return str(target)

    def execute(self, action, payload=None):
        with self._lock:
            if not self._script:
                raise RuntimeError('游戏连接尚未就绪，请等待自动连接完成。')
            payload = dict(payload or {})
            allowed = {'set_value', 'lock', 'add_item', 'toggle', 'skill', 'save', 'release_locks', 'restore_status'}
            if action not in allowed:
                raise ValueError('不支持的操作。')
            if action == 'add_item':
                ident = int(payload.get('id', 0))
                count = self._integer(payload.get('count'), 1, 9999, '物品数量')
                if not any(item['id'] == ident for item in self._catalog):
                    raise ValueError('该物品不在当前游戏的合法目录中。')
                payload.update(id=ident, count=count, request_id=uuid.uuid4().hex)
            if action in {'set_value', 'lock'}:
                value = float(payload.get('value', 0))
                if not math.isfinite(value):
                    raise ValueError('请输入有限数值。')
                payload['value'] = value
            if action == 'skill':
                payload['amount'] = self._integer(payload.get('amount'), 1, 100000, '熟练经验')
            if action != 'release_locks':
                current = self.snapshot()
                if not current.get('in_game') or not current.get('save_id'):
                    raise RuntimeError('请先进入游戏存档。')
                if self._backup_identity != current['save_id']:
                    self.backup()
            save_before = None
            if action == 'save':
                save_before = {p.name: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()) for p in SAVE_DIR.glob('Save_*.bytes') if '.snap' not in p.name}
            # Exactly once. A timeout is not proof of no effect; never retry a mutation.
            try:
                result = self._script.exports_sync.execute(action, payload)
            except Exception as exc:
                self._record('操作结果未确认', {'action': action, 'payload': payload, 'error': str(exc)})
                raise RuntimeError('操作结果未确认，请先核对游戏当前值；工具没有自动重试。\n' + str(exc)) from exc
            if save_before is not None:
                deadline = time.monotonic() + 2.5
                while time.monotonic() < deadline:
                    changed = []
                    for p in SAVE_DIR.glob('Save_*.bytes'):
                        if '.snap' in p.name:
                            continue
                        data = p.read_bytes()
                        info = (p.stat().st_mtime_ns, hashlib.sha256(data).hexdigest())
                        if info != save_before.get(p.name) and data and data == p.read_bytes():
                            changed.append({'name': p.name, 'sha256': info[1], 'bytes': len(data)})
                    if changed:
                        result.update(verified=True, message='游戏存档已写入，并完成文件回读校验。', files=changed)
                        break
                    time.sleep(0.1)
            self._record('操作结果', {'action': action, 'payload': payload, 'result': result})
            return result

    @staticmethod
    def _integer(value, low, high, label):
        try:
            numeric = float(value)
        except (ValueError, TypeError) as exc:
            raise ValueError(f'{label}必须是整数。') from exc
        if not math.isfinite(numeric) or not numeric.is_integer() or not low <= numeric <= high:
            raise ValueError(f'{label}必须是 {low} 到 {high} 的整数。')
        return int(numeric)

    @staticmethod
    def _record(event, details):
        folder = APP_DIR / 'logs'
        folder.mkdir(exist_ok=True)
        with (folder / (datetime.now().strftime('%Y%m%d') + '.jsonl')).open('a', encoding='utf-8') as f:
            f.write(json.dumps({'time': datetime.now().isoformat(timespec='seconds'), 'event': event, 'details': details}, ensure_ascii=False) + '\n')

    def disconnect(self, *, game_exited=False):
        with self._lock:
            script, session = self._script, self._session
            runtime_ready = self._runtime_ready and not game_exited and not (
                self._session_token is not None and self._detached_token is self._session_token)
            self._runtime_ready = False
            self._session_token = None
            self._detached_token = None
            self._script = self._session = None
            self._pid = 0
            self._catalog = []
            cleaned = True
            if script and runtime_ready:
                try:
                    script.exports_sync.dispose()
                except Exception as exc:
                    try:
                        script.exports_sync.emergencydispose()
                    except Exception as cleanup_exc:
                        cleaned = False
                        self._record('断开清理未确认', {'error': str(exc), 'cleanup_error': str(cleanup_exc)})
            if script:
                try:
                    script.unload()
                except Exception:
                    pass
            if session:
                try:
                    session.detach()
                except Exception:
                    pass
            self._backup_identity = None
            return {'ok': cleaned, 'message': '已解除本工具锁定并断开游戏连接。' if cleaned else '连接已断开，但锁定清理未能确认。请重启游戏，确保原生锁定开关复原。'}

    def close(self):
        self._closing = True
        return self.disconnect()
