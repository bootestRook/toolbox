"""连接正在运行的游戏，只调用内存中的游戏对象。"""
import json
import hashlib
import threading
import math
from datetime import datetime
from pathlib import Path

import frida

from .catalog import Catalog
from .affix_values import prepare_model,with_values


GAME_NAME = 'wuxiuxiantu.exe'
SAVE_DIR = Path.home() / 'AppData/LocalLow/GOCORE/WuXiuXianTu'
MAX_GAME_SPEED = 10


def runtime_source(root):
    return '\n'.join((root / name).read_text(encoding='utf-8') for name in ('runtime.js', 'affix_values.js', 'game_speed.js'))


def validate_game_speed(value):
    try:
        speed = float(value)
    except (ValueError, TypeError):
        raise ValueError('请输入 1～10 之间的加速倍率') from None
    if isinstance(value, bool) or not math.isfinite(speed) or not 1 <= speed <= MAX_GAME_SPEED:
        raise ValueError('游戏加速倍率须在 1～10 倍之间')
    return speed


class Trainer:
    def __init__(self, root: Path, output_root: Path | None = None):
        self.root = root
        self.output_root = output_root or root
        self.catalog = Catalog(root / 'catalog.json')
        self.version = json.loads((root / 'version.json').read_text(encoding='utf-8'))
        self.device = frida.get_local_device()
        self.session = None
        self.script = None
        self.pid = None
        self.identity = None
        self.backed_up = set()
        self.mutex = threading.RLock()

    def close(self):
        with self.mutex:
            if self.script:
                try:
                    self.script.exports_sync.shutdown()
                except Exception:
                    pass
            if self.session:
                try:
                    self.session.detach()
                except Exception:
                    pass
            self.script = self.session = self.pid = self.identity = None

    def connect(self):
        with self.mutex:
            processes = [p for p in self.device.enumerate_processes() if p.name.lower() == GAME_NAME]
            if not processes:
                self.close()
                return False
            pid = processes[0].pid
            if self.script and self.pid == pid:
                return True
            self.close()
            game_dir = Path(__import__('os').environ.get('TRAVELER_endless',self.version['game_dir']))
            checks = ((game_dir / 'GameAssembly.dll', self.version['assembly_sha256']),
                      (game_dir / 'UnityPlayer.dll', self.version['player_sha256']),
                      (game_dir / 'WuXiuXianTu_Data/il2cpp_data/Metadata/global-metadata.dat',
                       self.version['metadata_sha256']))
            for path, expected in checks:
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest().upper() != expected:
                    raise RuntimeError('游戏版本已变化，请为当前版本重新制作连接配置')
            self.session = self.device.attach(pid)
            self.script = self.session.create_script(runtime_source(self.root))
            self.script.load()
            self.pid = pid
            return True

    def snapshot(self):
        with self.mutex:
            if not self.connect():
                return {'loaded': False, 'status': '等待游戏启动'}
            try:
                state = self.script.exports_sync.snapshot()
            except Exception:
                self.close()
                raise
            if state.get('loaded'):
                self.identity = state['saveIdentity']
            return state

    def _require(self):
        state = self.snapshot()
        if not state.get('loaded'):
            raise RuntimeError('请先进入存档')
        if state['saveIdentity'] != self.identity:
            raise RuntimeError('存档已切换，请刷新后重试')
        return state

    def _backup(self, slot):
        if slot in self.backed_up:
            return
        source = SAVE_DIR / f'userData_{slot}.sav'
        if not source.is_file():
            raise RuntimeError('找不到当前存档，无法先做安全备份')
        dest = self.output_root / 'backups' / f'自动备份_存档{slot}_{datetime.now():%Y%m%d_%H%M%S}.sav'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
        self.backed_up.add(slot)

    def set_currency(self, item_id, amount, mode='cover', lock=False):
        with self.mutex:
            state = self._require()
            entry = self.catalog.item(item_id)
            if entry['group'] != '货币':
                raise ValueError('仅支持游戏定义的六种货币')
            current = next((int(i['amount']) for i in state['currency'] if i['id'] == item_id), 0)
            n = self.catalog.amount(amount, current, mode == 'cover')
            self._backup(state['slot'])
            if lock:
                target = n if mode == 'cover' else current+n
                result = self.script.exports_sync.lock(item_id, str(target))
            else:
                result = self.script.exports_sync.setitem(item_id, str(n), mode == 'cover')
            if not result:
                raise RuntimeError('游戏未接受该货币')
            expected = n if mode == 'cover' else current+n
            if int(result['amount']) != expected:
                raise RuntimeError('游戏写入后读回的数量不一致')
            return result

    def unlock(self, item_id):
        with self.mutex:
            if self.script:
                self.script.exports_sync.unlock(item_id)

    def set_game_speed(self, value):
        speed = validate_game_speed(value)
        with self.mutex:
            if not self.connect():
                raise RuntimeError('请先启动游戏')
            if speed > 1:
                state = self._require()
                self._backup(state['slot'])
            result = self.script.exports_sync.gamespeed(speed)
            if speed > 1 and abs(result['actual'] - speed) > 0.0001:
                raise RuntimeError('游戏加速倍率读回不一致')
            return result

    def add_item(self, item_id, amount, rank=1, level=1):
        with self.mutex:
            state = self._require()
            entry = self.catalog.item(item_id)
            if entry['group'] == '货币':
                raise ValueError('货币请在基础功能中操作')
            n = self.catalog.amount(amount)
            if n == 0:
                raise ValueError('添加数量必须大于零')
            self._backup(state['slot'])
            if entry['group'] == '装备':
                if n > 100:
                    raise ValueError('单次最多添加 100 件装备')
                if str(level) not in entry['tier'].split('|'):
                    raise ValueError('该装备不支持所选阶数')
                if not 0 <= int(rank) <= 5:
                    raise ValueError('装备品质不在游戏允许范围内')
                result = self.script.exports_sync.addequipment(item_id, int(rank), int(level), n)
                seen = {e['uid'] for e in self.script.exports_sync.snapshot()['equipment']}
                if len(result) != n or any(e['uid'] not in seen for e in result):
                    raise RuntimeError('装备生成后未全部出现在背包中')
                return result
            if entry['group'] == '功法':
                current = next((int(i['amount']) for i in state['gongs'] if i['id'] == item_id), 0)
                self.catalog.amount(n, current, False)
                result = self.script.exports_sync.addgong(item_id, str(n))
                if not result or int(result['amount']) != current+n:
                    raise RuntimeError('功法添加后读回的数量不一致')
                return result
            key = {'材料':'materials','图纸':'drawings','丹药':'pills','其他':'others'}[entry['group']]
            current = next((int(i['amount']) for i in state[key] if i['id'] == item_id), 0)
            self.catalog.amount(n, current, False)
            result = self.script.exports_sync.setitem(item_id, str(n), False)
            if not result or int(result['amount']) != current+n:
                raise RuntimeError('游戏没有完成物品添加与读回')
            return result

    def set_talents(self, uid, ids):
        with self.mutex:
            state = self._require()
            char = next((c for c in state['characters'] if c['uid'] == uid), None)
            if not char:
                raise ValueError('角色已变化')
            if len(ids) > char['talentSlots']:
                raise ValueError(f"当前角色仅有 {char['talentSlots']} 个可写入天赋槽位，请重新选择角色")
            self.catalog.validate_talents(char['rank'], ids)
            self._backup(state['slot'])
            result = self.script.exports_sync.talent(uid, ids)
            if result != ids:
                raise RuntimeError('天赋写入后读回不一致')
            return result

    def set_affix(self, uid, kind, index, affix_id, rolls, medium_id=None):
        with self.mutex:
            state = self._require()
            equip = next((e for e in state['equipment'] if e['uid'] == uid), None)
            if not equip:
                raise ValueError('装备已变化')
            self.catalog.validate_affix(equip, kind, index, affix_id, rolls, medium_id)
            change = self.catalog.medium_change(equip, kind, index, medium_id)
            self._backup(state['slot'])
            result = self.script.exports_sync.affix(uid, kind, index, affix_id, rolls, change, equip)
            got = result[kind][index]
            if got['id'] != affix_id or any(abs(a-b)>0.00001 for a,b in zip(got['roll'],rolls)):
                raise RuntimeError('词缀写入后读回不一致')
            if change and result['mediums'][change['slot']] != medium_id:
                raise RuntimeError('技能来源写入后读回不一致')
            return got

    def preview_skill(self, uid, index, affix_id, rolls, medium_id=None):
        with self.mutex:
            state = self._require()
            equip = next((e for e in state['equipment'] if e['uid'] == uid), None)
            if not equip:
                raise ValueError('装备已变化')
            self.catalog.validate_affix(equip, 'skill', index, affix_id, rolls, medium_id)
            return self.script.exports_sync.skillpreview(uid, index, affix_id, rolls)

    def _affix_value_model(self,equip,kind,index,affix_id,medium_id=None):
        rolls=equip[kind][index]['roll']
        self.catalog.validate_affix(equip,kind,index,affix_id,rolls,medium_id)
        fixed=kind=='skill' and self.catalog.equipment[equip['id']]['type']!='Treasure'
        raw=self.script.exports_sync.affixvalues(equip['uid'],kind,index,affix_id,rolls,fixed)
        return prepare_model(raw,self.catalog.affixes[affix_id])

    def affix_value_model(self,uid,kind,index,affix_id,medium_id=None):
        with self.mutex:
            state=self._require()
            equip=next((e for e in state['equipment'] if e['uid']==uid),None)
            if not equip:raise ValueError('装备已变化')
            return self._affix_value_model(equip,kind,index,affix_id,medium_id)

    def affix_value_rows(self,uid,kind):
        with self.mutex:
            equip=next((e for e in self._require()['equipment'] if e['uid']==uid),None)
            if not equip:raise ValueError('装备已变化')
            return [self._affix_value_model(equip,kind,i,a['id']) for i,a in enumerate(equip[kind])]

    def set_affix_values(self,uid,kind,index,affix_id,values,medium_id=None):
        with self.mutex:
            state=self._require()
            equip=next((e for e in state['equipment'] if e['uid']==uid),None)
            if not equip:raise ValueError('装备已变化')
            model=self._affix_value_model(equip,kind,index,affix_id,medium_id)
            desired=with_values(model,values)
            rolls=desired['rolls']
            self.catalog.validate_affix(equip,kind,index,affix_id,rolls,medium_id)
            change=self.catalog.medium_change(equip,kind,index,medium_id)
            self._backup(state['slot'])
            result=self.script.exports_sync.affix(uid,kind,index,affix_id,rolls,change,equip)
            got=result[kind][index]
            if got['id']!=affix_id or any(abs(a-b)>1e-5 for a,b in zip(got['roll'],rolls)):
                raise RuntimeError('实际数值写入后读回不一致')
            if change and result['mediums'][change['slot']]!=medium_id:raise RuntimeError('技能来源写入后读回不一致')
            actual=self._affix_value_model(result,kind,index,affix_id,medium_id)
            if any(abs(a['value']-b['value'])>max(.0001,abs(b['value'])*3e-7)
                   for a,b in zip(actual['fields'],desired['fields'])):
                raise RuntimeError('游戏实际数值读回不一致，请重新读取当前装备')
            return got
