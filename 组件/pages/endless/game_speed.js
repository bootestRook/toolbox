// Unity 全局时钟。保留暂停、真实时间存档及游戏原有战斗倍率。
const gameSpeed = (() => {
    const get = new NativeFunction(M.base.add(0x2724390), 'float', ['pointer']);
    const set = new NativeFunction(M.base.add(0x2724450), 'void', ['float', 'pointer']);
    let target = 1, original = 1, applied = null, identity = null;
    let heartbeat = 0, nextCheck = 0, manager = NULL, reason = '';
    function restore(message = '') {
        if (applied !== null && Math.abs(get(NULL) - applied) < 0.0001) set(original, NULL);
        target = 1; applied = null; identity = null; reason = message;
    }
    function read() {
        heartbeat = Date.now();
        return {target, actual: get(NULL), active: target > 1, reason, maximum: 10};
    }
    function tick(currentManager) {
        manager = currentManager;
        if (target === 1) return;
        if (!manager.add(0x21).readU8()) { restore('离开存档，已恢复原速'); return; }
        const now = Date.now();
        if (now - heartbeat > 15000) { restore('连接超时，已恢复原速'); return; }
        if (now >= nextCheck) {
            nextCheck = now + 500;
            const s = state();
            if (!s || s.u.toString() !== identity) { restore('存档已切换，已恢复原速'); return; }
        }
        const actual = get(NULL);
        if (actual <= 0) return; // 游戏暂停时绝不强行恢复计时。
        if (Math.abs(actual - applied) > 0.0001) {
            original = actual;
            set(target, NULL); applied = target;
        }
    }
    function change(value) {
        if (typeof value !== 'number' || !Number.isFinite(value) || value < 1 || value > 10)
            throw Error('游戏加速倍率须在 1～10 倍之间');
        if (value === 1) { restore(); return read(); }
        const s = state();
        if (!s || manager.isNull() || !manager.add(0x21).readU8()) throw Error('请先进入存档');
        if (get(NULL) <= 0) throw Error('游戏当前暂停，请继续游戏后再加速');
        if (target === 1) original = get(NULL);
        identity = s.u.toString(); target = value; reason = '';
        heartbeat = Date.now(); nextCheck = 0;
        set(value, NULL); applied = value;
        return read();
    }
    return {read, tick, change, restore, active: () => target > 1};
})();

rpc.exports.gamespeed = value => main(() => gameSpeed.change(value));
// 卸载阶段的现有拦截器已停止，不能再把清理排到 Update 队列。
// 已检查当前 Unity 原生 setter：有限非负数路径写入 TimeManager 标量，
// 不依赖托管对象或主线程检查。卸载时同步恢复，避免留住脚本或残留加速。
const speedLifetime = {};
Script.bindWeak(speedLifetime, () => {
    if (gameSpeed.active()) gameSpeed.restore();
});
