"""Chinese native desktop trainer. All game calls run on one worker thread."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import sys
import ctypes
import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk
from .backend import Backend, APP_DIR, user_error
from .search import matches

BG = '#F3F3F8'
SURFACE = '#FFFFFF'
INK = '#191A23'
MUTED = '#595C70'
ACCENT = '#5948B7'
HOVER = '#49399F'
LINE = '#DFE0E9'
RARITY = ['普通', '优秀', '稀有', '传奇', '神圣', '套装']
PAGES = ['基础功能', '角色属性', '添加随从', '添加物品', '装备词条', '游戏速度', '存档与备份']


def fmt(value):
    return f'{value:,.4f}'.rstrip('0').rstrip('.') if isinstance(value, (int, float)) else str(value)


class App(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, corner_radius=0)
        self.configure(fg_color=BG)
        self.topmost = tk.BooleanVar(value=False)
        self.backend = Backend()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.game_state = {}
        self.page = PAGES[0]
        self.busy = False
        self.closing = False
        self.future = None
        self.rows = {}
        self.selected = []
        self.category = '全部'
        self.search_value = tk.StringVar()
        self.target_value = tk.StringVar(value='1')
        self.rarity_value = tk.StringVar(value='普通')
        self.search_value.trace_add('write', lambda *_: self.filter_rows())
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.build_shell()
        self.show_page(self.page)
        self.after(150, self.poll)
        self.bind('<Control-f>', lambda _: self.search_entry.focus_set() if hasattr(self, 'search_entry') and self.search_entry.winfo_exists() else None)
        self.bind('<F5>', lambda _: self.poll())
        self.bind('<Escape>', lambda _: self.clear_selection())

    def label(self, parent, text, size=14, bold=False, color=INK, **kw):
        return ctk.CTkLabel(parent, text=text, text_color=color, font=('Microsoft YaHei UI', size, 'bold' if bold else 'normal'), **kw)

    def button(self, parent, text, command, secondary=False, **kw):
        return ctk.CTkButton(parent, text=text, command=command, height=38, corner_radius=8,
                             fg_color=BG if secondary else ACCENT, hover_color=LINE if secondary else HOVER,
                             text_color=INK if secondary else 'white', font=('Microsoft YaHei UI', 13), **kw)

    def build_shell(self):
        nav = ctk.CTkFrame(self, width=180, corner_radius=0, fg_color='#EFEDFD')
        nav.grid(row=0, column=0, sticky='nsew')
        nav.grid_propagate(False)
        self.label(nav, '挂机破坏神', 22, True).pack(anchor='w', padx=20, pady=(28, 2))
        self.label(nav, '离线修改器', 13, color=MUTED).pack(anchor='w', padx=22, pady=(0, 26))
        self.nav_buttons = {}
        for name in PAGES:
            button = self.button(nav, name, lambda n=name: self.show_page(n), width=148)
            button.pack(padx=16, pady=5)
            self.nav_buttons[name] = button
        self.label(nav, '适配构建 25613402\n仅连接离线角色', 12, color=MUTED, justify='left').pack(side='bottom', anchor='w', padx=22, pady=22)
        outer = ctk.CTkFrame(self, corner_radius=0, fg_color=BG)
        outer.grid(row=0, column=1, sticky='nsew', padx=24, pady=22)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(outer, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew')
        header.grid_columnconfigure(0, weight=1)
        self.title_label = self.label(header, self.page, 26, True)
        self.title_label.grid(row=0, column=0, sticky='w')
        self.connection = self.label(header, '正在连接…', 13, color=MUTED)
        self.connection.grid(row=0, column=1, padx=14)
        self.button(header, '刷新', self.poll, True, width=80).grid(row=0, column=2)
        ctk.CTkCheckBox(header, text='置顶', variable=self.topmost, width=68, checkbox_width=18, checkbox_height=18,
                        font=('Microsoft YaHei UI', 13), fg_color=ACCENT, text_color=INK,
                        command=lambda: __import__('panel_options').set_topmost(self.topmost.get())).grid(row=0, column=3, padx=(14, 0))
        self.subtitle = self.label(outer, '', 13, color=MUTED, anchor='w')
        self.subtitle.grid(row=1, column=0, sticky='ew', pady=(5, 18))
        self.content = ctk.CTkFrame(outer, corner_radius=0, fg_color='transparent')
        self.content.grid(row=2, column=0, sticky='nsew')
        self.status = self.label(outer, '启动游戏并进入离线角色后，自动读取。', 13, color=MUTED, anchor='w', justify='left', wraplength=950)
        self.status.grid(row=3, column=0, sticky='ew', pady=(15, 0))
        self.tree_style = ttk.Style(self)
        self.tree_style.theme_use('clam')
        self.tree_scale = 0
        self.sync_tree_scale()
        self.tree_style.map('Trainer.Treeview', background=[('selected', '#E1DCFA')], foreground=[('selected', '#35244F')])

    def sync_tree_scale(self):
        scale = self.content._get_widget_scaling()
        if scale != self.tree_scale:
            self.tree_scale = scale
            self.tree_style.configure('Trainer.Treeview', background=SURFACE, foreground=INK, fieldbackground=SURFACE,
                                      borderwidth=0, rowheight=round(44 * scale), font=('Microsoft YaHei UI', -round(15 * scale)))
            self.tree_style.configure('Trainer.Treeview.Heading', background=BG, foreground=MUTED, relief='flat',
                                      font=('Microsoft YaHei UI', -round(14 * scale)), padding=(round(8 * scale), round(9 * scale)))
            if hasattr(self, 'tree') and self.tree.winfo_exists():
                for col, width in [('name', 210), ('detail', 130), ('value', 110)]:
                    self.tree.column(col, width=round(width * scale), minwidth=round(80 * scale))

    def run(self, fn, done=None, message='正在处理…'):
        if self.busy:
            return
        self.busy = True
        self.status.configure(text=message, text_color=MUTED)
        self.future = self.worker.submit(fn)
        self.after(60, lambda: self.finish(done))

    def finish(self, done):
        if not self.future.done():
            self.after(60, lambda: self.finish(done))
            return
        self.busy = False
        try:
            result = self.future.result()
            if done:
                done(result)
            else:
                self.receive(result.get('state', result))
                if self.page in ['装备词条', '添加随从'] and self.selected:
                    self.build_detail()
                self.status.configure(text=self.game_state.get('notice') or '已完成并回读。', text_color='#20695F')
        except Exception as e:
            self.closing = False
            self.backend.log('ui_error', str(e))
            self.status.configure(text=user_error(e), text_color='#A32F46')
        if not self.closing:
            self.after(1600, self.poll)

    def poll(self):
        if self.closing:
            return
        if self.busy:
            return
        self.run(self.backend.poll, self.receive, '正在读取游戏…')

    def receive(self, state):
        self.sync_tree_scale()
        if not isinstance(state, dict) or 'ready' not in state:
            return
        previous_identity = self.game_state.get('identity')
        self.game_state = state
        ready = state.get('ready', False)
        if ready:
            self.connection.configure(text=f"已连接离线角色 · {state['name']} · 等级 {state['level']}", text_color='#20695F')
        else:
            self.connection.configure(text='尚未就绪', text_color=MUTED)
        if previous_identity and previous_identity != state.get('identity'):
            self.clear_selection()
        self.status.configure(text=state.get('error') or state.get('message') or state.get('notice') or '已读取当前游戏数据。', text_color=MUTED)
        if self.page in PAGES[1:5]:
            self.filter_rows()
        if self.page == '角色属性' and self.selected and hasattr(self, 'attribute_current') and self.attribute_current.winfo_exists():
            selected_row = self.rows.get(self.selected[0])
            if selected_row:
                self.attribute_current.configure(text=f"当前值：{fmt(selected_row['value'])}{selected_row['unit']}\n修改在本次连接内生效。")
        if self.page == '基础功能':
            for key, widget in getattr(self, 'current_labels', {}).items():
                value = state.get(key, '—')
                widget.configure(text=f'当前：{fmt(value)}')
            for key, variable in getattr(self, 'switches', {}).items():
                variable.set(state.get('flags', {}).get(key, False))
        if self.page == '游戏速度' and hasattr(self, 'speed_current'):
            self.speed_current.configure(text=f"当前速度  {fmt(state.get('speed', 1))} 倍")
        if hasattr(self, 'apply_button') and self.apply_button.winfo_exists():
            owned = self.page == '添加随从' and self.selected and self.rows.get(self.selected[0], {}).get('owned')
            self.apply_button.configure(state='normal' if ready and self.selected and not owned else 'disabled')

    def show_page(self, name):
        self.page = name
        self.category = '全部'
        self.selected = []
        self.search_value.set('')
        self.rows = {}
        for child in self.content.winfo_children():
            child.destroy()
        for page, button in self.nav_buttons.items():
            button.configure(fg_color=ACCENT if page == name else 'transparent', text_color='white' if page == name else INK,
                             hover_color=HOVER if page == name else LINE)
        self.title_label.configure(text=name)
        self.subtitle.configure(text={
            '基础功能': '战斗开关临时生效；资源应用前自动备份存档。',
            '角色属性': '66 项原生属性 · 百分比以 % 输入 · 支持多选，关闭工具恢复。',
            '添加随从': '从当前版本原生目录解锁随从；已拥有的随从不会重复添加。',
            '添加物品': '按当前角色等级生成，加入原生背包；稀有度遵循装备模板。',
            '装备词条': '读取当前穿戴装备；仅允许部位词条池、原生数值范围和精度。',
            '游戏速度': '调整游戏世界时间，正常关闭工具或切换角色时自动恢复。',
            '存档与备份': '物品、随从、词条及资源修改前自动保存备份。恢复备份需先退出游戏。',
        }[name])
        if name == '基础功能':
            self.build_basic()
        elif name == '游戏速度':
            self.build_speed()
        elif name == '存档与备份':
            self.build_backups()
        else:
            self.build_catalog()
        if self.game_state:
            self.receive(self.game_state)

    def build_basic(self):
        frame = ctk.CTkScrollableFrame(self.content, fg_color='transparent')
        frame.pack(fill='both', expand=True)
        frame.grid_columnconfigure((0, 1), weight=1, uniform='cards')
        self.current_labels, self.switches = {}, {}
        definitions = [('god', '无敌', '拦截角色常规受伤，持续补满生命', 'switch'),
                       ('kill', '秒杀', '大幅提高当前角色造成的直接伤害', 'switch'),
                       ('mana', '无限法力', '持续补满当前角色法力', 'switch'),
                       ('gold', '金币', '设置金币总量', 'resource'),
                       ('talents', '天赋点数', '设置未分配点数', 'resource'),
                       ('damage', '伤害倍率', '调整角色直接命中的伤害', 'flag'),
                       ('xp', '经验倍率', '调整经验获得量，最大 100 倍', 'flag'),
                       ('move', '移动速度倍率', '调整当前角色移动速度', 'flag'),
                       ('capacity', '背包容量', '缩小时，移除范围必须为空', 'resource'),
                       ('skull', '恶魔头骨', '设置材料总量', 'resource'),
                       ('soul', '灵魂碎片', '遵循原生携带上限 2000', 'resource')]
        for idx, (key, title, desc, kind) in enumerate(definitions):
            card = ctk.CTkFrame(frame, fg_color=SURFACE, corner_radius=12)
            card.grid(row=idx // 2, column=idx % 2, sticky='nsew', padx=6, pady=6)
            card.grid_columnconfigure(0, weight=1)
            self.label(card, title, 17, True).grid(row=0, column=0, sticky='w', padx=18, pady=(15, 3))
            self.label(card, desc, 12, color=MUTED).grid(row=1, column=0, columnspan=3, sticky='w', padx=18, pady=(0, 10))
            if kind == 'switch':
                var = tk.BooleanVar(value=False)
                self.switches[key] = var
                sw = ctk.CTkSwitch(card, text='', variable=var, width=44, progress_color=ACCENT,
                                  command=lambda k=key, v=var: self.apply_flag(k, v.get()))
                sw.grid(row=0, column=2, padx=18)
            else:
                default = '1' if kind == 'flag' else '40' if key == 'capacity' else '100'
                var = tk.StringVar(value=default)
                entry = ctk.CTkEntry(card, textvariable=var, width=100, height=34, fg_color=BG, border_color=LINE)
                entry.grid(row=2, column=1, padx=(5, 8), pady=(0, 15))
                cmd = lambda k=key, v=var, t=kind: self.numeric_basic(k, v.get(), t)
                entry.bind('<Return>', lambda _, fn=cmd: fn())
                self.button(card, '应用', cmd, width=72).grid(row=2, column=2, padx=(0, 18), pady=(0, 15))
                current = self.label(card, '当前：—', 12, color=MUTED)
                current.grid(row=2, column=0, sticky='w', padx=18, pady=(0, 15))
                if kind == 'resource':
                    self.current_labels[key] = current
                else:
                    current.configure(text='输入 1 恢复倍率')
        self.button(frame, '恢复全部临时功能', lambda: self.run(lambda: self.backend.rpc('reset')), True).grid(row=6, column=0, columnspan=2, pady=14)

    def numeric_basic(self, key, text, kind):
        try:
            value = float(text)
            if kind == 'resource':
                if not value.is_integer():
                    raise ValueError
                self.write('resource', {'key': key, 'value': int(value)})
            else:
                self.apply_flag(key, value)
        except ValueError:
            self.status.configure(text='请输入有效数字；资源数量必须为整数。', text_color='#A32F46')

    def apply_flag(self, key, value):
        identity = self.game_state.get('identity')
        self.run(lambda: self.backend.rpc('setflag', key, value, identity))

    def write(self, kind, args):
        if not self.game_state.get('ready'):
            self.status.configure(text='请先进入离线角色。', text_color='#A32F46')
            return
        identity = self.game_state['identity']
        self.run(lambda: self.backend.write(kind, args, identity), message='正在备份存档并应用…')

    def build_catalog(self):
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_columnconfigure(1, minsize=280)
        self.content.grid_rowconfigure(1, weight=1)
        search_bar = ctk.CTkFrame(self.content, fg_color='transparent')
        search_bar.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 14))
        self.label(search_bar, '搜索名称或标识（支持模糊搜索）', 13, color=MUTED).pack(anchor='w', pady=(0, 6))
        self.search_entry = ctk.CTkEntry(search_bar, textvariable=self.search_value,
                                       height=40, fg_color=SURFACE, border_color=LINE, font=('Microsoft YaHei UI', 13))
        self.search_entry.pack(fill='x')
        left = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=12)
        left.grid(row=1, column=0, sticky='nsew', padx=(0, 14))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)
        categories = {'角色属性': ['全部', '主要', '次要'], '添加随从': ['全部', '未拥有', '已拥有'],
                      '添加物品': ['全部', '消耗品', '材料', '装备', '商品', '宝石', '符文', '随机装备'], '装备词条': ['全部', '已穿戴']}[self.page]
        chips = ctk.CTkFrame(left, fg_color='transparent')
        chips.grid(row=0, column=0, sticky='ew', padx=10, pady=10)
        self.chips = {}
        for index, cat in enumerate(categories):
            btn = self.button(chips, cat, lambda c=cat: self.change_category(c), secondary=cat != '全部', width=65)
            btn.grid(row=index // 4, column=index % 4, padx=3, pady=3, sticky='ew')
            chips.grid_columnconfigure(index % 4, weight=1)
            self.chips[cat] = btn
        table = tk.Frame(left, bg=SURFACE)
        table.grid(row=1, column=0, sticky='nsew', padx=10)
        table.grid_columnconfigure(0, weight=1)
        table.grid_rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=('name', 'detail', 'value'), show='headings', selectmode='extended' if self.page == '角色属性' else 'browse', style='Trainer.Treeview')
        value_title = '当前值' if self.page == '角色属性' else '稀有度'
        for col, title, width, anchor in [('name', '名称', 210, 'w'), ('detail', '分类／状态', 130, 'w'), ('value', value_title, 110, 'e')]:
            self.tree.heading(col, text=title, anchor=anchor)
            self.tree.column(col, width=round(width * self.tree_scale), minwidth=round(80 * self.tree_scale), anchor=anchor, stretch=col == 'name')
        self.tree.grid(row=0, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky='ns')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind('<<TreeviewSelect>>', self.select_row)
        self.tree.bind('<Control-a>', lambda _: self.tree.selection_set(self.tree.get_children()))
        self.count_label = self.label(left, '等待读取目录', 12, color=MUTED, anchor='w')
        self.count_label.grid(row=2, column=0, sticky='ew', padx=16, pady=12)
        self.detail = ctk.CTkScrollableFrame(self.content, fg_color=SURFACE, corner_radius=12, width=258)
        self.detail.grid(row=1, column=1, sticky='nsew')
        self.build_detail()
        self.filter_rows()

    def change_category(self, cat):
        self.category = cat
        for name, btn in self.chips.items():
            btn.configure(fg_color=ACCENT if cat == name else BG, text_color='white' if cat == name else INK)
        self.filter_rows()

    def source_rows(self):
        if self.page == '角色属性':
            return self.game_state.get('stats', [])
        if self.page == '添加随从':
            owned = set(self.game_state.get('owned', []))
            return [{**r, 'owned': r['id'] in owned} for r in self.backend.catalog.get('slaves', [])]
        if self.page == '添加物品':
            return self.backend.catalog.get('items', [])
        if self.page == '装备词条':
            return self.game_state.get('gear', [])
        return []

    def filter_rows(self):
        if not hasattr(self, 'tree') or not self.tree.winfo_exists() or self.page not in PAGES[1:5]:
            return
        page = self.page
        selected = set(self.tree.selection())
        y = self.tree.yview()
        data = []
        self.rows = {}
        for row in self.source_rows():
            key = str(row.get('slot') if page == '装备词条' else row['id'])
            self.rows[key] = row
            cat = self.category
            if not matches(row, self.search_value.get()):
                continue
            if cat != '全部':
                if page == '角色属性' and row['category'] != (0 if cat == '主要' else 1):
                    continue
                if page == '添加随从' and row['owned'] != (cat == '已拥有'):
                    continue
                if page == '添加物品' and row['category'] != cat:
                    continue
                if page == '装备词条' and row.get('empty'):
                    continue
            if page == '角色属性':
                values = (row['name'], ('主要属性' if row['category'] == 0 else '次要属性') + (' · 已改' if row['modified'] else ''), fmt(row['value']) + row['unit'])
            elif page == '添加随从':
                values = (row['name'], '已拥有' if row['owned'] else '未拥有', RARITY[row['rarity']])
            elif page == '添加物品':
                values = (row['name'], row['category'], RARITY[row['rarity']])
            else:
                values = (row['name'], row.get('itemName', '未穿戴'), '' if row.get('empty') else RARITY[row['rarity']])
            data.append((key, values))
        existing = self.tree.get_children()
        ids = [k for k, _ in data]
        if list(existing) == ids:
            for key, values in data:
                if tuple(str(v) for v in self.tree.item(key, 'values')) != tuple(str(v) for v in values):
                    self.tree.item(key, values=values)
        else:
            self.tree.delete(*existing)
            for key, values in data:
                self.tree.insert('', 'end', iid=key, values=values)
            self.tree.selection_set([x for x in ids if x in selected])
            if y:
                self.tree.yview_moveto(y[0])
        self.count_label.configure(text=f'显示 {len(data)} / {len(self.rows)} 项' + (' · Ctrl 多选 / Shift 连选' if page == '角色属性' else ''))

    def clear_selection(self):
        self.selected = []
        if hasattr(self, 'tree') and self.tree.winfo_exists():
            self.tree.selection_remove(self.tree.selection())

    def select_row(self, _=None):
        keys = list(self.tree.selection())
        if keys == self.selected:
            return
        self.selected = keys
        self.build_detail()

    def build_detail(self):
        for child in self.detail.winfo_children():
            child.destroy()
        rows = [self.rows[k] for k in self.selected if k in self.rows]
        self.label(self.detail, '编辑所选' if rows else '选择条目', 20, True, anchor='w').pack(fill='x', padx=12, pady=(16, 12))
        if not rows:
            self.label(self.detail, '从左侧列表选择一项，\n查看详情和可用操作。', 13, color=MUTED, justify='left').pack(anchor='w', padx=12, pady=10)
            return
        row = rows[0]
        self.label(self.detail, row.get('itemName', row['name']) if len(rows) == 1 else f'已选择 {len(rows)} 项属性', 16, True, wraplength=235, justify='left').pack(anchor='w', padx=12, pady=(0, 14))
        if self.page == '装备词条':
            self.build_gear_detail(row)
            return
        if self.page == '角色属性':
            current = fmt(row['value']) + row['unit']
            self.attribute_current = self.label(self.detail, f'当前值：{current}\n修改在本次连接内生效。', 13, color=MUTED, justify='left', wraplength=235)
            self.attribute_current.pack(anchor='w', padx=12, pady=(0, 12))
            self.target_value.set(str(round(row['value'], 4)))
            label = '目标数值' + ('（%）' if row['unit'] else '')
        elif self.page == '添加随从':
            self.label(self.detail, '唯一解锁，无需设置数量。', 13, color=MUTED).pack(anchor='w', padx=12, pady=(0, 15))
            self.apply_button = self.button(self.detail, '已拥有' if row['owned'] else '添加到当前角色', self.apply_selected)
            self.apply_button.pack(fill='x', padx=12)
            if row['owned']:
                self.apply_button.configure(state='disabled')
            return
        else:
            self.target_value.set('1')
            label = '数量（1—100）'
            self.label(self.detail, f"{row['category']} · {RARITY[row['rarity']]}\n生成依据：角色等级 {self.game_state.get('level', '—')}\n最低掉落等级：{row['min']}", 13, color=MUTED, justify='left').pack(anchor='w', padx=12, pady=(0, 12))
            if row['type'] == 3:
                qualities = RARITY[:3] if row['rarity'] <= 2 else [RARITY[row['rarity']]]
                self.rarity_value.set(RARITY[row['rarity']])
                self.label(self.detail, '稀有度', 13).pack(anchor='w', padx=12, pady=(0, 6))
                ctk.CTkOptionMenu(self.detail, values=qualities, variable=self.rarity_value, fg_color=BG, button_color=ACCENT, text_color=INK).pack(fill='x', padx=12, pady=(0, 14))
        self.label(self.detail, label, 13).pack(anchor='w', padx=12, pady=(0, 6))
        entry = ctk.CTkEntry(self.detail, textvariable=self.target_value, height=40, fg_color=BG, border_color=LINE)
        entry.pack(fill='x', padx=12, pady=(0, 14))
        entry.bind('<Return>', lambda _: self.apply_selected())
        self.apply_button = self.button(self.detail, '应用所选' if self.page == '角色属性' else '添加到背包', self.apply_selected)
        self.apply_button.pack(fill='x', padx=12)
        if self.page == '角色属性':
            self.button(self.detail, '恢复所选属性', self.restore_selected, True).pack(fill='x', padx=12, pady=(10, 0))
            self.button(self.detail, '恢复全部属性', lambda: self.run(lambda: self.backend.rpc('restorestats', None, self.game_state['identity'])), True).pack(fill='x', padx=12, pady=(10, 0))
        else:
            self.label(self.detail, '应用前自动备份存档。\n背包满或超出规则时会拒绝。', 12, color=MUTED, justify='left', wraplength=230).pack(anchor='w', padx=12, pady=18)

    def apply_selected(self):
        if not self.selected:
            return
        row = self.rows[self.selected[0]]
        try:
            if self.page == '添加随从':
                self.write('slave', {'item': row['id']})
            elif self.page == '角色属性':
                keys = [self.rows[k]['id'] for k in self.selected]
                value, identity = float(self.target_value.get()), self.game_state['identity']
                self.run(lambda: self.backend.rpc('setstat', keys, value, identity))
            else:
                value = float(self.target_value.get())
                if not value.is_integer():
                    raise ValueError
                self.write('item', {'item': row['id'], 'count': int(value), 'rarity': RARITY.index(self.rarity_value.get())})
        except (ValueError, KeyError):
            self.status.configure(text='请输入有效数值，物品数量必须是整数。', text_color='#A32F46')

    def restore_selected(self):
        keys = [self.rows[k]['id'] for k in self.selected]
        identity = self.game_state['identity']
        self.run(lambda: self.backend.rpc('restorestats', keys, identity))

    def build_gear_detail(self, row):
        if row.get('empty'):
            self.label(self.detail, '这个部位尚未穿戴装备。', color=MUTED).pack(anchor='w', padx=12)
            return
        self.gear_selection = row
        self.label(self.detail, f"{RARITY[row['rarity']]} · 内部物品等级 {row['level']}\n强化等级 {row['upgrade']}", 12, color=MUTED, justify='left').pack(anchor='w', padx=12, pady=(0, 14))
        self.mod_labels = {f"{m['index']+1}. {m['name']}  {fmt(m['display'])}{m['unit']}": m for m in row['mods']}
        if not self.mod_labels:
            return
        self.mod_value = tk.StringVar(value=next(iter(self.mod_labels)))
        ctk.CTkOptionMenu(self.detail, values=list(self.mod_labels), variable=self.mod_value, command=lambda _: self.load_affix(), fg_color=BG, button_color=ACCENT, text_color=INK, width=235).pack(fill='x', padx=12)
        self.affix_body = ctk.CTkFrame(self.detail, fg_color='transparent')
        self.affix_body.pack(fill='x', padx=12, pady=16)
        self.label(self.affix_body, '选择词条后读取合法范围。', 12, color=MUTED).pack(anchor='w')
        self.button(self.detail, '读取该词条范围', self.load_affix, True).pack(fill='x', padx=12, pady=(0, 15))

    def load_affix(self):
        g = self.gear_selection
        m = self.mod_labels[self.mod_value.get()]
        identity = self.game_state['identity']
        def done(result):
            if self.page != '装备词条' or not self.affix_body.winfo_exists():
                return
            for w in self.affix_body.winfo_children():
                w.destroy()
            if result['locked']:
                self.label(self.affix_body, result['reason'], 13, color=MUTED, wraplength=225, justify='left').pack(anchor='w')
                return
            self.affix_options = {o['name']: o for o in result['options']}
            self.affix_stat = tk.StringVar(value=m['name'])
            self.label(self.affix_body, '词条类型', 13).pack(anchor='w', pady=(0, 6))
            ctk.CTkOptionMenu(self.affix_body, values=list(self.affix_options), variable=self.affix_stat, command=lambda _: self.range_changed(), fg_color=BG, button_color=ACCENT, text_color=INK).pack(fill='x')
            self.range_label = self.label(self.affix_body, '', 12, color=MUTED, wraplength=225, justify='left')
            self.range_label.pack(fill='x', pady=12)
            self.affix_number = tk.StringVar(value=str(round(m['display'], 4)))
            ctk.CTkEntry(self.affix_body, textvariable=self.affix_number, height=40, fg_color=BG, border_color=LINE).pack(fill='x', pady=(0, 12))
            self.button(self.affix_body, '应用合法词条', lambda: self.apply_affix(g, m)).pack(fill='x')
            self.range_changed(False)
        self.run(lambda: self.backend.rpc('options', g['slot'], m['index'], g['uid'], identity), done)

    def range_changed(self, reset=True):
        option = self.affix_options[self.affix_stat.get()]
        self.range_label.configure(text=f"合法范围：{fmt(option['min'])}—{fmt(option['max'])}{option['unit']}\n最小步长：{fmt(option['step'])}{option['unit']}")
        if reset:
            self.affix_number.set(str(round(option['max'], 6)))

    def apply_affix(self, gear, modifier):
        try:
            option = self.affix_options[self.affix_stat.get()]
            self.write('affix', {'slot': gear['slot'], 'uid': gear['uid'], 'index': modifier['index'], 'stat': option['stat'], 'value': float(self.affix_number.get())})
        except ValueError:
            self.status.configure(text='请输入合法范围内的数字。', text_color='#A32F46')

    def build_speed(self):
        panel = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=12)
        panel.pack(fill='x')
        self.label(panel, '世界时间倍率', 22, True).pack(anchor='w', padx=30, pady=(30, 8))
        self.speed_current = self.label(panel, '当前速度  1 倍', 16, color=MUTED)
        self.speed_current.pack(anchor='w', padx=30, pady=(0, 24))
        row = ctk.CTkFrame(panel, fg_color='transparent')
        row.pack(fill='x', padx=30)
        self.speed_input = tk.StringVar(value='2')
        ctk.CTkEntry(row, textvariable=self.speed_input, width=130, height=42, fg_color=BG, border_color=LINE).pack(side='left', padx=(0, 12))
        self.button(row, '应用倍率', lambda: self.numeric_basic('speed', self.speed_input.get(), 'flag'), width=120).pack(side='left')
        self.label(panel, '范围 0.1—10 倍。战斗、移动和游戏内计时一起变化。', 13, color=MUTED).pack(anchor='w', padx=30, pady=18)
        presets = ctk.CTkFrame(panel, fg_color='transparent')
        presets.pack(anchor='w', padx=30, pady=(0, 30))
        for value in [0.5, 1, 2, 3, 5, 10]:
            self.button(presets, f'{value} 倍', lambda n=value: self.apply_flag('speed', n), True, width=82).pack(side='left', padx=(0, 10))
        self.button(panel, '恢复原始速度', lambda: self.apply_flag('speed', 1), True, width=200).pack(anchor='w', padx=30, pady=(0, 30))

    def build_backups(self):
        panel = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=12)
        panel.pack(fill='both', expand=True)
        self.label(panel, '本地存档', 21, True).pack(anchor='w', padx=26, pady=(26, 12))
        self.label(panel, '自动备份包含修改前的存档和操作记录。\n资源、物品与随从会保留；临时属性与速度会在关闭工具时恢复。', 14, color=MUTED, justify='left').pack(anchor='w', padx=26, pady=(0, 20))
        self.button(panel, '立即保存游戏进度', lambda: self.write('save', {}), width=220).pack(anchor='w', padx=26, pady=(0, 12))
        self.button(panel, '打开备份目录', self.open_backups, True, width=220).pack(anchor='w', padx=26, pady=(0, 24))
        paths = self.backend.backups()
        self.backup_mapping = {p.parent.name: p for p in paths}
        choices = list(self.backup_mapping) or ['尚无备份']
        self.backup_var = tk.StringVar(value=choices[0])
        ctk.CTkOptionMenu(panel, values=choices, variable=self.backup_var, width=350, fg_color=BG, button_color=ACCENT, text_color=INK).pack(anchor='w', padx=26, pady=(0, 12))
        self.button(panel, '恢复选定备份', self.restore_backup, True, width=220).pack(anchor='w', padx=26)
        self.label(panel, '恢复前必须退出游戏。当前存档会另存一份，以便撤销恢复。', 13, color=MUTED).pack(anchor='w', padx=26, pady=16)

    def open_backups(self):
        folder = APP_DIR / '备份'
        folder.mkdir(exist_ok=True)
        os.startfile(folder)

    def restore_backup(self):
        path = self.backup_mapping.get(self.backup_var.get())
        if not path:
            return
        if self.backend.process():
            self.status.configure(text='请先退出游戏，再恢复备份。', text_color='#A32F46')
            return
        if messagebox.askyesno('恢复存档', '恢复所选时间的完整离线存档？之后的进度将被替换，当前文件会另存备份。', parent=self):
            self.run(lambda: self.backend.restore_backup(path), lambda text: self.status.configure(text=text))

    def close(self):
        if self.busy:
            self.status.configure(text='正在完成当前操作，请稍后关闭。')
            return
        self.closing = True
        def done(_):
            self.worker.shutdown(wait=False)
            self.destroy()
        self.run(self.backend.close, done, '正在恢复临时功能并关闭…')


