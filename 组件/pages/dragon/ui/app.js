'use strict';
const $ = (id) => document.getElementById(id);
const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]
  );
const fmt = (value) => Number(value).toLocaleString('zh-CN');
const paths = {
  folder: 'M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  chevrons: 'm8 9 4-4 4 4m-8 6 4 4 4-4',
  down: 'm6 9 6 6 6-6',
  close: 'm6 6 12 12M18 6 6 18',
  wallet:
    'M3 8a2 2 0 0 1 2-2l12-2v3M3 8v10a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2H5m16 5h-5a2 2 0 0 0 0 4h5',
  bag: 'M5 8h14l1 12H4L5 8zm4 1V6a3 3 0 0 1 6 0v3',
  gear: 'm4 20 5-5m-3-2 5 5m-3-4L17 4l4-1-1 5-10 9',
  refresh: 'M20 10a8 8 0 1 0-1 7m1-13v6h-6',
  history: 'M3 6v5h5M3 11a9 9 0 1 1 2 7m7-11v6l4 2',
  search: 'M16 10a6 6 0 1 1-12 0 6 6 0 0 1 12 0zm-2 5 6 6',
  check: 'm4 12 5 5L20 6',
  shield: 'm12 3 8 3v5c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6zm-4 9 3 3 5-6',
  dot: 'M7 12h10'
};
const svg = (key) => '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[key] + '"/></svg>';
document.querySelectorAll('[data-i]').forEach((i) => (i.innerHTML = svg(i.dataset.i)));
const tabIds = ['wallet', 'items', 'gear'];
const grades = { NORMAL: '普通', SUPERIOR: '高级', RARE: '稀有', EPIC: '英雄', LEGENDARY: '传说' };
const colors = {
  NORMAL: '#e8eae2',
  SUPERIOR: '#d8e9d8',
  RARE: '#dce8f5',
  EPIC: '#e9def3',
  LEGENDARY: '#f7e8c3'
};
const kinds = { stack: '材料与道具', food: '料理', gear: '装备', gem: '符文', karma: '因果' };
const model = {
  tab: 'wallet',
  slots: [],
  data: null,
  items: {},
  groups: {},
  characters: {},
  rows: 1,
  selectedMoney: null,
  selectedItem: null,
  hero: null,
  gearPart: 'HEAD',
  portraits: {},
  busy: false
};
let api, timer;
function item(cid) {
  return model.items[cid] || { name: '编号 ' + cid, icon: -1, cat: '存档记录', grade: '' };
}
function icon(cid) {
  const it = item(cid),
    n = it.icon;
  const art =
    n >= 0
      ? '<span class="art" style="background-position:' +
        ((n % 24) / 23) * 100 +
        '% ' +
        (Math.floor(n / 24) / (model.rows - 1)) * 100 +
        '%"></span>'
      : svg('bag');
  return (
    '<span aria-hidden="true" class="ico" style="--tile:' +
    (colors[it.grade] || '#e5eae4') +
    '">' +
    art +
    '</span>'
  );
}
function message(text, error = false) {
  clearTimeout(timer);
  const node = $('status');
  node.textContent = text;
  node.className = 'show' + (error ? ' error' : '');
  if (!error) timer = setTimeout(() => (node.className = ''), 3700);
}
function lock(busy) {
  model.busy = busy;
  $('pane').inert = busy;
  $('pane').setAttribute('aria-busy', String(busy));
  $('refresh').disabled = busy || !model.data;
  $('backups').disabled = busy || !model.data;
  $('slotButton').disabled = busy;
  document.querySelector('.tabs').inert = busy;
  $('slotSheet')
    .querySelectorAll('button')
    .forEach((b) => (b.disabled = busy));
}
async function during(task) {
  if (model.busy) return;
  lock(true);
  try {
    await task();
  } catch (e) {
    message(e.message || String(e), true);
  } finally {
    lock(false);
  }
}
function empty(text) {
  return '<div class="empty small">' + esc(text) + '</div>';
}
function section(title, sub) {
  return '<div class="heading"><h2>' + esc(title) + '</h2><small>' + esc(sub) + '</small></div>';
}
function listRow(cid, id, selected, subtitle, end) {
  return (
    '<button class="row ' +
    (selected ? 'sel' : '') +
    '" data-row="' +
    esc(id) +
    '" aria-pressed="' +
    selected +
    '">' +
    icon(cid) +
    '<span class="rowtext"><b>' +
    esc(item(cid).name) +
    '</b><small>' +
    esc(subtitle) +
    '</small></span><span class="rowend">' +
    esc(end) +
    '</span></button>'
  );
}
function note() {
  return '<p class="moneyfoot">' + svg('shield') + '每次写入前自动备份当前存档</p>';
}
function animate() {
  const el = $('pane');
  el.classList.remove('fade');
  void el.offsetWidth;
  el.classList.add('fade');
}
function render() {
  const pane = $('pane');
  document
    .querySelectorAll('[data-tab]')
    .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.tab === model.tab)));
  $('lens').style.transform = 'translateX(' + tabIds.indexOf(model.tab) * 100 + '%)';
  if (!model.data) {
    pane.innerHTML =
      '<div class="panel empty">请选择一个存档以开始编辑。<br><button id="openEmpty" class="secondary">选择存档</button></div>';
    $('openEmpty').onclick = showSlots;
    return;
  }
  if (model.tab === 'wallet') walletView();
  if (model.tab === 'items') itemsView();
  if (model.tab === 'gear') gearView();
}
async function read(key, reset = true) {
  const state = await api.read(key);
  const slot = model.slots.find((s) => s.key === key);
  if (reset) {
    model.selectedMoney = null;
    model.selectedItem = null;
    model.hero = null;
    model.gearPart = 'HEAD';
  }
  model.data = state;
  $('slotLabel').textContent = '存档 ' + slot.slot + ' · ' + slot.account;
  const scene = await api.thumbnail(key);
  $('scene').style.backgroundImage = scene ? 'url("' + scene + '")' : 'none';
  render();
}
function showSlots() {
  const list = $('slotList');
  list.innerHTML =
    model.slots
      .map(
        (s) =>
          '<button class="slotrow ' +
          (model.data?.key === s.key ? 'sel' : '') +
          '" data-key="' +
          esc(s.key) +
          '"><b>存档 ' +
          esc(s.slot) +
          ' · ' +
          esc(s.account) +
          '</b><span class="filepath">' +
          esc(s.path) +
          '</span></button>'
      )
      .join('') || empty('尚未发现存档。');
  list.querySelectorAll('button').forEach(
    (b) =>
      (b.onclick = () =>
        during(async () => {
          await read(b.dataset.key);
          $('slotSheet').close();
        }))
  );
  $('slotSheet').showModal();
}
function write(change, success) {
  return during(async () => {
    const key = model.data.key;
    const result = await api.save(key, model.data.revision, change);
    model.data = result.state;
    render();
    message(success + ' · 已备份');
  });
}
function intValue(el, lo = 0) {
  const v = el.valueAsNumber;
  return el.value.trim() !== '' && Number.isSafeInteger(v) && v >= lo && v <= 2147483647 ? v : null;
}

function walletView() {
  const w = model.data.wallet,
    ids = Object.keys(w);
  if (!ids.includes(model.selectedMoney)) model.selectedMoney = ids[0];
  const cid = model.selectedMoney,
    amount = w[cid];
  let html = section('货币', ids.length + ' 种货币');
  if (!cid) {
    $('pane').innerHTML = html + empty('这个存档还没有货币记录。');
    return;
  }
  html +=
    '<div class="layout"><div class="panel listpanel"><div class="grouphead"><h3>我的钱包</h3></div><div class="rows">' +
    ids.map((k) => listRow(k, k, k === cid, '余额', fmt(w[k]))).join('') +
    '</div></div><div class="panel"><div class="moneyhead">' +
    icon(cid) +
    '<div><p class="eyelabel">当前余额</p><h3>' +
    esc(item(cid).name) +
    '</h3></div></div><div class="balance">' +
    fmt(amount) +
    '</div><div class="rule"></div><form id="moneyForm"><label class="field" for="amount">修改后的数量</label><input id="amount" type="number" min="0" max="2147483647" step="1" required value="' +
    amount +
    '"><div class="chips">' +
    [1000, 10000, 100000]
      .map((n) => '<button type="button" class="chip" data-inc="' + n + '">+ ' + fmt(n) + '</button>')
      .join('') +
    '</div><div class="submitrow"><span class="dim" id="moneyDelta"></span><button id="saveMoney" class="primary">保存货币</button></div></form></div></div>' +
    note();
  $('pane').innerHTML = html;
  document.querySelectorAll('[data-row]').forEach(
    (b) =>
      (b.onclick = () => {
        model.selectedMoney = b.dataset.row;
        walletView();
      })
  );
  const input = $('amount');
  const update = () => {
    const v = intValue(input);
    $('saveMoney').disabled = v === null || v === amount;
    $('moneyDelta').textContent =
      v === null
        ? '请输入有效数量'
        : v === amount
          ? '余额无变化'
          : (v > amount ? '增加 ' : '减少 ') + fmt(Math.abs(v - amount));
  };
  document.querySelectorAll('[data-inc]').forEach(
    (b) =>
      (b.onclick = () => {
        input.value = Math.min(2147483647, (intValue(input) ?? amount) + Number(b.dataset.inc));
        update();
      })
  );
  input.oninput = update;
  update();
  $('moneyForm').onsubmit = (e) => {
    e.preventDefault();
    if (!$('saveMoney').disabled)
      write(
        { action: 'currency', cid: Number(cid), amount: intValue(input) },
        '已保存' + item(cid).name
      );
  };
}
const normalize = (s) => String(s).normalize('NFKC').toLowerCase().replace(/\s+/g, '');
function ordered(hay, needle) {
  let idx = 0;
  for (const c of hay) {
    if (c === needle[idx] && ++idx === needle.length) return true;
  }
  return false;
}
function rank(cid, query) {
  const it = item(cid),
    parts = query.trim().split(/\s+/).map(normalize).filter(Boolean);
  let score = 0;
  for (const q of parts) {
    const name = normalize(it.name),
      py = (it.py || '').split(' '),
      cat = normalize(it.cat);
    if (name === q || cid === q) score += 100;
    else if (name.startsWith(q)) score += 70;
    else if (name.includes(q)) score += 62;
    else if (cid.includes(q) || py.some((s) => s.startsWith(q))) score += 54;
    else if (py.some((s) => s.includes(q)) || cat.includes(q)) score += 44;
    else if (ordered(name, q) || py.some((s) => ordered(s, q))) score += 24;
    else return -1;
  }
  return score;
}
function owned(cid) {
  return model.data.counts[cid] || 0;
}
function itemsView() {
  const inventory = Object.keys(model.data.counts).filter((k) => owned(k) > 0 && kinds[item(k).kind]);
  const candidates = Object.keys(model.items).filter((k) => kinds[item(k).kind]);
  $('pane').innerHTML =
    section('道具', candidates.length + ' 种可添加') +
    '<div class="layout"><div class="panel listpanel"><div class="grouphead"><h3>当前背包</h3><small>' +
    inventory.length +
    ' 种</small></div><div class="rows">' +
    (inventory
      .map((k) => listRow(k, k, k === model.selectedItem, item(k).cat, '× ' + fmt(owned(k))))
      .join('') || empty('背包暂无道具。')) +
    '</div></div><div class="panel"><label class="field" for="query">查找并添加道具</label><div class="combo"><i class="magnify">' +
    svg('search') +
    '</i><input id="query" type="text" autocomplete="off" role="combobox" aria-autocomplete="list" aria-controls="results" aria-expanded="false" placeholder="搜索名称、拼音、首字母或编号"><button id="expand" aria-label="展开道具列表">' +
    svg('down') +
    '</button><div id="results" class="popover" role="listbox" aria-label="道具搜索结果" hidden></div></div><div id="chosen" class="choice"></div><label class="field" for="quantity">添加数量</label><div class="numrow"><input id="quantity" type="number" min="1" max="2147483647" step="1" value="1"><div class="stepper"><button id="minus" aria-label="减少数量">−</button><button id="plus" aria-label="增加数量">+</button></div></div><div class="submitrow"><span class="dim" id="afterCount"></span><button id="add" class="primary">添加到背包</button></div></div></div>' +
    note();
  const q = $('query'),
    list = $('results'),
    num = $('quantity');
  function close() {
    list.hidden = true;
    q.setAttribute('aria-expanded', 'false');
    q.removeAttribute('aria-activedescendant');
  }
  function choose(cid) {
    model.selectedItem = cid;
    close();
    itemsView();
    $('add').focus({ preventScroll: true });
  }
  let results = [],
    active = 0,
    limit = 60;
  function paintOptions() {
    const choices = results.slice(0, limit);
    list.innerHTML =
      choices
        .map(
          (cid, i) =>
            '<div class="option ' +
            (i === active ? 'active' : '') +
            '" id="opt' +
            i +
            '" role="option" aria-selected="' +
            (i === active) +
            '" data-cid="' +
            cid +
            '">' +
            icon(cid) +
            '<span class="rowtext"><b>' +
            esc(item(cid).name) +
            '</b><small>' +
            esc(item(cid).cat) +
            ' · ' +
            cid +
            '</small></span><small>× ' +
            fmt(owned(cid)) +
            '</small></div>'
        )
        .join('') || empty('没有匹配的道具，试试名称中的几个字。');
    if (choices.length) q.setAttribute('aria-activedescendant', 'opt' + active);
    else q.removeAttribute('aria-activedescendant');
  }
  function open(query) {
    const scores = candidates.map((cid) => [cid, rank(cid, query)]).filter((x) => x[1] >= 0);
    scores.sort(
      (a, b) =>
        b[1] - a[1] || Number(owned(b[0]) > 0) - Number(owned(a[0]) > 0) || Number(a[0]) - Number(b[0])
    );
    results = scores.map((r) => r[0]);
    active = 0;
    limit = 60;
    list.scrollTop = 0;
    list.hidden = false;
    list.classList.toggle(
      'above',
      innerHeight - q.getBoundingClientRect().bottom < 175 && q.getBoundingClientRect().top > 235
    );
    q.setAttribute('aria-expanded', 'true');
    paintOptions();
  }
  function refreshCount() {
    const cid = model.selectedItem,
      it = item(cid),
      single = ['gem', 'gear', 'karma'].includes(it.kind);
    num.max = single ? '1' : '2147483647';
    num.disabled = single;
    if (single) num.value = '1';
    const v = intValue(num, 1);
    $('add').disabled = !cid || v === null || (!single && owned(cid) + v > 2147483647);
    $('plus').disabled = single || v === 2147483647;
    $('minus').disabled = single || !v || v <= 1;
    $('afterCount').textContent = !cid
      ? '请先选择道具'
      : single
        ? '每次添加 1 件独立物品'
        : v === null
          ? '请输入有效数量'
          : '添加后共 ' + fmt(owned(cid) + v) + ' 个';
  }
  const selected = model.selectedItem;
  function selection() {
    const cid = model.selectedItem;
    $('chosen').innerHTML = cid
      ? '<div class="stackhead">' +
        icon(cid) +
        '<div><h3>' +
        esc(item(cid).name) +
        '</h3><p class="dim">' +
        esc(item(cid).cat) +
        ' · ' +
        cid +
        ' · 持有 ' +
        fmt(owned(cid)) +
        '</p></div></div>'
      : '<span class="dim">从下拉列表中选择要添加的道具。</span>';
    refreshCount();
  }
  if (selected) q.value = item(selected).name;
  selection();
  num.oninput = refreshCount;
  $('minus').onclick = () => {
    num.value = Math.max(1, (intValue(num, 1) ?? 1) - 1);
    refreshCount();
  };
  $('plus').onclick = () => {
    num.value = Math.min(2147483647, (intValue(num, 1) ?? 0) + 1);
    refreshCount();
  };
  q.onfocus = () => {
    q.select();
    open(model.selectedItem ? '' : q.value);
  };
  q.oninput = () => {
    model.selectedItem = null;
    selection();
    open(q.value);
  };
  q.onblur = () => close();
  $('expand').onmousedown = (e) => e.preventDefault();
  $('expand').onclick = () => {
    if (!list.hidden) {
      close();
      return;
    }
    q.focus();
    open(model.selectedItem ? '' : q.value);
  };
  list.onmousedown = (e) => e.preventDefault();
  list.onclick = (e) => {
    const option = e.target.closest('[data-cid]');
    if (option) choose(option.dataset.cid);
  };
  list.onscroll = () => {
    if (limit < results.length && list.scrollTop + list.clientHeight >= list.scrollHeight - 8) {
      limit += 60;
      paintOptions();
    }
  };
  q.onkeydown = (e) => {
    if (e.isComposing) return;
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === 'Enter' && !list.hidden) {
      e.preventDefault();
      if (results[active]) choose(results[active]);
      return;
    }
    if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return;
    e.preventDefault();
    if (list.hidden) {
      open(q.value);
      return;
    }
    active = Math.max(0, Math.min(results.length - 1, active + (e.key === 'ArrowDown' ? 1 : -1)));
    if (active >= limit) limit += 60;
    paintOptions();
    $('opt' + active)?.scrollIntoView({ block: 'nearest' });
  };
  document.querySelectorAll('[data-row]').forEach((b) => (b.onclick = () => choose(b.dataset.row)));
  $('add').onclick = () => {
    const cid = model.selectedItem;
    if (cid && !$('add').disabled)
      write(
        { action: 'add', cid: Number(cid), count: intValue(num, 1) },
        '已添加' + item(cid).name + ' × ' + num.value
      );
  };
}
function wearerName(id) {
  return model.characters[id] || model.portraits[id]?.name || '角色 ' + id;
}
function gearView() {
  $('pane').innerHTML = '<h2 class="gear-title">装备</h2><div id="gearContent"></div>' + note();
  renderLoadout();
}
function renderGearDetail(current, container, save) {
  const it = item(current.cid);
  if (it.kind !== 'gear') {
    container.innerHTML = empty('此装备缺少当前版本的数据定义。');
    return;
  }
  const groupMarkup = it.groups
    .map((group, idx) => {
      const original = current.stats[idx];
      if (!group && !original) return '';
      const options = [...(model.groups[group] || [])];
      if (!options.some((row) => row[0] === original))
        options.unshift([original, original ? '原存档词条 ' + original : '空槽']);
      const label = idx ? '副词条 ' + idx : '主词条';
      if (options.length === 1)
        return (
          '<div class="statline"><span>' +
          label +
          '</span><span class="fixed">' +
          esc(options[0][1]) +
          ' <small class="dim">· 固定</small></span></div>'
        );
      return (
        '<div class="statline"><label for="stat' +
        idx +
        '">' +
        label +
        '<small class="stat-original" hidden></small></label><select id="stat' +
        idx +
        '" data-stat="' +
        idx +
        '">' +
        options
          .map(
            ([id, name]) =>
              '<option value="' +
              id +
              '" ' +
              (id === original ? 'selected' : '') +
              '>' +
              esc(name) +
              (options.filter((row) => row[1] === name).length > 1 ? ' · ' + id : '') +
              '</option>'
          )
          .join('') +
        '</select></div>'
      );
    })
    .join('');
  container.innerHTML =
    '<div class="stackhead">' +
    icon(current.cid) +
    '<div><p class="eyelabel">' +
    esc(grades[it.grade] || it.grade) +
    ' · ' +
    esc(it.cat) +
    '</p><h3>' +
    esc(it.name) +
    '</h3><p class="dim">' +
    (current.wearer != null ? '佩戴者：' + esc(wearerName(current.wearer)) : '背包') +
    ' · 实例 ' +
    current.id +
    '</p></div></div><div class="rule"></div>' +
    groupMarkup +
    '<div class="rule"></div><div class="statline"><label for="level">强化等级</label><select id="level">' +
    Array.from(
      { length: it.maxLevel + 1 },
      (_, i) =>
        '<option value="' + i + '" ' + (i === current.level ? 'selected' : '') + '>+' + i + '</option>'
    ).join('') +
    '</select></div><div class="fieldline"><label for="locked">锁定装备</label><label class="toggle"><input type="checkbox" id="locked" role="switch" ' +
    (current.locked ? 'checked' : '') +
    '><i></i></label></div><div class="submitrow"><span class="dim" id="gearHint"></span><button class="primary" id="saveGear">保存装备</button></div>';
  function change() {
    const stats = [...current.stats];
    container.querySelectorAll('[data-stat]').forEach((s) => {
      stats[Number(s.dataset.stat)] = Number(s.value);
    });
    return {
      action: 'gear',
      id: current.id,
      level: Number($('level').value),
      locked: Number($('locked').checked),
      stats
    };
  }
  function update() {
    const c = change(),
      changed =
        c.level !== current.level ||
        c.locked !== current.locked ||
        c.stats.some((v, i) => v !== current.stats[i]);
    container.querySelectorAll('[data-stat]').forEach((select) => {
      const original = select.querySelector('option[selected]');
      const hint = select.labels[0].querySelector('.stat-original');
      hint.hidden = select.value === original.value;
      hint.textContent = hint.hidden ? '' : '原为' + original.textContent;
    });
    $('saveGear').disabled = !changed;
    $('gearHint').textContent =
      c.level !== current.level
        ? '更改等级会清零本级强化经验'
        : changed
          ? '有修改待保存'
          : '已读取当前词条';
  }
  container.onchange = update;
  update();
  $('saveGear').onclick = () => save(change());
}
function switchTab(tab) {
  model.tab = tab;
  render();
  animate();
  // Keep the section heading in view when changing pages from a scrolled form.
  if (scrollY > document.querySelector('.toolbar').offsetHeight) {
    $('pane').scrollIntoView({ block: 'start', behavior: 'instant' });
  }
}
const toolbar = document.querySelector('.toolbar'),
  tabs = document.querySelector('.tabs');
const steady = matchMedia('(prefers-reduced-motion: reduce)');
const finePointer = matchMedia('(hover: hover) and (pointer: fine)');
function trackLight(e) {
  if (steady.matches || !finePointer.matches) return;
  const b = tabs.getBoundingClientRect();
  tabs.style.setProperty('--light-x', ((e.clientX - b.left) / b.width) * 100 + '%');
  tabs.style.setProperty('--light-y', ((e.clientY - b.top) / b.height) * 100 + '%');
}
tabs.addEventListener('pointermove', trackLight, { passive: true });
const headerObserver = new IntersectionObserver((entries) =>
  toolbar.classList.toggle('condensed', !entries[0].isIntersecting)
);
headerObserver.observe(document.querySelector('.hero'));
document.querySelectorAll('[data-tab]').forEach((b) => (b.onclick = () => switchTab(b.dataset.tab)));
$('slotButton').onclick = showSlots;
$('dismiss').onclick = () => $('slotSheet').close();
$('chooseFile').onclick = () =>
  during(async () => {
    const choice = await api.choose();
    if (choice) {
      model.slots = choice.slots;
      await read(choice.key);
      $('slotSheet').close();
    }
  });
$('refresh').onclick = () =>
  during(async () => {
    model.slots = (await api.bootstrap()).slots;
    await read(model.data.key, false);
    message('已重新读取存档');
  });
$('backups').onclick = () =>
  during(async () => {
    await api.backups(model.data.key);
  });
async function init() {
  api = window.pywebview.api;
  await during(async () => {
    const info = await api.bootstrap();
    model.items = info.catalog.items;
    model.groups = info.catalog.groups;
    model.characters = info.catalog.characters;
    model.portraits = info.catalog.portraits;
    model.rows = info.catalog.atlasRows;
    document.documentElement.style.setProperty('--atlas-rows', model.rows);
    model.slots = info.slots;
    render();
    if (info.initial) await read(info.initial);
    else if (model.slots.length === 1) await read(model.slots[0].key);
    else if (model.slots.length > 1) showSlots();
  });
}
window.addEventListener('pywebviewready', init, { once: true });
