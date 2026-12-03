"""游戏配置目录与合法性约束。"""
import json
from pathlib import Path

MAX_AMOUNT = 9_223_372_036_854_775_807
GROUPS = ('材料', '图纸', '丹药', '功法', '其他', '装备')


class Catalog:
    def __init__(self, path: Path):
        self.data = json.loads(path.read_text(encoding='utf-8'))
        self.items = {item['id']: item for item in self.data['items']}
        self.equipment = self.data['equipment']
        self.talents = self.data['talents']
        self.affixes = self.data['affixes']

    def item(self, item_id):
        if item_id in self.items:
            return self.items[item_id]
        if item_id in self.equipment:
            result = self.equipment[item_id].copy()
            result['group'] = '装备'
            return result
        raise ValueError('该物品不在游戏配置中')

    @staticmethod
    def amount(value, current=0, cover=True):
        try:
            number = int(str(value).strip())
        except ValueError as exc:
            raise ValueError('数量必须是整数') from exc
        if number < 0 or number > MAX_AMOUNT:
            raise ValueError('数量超出游戏使用的非负 64 位整数范围')
        if not cover and current + number > MAX_AMOUNT:
            raise ValueError('添加后会超过游戏数值范围')
        return number

    def legal_talents(self, rank):
        return sorted((t for t in self.talents.values() if t['rank'] <= rank),
                      key=lambda t: -t['rank'])

    def validate_talents(self, rank, ids):
        if len(ids) > 3 or len(ids) != len(set(ids)):
            raise ValueError('最多选择三个互不重复的天赋')
        allowed = {t['id'] for t in self.legal_talents(rank)}
        if any(t not in allowed for t in ids):
            raise ValueError('包含未解锁或不存在的天赋')

    def legal_affixes(self, equipped, kind, index, medium_id=None):
        conf = self.equipment.get(equipped['id'])
        if not conf:
            return []
        current = equipped[kind][index]
        if kind == 'basic':
            groups = (conf['base_group'] + '|' + conf['type_group']).split('|')
            allowed = {a for g in groups for a in self.data['fixed_groups'].get(g, [])}
            # 固定词缀的槽位由游戏模板定义。只能保留这一槽的原词缀并修改合法掷值。
            return [current['id']] if current['id'] in allowed else []
        if kind == 'main' or kind == 'addition':
            rows = [p for p in self.data['pools'] if p['tier'] == equipped['level']
                    and p['type'] == conf['type'] and
                    ('主要' if kind == 'main' else '附加') in p['id']]
            return sorted({a for p in rows for a in p['ids']} | {current['id']})
        if kind == 'skill':
            rows = self.skill_sources(equipped, index)
            if medium_id is not None:
                options = self.skill_source_options(equipped, index)
                source = next((x for x in options if x['id'] == medium_id), None)
                if not source:
                    return []
                rows = [p for p in self.data['pools'] if p['id'] == source['group']]
            ids = {a for p in rows for a in p['ids']}
            if medium_id is None:
                ids.add(current['id'])
            return sorted(a for a in ids if a == current['id'] or
                          max(1,sum(bool(x) for x in self.affixes.get(a,{}).get('params',[]))) == len(current['roll']))
        return []

    def skill_sources(self, equipped, index):
        """原生生成先使用装备技能组，再使用 mediumIDArray 中的灵质/魂魄组。

        当前词缀所属的组确定该槽的来源；跨来源替换必须同步更换对应媒介。
        """
        conf = self.equipment[equipped['id']]
        groups = set(conf['skill_group'].split('|'))
        for medium_id in equipped['mediums']:
            medium = self.data['mediums'].get(medium_id)
            if medium:
                groups.add(medium['group'])
        current_id = equipped['skill'][index]['id']
        return [p for p in self.data['pools'] if p['id'] in groups and current_id in p['ids']]

    def skill_source_options(self, equipped, index):
        """保留媒介类别、品质和数量，只更换能唯一对应到当前技能的媒介。"""
        pools = {p['id']: p for p in self.data['pools']}
        conf = self.equipment[equipped['id']]
        current_id = equipped['skill'][index]['id']
        if any(current_id in pools.get(g, {}).get('ids', []) for g in conf['skill_group'].split('|')):
            return []
        mediums = self.data['mediums']
        matches = [(slot, mid, mediums[mid]) for slot,mid in enumerate(equipped['mediums'])
                   if mid in mediums and current_id in pools.get(mediums[mid]['group'],{}).get('ids',[])]
        if len(matches) != 1:
            return []
        slot, original_id, original = matches[0]
        source_ids = pools[original['group']]['ids']
        if sum(a['id'] in source_ids for a in equipped['skill']) != 1:
            return []
        occupied = {mediums[mid]['group'] for i,mid in enumerate(equipped['mediums']) if i != slot and mid in mediums}
        result = []
        for mid, medium in mediums.items():
            pool = pools.get(medium['group'], {})
            # 当前版本中五行/八魂各品质恰好生成一个技能，不扩展未知的生成结构。
            if (medium['type'] == original['type'] and medium['quality'] == original['quality']
                    and medium['group'] not in occupied and pool.get('counts') == ['1']*5):
                result.append(dict(medium, id=mid, slot=slot, original_id=original_id))
        return result

    def medium_change(self, equipped, kind, index, medium_id):
        if medium_id is None:
            return None
        if kind != 'skill':
            raise ValueError('只有媒介技能槽位可以更换来源')
        source = next((x for x in self.skill_source_options(equipped,index) if x['id'] == medium_id), None)
        if source is None:
            raise ValueError('无法唯一对应技能来源，或材料类别、品质不符')
        return {'slot': source['slot'], 'before': source['original_id'], 'after': medium_id}

    def validate_affix(self, equipped, kind, index, affix_id, rolls, medium_id=None):
        if kind not in ('basic', 'main', 'addition', 'skill'):
            raise ValueError('词缀类型无效')
        if index < 0 or index >= len(equipped[kind]):
            raise ValueError('词缀位置无效')
        self.medium_change(equipped, kind, index, medium_id)
        if affix_id not in self.legal_affixes(equipped, kind, index, medium_id):
            raise ValueError('该词缀不属于此装备的合法词缀池')
        original = equipped[kind][index]
        if affix_id != original['id'] and any(a['id'] == affix_id for n,a in enumerate(equipped[kind]) if n != index):
            raise ValueError('该装备已有相同词缀')
        if len(rolls) != len(original['roll']):
            raise ValueError('词缀数值参数数量不符')
        if any(not 0 <= v <= 1 for v in rolls):
            raise ValueError('词缀掷值必须在 0 到 1 之间')
        if kind == 'skill' and conf_not_treasure(equipped, self.equipment):
            # 普通装备的技能掷值由原生代码固定，现有槽位值就是该槽的合法值。
            if any(abs(v-o)>0.00001 for v,o in zip(rolls,original['roll'])):
                raise ValueError('此装备的技能掷值由游戏固定，可更换合法技能效果')


def conf_not_treasure(equipped, equipment):
    return equipment.get(equipped['id'], {}).get('type') != 'Treasure'
