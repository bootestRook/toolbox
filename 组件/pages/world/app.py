from __future__ import annotations

import ctypes
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QStringListModel
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QFrame, QStackedWidget, QScrollArea, QCheckBox,
    QDoubleSpinBox, QComboBox, QCompleter, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView, QTabBar, QPlainTextEdit, QSplitter,
    QMessageBox, QStyle,
)
from rapidfuzz.fuzz import WRatio

from .backend import RuntimeWorker, HOME, RESOURCE


STYLE = '''
QWidget {font-family:"Microsoft YaHei UI";font-size:14px;color:#191A23;}
QMainWindow,QWidget#root {background:#F3F3F8;}
QFrame#sidebar {background:#EDEEF8;border-right:1px solid #DFE0E9;}
QLabel#brand {font-size:23px;font-weight:700;color:#5142AD;}
QLabel#title {font-size:25px;font-weight:700;}
QLabel#muted {color:#595C70;font-size:12px;}
QLabel#status {border:1px solid #DFE0E9;border-radius:8px;padding:9px 13px;background:white;font-size:12px;}
QPushButton {background:white;border:1px solid #D9D2E5;border-radius:7px;padding:9px 17px;min-height:20px;}
QPushButton:hover {background:#EFEDFD;border-color:#9172C4;}
QPushButton:pressed {background:#E4DAF3;}
QPushButton:focus,QComboBox:focus,QDoubleSpinBox:focus {border:2px solid #5948B7;}
QPushButton:disabled {background:#F0EEF4;color:#8D8798;border-color:#E4DFEC;}
QPushButton#primary {background:#5948B7;color:white;border-color:#5948B7;font-weight:600;}
QPushButton#primary:hover {background:#5142AD;}
QPushButton#primary:disabled {background:#DCD3EC;color:#71677F;border-color:#DCD3EC;}
QPushButton#nav {text-align:left;background:transparent;border:0;padding:13px 16px;font-size:15px;}
QPushButton#nav:checked {background:#DED3F0;color:#503780;font-weight:700;}
QPushButton#nav:hover {background:#E6DDF2;}
QFrame#card,QFrame#editor {background:white;border:1px solid #E1DBEA;border-radius:12px;}
QLabel#cardtitle {font-size:16px;font-weight:600;}
QLineEdit,QComboBox,QDoubleSpinBox {background:white;border:1px solid #D9D2E5;border-radius:7px;padding:8px;min-height:23px;selection-background-color:#5948B7;}
QComboBox::drop-down {width:28px;border:0;}
QDoubleSpinBox {padding-right:27px;}
QDoubleSpinBox::up-button {subcontrol-origin:border;subcontrol-position:top right;width:25px;height:20px;border:0;border-left:1px solid #E1DBEA;}
QDoubleSpinBox::down-button {subcontrol-origin:border;subcontrol-position:bottom right;width:25px;height:20px;border:0;border-left:1px solid #E1DBEA;}
QDoubleSpinBox::up-button:hover,QDoubleSpinBox::down-button:hover {background:#EFEDFD;}
QComboBox QAbstractItemView {background:white;selection-background-color:#EFEDFD;selection-color:#362751;border:1px solid #D9D2E5;}
QCheckBox {spacing:9px;}
QCheckBox::indicator {width:19px;height:19px;border-radius:5px;border:1px solid #B7AACB;background:#F4F1F8;}
QCheckBox::indicator:checked {background:#5948B7;border-color:#5948B7;image:none;}
QCheckBox:disabled {color:#8D8798;}
QTableWidget {background:white;alternate-background-color:#FAF8FD;border:1px solid #E1DBEA;border-radius:9px;gridline-color:#F0EBF5;selection-background-color:#EFEDFD;selection-color:#30243F;}
QTableWidget::item {padding:9px 8px;border-bottom:1px solid #F0EBF5;}
QHeaderView::section {background:#F0ECF6;color:#595C70;font-size:12px;font-weight:600;border:0;padding:11px;text-align:left;}
QTabBar::tab {background:#EEE9F5;color:#595C70;border-radius:7px;padding:11px 15px;margin-right:6px;}
QTabBar::tab:selected {background:#5948B7;color:white;}
QTabBar::tab:hover:!selected {background:#E4DBF1;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {background:#F0ECF6;width:9px;border-radius:4px;}
QScrollBar::handle:vertical {background:#C5B9D7;border-radius:4px;min-height:35px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QPlainTextEdit {background:#F0ECF6;color:#514962;border:0;border-radius:8px;padding:7px;font-size:12px;}
QToolTip {background:#30243F;color:white;border:0;padding:8px;}
'''
STYLE += f'''QDoubleSpinBox::up-arrow {{image:url("{(RESOURCE/'chevron-up.svg').as_posix()}");width:12px;height:8px;}}
QDoubleSpinBox::down-arrow,QComboBox::down-arrow {{image:url("{(RESOURCE/'chevron-down.svg').as_posix()}");width:12px;height:8px;}}
QWidget#combatBody {{background:#F3F3F8;}}'''


def label(text='', name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, callback=None, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName('primary')
    if callback:
        b.clicked.connect(callback)
    return b


def number_input(value=0, minimum=-1e8, maximum=1e8, decimals=3):
    w = QDoubleSpinBox()
    w.setRange(minimum, maximum)
    w.setDecimals(decimals)
    w.setValue(value)
    w.setGroupSeparatorShown(True)
    w.setKeyboardTracking(False)
    w.setMinimumWidth(120)
    return w


def fmt(v):
    if v is None:
        return '—'
    if isinstance(v, float):
        return f'{v:,.3f}'.rstrip('0').rstrip('.')
    return f'{v:,}' if isinstance(v, int) else str(v)


class SearchCombo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMinimumWidth(280)
        self.lineEdit().setPlaceholderText('输入名称或编号，支持模糊搜索')
        self.suggestions = QStringListModel()
        self.completion = QCompleter(self.suggestions, self)
        self.completion.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.setCompleter(self.completion)
        self.setAccessibleName('按名称或编号搜索')


class BrowserPage(QWidget):
    def __init__(self, host, mode):
        super().__init__()
        self.host, self.mode = host, mode
        self.rows, self.filtered = [], []
        self.kind = 'basic' if mode == 'attributes' else mode
        self.categories = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(17)
        if mode == 'attributes':
            self.tabs = QTabBar()
            self.tabs.setExpanding(False)
            for name in ['基本信息', '基础属性', '战斗属性', '探索属性', '五行灵根', '境界']:
                self.tabs.addTab(name)
            self.tabs.currentChanged.connect(self.load_rows)
            layout.addWidget(self.tabs)
        tools = QHBoxLayout()
        self.category = QComboBox()
        self.category.setMinimumWidth(160)
        self.category.currentTextChanged.connect(self.filter_rows)
        tools.addWidget(self.category)
        self.search = SearchCombo()
        self.search.lineEdit().textEdited.connect(self.filter_rows)
        self.search.activated.connect(self.filter_rows)
        self.search.completion.activated[str].connect(self.choose_search)
        tools.addWidget(self.search, 1)
        self.refresh = button('刷新目录', self.host.refresh_catalog)
        tools.addWidget(self.refresh)
        layout.addLayout(tools)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['名称', '分类', '当前值', '编号'])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(53)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i, width in [(1, 120), (2, 105), (3, 88)]:
            self.table.setColumnWidth(i, width)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.table.itemDoubleClicked.connect(lambda _: self.copy_current())
        split.addWidget(self.table)
        panel = QFrame()
        panel.setObjectName('editor')
        panel.setMinimumWidth(245)
        panel.setMaximumWidth(340)
        edit = QVBoxLayout(panel)
        edit.setContentsMargins(21, 22, 21, 22)
        edit.setSpacing(14)
        self.selected_title = label('选择一个条目', 'cardtitle', True)
        edit.addWidget(self.selected_title)
        self.details = label('可使用 Ctrl 多选、Shift 连选。', 'muted', True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        edit.addWidget(self.details)
        self.live = label('当前值：—', None, True)
        edit.addWidget(self.live)
        self.layer_label = label('修改数值层', 'muted')
        self.layer = QComboBox()
        self.layer.addItems(['基础值', '成长值'])
        self.layer.currentIndexChanged.connect(self.update_live)
        edit.addWidget(self.layer_label)
        edit.addWidget(self.layer)
        self.operation = QComboBox()
        for text, op in [('修改亲密度', 'intimacy'), ('设为好友', 'friend'), ('设为道侣', 'companion'), ('设为师父', 'master'), ('设为弟子', 'disciple'), ('设为仇敌', 'enemy'), ('删除关系', 'remove')]:
            self.operation.addItem(text, op)
        self.operation.currentIndexChanged.connect(self.update_input)
        self.operation_label = label('人物操作', 'muted')
        edit.addWidget(self.operation_label)
        edit.addWidget(self.operation)
        self.target_label = label('目标数值', 'muted')
        edit.addWidget(self.target_label)
        self.value = number_input()
        self.value.setAccessibleName('目标数值')
        edit.addWidget(self.value)
        self.use_current = button('填入当前值', self.copy_current)
        edit.addWidget(self.use_current)
        self.lock = QCheckBox('应用后持续锁定')
        edit.addWidget(self.lock)
        self.apply = button('应用修改', self.apply_change, True)
        edit.addWidget(self.apply)
        self.unlock = button('取消所选锁定', self.unlock_selected)
        edit.addWidget(self.unlock)
        self.hint = label('', 'muted', True)
        edit.addWidget(self.hint)
        edit.addStretch()
        self.feedback = label('修改后显示游戏回读结果。', 'muted', True)
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        edit.addWidget(self.feedback)
        split.addWidget(panel)
        split.setStretchFactor(0, 1)
        split.setSizes([710, 275])
        layout.addWidget(split, 1)
        bottom = QHBoxLayout()
        self.count = label('等待目录', 'muted')
        bottom.addWidget(self.count, 1)
        bottom.addWidget(button('全选结果', self.table.selectAll))
        bottom.addWidget(button('清除选择', self.table.clearSelection))
        layout.addLayout(bottom)
        self.update_input()

    def choose_search(self, text):
        self.search.setEditText(text)
        self.filter_rows()

    def load_rows(self, *_):
        cat = self.host.catalog_data
        if self.mode == 'attributes':
            idx = self.tabs.currentIndex()
            self.kind = ['basic', 'attr', 'attr', 'explore', 'root', 'realm'][idx]
            key = ['basic', 'attributes', 'attributes', 'explore', 'roots', 'layers'][idx]
            self.rows = list(cat.get(key, []))
            if idx in (1, 2):
                self.rows = [r for r in self.rows if r.get('group') == ['基础属性', '战斗属性'][idx-1]]
        else:
            self.rows = list(cat.get(self.mode, []))
        previous = self.category.currentText()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem('全部分类')
        self.category.addItems(sorted({r.get('group', '其他') for r in self.rows}))
        i = self.category.findText(previous)
        self.category.setCurrentIndex(max(0, i))
        self.category.blockSignals(False)
        self.search.blockSignals(True)
        text = self.search.currentText()
        self.search.clear()
        self.search.addItems([f'{r["name"]} · {r["id"]}' for r in self.rows])
        self.search.setEditText(text)
        self.search.blockSignals(False)
        self.update_input()
        self.filter_rows()

    def filter_rows(self, *_):
        selection = {r['id'] for r in self.selected()}
        q = self.search.currentText().strip().lower()
        category = self.category.currentText()
        source = [r for r in self.rows if category in ('全部分类', '') or r.get('group') == category]
        if q:
            ranks = []
            for r in source:
                candidate = f'{r["name"]} · {r["id"]}'.lower()
                if q in candidate:
                    ranks.append((110, r))
                else:
                    score = WRatio(q, candidate)
                    if score >= 58:
                        ranks.append((score, r))
            source = [r for _, r in sorted(ranks, key=lambda x: -x[0])]
        self.filtered = source
        self.search.suggestions.setStringList([f'{r["name"]} · {r["id"]}' for r in source[:80]])
        self.table.blockSignals(True)
        self.table.setRowCount(len(source))
        for i, r in enumerate(source):
            for j, text in enumerate([r['name'], r.get('group', ''), '—', str(r['id'])]):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, r)
                if j in (2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(i, j, item)
        self.table.clearSelection()
        from PySide6.QtCore import QItemSelectionModel
        for row, r in enumerate(source):
            if r['id'] in selection:
                self.table.selectionModel().select(self.table.model().index(row, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.table.blockSignals(False)
        self.selection_changed()
        self.update_live()

    def selected(self):
        return [self.table.item(i.row(), 0).data(Qt.ItemDataRole.UserRole) for i in self.table.selectionModel().selectedRows()]

    def selection_changed(self):
        rows = self.selected()
        self.count.setText(f'{len(self.filtered)} 项结果 · 已选 {len(rows)} 项')
        self.selected_title.setText(rows[0]['name'] if len(rows) == 1 else f'已选 {len(rows)} 项' if rows else '选择一个条目')
        desc = rows[0].get('desc', '') if len(rows) == 1 else '可使用 Ctrl 多选、Shift 连选。'
        self.details.setText(re.sub('<[^>]+>', '', desc) or (f'编号 {rows[0]["id"]}' if rows else '从列表中选择需要修改的条目。'))
        if self.mode == 'npcs':
            self.host.worker.selected_npcs = [r['id'] for r in rows[:100]]
        elif self.mode == 'items':
            self.host.worker.selected_items = [r['id'] for r in rows[:100]]
        self.update_live()
        self.update_enabled()

    def update_input(self, *_):
        is_attr = self.kind == 'attr'
        is_npc, is_item = self.mode == 'npcs', self.mode == 'items'
        self.layer.setVisible(is_attr)
        self.layer_label.setVisible(is_attr)
        self.operation.setVisible(is_npc)
        self.operation_label.setVisible(is_npc)
        is_realm = self.kind == 'realm'
        self.value.setVisible(not is_realm)
        self.target_label.setVisible(not is_realm)
        self.use_current.setVisible(not is_realm and not is_item)
        self.lock.setVisible(not is_npc and not is_item and not is_realm)
        self.unlock.setVisible(not is_npc and not is_item and not is_realm)
        self.value.setDecimals(3 if is_attr else 0)
        self.value.setRange(1 if is_item else -1e8, 999999 if is_item else 2e9)
        if is_item and self.value.value() < 1:
            self.value.setValue(1)
        self.target_label.setText('添加数量' if is_item else '目标亲密度' if is_npc else '目标数值')
        self.value.setEnabled(not is_npc or self.operation.currentData() == 'intimacy')
        self.apply.setText('添加所选物品' if is_item else '切换到所选境界' if is_realm else '应用修改')
        if is_npc:
            self.hint.setText('设置关系会替换所选人物原有关系。师父限一位；删除关系保留亲密度。未生成的人物由游戏尝试初始化。')
        elif is_item:
            self.hint.setText('使用游戏原生发放方法。虚拟物品可能直接转为经验；亲密度请到 NPC 设置中修改。')
        elif is_attr:
            self.hint.setText('当前值是游戏结算后的综合值。修改基础值或成长值；百分比属性使用游戏内部原始数值。')
        elif is_realm:
            self.hint.setText('直接切换层级并执行游戏属性重算。会影响境界进度，请一次选择一个境界。')
        elif self.kind == 'root':
            self.hint.setText('修改对应五行已分配点数，并通知游戏刷新灵根效果。')
        else:
            self.hint.setText('应用后读取实际数值。游戏会按自身规则保存修改。')

    def current(self, r):
        s, i = self.host.live_data, r['id']
        if not s:
            return None
        if self.kind == 'basic':
            return s.get('basic', {}).get(i)
        if self.kind == 'attr':
            return s.get('attrs', {}).get(str(i), {}).get('total')
        if self.kind in ('explore', 'root'):
            return s.get('roots' if self.kind == 'root' else 'explore', {}).get(str(i))
        if self.kind == 'realm':
            return '当前境界' if s.get('layer') == i else ''
        if self.mode == 'npcs':
            return s.get('npcs', {}).get(str(i), {}).get('intimacy')
        return s.get('inventory', {}).get(str(i))

    def update_live(self, *_):
        for row, r in enumerate(self.filtered):
            item = self.table.item(row, 2)
            if item:
                item.setText(fmt(self.current(r)))
        selected = self.selected()
        if len(selected) != 1:
            self.live.setText('当前值：—')
            return
        r = selected[0]
        value = self.current(r)
        if self.kind == 'attr' and self.host.live_data:
            a = self.host.live_data.get('attrs', {}).get(str(r['id']), {})
            self.live.setText(f'综合值：{fmt(a.get("total"))}\n基础值：{fmt(a.get("base"))}\n成长值：{fmt(a.get("growth"))}')
        elif self.mode == 'npcs':
            n = self.host.live_data.get('npcs', {}).get(str(r['id']), {})
            names = ['未建立关系', '道侣', '师父', '弟子', '好友', '仇敌']
            relation = int(n.get('relation', 0))
            relation_name = names[relation] if 0 <= relation < len(names) else '多重关系'
            self.live.setText(f'亲密度：{fmt(value)}\n关系：{relation_name if n else "等待回读"}')
        else:
            self.live.setText(f'当前值：{fmt(value)}')

    def copy_current(self):
        rows = self.selected()
        if len(rows) != 1:
            return
        v = self.current(rows[0])
        if self.kind == 'attr':
            v = self.host.live_data.get('attrs', {}).get(str(rows[0]['id']), {}).get('growth' if self.layer.currentIndex() else 'base')
        if isinstance(v, (int, float)):
            self.value.setValue(v)

    def update_enabled(self):
        selected = self.selected()
        ready = self.host.connected and bool(selected)
        self.apply.setEnabled(ready)
        self.unlock.setEnabled(ready)
        self.refresh.setEnabled(self.host.connected)

    def apply_change(self):
        rows = self.selected()
        if not rows:
            return
        ids = [r['id'] for r in rows]
        value = self.value.value()
        if self.mode == 'items':
            if len(ids) != 1:
                self.host.record('请一次选择一个物品，数量可批量填写。', False)
                return
            self.host.send('additem', [ids[0], int(value)], '添加 '+rows[0]['name'])
        elif self.mode == 'npcs':
            if len(ids) > 100:
                self.host.record('人物修改每批最多 100 项，请缩小选择范围。', False)
                return
            self.host.send('npcwrite', [ids, self.operation.currentData(), int(value)], self.operation.currentText())
        elif self.kind == 'realm':
            if len(ids) != 1:
                self.host.record('请只选择一个境界。', False)
                return
            self.host.send('write', ['realm', [ids[0]], ids[0], 'base'], '境界切换')
        elif self.lock.isChecked():
            layer = 'growth' if self.layer.currentIndex() else 'base'
            for r in rows:
                self.host.send('lock', [self.kind, r['id'], value, layer, True], '锁定 '+r['name'])
        else:
            self.host.send('write', [self.kind, ids, value, 'growth' if self.layer.currentIndex() else 'base'], '属性修改')

    def unlock_selected(self):
        for r in self.selected():
            self.host.send('lock', [self.kind, r['id'], 0, 'growth' if self.layer.currentIndex() else 'base', False], '取消锁定 '+r['name'])


FEATURES = [
    ('medical','一键完成疏导经脉','进入疏导经脉小游戏后，完成当前棋盘并正常结算','action',0),
    ('health','无限生命','保持生命值，并保护当前战斗角色','flag',0),
    ('onehit','一击必杀','对敌方造成伤害时将其生命降至零','flag',0),
    ('stamina','无限精力','保持当前角色精力充足','flag',0),
    ('mana','无限灵力','保持角色与战斗中的灵力','flag',0),
    ('resilience','无限韧性','保持角色与战斗中的韧性','flag',0),
    ('speed','自定义移速','关闭后恢复启用前的基础移速','numberflag',100),
    ('timescale','全局加速','游戏时间倍率，范围 0.1 至 20 倍','numberflag',1),
    ('money','自定义灵石','设置当前角色持有的灵石总量','value',10000),
    ('evil','自定义善恶值','设置游戏中的善恶原始数值','value',0),
    ('path','自定义道途点','设置可用道途点数','value',100),
    ('spirit','自定义灵根点','设置剩余可分配灵根点','value',100),
    ('travel','地图传送不消耗天数','地图移动耗时归零','flag',0),
    ('fog','去除地图迷雾','开启后重新打开地图查看','flag',0),
    ('harvest','采集无冷却','忽略场景采集点恢复时间','flag',0),
    ('gather','自定义采集倍率','仅增加场景采集获得的物品，1 至 100 倍','numberflag',2),
    ('unlock','解锁所有传送点','当前会话放开地图显示与交互限制','flag',0),
    ('steal','偷窃无视修为且必定成功','忽略境界差异，成功概率设为 100%','flag',0),
    ('breakthrough','突破境界必定成功','成功概率 100%，仍需材料与渡劫流程','flag',0),
]


class CombatPage(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host, self.controls = host, {}
        self.medical_pending = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        row = QHBoxLayout()
        self.summary = label(f'{len(FEATURES)} 项功能 · 开关随连接关闭，数值修改由游戏保存', 'muted')
        row.addWidget(self.summary, 1)
        row.addWidget(button('关闭全部开关', lambda: host.send('cleanup', [], '关闭全部开关')))
        outer.addLayout(row)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName('combatBody')
        grid = QGridLayout(body)
        grid.setContentsMargins(0,8,9,0)
        grid.setSpacing(13)
        for i, (key,title,desc,kind,value) in enumerate(FEATURES):
            card = QFrame()
            card.setObjectName('card')
            box = QVBoxLayout(card)
            box.setContentsMargins(19,16,19,15)
            box.setSpacing(9)
            box.addWidget(label(title, 'cardtitle'))
            box.addWidget(label(desc, 'muted', True))
            line = QHBoxLayout()
            current = label('', 'muted')
            line.addWidget(current, 1)
            spin = None
            if kind in ('value','numberflag'):
                spin = number_input(value, 0.1 if key=='timescale' else -2e9 if key=='evil' else 0, 20 if key=='timescale' else 100 if key=='gather' else 10000 if key=='speed' else 2e9, 1 if key=='timescale' else 0)
                spin.setMaximumWidth(155)
                spin.setAccessibleName(title+'目标值')
                line.addWidget(spin)
            if kind=='action':
                control = button('一键完成', self.complete_medical, True)
                control.setAccessibleName(title)
            elif kind=='value':
                control = button('应用', lambda _=False,k=key,s=spin:host.send('write',['basic',[k],s.value(),'base'],'修改'+dict((x[0],x[1]) for x in FEATURES)[k]), True)
            else:
                control = QCheckBox('启用')
                control.toggled.connect(lambda enabled,k=key,s=spin:host.send('flag',[k,enabled,s.value() if s else 0],('开启' if enabled else '关闭')+dict((x[0],x[1]) for x in FEATURES)[k]))
                if spin:
                    spin.editingFinished.connect(lambda k=key,s=spin,c=control:host.send('flag',[k,True,s.value()],'更新倍率') if c.isChecked() else None)
            line.addWidget(control)
            box.addLayout(line)
            self.controls[key]=(control,spin,current,kind)
            if kind=='action':grid.addWidget(card,0,0,1,2)
            else:grid.addWidget(card,1+(i-1)//2,(i-1)%2)
        grid.setColumnStretch(0,1)
        grid.setColumnStretch(1,1)
        scroll.setWidget(body)
        outer.addWidget(scroll)

    def complete_medical(self):
        if self.medical_pending or not self.host.connected or not self.host.live_data.get('medical',{}).get('available'):
            return
        self.medical_pending=True
        self.update_live()
        self.host.send('complete_medical',[],'一键完成疏导经脉')

    def update_live(self):
        s=self.host.live_data
        if not self.host.connected:self.medical_pending=False
        for key,(control,spin,current,kind) in self.controls.items():
            control.setEnabled(self.host.connected)
            if kind=='action':
                medical=s.get('medical',{})
                control.setEnabled(self.host.connected and bool(medical.get('available')) and not self.medical_pending)
                control.setText('正在完成…' if self.medical_pending else '一键完成')
                current.setText('正在处理当前棋盘…' if self.medical_pending else medical.get('message','连接游戏后可用') if self.host.connected else '连接游戏后可用')
                control.setToolTip(current.text())
            elif isinstance(control,QCheckBox):
                control.blockSignals(True)
                control.setChecked(bool(s.get('flags',{}).get(key)))
                control.setText('已启用' if control.isChecked() else '启用')
                control.blockSignals(False)
            elif key in s.get('basic',{}):
                current.setText('当前 '+fmt(s['basic'][key]))
            else:
                current.setText('当前 —' if kind=='value' else '')


class Window(QMainWindow):
    def __init__(self, offline=False):
        super().__init__()
        self.setWindowTitle('不问凡尘 · 实时修改器')
        self.setWindowIcon(QIcon(str(RESOURCE/'icon.ico')))
        self.resize(1280,850)
        self.setMinimumSize(1100,720)
        self.connected=False
        self.live_data={}
        self.catalog_data={}
        self.closing=False
        self.worker=RuntimeWorker()
        self.worker.status.connect(self.on_status)
        self.worker.catalog.connect(self.on_catalog)
        self.worker.snapshot.connect(self.on_snapshot)
        self.worker.result.connect(self.on_result)
        self.worker.note.connect(lambda s:self.record(s,False))
        root=QWidget()
        root.setObjectName('root')
        self.setCentralWidget(root)
        main=QHBoxLayout(root)
        main.setContentsMargins(0,0,0,0)
        main.setSpacing(0)
        side=QFrame()
        side.setObjectName('sidebar')
        side.setFixedWidth(188)
        nav=QVBoxLayout(side)
        nav.setContentsMargins(17,29,17,22)
        nav.setSpacing(9)
        nav.addWidget(label('不问凡尘','brand'))
        nav.addWidget(label('实时修改器','muted'))
        nav.addSpacing(31)
        self.nav=[]
        for i,text in enumerate(['战斗与资源','角色属性','添加物品','NPC 设置']):
            b=button(text,lambda _=False,i=i:self.switch(i))
            b.setObjectName('nav')
            b.setCheckable(True)
            self.nav.append(b)
            nav.addWidget(b)
        nav.addStretch()
        self.identity=label('等待游戏角色','muted',True)
        nav.addWidget(self.identity)
        nav.addSpacing(13)
        pin=QCheckBox('窗口置顶')
        pin.toggled.connect(self.pin)
        nav.addWidget(pin)
        nav.addWidget(button('打开操作记录',lambda:os.startfile(str(self.ensure_logs()))))
        main.addWidget(side)
        content=QVBoxLayout()
        content.setContentsMargins(25,25,25,18)
        content.setSpacing(18)
        head=QHBoxLayout()
        self.title=label('战斗与资源','title')
        head.addWidget(self.title,1)
        self.connection=label('等待游戏启动 · 自动检测中','status')
        head.addWidget(self.connection)
        self.reconnect=button('重新检测',self.reconnect_runtime)
        head.addWidget(self.reconnect)
        content.addLayout(head)
        self.stack=QStackedWidget()
        self.combat=CombatPage(self)
        self.pages=[self.combat,BrowserPage(self,'attributes'),BrowserPage(self,'items'),BrowserPage(self,'npcs')]
        for p in self.pages:self.stack.addWidget(p)
        content.addWidget(self.stack,1)
        self.records=QPlainTextEdit()
        self.records.setReadOnly(True)
        self.records.setMaximumBlockCount(250)
        self.records.setFixedHeight(76)
        self.records.setPlaceholderText('操作结果与异常会显示在这里。')
        content.addWidget(self.records)
        main.addLayout(content,1)
        self.switch(0)
        shortcut=QShortcut(QKeySequence('Ctrl+F'),self)
        shortcut.activated.connect(self.focus_search)
        path=RESOURCE/'catalog.json'
        if path.exists():self.on_catalog(json.loads(path.read_text(encoding='utf-8')))
        self.on_snapshot({})
        if not offline:self.worker.start()
        else:self.connection.setText('界面预览 · 未连接游戏')

    def ensure_logs(self):
        path=HOME/'logs';path.mkdir(exist_ok=True);return path

    def pin(self,value):
        from panel_options import set_topmost
        set_topmost(value)

    def focus_search(self):
        if self.stack.currentIndex()==0:self.switch(1)
        self.pages[self.stack.currentIndex()].search.setFocus()

    def switch(self,index):
        self.stack.setCurrentIndex(index)
        for i,b in enumerate(self.nav):b.setChecked(i==index)
        self.title.setText(['战斗与资源','角色属性','添加物品','NPC 设置'][index])

    def reconnect_runtime(self):
        self.connected=False
        self.worker.reconnect_event.set()
        self.on_snapshot({})

    def refresh_catalog(self):
        if self.connected:self.worker.submit('catalog',[],'刷新目录')

    def send(self,action,args,text):
        if not self.connected:return
        self.worker.submit(action,args,text)
        self.record(text+'：正在执行')

    def on_status(self,state,text):
        self.connected=state=='connected'
        self.connection.setText(text)
        self.connection.setStyleSheet('color:#247961;background:#EDF7F3;border-color:#C6E2D5;' if self.connected else 'color:#595C70;')
        self.combat.update_live()
        for p in self.pages[1:]:p.update_enabled()

    def on_catalog(self,data):
        self.catalog_data=data
        for p in self.pages[1:]:p.load_rows()

    def on_snapshot(self,data):
        self.live_data=data
        if data:self.identity.setText(f'{data["name"]}\n{data.get("age","—")} 岁 · 自动刷新中')
        else:self.identity.setText('等待游戏角色')
        self.combat.update_live()
        for p in self.pages[1:]:p.update_live()

    def on_result(self,name,data,ok):
        if name=='一键完成疏导经脉':
            self.combat.medical_pending=False
            self.live_data['medical']={'available':False,'message':data.get('message','正在刷新当前棋盘状态') if isinstance(data,dict) else str(data)}
            self.combat.update_live()
        if name=='刷新目录' and isinstance(data,dict) and 'items' in data:
            self.on_catalog(data)
            self.record('目录已更新')
            return
        if isinstance(data,str):message=data
        elif isinstance(data,list):
            passed=sum(bool(x.get('verified')) for x in data)
            message=f'{passed}/{len(data)} 项已通过回读'
            bad=[x.get('error') for x in data if x.get('error')]
            if bad:message+='；'+bad[0]
            elif len(data)==1 and 'after' in data[0]:message+=f' · {fmt(data[0]["before"])} → {fmt(data[0]["after"])}'
        elif isinstance(data,dict) and 'message' in data:
            message=data['message']
        elif isinstance(data,dict) and 'before' in data:
            message=f'回读 {fmt(data["before"])} → {fmt(data["after"])}'
            if not data.get('verified',True):message+='；未检测到预期增量，请查看游戏中的境界限制或物品效果'
        else:message='已执行' if ok else '未通过验证'
        text=name+'：'+message
        self.record(text,ok)
        for p in self.pages[1:]:p.feedback.setText(text)
        if not ok:self.combat.update_live()

    def record(self,text,ok=True):
        self.records.appendPlainText(f'{datetime.now():%H:%M:%S}  '+('' if ok else '注意 · ')+text)

    def closeEvent(self,event):
        if not self.worker.isRunning():event.accept();return
        event.ignore()
        if self.closing:return
        self.closing=True
        self.connected=False
        self.connection.setText('正在解除锁定并断开连接…')
        self.centralWidget().setEnabled(False)
        self.worker.finished.connect(self.close)
        self.worker.stop()


def main():
    ctypes.windll.kernel32.CreateMutexW.restype=ctypes.c_void_p
    mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'WorldApartRealtimeTrainer')
    already_running=ctypes.windll.kernel32.GetLastError()==183
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    app.setFont(QFont('Microsoft YaHei UI',10))
    if already_running:
        QMessageBox.information(None,'已在运行','修改器已经打开，请使用现有窗口。')
        return 0
    w=Window('--offline-preview' in sys.argv)
    smoke='--smoke-test' in sys.argv
    if smoke:w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    if smoke:
        def finish_smoke():
            folder=HOME/'verification'
            folder.mkdir(exist_ok=True)
            w.grab().save(str(folder/'exe-smoke.png'))
            report={'status':w.worker.last_status,'catalog':{k:len(v) for k,v in w.catalog_data.items()},'ready':w.connected,'pid':w.live_data.get('pid')}
            (folder/'exe-smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            w.close()
        QTimer.singleShot(8000,finish_smoke)
    result=app.exec()
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))
    return result


