'use strict';

const armorSlots = [
  ['HEAD', '头部', 'M4 17v-4a8 8 0 0 1 16 0v4l-5 3v-7h-6v7l-5-3zm3-6 5-2 5 2'],
  ['CHEST', '胸部', 'm8 4-5 3-2 5 4 2 2-3v9h10v-9l2 3 4-2-2-5-5-3c-1 4-7 4-8 0z'],
  ['LEG', '腿部', 'M5 4h14l1 16h-6l-2-9-2 9H4L5 4zm1 3h12'],
  ['HAND', '手部', 'm7 12-2-5 2-1 3 4-1-7 2-1 2 8V3l2 1 1 6 1-4 2 1-1 7-3 5-5 2-5-4-2-4 2-1 4 3'],
  ['FOOT', '脚部', 'M9 3h9l-1 8 3 5v4H4v-3l7-4-2-10zm-4 14h14']
];
const charmSlots = [
  ['TALISMAN_1', '护符一', 'm12 2 7 9-7 11-7-11z'],
  ['TALISMAN_2', '护符二', 'm12 2 7 9-7 11-7-11z']
];
const starCount = { NORMAL: 1, SUPERIOR: 2, RARE: 3, EPIC: 4, LEGENDARY: 5 };

function partGlyph(path) {
  return '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' + path + '"/></svg>';
}
function heroImage(id, face = false) {
  const key = model.portraits[id]?.image;
  if (!key) return '';
  return (
    '<img draggable="false" ' +
    (face ? 'alt=""' : 'alt="' + esc(wearerName(id)) + '角色立绘"') +
    ' src="portraits/' +
    encodeURIComponent(key) +
    (face ? '-face' : '') +
    '.webp">'
  );
}
function gearTile(gear, location, partName) {
  const data = item(gear.cid);
  const owner = gear.wearer == null ? '背包' : wearerName(gear.wearer);
  const label = partName + ' · ' + data.name + ' +' + gear.level + ' · ' + owner;
  const ownerFace =
    location === 'inventory' && gear.wearer != null
      ? '<span class="tile-owner">' +
        (heroImage(gear.wearer, true) || esc(owner.slice(0, 1))) +
        '</span>'
      : '';
  return (
    '<button type="button" class="gear-tile" data-item="' +
    gear.id +
    '" data-location="' +
    location +
    '" data-grade="' +
    esc(data.grade) +
    '" aria-label="' +
    esc(label) +
    '" title="' +
    esc(label) +
    '">' +
    ownerFace +
    (gear.locked
      ? '<span class="tile-locked" title="已锁定"><svg aria-hidden="true" viewBox="0 0 16 16"><path d="M5 7V5a3 3 0 0 1 6 0v2m-8 0h10v7H3z"/></svg></span>'
      : '') +
    icon(gear.cid) +
    '<span class="tile-stars" aria-hidden="true">' +
    '★'.repeat(starCount[data.grade] || 0) +
    '</span><span class="tile-level">+' +
    gear.level +
    '</span></button>'
  );
}
function equipmentEditor(gear, opener) {
  const sheet = $('equipmentSheet'),
    body = $('equipmentForm'),
    error = $('equipmentError');
  const key = model.data.key,
    revision = model.data.revision;
  const origin = opener.dataset.location,
    id = gear.id;
  error.hidden = true;
  sheet.oncancel = (e) => {
    if (model.busy) e.preventDefault();
  };
  $('closeEquipment').onclick = () => sheet.close();
  sheet.onclose = () => {
    body.replaceChildren();
    const target = document.querySelector('[data-location="' + origin + '"][data-item="' + id + '"]');
    target?.focus({ preventScroll: true });
  };
  renderGearDetail(gear, body, (change) =>
    during(async () => {
      body.inert = true;
      $('closeEquipment').disabled = true;
      try {
        const result = await api.save(key, revision, change);
        model.data = result.state;
        sheet.close();
        gearView();
        message('已保存 ' + item(gear.cid).name + ' · 已备份');
      } catch (e) {
        error.textContent = e.message || String(e);
        error.hidden = false;
      } finally {
        body.inert = false;
        $('closeEquipment').disabled = false;
      }
    })
  );
  sheet.showModal();
}

function renderLoadout() {
  const roster = model.data.roster;
  const hero =
    roster.find((r) => r.cid === model.hero) ||
    roster.find((r) => model.data.gear.some((g) => g.wearer === r.cid)) ||
    roster[0];
  model.hero = hero?.cid ?? null;
  const worn = hero ? model.data.gear.filter((g) => g.wearer === hero.cid) : [];
  const parts = [...armorSlots, ...charmSlots.filter(([slot]) => model.data.gear.some((g) => g.slot === slot))];
  if (!parts.some(([slot]) => slot === model.gearPart)) model.gearPart = 'HEAD';
  const name = hero ? wearerName(hero.cid) : '背包';
  const partButtons = parts
    .map(
      ([slot, label, path]) =>
        '<button type="button" data-part="' +
        slot +
        '" aria-label="' +
        label +
        '" title="' +
        label +
        '" aria-pressed="' +
        (model.gearPart === slot) +
        '">' +
        partGlyph(path) +
        '<span>' +
        label +
        '</span></button>'
    )
    .join('');
  const sockets = parts
    .map(([slot, label, path]) => {
      const gear = worn.find((g) => g.slot === slot);
      const control = gear
        ? gearTile(gear, 'worn', label)
        : '<button type="button" class="gear-tile vacant" disabled title="' +
          label +
          ' · 未佩戴" aria-label="' +
          label +
          ' · 未佩戴">' +
          partGlyph(path) +
          '</button>';
      return (
        '<div class="gear-socket" data-slot="' +
        slot +
        '">' +
        control +
        '<span class="socket-label">' +
        label +
        '</span></div>'
      );
    })
    .join('');
  const faces = roster
    .map((r) => {
      const label = wearerName(r.cid);
      return (
        '<button type="button" class="hero-choice" data-hero="' +
        r.cid +
        '" aria-label="' +
        esc(label) +
        '" aria-pressed="' +
        (r.cid === model.hero) +
        '" title="' +
        esc(label) +
        '"><span>' +
        (heroImage(r.cid, true) || esc(label.slice(0, 1))) +
        '</span><small>' +
        esc(label) +
        '</small></button>'
      );
    })
    .join('');
  $('gearContent').innerHTML =
    '<section class="loadout" aria-label="装备与背包"><div class="loadout-main">' +
    '<header class="hero-name">' +
    (hero ? '<span>英雄</span><span class="hero-slash">/</span>' : '') + '<h3>' +
    esc(name) +
    '</h3>' +
    (hero?.level != null ? '<small>Lv. ' + hero.level + '</small>' : '') +
    '</header>' +
    (hero ? '<div class="hero-art">' + (heroImage(hero.cid) || '<span>暂无角色立绘</span>') + '</div>' : '') +
    '<section class="part-inventory" aria-label="同部位装备"><div class="part-tabs" role="group" aria-label="装备部位">' +
    partButtons +
    '</div><div class="part-grid" id="partGrid"></div><p class="part-count" id="partCount" aria-live="polite"></p></section>' +
    (hero ? '<div class="gear-sockets" role="group" aria-label="' + esc(name) + '佩戴的装备">' + sockets + '</div>' : '') +
    '</div>' +
    (hero ? '<div class="hero-rail" role="group" aria-label="选择已拥有的角色">' + faces + '</div>' : '') +
    '</section>';

  const stage = $('gearContent').querySelector('.loadout');
  function showPart(slot) {
    model.gearPart = slot;
    stage
      .querySelectorAll('[data-part]')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.part === slot)));
    const matches = model.data.gear.filter((g) => (g.slot || item(g.cid).slot) === slot);
    const wearerOrder = (g) => (g.wearer === model.hero ? 0 : g.wearer == null ? 1 : 2);
    matches.sort((a, b) => wearerOrder(a) - wearerOrder(b));
    const label = parts.find((p) => p[0] === slot)?.[1] || '装备';
    const bagCount = matches.filter((g) => g.wearer == null).length;
    $('partCount').textContent = '已佩戴 ' + (matches.length - bagCount) + ' · 背包 ' + bagCount;
    $('partGrid').innerHTML =
      matches.map((g) => gearTile(g, 'inventory', label)).join('') ||
      '<p class="part-empty">暂无' + esc(label) + '装备</p>';
    $('partGrid').scrollTop = 0;
  }
  showPart(model.gearPart);
  const rail = stage.querySelector('.hero-rail');
  const active = rail?.querySelector('[aria-pressed=true]');
  if (active)
    rail.scrollLeft = Math.max(
      0,
      active.offsetLeft - rail.offsetLeft - (rail.clientWidth - active.offsetWidth) / 2
    );
  stage.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    if (b.dataset.hero) {
      if (model.hero === Number(b.dataset.hero)) return;
      model.hero = Number(b.dataset.hero);
      renderLoadout();
      $('gearContent').querySelector('.hero-choice[aria-pressed=true]').focus({ preventScroll: true });
    } else if (b.dataset.part) showPart(b.dataset.part);
    else if (b.dataset.item) {
      const gear = model.data.gear.find((g) => g.id === b.dataset.item);
      if (!gear) return;
      if (b.dataset.location === 'worn') showPart(gear.slot);
      equipmentEditor(gear, b);
    }
  };
}
