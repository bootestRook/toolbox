"""中文人物属性与技能耗蓝工具，当前值、目标与恢复在同一行。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from queue import Queue, Empty
import ctypes
from ctypes import wintypes
import math
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from .backend import Backend, user_error

BG, SURFACE, TEXT, MUTED = '#F3F3F8', '#FFFFFF', '#191A23', '#595C70'
ACCENT, HOVER, LINE, ERROR = '#5948B7', '#49399F', '#DFE0E9', '#9C362C'
FONT = 'Microsoft YaHei UI'
ATTRIBUTES = [
    ('crit_chance', '暴击率', '%'), ('crit_damage', '暴击伤害', '%'),
    ('attack_speed', '攻速加成', '%'), ('move_speed', '移动速度', ''), ('dodge', '闪避率', '%'),
]


def number(value):
    return f'{value:.3f}'.rstrip('0').rstrip('.') if isinstance(value, (float, int)) else '—'


def parse_target(text, kind, data):
    text = text.strip()
    if kind == 'skill':
        if not text.isascii() or not text.isdigit() or not 0 <= int(text) <= 1000000:
            raise ValueError('目标耗蓝请输入 0 至 1000000 的整数。')
        return int(text)
    if data.get('unit') == '%':
        text = text.removesuffix('%').strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError('目标基础值请输入数字。') from None
    if not math.isfinite(value) or not data['min'] <= value <= data['max']:
        raise ValueError(f"{data['name']}：请输入 {data['min']:g} 至 {data['max']:g} 的基础值。")
    return value


class EditorRow:
    def __init__(self, app, parent, kind, index):
        self.app, self.kind, self.index = app, kind, index
        self.data, self.draft_key = {}, None
        self.frame = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=0)
        self.frame.grid(row=index, column=0, sticky='ew')
        self.frame.grid_columnconfigure(0, weight=1, minsize=170)
        text = ctk.CTkFrame(self.frame, fg_color='transparent')
        text.grid(row=0, column=0, sticky='ew', pady=(12, 11), padx=(0, 12))
        name = ATTRIBUTES[index][1] if kind == 'attribute' else f'技能槽位 {index + 1}'
        self.name = app.label(text, name, 16, bold=True, anchor='w', justify='left', height=24)
        self.name.pack(fill='x')
        self.detail = app.label(text, '等待读取', 12, MUTED, anchor='w', justify='left', height=20)
        self.detail.pack(fill='x', pady=(2, 0))
        text.bind('<Configure>', lambda event: self.wrap(event.width))
        self.base = app.label(self.frame, '—', 15, MUTED, width=90)
        self.base.grid(row=0, column=1, padx=(0, 10))
        self.current = app.label(self.frame, '—', 19, width=106, bold=True)
        self.current.grid(row=0, column=2, padx=(0, 12))
        self.value = tk.StringVar(value='')
        self.entry = ctk.CTkEntry(self.frame, textvariable=self.value, width=126, height=38,
                                 font=(FONT, 15), fg_color=BG, border_color=LINE, text_color=TEXT,
                                 placeholder_text='输入目标', justify='right')
        self.entry.grid(row=0, column=3, padx=(0, 12))
        self.entry.bind('<Return>', lambda event: self.apply())
        self.entry.bind('<FocusIn>', lambda event: self.entry.configure(border_color=ACCENT))
        self.entry.bind('<FocusOut>', lambda event: self.entry.configure(border_color=LINE))
        self.value.trace_add('write', self.save_draft)
        self.apply_button = app.button(self.frame, '应用', self.apply, 70)
        self.apply_button.grid(row=0, column=4, padx=(0, 8))
        self.restore_button = app.button(self.frame, '恢复', self.restore, 64, secondary=True)
        self.restore_button.grid(row=0, column=5)
        ctk.CTkFrame(self.frame, height=1, fg_color=LINE, corner_radius=0).grid(row=1, column=0, columnspan=6, sticky='ew')

    def wrap(self, width):
        self.name.configure(wraplength=max(140, width))
        self.detail.configure(wraplength=max(140, width))

    def save_draft(self, *_):
        if self.draft_key:
            self.app.drafts[self.draft_key] = self.value.get()

    def render(self, data, identity, ready):
        self.data = data
        active = ready and bool(data) and not data.get('empty')
        item_id = data.get('key') if self.kind == 'attribute' else (self.index, data.get('id'))
        key = (self.kind, identity, item_id) if active else None
        if key != self.draft_key:
            self.draft_key = key
            initial = data.get('base' if self.kind == 'attribute' else 'final')
            self.value.set(self.app.drafts.get(key, number(initial)) if key else '')
        fallback = ATTRIBUTES[self.index][1] if self.kind == 'attribute' else f'技能槽位 {self.index + 1}'
        self.name.configure(text=data.get('name', fallback))
        if active:
            unit = data.get('unit', '')
            self.base.configure(text=number(data.get('base' if self.kind == 'attribute' else 'configured')) + unit)
            self.current.configure(text=number(data['final']) + unit, text_color=ACCENT if data.get('modified') else TEXT)
            if self.kind == 'attribute':
                detail = '百分比数值' if unit else '游戏内速度数值'
                if data.get('modified'):
                    detail = f"已应用基础 {number(data['target'])}{unit}"
            else:
                detail = f"等级 {data['level']}"
                if data.get('modified'):
                    detail += f" · 已应用最终 {data['target']}"
            self.detail.configure(text=detail, text_color=ACCENT if data.get('modified') else MUTED)
        else:
            self.detail.configure(text='未装备技能' if ready and self.kind == 'skill' else '等待读取当前角色', text_color=MUTED)
            self.base.configure(text='—')
            self.current.configure(text='—', text_color=MUTED)
        self.entry.configure(state='normal' if active and not self.app.closing else 'disabled')
        # Polls do not make the controls flicker. A click during a poll is queued once.
        blocked = self.app.writing or self.app.closing
        self.apply_button.configure(state='normal' if active and not blocked else 'disabled')
        self.restore_button.configure(state='normal' if active and data.get('modified') and not blocked else 'disabled')

    def apply(self):
        if self.app.writing or not self.draft_key:
            return
        try:
            target = parse_target(self.value.get(), self.kind, self.data)
        except ValueError as exc:
            self.app.feedback(str(exc), error=True)
            self.entry.focus_set()
            return
        identity = self.draft_key[1]
        if self.kind == 'attribute':
            action = partial(self.app.backend.apply_attribute, self.data['key'], identity, target)
        else:
            action = partial(self.app.backend.apply, self.index, self.data['id'], identity, target)
        self.app.submit('apply', action)

    def restore(self):
        if not self.draft_key or self.app.writing:
            return
        identity = self.draft_key[1]
        if self.kind == 'attribute':
            action = partial(self.app.backend.restore_attribute, self.data['key'], identity)
        else:
            action = partial(self.app.backend.restore, self.index, self.data['id'], identity)
        self.app.submit('restore', action)


class App(ctk.CTkFrame):
    def __init__(self, master, backend=None):
        super().__init__(master, corner_radius=0)
        self.configure(fg_color=BG)
        self.backend = backend or Backend()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='balance')
        self.events, self.drafts = Queue(), {}
        self.busy = self.writing = self.closing = False
        self.queued_action = None
        self.game_state, self.message, self.message_error = {}, '', False
        self.last_identity = None
        self.build()
        self.after(80, self.drain)
        self.after(100, self.poll)

    def label(self, parent, text, size=14, color=TEXT, bold=False, **kwargs):
        return ctk.CTkLabel(parent, text=text, text_color=color,
                           font=ctk.CTkFont(FONT, size, weight='bold' if bold else 'normal'), **kwargs)

    def button(self, parent, text, command, width=120, secondary=False):
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=38,
                            font=(FONT, 14), fg_color=SURFACE if secondary else ACCENT,
                            text_color=ACCENT if secondary else SURFACE,
                            hover_color='#EDEEF8' if secondary else HOVER,
                            border_width=1 if secondary else 0, border_color=LINE)

    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=24, pady=(20, 12))
        header.grid_columnconfigure(0, weight=1)
        self.label(header, '人物属性与耗蓝', 25, bold=True).grid(row=0, column=0, sticky='w')
        self.connection = self.label(header, '正在检测游戏…', 13, MUTED)
        self.connection.grid(row=0, column=1, sticky='e')
        self.label(header, '读取当前角色，逐项调整，随时恢复。', 13, MUTED).grid(row=1, column=0, columnspan=2, sticky='w', pady=(4, 0))
        self.tabs = ctk.CTkTabview(self, fg_color=SURFACE, corner_radius=10,
                                 segmented_button_fg_color=LINE, segmented_button_selected_color='#EFEDFD',
                                 segmented_button_selected_hover_color='#E2DFFF',
                                 segmented_button_unselected_color=LINE,
                                 segmented_button_unselected_hover_color='#EDEEF8',
                                 text_color=TEXT, anchor='w')
        self.tabs.grid(row=1, column=0, sticky='nsew', padx=24)
        self.tabs._segmented_button.configure(font=(FONT, 14), text_color=TEXT)
        self.attribute_rows = self.build_table('人物属性', 'attribute', 5)
        self.rows = self.build_table('技能耗蓝', 'skill', 4)
        self.tabs.set('人物属性')
        bottom = ctk.CTkFrame(self, fg_color='transparent')
        bottom.grid(row=2, column=0, sticky='ew', padx=24, pady=(12, 8))
        bottom.grid_columnconfigure(0, weight=1)
        self.result = self.label(bottom, '正在读取…', 13, MUTED, anchor='w', justify='left', wraplength=720)
        self.result.grid(row=0, column=0, sticky='ew', padx=(0, 16))
        self.result.bind('<Configure>', lambda event: self.result.configure(wraplength=max(300, event.width)))
        self.restore_all = self.button(bottom, '全部恢复', lambda: self.submit('restore', self.backend.restore), 120, secondary=True)
        self.restore_all.grid(row=0, column=1)
        self.note = self.label(self, '正常关闭会恢复本工具的修改。强制退出或连接中断可能需要重启游戏恢复。', 12, MUTED, anchor='w', justify='left')
        self.note.grid(row=3, column=0, sticky='ew', padx=24, pady=(0, 16))
        self.note.bind('<Configure>', lambda event: self.note.configure(wraplength=max(400, event.width)))
        self.render()

    def build_table(self, title, kind, count):
        tab = self.tabs.add(title)
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)
        description = ('修改基础值；装备、增益仍会影响最终值。百分比填数字，例如 50 表示 50%。'
                       if kind == 'attribute' else '修改每次施放的最终耗蓝，输入整数；持续引导耗蓝不在此范围。')
        note = self.label(tab, description, 12, MUTED, anchor='w', justify='left')
        note.grid(row=0, column=0, sticky='ew', padx=16, pady=(8, 12))
        note.bind('<Configure>', lambda event: note.configure(wraplength=max(400, event.width)))
        headings = ctk.CTkFrame(tab, fg_color='transparent')
        headings.grid(row=1, column=0, sticky='ew', padx=(22, 40))
        headings.grid_columnconfigure(0, weight=1, minsize=170)
        self.label(headings, '人物属性' if kind == 'attribute' else '当前装备技能', 12, MUTED, anchor='w').grid(row=0, column=0, sticky='ew', padx=(0, 12))
        self.label(headings, '当前基础' if kind == 'attribute' else '配置耗蓝', 12, MUTED, width=90).grid(row=0, column=1, padx=(0, 10))
        self.label(headings, '当前最终', 12, MUTED, width=106).grid(row=0, column=2, padx=(0, 12))
        self.label(headings, '目标基础值' if kind == 'attribute' else '目标最终耗蓝', 12, MUTED, width=126).grid(row=0, column=3, padx=(0, 12))
        self.label(headings, '操作', 12, MUTED, width=142).grid(row=0, column=4)
        scroll = ctk.CTkScrollableFrame(tab, fg_color=SURFACE, corner_radius=0,
                                      scrollbar_button_color=LINE, scrollbar_button_hover_color=MUTED)
        scroll.grid(row=2, column=0, sticky='nsew', padx=16, pady=(0, 8))
        scroll.grid_columnconfigure(0, weight=1)
        return [EditorRow(self, scroll, kind, i) for i in range(count)]

    def feedback(self, text, error=False):
        self.message, self.message_error = text, error
        self.render()

    def submit(self, kind, action):
        if self.busy:
            if kind != 'poll' and not self.writing and not self.queued_action:
                self.queued_action = (kind, action)
                self.writing = True
                self.render()
            return
        self.busy, self.writing = True, kind != 'poll'
        if kind != 'poll':
            self.message_error = False
            self.message = {'apply': '正在备份、应用并回读…', 'restore': '正在恢复原值…', 'close': '正在恢复并关闭…'}[kind]
        self.render()
        future = self.pool.submit(action)
        future.add_done_callback(lambda f: self.events.put((kind, f)))

    def poll(self):
        if not self.busy and not self.closing:
            self.submit('poll', self.backend.watch)
        if not self.closing:
            self.after(1000, self.poll)

    def drain(self):
        try:
            while True:
                kind, future = self.events.get_nowait()
                self.busy = self.writing = False
                try:
                    result = future.result()
                    if kind == 'close':
                        self.pool.shutdown(wait=False)
                        self.destroy()
                        return
                    previous_notice = self.game_state.get('notice')
                    self.game_state = result
                    if kind in ('apply', 'restore'):
                        self.message, self.message_error = result.get('notice', '已完成'), False
                    elif kind == 'poll' and not self.message_error and result.get('notice') != previous_notice:
                        self.message = result.get('notice', '')
                except Exception as exc:
                    self.backend.log(kind + '_error', str(exc))
                    self.message, self.message_error = user_error(exc), True
                    if kind == 'close':
                        self.closing = False
                        self.after(1000, self.poll)
                        messagebox.showerror('尚未确认恢复', self.message, parent=self)
                    elif kind == 'poll':
                        self.game_state = {**self.game_state, 'ready': False, 'rows': [], 'attributes': [], 'message': self.message}
                self.render()
                if self.queued_action:
                    pending = self.queued_action
                    self.queued_action = None
                    self.submit(*pending)
        except Empty:
            pass
        self.after(80, self.drain)

    def render(self):
        state = self.game_state
        ready = bool(state.get('ready'))
        identity = state.get('identity') if ready else None
        if identity and self.last_identity and identity != self.last_identity:
            self.message, self.message_error = '', False
        if not ready and self.message_error and not self.closing:
            # An input/operation error belongs to the former character context.
            # The current waiting/read failure is carried by state['message'].
            self.message, self.message_error = '', False
        if identity:
            self.last_identity = identity
        mode = {0: '离线角色', 1: '在线角色'}.get(state.get('mode'), '模式待确认')
        count = state.get('modified', 0)
        status = f'已连接 · {mode}' + (f' · 已修改 {count} 项' if count else '') if ready else '等待当前角色' if state.get('connected') else '等待游戏连接'
        self.connection.configure(text=status, text_color=ACCENT if ready else MUTED)
        rows = {item['slot']: item for item in state.get('rows', [])}
        for index, widget in enumerate(self.rows):
            widget.render(rows.get(index, {'slot': index, 'empty': True}), identity, ready)
        attrs = {item['key']: item for item in state.get('attributes', [])}
        for index, widget in enumerate(self.attribute_rows):
            widget.render(attrs.get(ATTRIBUTES[index][0], {}), identity, ready)
        text = state.get('guardError') or self.message or state.get('notice') or state.get('message')
        if not ready and not self.message_error and not self.closing:
            text = state.get('message') or '进入角色后自动读取属性和当前装备技能。'
        self.result.configure(text=text or '每秒自动刷新；切换页签和刷新均保留输入。',
                              text_color=ERROR if self.message_error or state.get('guardError') else MUTED)
        self.restore_all.configure(state='normal' if (count or state.get('can_restore')) and not self.writing and not self.closing else 'disabled')

    def request_close(self):
        if self.closing:
            return
        self.queued_action = None
        if self.busy:
            self.after(150, self.request_close)
            return
        self.closing = True
        self.submit('close', self.backend.close)


def main():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel.CreateMutexW(None, False, 'Local\\DeskrawlManaTool')
    if ctypes.get_last_error() == 183:
        root = tk.Tk(); root.withdraw()
        messagebox.showinfo('工具已经打开', '请先关闭已经打开的属性或耗蓝工具，再启动此版本。', parent=root)
        root.destroy()
        return
    ctk.set_appearance_mode('light')
    try:
        App().mainloop()
    finally:
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle(handle)


