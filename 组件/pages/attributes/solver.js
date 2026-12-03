'use strict';
// Search the representable float32 inputs using the game's integer cost function.
function solveFinalCost(target, evaluate) {
    if (!Number.isInteger(target) || target < 0 || target > 1000000)
        throw Error('目标耗蓝请输入 0 至 1000000 的整数。');
    if (target === 0) {
        if (evaluate(0) !== 0) throw Error('当前技能无法得到零耗蓝，未修改。');
        return 0;
    }
    const storage = new ArrayBuffer(4), f = new Float32Array(storage), u = new Uint32Array(storage);
    const asBits = v => {f[0] = v; return u[0];};
    const asFloat = bits => {u[0] = bits; return f[0];};
    let upper = Math.fround(Math.max(1, target));
    while (evaluate(upper) < target) {
        if (upper >= 1e9) throw Error('当前减耗效果下无法达到该目标，未修改。');
        upper = Math.fround(Math.min(1e9, upper * 2));
    }
    let low = 0, high = asBits(upper);
    while (low < high) {
        const middle = low + Math.floor((high - low) / 2);
        if (evaluate(asFloat(middle)) < target) low = middle + 1;
        else high = middle;
    }
    const result = asFloat(low);
    if (evaluate(result) !== target) throw Error('当前浮点精度无法准确达到该目标，未修改。');
    return result;
}
if (typeof module !== 'undefined') module.exports = {solveFinalCost};
