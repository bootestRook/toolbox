// Main-thread, read-only game inspection. Concatenated after runtime.js.
const ReadNative = {
    fields: api('class_get_fields', 'pointer', ['pointer', 'pointer']),
    fieldName: api('field_get_name', 'pointer', ['pointer']),
    fieldFlags: api('field_get_flags', 'uint', ['pointer']),
    elementClass: api('class_get_element_class', 'pointer', ['pointer']),
    valueSize: api('class_value_size', 'int', ['pointer', 'pointer'])
};
const readEnumCache = new Map();
const readDictionaryLayout = new Map();
const readDirectMethods = new Map();
let readCatalogCache = null;
let readCatalogById = new Map();
let readCatalogExcluded = [];
const readConfigIndexes = new Map();

function readEnum(name) {
    if (readEnumCache.has(name)) return readEnumCache.get(name);
    const result = {}, iterator = Memory.alloc(8);
    iterator.writePointer(NULL);
    let f;
    while (!(f = ReadNative.fields(cls(name), iterator)).isNull()) {
        if (!(ReadNative.fieldFlags(f) & 0x40)) continue;
        const key = ReadNative.fieldName(f).readUtf8String(), value = Memory.alloc(8);
        A.sget(f, value);
        result[key] = value.readS32();
    }
    readEnumCache.set(name, result);
    return result;
}

function readDictionaryEntries(dict) {
    if (!dict || dict.isNull()) return [];
    const entries = field(dict, '_entries'), count = field(dict, '_count');
    if (entries.isNull() || count === 0) return [];
    if (count < 0 || count > 1000000) throw Error('游戏字典长度异常');
    const entryClass = ReadNative.elementClass(A.objclass(entries)), classKey = entryClass.toString();
    let layout = readDictionaryLayout.get(classKey);
    if (!layout) {
        const hash = A.field(entryClass, z('hashCode'));
        const key = A.field(entryClass, z('key')), value = A.field(entryClass, z('value'));
        if (hash.isNull() || key.isNull() || value.isNull()) throw Error('不支持的游戏字典结构');
        const boxedOffset = A.offset(hash);
        layout = {
            stride: ReadNative.valueSize(entryClass, Memory.alloc(8)),
            key: A.offset(key) - boxedOffset,
            value: A.offset(value) - boxedOffset,
            keyType: A.typename(A.type(key)).readUtf8String()
        };
        readDictionaryLayout.set(classKey, layout);
    }
    const result = [];
    for (let i = 0; i < count; i++) {
        const entry = entries.add(32 + i * layout.stride);
        if (entry.readS32() < 0) continue;
        const value = entry.add(layout.value).readPointer();
        if (value.isNull()) continue;
        let key;
        if (layout.keyType === 'System.Int64') key = entry.add(layout.key).readS64().toString();
        else if (layout.keyType === 'System.String') key = str(entry.add(layout.key).readPointer());
        else key = entry.add(layout.key).readS32();
        result.push({key, value});
    }
    return result;
}

function readReferenceList(list) {
    if (!list || list.isNull()) return [];
    const size = field(list, '_size'), items = field(list, '_items');
    if (items.isNull() || size === 0) return [];
    if (size < 0 || size > 1000000) throw Error('游戏列表长度异常');
    const out = [];
    for (let i = 0; i < size; i++) {
        const p = items.add(32 + i * 8).readPointer();
        if (!p.isNull()) out.push(p);
    }
    return out;
}

function readComponents(agent) {
    const result = {};
    for (const entry of readDictionaryEntries(field(agent, 'agentComponentDictionary'))) {
        result[A.name(A.objclass(entry.value)).readUtf8String()] = entry.value;
    }
    return result;
}

function readBoxedInt(object, method, args = []) { return A.unbox(call(object, method, args)).readS32(); }
function readBoxedFloat(object, method, args = []) { return A.unbox(call(object, method, args)).readFloat(); }
function readBoxedBool(object, method, args = []) { return !!A.unbox(call(object, method, args)).readU8(); }
function readEnumArgument(object, methodName, value, returnType) {
    const method = meth(A.objclass(object),methodName,1);
    const key = method.toString()+':'+returnType;
    let fn = readDirectMethods.get(key);
    if (!fn) {
        fn = new NativeFunction(method.readPointer(),returnType,['pointer','int','pointer']);
        readDirectMethods.set(key,fn);
    }
    return fn(object,value,method);
}
function readText(value) { return String(value || '').replace(/<[^>]*>/g, '').replace(/\\n/g, '\n').trim(); }

function readChineseConfigText(config, baseName) {
    const original = data(config, baseName), local = data(config, baseName + '_Local');
    if (/[\u3400-\u9fff]/.test(original)) return readText(original);
    if (/[\u3400-\u9fff]/.test(local)) return readText(local);
    return readText(original || local);
}

function readConfigIndex(name) {
    if (readConfigIndexes.has(name)) return readConfigIndexes.get(name);
    const entries = readDictionaryEntries(field(singleton('ConfigManager'), '_'+name+'_Dict'));
    const index = new Map(entries.map(e => [e.key,e.value]));
    if (index.size) readConfigIndexes.set(name,index);
    return index;
}

function readCatalog() {
    if (readCatalogCache) return readCatalogCache;
    const categories = readEnum('ItemCategory');
    const labels = {None:'其他',Food:'食物',Drug:'药品',Books:'书籍',ElectricalAppliances:'电器',DailyNecessities:'日用品',Tool:'工具',Pet:'宠物',Pack:'包裹',Material:'材料',Seed:'种子',Fertilizer:'肥料',Trap:'陷阱',Fuel:'燃料',BagFurniture:'收纳家具',Flower:'花卉',Throwable:'投掷物'};
    const categoryNames = new Map(Object.entries(categories).map(([key, value]) => [value, labels[key] || '其他']));
    const config = singleton('ConfigManager');
    const entries = readDictionaryEntries(field(config, '_Config_Item_Dict'));
    const all = entries.map(({value}) => ({
        id: data(value, 'ID'),
        name: readChineseConfigText(value, 'ItemName'),
        category: categoryNames.get(data(value, 'Category')) || '其他',
        stack_limit: data(value, 'StackLimit'),
        description: [readChineseConfigText(value, 'ItemDes1'), readChineseConfigText(value, 'ItemDes2')].filter(Boolean).join('\n')
    })).sort((a,b) => a.id-b.id);
    const redirectMethod = meth(cls('ItemManager'),'RedirectRetiredItemId',1);
    const redirect = new NativeFunction(redirectMethod.readPointer(),'int',['int','pointer']);
    readCatalogExcluded = [];
    const result = all.filter(item => {
        const replacement = redirect(item.id,redirectMethod);
        let reason = '';
        if (replacement !== item.id) reason = '游戏已将此物品替换为 '+replacement;
        else if (/测试种子|无效删除/.test(item.name)) reason = '原生名称标明测试或无效删除';
        else if (item.description.includes('C4适合烹饪调味')) reason = '原生描述含统一占位样文';
        if (reason) readCatalogExcluded.push({id:item.id,name:item.name,reason});
        return !reason;
    });
    if (result.length) {
        readCatalogCache = result;
        readCatalogById = new Map(all.map(item => [item.id, item]));
    }
    return result;
}

function readSnapshot(includeInventory = true) {
    const snapshot = {in_game:false,character:'',scene:'',game_time:'',resources:[],attributes:[],inventory:[],skills:[]};
    const saveManager = singleton('GameSaveManager');
    if (saveManager.isNull() || !data(saveManager, 'IsInBattle')) return snapshot;
    const currentSave = call(saveManager, 'GetGameSaveData');
    snapshot.save_id = currentSave.isNull() ? '' : data(currentSave, 'FileName');
    const world = singleton('BattleLogicWorld'), agents = data(world, '_AgentManager');
    if (agents.isNull()) return snapshot;
    const role = call(agents, 'GetLeadingRole');
    if (role.isNull()) return snapshot;
    snapshot.in_game = true;
    const roleId = data(role, 'InstanceId'), components = readComponents(role);
    const user = components.UserComponent, attrs = components.AttributeComponent;
    if (user) {
        snapshot.character = data(user, 'name');
        const mapId = data(user,'MapConfigId'), mapConfig = readConfigIndex('Config_MapPoint').get(mapId);
        snapshot.scene = mapConfig ? readChineseConfigText(mapConfig,'Name') : '地图 '+mapId;
        snapshot.resources.push({key:'money',label:'金钱',value:data(user,'Money'),min:0,max:100000000,unit:''});
    }
    const faith = data(world, '_FaithManager');
    if (!faith.isNull()) snapshot.resources.push({key:'faith',label:'信念点',value:readBoxedInt(faith,'GetFaithPoint'),min:0,max:100000000,unit:'点'});
    const power = data(world, '_PowerManager');
    if (!power.isNull()) {
        snapshot.resources.push({key:'stored_power',label:'储电量',value:data(power,'CurrentStoredPower'),min:0,max:data(power,'TotalCapacity'),unit:''});
    }
    if (attrs) {
        const enums = readEnum('AttrName');
        const attrInstances = new Map(readDictionaryEntries(field(attrs, 'AttrDict')).map(e => [e.key,e.value]));
        const valueOf = name => {
            const id = enums[name];
            if (id === undefined || !attrInstances.has(id)) return null;
            return readEnumArgument(attrs,'IsSingle',id,'bool') ? readEnumArgument(attrs,'GetTotalValue_Float',id,'float') : readEnumArgument(attrs,'GetTotalValue_Int',id,'int');
        };
        const definitions = ['Satiety','Morale','Stamina','Health','Vitality','MaxSatiety','MaxMorale','MaxStamina','MaxHealth','MaxVitality','MoveSpeed','Efficiency'];
        const attributeConfig = readConfigIndex('Config_AttributeStandard');
        for (const name of definitions) {
            const value = valueOf(name);
            if (value === null) continue;
            const dynamicMax = valueOf('Max'+name);
            const config = attributeConfig.get(enums[name]);
            if (!config) continue;
            const instance = attrInstances.get(enums[name]), single = !!readEnumArgument(attrs,'IsSingle',enums[name],'bool');
            const scale = single ? 1000 : 1;
            snapshot.attributes.push({key:name,label:readChineseConfigText(config,'Des'),value,min:data(instance,'Min')/scale,max:dynamicMax === null ? data(instance,'Max')/scale : dynamicMax,unit:'',is_single:single});
        }
    }
    const proficiency = data(world, '_ProficiencyManager');
    if (!proficiency.isNull()) {
        for (const [key,value] of Object.entries(readEnum('ProficiencyType'))) {
            snapshot.skills.push({key,label:str(readEnumArgument(proficiency,'GetSystemName',value,'pointer')),value:readEnumArgument(proficiency,'GetLevel',value,'int'),exp:readEnumArgument(proficiency,'GetExp',value,'int')});
        }
    }
    const time = data(world, '_GameTimeManager');
    if (!time.isNull() && readBoxedBool(time,'IsInitialized')) {
        const day = readBoxedInt(time,'GetDay'), seconds = readBoxedInt(time,'GetSecond');
        const hour = readBoxedInt(time,'GetHour24'), minute = Math.floor((seconds % 3600) / 60);
        snapshot.game_time = '第 '+day+' 天 · '+String(hour).padStart(2,'0')+':'+String(minute).padStart(2,'0');
        snapshot.day = day;
        snapshot.total_seconds = readBoxedInt(time,'GetTotalSeconds');
        snapshot.paused = data(world,'IsPause');
    }
    readCatalog();
    const items = data(world, '_ItemManager');
    if (includeInventory && !items.isNull()) {
        const ownerNames = new Map([[roleId,'主角背包']]);
        const furnitureConfigs = readConfigIndex('Config_Furniture');
        for (const agent of readReferenceList(call(agents,'GetAllAgent'))) {
            const id = data(agent,'InstanceId');
            if (id === roleId) continue;
            let type = A.objclass(agent), furniture = false;
            while (!type.isNull()) {
                if (A.name(type).readUtf8String() === 'Furniture') { furniture = true; break; }
                type = A.parent(type);
            }
            if (furniture) {
                const config = furnitureConfigs.get(data(agent,'AgentConfigId'));
                if (config) ownerNames.set(id,readChineseConfigText(config,'Name')+' · '+id);
            }
        }
        for (const entry of readDictionaryEntries(data(items, 'Cache'))) {
            const item = entry.value, ownerId = data(item,'OwnerId'), configId = data(item,'ItemConfigId');
            if (!ownerNames.has(ownerId)) ownerNames.set(ownerId, '容器 '+ownerId);
            const config = readCatalogById.get(configId);
            snapshot.inventory.push({id:data(item,'InstanceId'),config_id:configId,name:config ? config.name : '物品 '+configId,count:data(item,'ItemCount'),owner:ownerNames.get(ownerId),owner_id:ownerId});
        }
        snapshot.inventory.sort((a,b) => ((a.owner_id === roleId ? 0 : 1)-(b.owner_id === roleId ? 0 : 1)) || a.owner.localeCompare(b.owner) || a.config_id-b.config_id);
    }
    return snapshot;
}
