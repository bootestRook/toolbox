"""Pure preview of the runtime's native-effect union; never writes game state."""


def merge_catalog(catalog, target, sources):
    by_id = {item['id']: item for item in catalog}
    ids = list(dict.fromkeys([target, *sources]))
    if any(item not in by_id for item in ids):
        raise ValueError('组合来源不在当前原生目录中。')
    passives, abilities = [], []
    passive_keys, ability_keys = set(), set()
    removed = 0
    for item_id in ids:
        for effect in by_id[item_id]['passives']:
            key = (effect['title'], effect['description'])
            if key not in passive_keys:
                passive_keys.add(key)
                passives.append(effect)
            else:
                removed += 1
        for effect in by_id[item_id]['abilities']:
            if effect['id'] not in ability_keys:
                ability_keys.add(effect['id'])
                abilities.append(effect)
            else:
                removed += 1
    return {'sources': ids, 'names': [by_id[item]['name'] for item in ids],
            'passives': passives, 'abilities': abilities, 'duplicates': removed}
