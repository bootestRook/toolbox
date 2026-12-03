"""中文仆从效果工具。

THESIS: 把当前真实效果、来源效果与应用结果放在同一个操作窗口。
OWN-WORLD: 浅灰工作区、白色内容面、深绿操作色，微软雅黑与原生列表。
STORY: 自动连接，搜索来源，单套替换或添加多来源组合，保存预设后可再次选取应用。
FIRST VIEWPORT: 顶部当前仆从，左侧目录，右侧效果预览，底部固定操作。
FORM: Windows 小型操作面板；直接编码，低动效，避免额外配置流程。
FINISH: 验证实际行为、界面截图、独立审阅与 DESIGN.md。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue, Empty
import argparse
import ctypes
import json
import re
import sys
import traceback
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import customtkinter as ctk
from .backend import Backend, APP_DIR
from .effects import merge_catalog
from .presets import PresetStore, PresetError
from .xp_potion import parse_bonus

BG = '#F3F3F8'
SURFACE = '#FFFFFF'
TEXT = '#191A23'
MUTED = '#595C70'
ACCENT = '#5948B7'
ACCENT_HOVER = '#49399F'
LINE = '#DFE0E9'
ADDED = '#FFF1A8'
ADDED_SELECTED = '#F4D35E'
FONT = 'Microsoft YaHei UI'


def plain(text):
    return re.sub(r'<[^>]*>', '', str(text or '')).strip()


def effects_text(item):
    parts = ['被动效果']
    for effect in item.get('passives', []):
        parts.extend([plain(effect['name']), plain(effect['description']), ''])
    if not item.get('passives'):
        parts.extend(['无被动效果', ''])
    parts.append('主动技能')
    for ability in item.get('abilities', []):
        parts.extend([plain(ability['name']), plain(ability['description']), ''])
    if not item.get('abilities'):
        parts.append('无主动技能')
    return '\n'.join(parts)


class App(ctk.CTkFrame):
    def __init__(self, master, smoke_output=None, preset_path=None):
        super().__init__(master, corner_radius=0)
        self.configure(fg_color=BG)
        self.backend = Backend()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='game')
        self.events = Queue()
        self.busy = False
        self.closing = False
        self.game_state = {}
        self.catalog = []
        self.catalog_signature = None
        self.selected = None
        self.stack_sources = set()
        self.preset_id = None
        self.preset_error = None
        try:self.presets = PresetStore(preset_path)
        except PresetError as exc:self.presets=None;self.preset_error=str(exc)
        self.preview_view = 'source'
        self.preview_contents = None
        self.draft_context = None
        self.operation_error = None
        self.xp_error = None
        self.xp_error_identity = None
        self.last_context = None
        self.smoke_output = smoke_output
        self.smoke_done = False
        self._build()
        self._refresh_presets()
        self.after(80, self._drain)
        self.after(100, self._poll)

    def label(self, master, text, size=14, color=TEXT, bold=False, **kwargs):
        return ctk.CTkLabel(master, text=text, font=ctk.CTkFont(FONT, size, weight='bold' if bold else 'normal'), text_color=color, **kwargs)

    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=28, pady=(20, 12))
        header.grid_columnconfigure(0, weight=1)
        self.label(header, '仆从效果工具', 25, bold=True).grid(row=0, column=0, sticky='w')
        self.status = self.label(header, '正在检测游戏…', 13, MUTED)
        self.status.grid(row=0, column=1, sticky='e')
        self.label(header, '从原生仆从目录取用效果，应用前可查看完整内容。', 13, MUTED).grid(row=1, column=0,columnspan=2, sticky='w', pady=(3,0))
        self.mode = tk.StringVar(value='单套替换')
        self.mode_switch = ctk.CTkSegmentedButton(header, values=['单套替换','多来源叠加'], variable=self.mode, command=self._mode_changed,
            font=(FONT,13), selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=MUTED, unselected_hover_color='#595C70', text_color='white',
            height=32)
        self.mode_switch.grid(row=2,column=0,sticky='w',pady=(10,0))
        self.preset_bar=ctk.CTkFrame(header,fg_color='transparent')
        self.preset_bar.grid(row=2,column=1,sticky='e',padx=(12,0),pady=(10,0))
        self.label(self.preset_bar,'预设',13,MUTED).grid(row=0,column=0,padx=(0,6))
        self.preset_menu=ctk.CTkComboBox(self.preset_bar,width=175,height=32,state='readonly',
            font=(FONT,13),dropdown_font=(FONT,13),fg_color=SURFACE,border_color=LINE,text_color=TEXT,
            button_color=MUTED,button_hover_color=ACCENT,dropdown_fg_color=SURFACE,
            dropdown_text_color=TEXT,dropdown_hover_color=BG,command=self._select_preset)
        self.preset_menu.grid(row=0,column=1,padx=(0,6))
        self.new_preset_button=ctk.CTkButton(self.preset_bar,text='新建',width=52,height=32,command=self._new_preset,
            font=(FONT,13),fg_color=BG,hover_color='#EDEEF8',text_color=TEXT)
        self.new_preset_button.grid(row=0,column=2,padx=(0,6))
        self.save_preset_button=ctk.CTkButton(self.preset_bar,text='保存',width=52,height=32,command=self._save_preset,
            font=(FONT,13),fg_color=BG,hover_color='#EDEEF8',text_color=TEXT)
        self.save_preset_button.grid(row=0,column=3,padx=(0,6))
        self.rename_preset_button=ctk.CTkButton(self.preset_bar,text='重命名',width=66,height=32,command=self._rename_preset,
            font=(FONT,13),fg_color=BG,hover_color='#EDEEF8',text_color=TEXT)
        self.rename_preset_button.grid(row=0,column=4,padx=(0,6))
        self.apply_preset_button=ctk.CTkButton(self.preset_bar,text='应用预设',width=92,height=32,command=self._apply_preset,
            font=(FONT,13),fg_color=ACCENT,hover_color=ACCENT_HOVER,text_color='white')
        self.apply_preset_button.grid(row=0,column=5)
        self.preset_bar.grid_remove()

        current = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=10)
        current.grid(row=1, column=0, sticky='ew', padx=28, pady=(0,14))
        current.grid_columnconfigure(0, weight=1)
        self.current_title = self.label(current, '等待读取当前仆从', 20, bold=True, anchor='w')
        self.current_title.grid(row=0, column=0, sticky='ew', padx=20, pady=(14,3))
        self.current_button=ctk.CTkButton(current,text='查看全部效果',command=self._show_current,width=112,height=28,
            font=(FONT,12),fg_color=BG,hover_color='#EDEEF8',text_color=ACCENT)
        self.current_button.grid(row=0,column=1,padx=(0,20),pady=(14,3))
        self.current_effects = self.label(current, '启动游戏并进入角色后，工具会自动显示真实效果。', 13, MUTED, anchor='w', justify='left', wraplength=880)
        self.current_effects.grid(row=1, column=0,columnspan=2, sticky='ew', padx=20, pady=(0,8))
        self.current_stats = self.label(current, '', 13, ACCENT, anchor='w')
        self.current_stats.grid(row=2, column=0,columnspan=2, sticky='ew', padx=20, pady=(0,12))

        body = ctk.CTkFrame(self, fg_color='transparent')
        body.grid(row=2, column=0, sticky='nsew', padx=28)
        body.grid_rowconfigure(0, weight=1)
        scale=body._get_widget_scaling()
        body.grid_columnconfigure(0, weight=0, minsize=int(334*scale))
        body.grid_columnconfigure(1, weight=1)
        left = ctk.CTkFrame(body, fg_color=SURFACE, corner_radius=10)
        left.grid(row=0, column=0, sticky='nsew', padx=(0,14))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(2, weight=1)
        self.list_title = self.label(left, '效果来源', 16, bold=True, anchor='w')
        self.list_title.grid(row=0, column=0, sticky='ew', padx=16, pady=(14,8))
        self.search_var = tk.StringVar()
        self.search = ctk.CTkEntry(left, textvariable=self.search_var, placeholder_text='搜索仆从或效果', height=36, font=(FONT,13), fg_color=BG, border_color=LINE, text_color=TEXT)
        self.search.grid(row=1, column=0, sticky='ew', padx=16, pady=(0,10))
        self.search_var.trace_add('write', lambda *_: self._filter())
        tree_frame = tk.Frame(left, bg=SURFACE)
        tree_frame.grid(row=2, column=0, sticky='nsew', padx=12, pady=(0,12))
        tree_frame.rowconfigure(0,weight=1);tree_frame.columnconfigure(0,weight=1)
        style=ttk.Style(self);style.theme_use('clam');self.tree_style=style
        style.configure('Minions.Treeview', font=(FONT,-int(14*scale)), rowheight=int(34*scale), background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, borderwidth=0)
        style.configure('Minions.Treeview.Heading',font=(FONT,-int(12*scale)),background=BG,foreground=MUTED,relief='flat')
        style.map('Minions.Treeview',background=[('selected',ACCENT)],foreground=[('selected','white')])
        self.tree=ttk.Treeview(tree_frame,columns=('name','count'),show='headings',selectmode='browse',style='Minions.Treeview')
        self.tree.tag_configure('added',background=ADDED,foreground=TEXT)
        self.tree.heading('name',text='来源仆从');self.tree.heading('count',text='被动 / 技能')
        self.tree.column('name',width=int(208*scale),minwidth=int(170*scale),stretch=True);self.tree.column('count',width=int(78*scale),minwidth=int(78*scale),stretch=False,anchor='center')
        self.tree.grid(row=0,column=0,sticky='nsew')
        scrollbar=ttk.Scrollbar(tree_frame,orient='vertical',command=self.tree.yview)
        scrollbar.grid(row=0,column=1,sticky='ns');self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind('<<TreeviewSelect>>',self._select)

        right=ctk.CTkFrame(body,fg_color=SURFACE,corner_radius=10)
        right.grid(row=0,column=1,sticky='nsew');right.grid_columnconfigure(0,weight=1);right.grid_rowconfigure(2,weight=1)
        self.preview_title=self.label(right,'选择一个来源仆从',19,bold=True,anchor='w')
        self.preview_title.grid(row=0,column=0,sticky='ew',padx=20,pady=(15,3))
        self.preview_meta=self.label(right,'选择后显示将要替换的全部效果。',13,MUTED,anchor='w')
        self.preview_meta.grid(row=1,column=0,sticky='ew',padx=20,pady=(0,12))
        self.preview=ctk.CTkTextbox(right,fg_color=SURFACE,text_color=TEXT,font=(FONT,14),wrap='word',border_width=0,corner_radius=0)
        self.preview.grid(row=2,column=0,sticky='nsew',padx=14,pady=(0,8));self.preview.configure(state='disabled')
        self.stack_controls=ctk.CTkFrame(right,fg_color='transparent')
        self.stack_controls.grid(row=3,column=0,sticky='ew',padx=20,pady=(0,8))
        self.stack_controls.grid_columnconfigure(0,weight=1)
        self.add_button=ctk.CTkButton(self.stack_controls,text='加入叠加',command=self._toggle_source,width=110,height=32,
            font=(FONT,13),fg_color=ACCENT,hover_color=ACCENT_HOVER,text_color='white')
        self.add_button.grid(row=0,column=0,sticky='w')
        self.combo_button=ctk.CTkButton(self.stack_controls,text='查看组合',command=self._show_combination,width=92,height=32,
            font=(FONT,13),fg_color=BG,hover_color='#EDEEF8',text_color=ACCENT)
        self.combo_button.grid(row=0,column=1,padx=(8,8))
        self.clear_button=ctk.CTkButton(self.stack_controls,text='清空',command=self._clear_sources,width=60,height=32,
            font=(FONT,13),fg_color=BG,hover_color='#EDEEF8',text_color=TEXT)
        self.clear_button.grid(row=0,column=2)
        self.stack_controls.grid_remove()
        self.scope_note=self.label(right,'整套替换被动与主动技能；外观、品质、容量保持当前仆从。',12,MUTED,wraplength=540,justify='left',anchor='w')
        self.scope_note.grid(row=4,column=0,sticky='ew',padx=20,pady=(0,15))

        potion=ctk.CTkFrame(self,fg_color=SURFACE,corner_radius=10)
        potion.grid(row=3,column=0,sticky='ew',padx=28,pady=(14,0))
        potion.grid_columnconfigure(0,weight=1)
        self.label(potion,'经验药水',16,bold=True,anchor='w').grid(row=0,column=0,sticky='w',padx=16,pady=(12,0))
        self.xp_status=self.label(potion,'等待进入角色后读取。',13,MUTED,anchor='w',justify='left',wraplength=840)
        self.xp_status.grid(row=1,column=0,sticky='ew',padx=16,pady=(2,8))
        controls=ctk.CTkFrame(potion,fg_color='transparent')
        controls.grid(row=2,column=0,sticky='ew',padx=16,pady=(0,12));controls.grid_columnconfigure(2,weight=1)
        self.label(controls,'加成系数',13).grid(row=0,column=0,padx=(0,10))
        self.xp_input=tk.StringVar(value='1')
        self.xp_entry=ctk.CTkEntry(controls,textvariable=self.xp_input,width=94,height=34,font=(FONT,14),fg_color=BG,border_color=LINE,text_color=TEXT)
        self.xp_entry.grid(row=0,column=1,padx=(0,12))
        self.xp_hint=self.label(controls,'1 表示增加 100%',13,MUTED,anchor='w')
        self.xp_hint.grid(row=0,column=2,sticky='w')
        self.xp_restore_button=ctk.CTkButton(controls,text='恢复药水',width=108,height=34,command=self._restore_xp,
            font=(FONT,13),fg_color=SURFACE,hover_color='#EDEEF8',text_color=ACCENT,border_color=LINE,border_width=1,state='disabled')
        self.xp_restore_button.grid(row=0,column=3,padx=(10,10))
        self.xp_apply_button=ctk.CTkButton(controls,text='应用加成',width=108,height=34,command=self._apply_xp,
            font=(FONT,13),fg_color=ACCENT,hover_color=ACCENT_HOVER,text_color='white',state='disabled')
        self.xp_apply_button.grid(row=0,column=4)
        self.xp_input.trace_add('write',lambda *_:self._xp_input_changed())

        footer=ctk.CTkFrame(self,fg_color='transparent')
        footer.grid(row=4,column=0,sticky='ew',padx=28,pady=(14,18));footer.grid_columnconfigure(0,weight=1)
        self.message=self.label(footer,'尚未进行修改。',13,MUTED,anchor='w',justify='left',wraplength=590)
        self.message.grid(row=0,column=0,sticky='ew',padx=(0,16))
        self.restore_button=ctk.CTkButton(footer,text='恢复全部效果',command=self._restore,width=130,height=40,font=(FONT,14),fg_color=SURFACE,hover_color='#EDEEF8',text_color=ACCENT,border_color=LINE,border_width=1,state='disabled')
        self.restore_button.grid(row=0,column=1,padx=(0,10))
        self.apply_button=ctk.CTkButton(footer,text='替换当前效果',command=self._apply,width=156,height=40,font=(FONT,14),fg_color=ACCENT,hover_color=ACCENT_HOVER,text_color='white',state='disabled')
        self.apply_button.grid(row=0,column=2)
        self.label(footer,'原生效果不代表官方允许在线修改。正常退出自动恢复；强制结束工具后请重启游戏。',11,MUTED,anchor='w',wraplength=940).grid(row=1,column=0,columnspan=3,sticky='ew',pady=(10,0))

    def _submit(self,kind,fn):
        if self.busy:return
        self.busy=True;self._buttons()
        future=self.pool.submit(fn)
        def done(f):
            try:self.events.put((kind,f.result(),None))
            except Exception as exc:self.events.put((kind,None,exc))
        future.add_done_callback(done)

    def _poll(self):
        if self.closing:return
        if not self.busy:self._submit('watch',self.backend.watch)
        self.after(1200,self._poll)

    def _drain(self):
        try:
            while True:
                kind,data,error=self.events.get_nowait();self.busy=False
                if error:
                    self.closing=False
                    self.backend.log('ui_error',str(error))
                    text=str(error).split('\n')[0].removeprefix('Error: ')
                    if not re.search('[\u4e00-\u9fff]',text):text='操作未完成，详细原因已记录到日志。请返回游戏后重试。'
                    if kind in ('xp_apply','xp_restore'):
                        self.xp_error=text
                        self.xp_error_identity=(self.game_state.get('experiencePotion') or {}).get('identity')
                        self.xp_status.configure(text=text,text_color='#9C362C')
                    else:
                        self.operation_error=text
                        self.message.configure(text=text,text_color='#9C362C')
                    if kind=='close':messagebox.showerror('尚未关闭',text,parent=self)
                elif kind=='close':
                    self.pool.shutdown(wait=False);self.destroy();return
                else:
                    self._render(data)
                    if kind in ('apply','stack'):self.message.configure(text='效果已应用，原生引用及技能绑定已回读验证。',text_color=ACCENT)
                    elif kind=='restore':self.message.configure(text='仆从与经验药水均已恢复原始效果。',text_color=ACCENT)
                self._buttons()
                if self.closing and not self.busy:self._submit('close',self.backend.close)
        except Empty:pass
        self.after(80,self._drain)

    def _render(self,state):
        self.game_state=state
        self._render_xp()
        if not state.get('connected'):
            self._reset_draft(None)
            self.status.configure(text='等待游戏' if state.get('status')=='waiting' else '连接待处理',text_color=MUTED)
            self.message.configure(text=state.get('message','等待游戏'),text_color=MUTED)
            self.current_title.configure(text='等待读取当前仆从')
            self.current_effects.configure(text='游戏就绪后自动显示；不会自动重放上次的修改。')
            self.current_stats.configure(text='')
            return
        mode={'Online':'在线角色','Offline':'离线角色'}.get(state.get('modeName'),'角色模式待确认')
        self.status.configure(text=f'已连接 · {mode}',text_color=ACCENT)
        if not state.get('ready'):
            self._reset_draft(None)
            self.current_title.configure(text='等待进入角色')
            self.current_effects.configure(text='请在游戏中选择角色。')
            self.current_stats.configure(text='')
            self.operation_error=None
            self.last_context=None
            self.message.configure(text='角色尚未就绪，暂不可替换效果。',text_color=MUTED)
            return
        current=state['current']
        context=(state.get('identity'),current['id'])
        self._reset_draft(context)
        if self.last_context is not None and context!=self.last_context:self.operation_error=None
        self.last_context=context
        self.current_title.configure(text=f'当前仆从 · {current["name"]}')
        fragments=[f'{plain(x["name"])}：{plain(x["description"])}' for x in current['passives']]
        fragments += [f'技能：{plain(x["name"])}' for x in current['abilities']]
        summary='   /   '.join(fragments) or '当前没有效果'
        if len(summary)>105:summary=summary[:100]+'…（查看全部效果）'
        self.current_effects.configure(text=summary)
        stats=state.get('stats',{})
        self.current_stats.configure(text=f'角色实际属性   击中回复 {stats.get("LifeOnHit",0):g}    暴击率 {stats.get("CritChance",0)*100:.2f}%')
        self.catalog=state.get('catalog',self.catalog)
        signature=json.dumps(self.catalog,ensure_ascii=False,sort_keys=True)
        if signature!=self.catalog_signature:
            self.catalog_signature=signature
            if not self.selected:self.selected=current['id']
            self._filter()
        if self.preview_view in ('current','combined'):self._render_preview()
        self._scope()
        if self.operation_error:self.message.configure(text=self.operation_error,text_color='#9C362C')
        elif state.get('notice'):self.message.configure(text=state['notice'],text_color=ACCENT)
        elif not state.get('modified'):self.message.configure(text='添加来源并预览后，点击“应用叠加”生效。' if self.mode.get()=='多来源叠加' else '选择来源后，点击“替换当前效果”生效。',text_color=MUTED)
        if self.smoke_output and not self.smoke_done:
            self.smoke_done=True
            if self.presets and self.presets.all():
                self.mode.set('多来源叠加');self._mode_changed('多来源叠加')
                self._select_preset(self.presets.all()[0].name)
            else:self.search_var.set('血月')
            self.after(600,self._smoke_capture)

    def _filter(self):
        query=self.search_var.get().strip().casefold()
        for iid in self.tree.get_children():self.tree.delete(iid)
        rows=[x for x in self.catalog if query in (x['name']+' '+effects_text(x)).casefold()]
        rows.sort(key=lambda item:not self._is_added(item['id']))
        for item in rows:self.tree.insert('',tk.END,iid=item['id'],values=(self._row_name(item),f'{len(item["passives"])} / {len(item["abilities"])}'),tags=('added',) if self._is_added(item['id']) else ())
        self.list_title.configure(text=f'效果来源 · {len(rows)} / {len(self.catalog)}')
        ids={x['id'] for x in rows}
        if self.selected in ids:self.tree.selection_set(self.selected);self.tree.see(self.selected)
        elif rows:self.selected=rows[0]['id'];self.tree.selection_set(self.selected)
        else:self.selected=None;self.preview_title.configure(text='没有匹配的仆从');self.preview_meta.configure(text='换一个名称或效果关键词试试。');self._preview_text('')
        if any(self._is_added(item['id']) for item in rows):self.tree.yview_moveto(0)
        self._buttons()

    def _select(self,event=None):
        selected=self.tree.selection()
        if not selected:return
        self.selected=selected[0]
        self.preview_view='source'
        self._render_preview();self._buttons()

    def _render_preview(self):
        current=self.game_state.get('current') or {}
        if self.preview_view=='combined':
            if not current or not self.catalog:
                self.preview_title.configure(text='预设组合已载入')
                self.preview_meta.configure(text=f'{len(self.stack_sources)} 个额外来源 · 等待进入角色')
                self._preview_text('进入角色后可查看完整效果，再点击“应用预设”或“应用叠加”。');return
            missing=self.stack_sources-{item['id'] for item in self.catalog}
            if missing:
                self.preview_title.configure(text='预设来源不可用')
                self.preview_meta.configure(text=f'当前目录中缺少 {len(missing)} 个来源，已禁止应用。')
                self._preview_text('请重新创建组合；原预设仍保留，不会自动删掉其中的来源。');return
            merged=merge_catalog(self.catalog,current['id'],sorted(self.stack_sources))
            self.preview_title.configure(text='叠加组合预览')
            self.preview_meta.configure(text=f'含当前原始效果 · {len(merged["passives"])} 项被动 · {len(merged["abilities"])} 项技能')
            text='来源：'+'、'.join(merged['names'])+f'\n已去除 {merged["duplicates"]} 条重复配置；以本次组合为准，不累加上次结果。\n\n'+effects_text(merged)
            self._preview_text(text);return
        if self.preview_view=='current':
            if not current:return
            self.preview_title.configure(text=f'当前实际效果 · {current["name"]}')
            self.preview_meta.configure(text=f'{len(current["passives"])} 项被动 · {len(current["abilities"])} 项技能 · 实时回读')
            self._preview_text(effects_text(current));return
        if not self.selected:return
        item=next(x for x in self.catalog if x['id']==self.selected)
        self.preview_title.configure(text=item['name'])
        ownership='已解锁' if item['unlocked'] else '未解锁，仅取用其原生效果'
        self.preview_meta.configure(text=f'{ownership} · {len(item["passives"])} 项被动 · {len(item["abilities"])} 项技能')
        self._preview_text(effects_text(item))

    def _preview_text(self,text):
        if text==self.preview_contents:return
        self.preview_contents=text
        self.preview.configure(state='normal');self.preview.delete('1.0',tk.END);self.preview.insert('1.0',text);self.preview.configure(state='disabled')

    def _row_name(self,item):
        return ('已加入 · ' if self._is_added(item['id']) else '')+item['name']

    def _is_added(self,item_id):
        return self.mode.get()=='多来源叠加' and item_id in self.stack_sources

    def _mark_sources(self):
        by_id={x['id']:x for x in self.catalog}
        ranks={iid:index for index,iid in enumerate(by_id)}
        order=sorted(self.tree.get_children(),key=lambda iid:(not self._is_added(iid),ranks[iid]))
        for index,iid in enumerate(order):
            self.tree.set(iid,'name',self._row_name(by_id[iid]))
            self.tree.item(iid,tags=('added',) if self._is_added(iid) else ())
            self.tree.move(iid,'',index)
        self.tree.yview_moveto(0)

    def _reset_draft(self,context):
        if context==self.draft_context:return
        initial_preset=self.draft_context is None and context is not None and self.preset_id is not None
        if initial_preset:
            self.draft_context=context
            self.stack_sources.discard(context[1]);self._mark_sources();return
        self.draft_context=context;self.stack_sources.clear()
        self.preset_id=None;self._refresh_presets()
        self._mark_sources()
        if context is None:
            self.preview_view='source';self._render_preview()
        self._scope()

    def _scope(self):
        text=f'含当前原始效果；已加入 {len(self.stack_sources)} 个来源。相同配置去重，点击应用才生效。' if self.mode.get()=='多来源叠加' else '整套替换被动与主动技能；外观、品质、容量保持当前仆从。'
        if self.mode.get()=='多来源叠加' and self.preset_error:text=self.preset_error.split('\n')[0]
        elif self.mode.get()=='多来源叠加' and self.preset_id:
            stored=set(self.presets.get(self.preset_id).sources)-{(self.game_state.get('current') or {}).get('id')}
            if stored!=self.stack_sources:text='组合有未保存修改；“保存”更新预设，“应用叠加”只应用当前组合。'
            else:text=f'预设已保存；已加入 {len(self.stack_sources)} 个来源，另含当前原始效果。应用才生效。'
        self.scope_note.configure(text=text,text_color='#9C362C' if self.preset_error and self.mode.get()=='多来源叠加' else MUTED)

    def _mode_changed(self,value):
        if value=='多来源叠加':self.stack_controls.grid();self.preset_bar.grid()
        else:self.stack_controls.grid_remove();self.preset_bar.grid_remove()
        self.preview_view='source';self._render_preview();self._scope();self._mark_sources();self._buttons()
        if self.game_state.get('ready') and not self.game_state.get('modified') and not self.operation_error:
            self.message.configure(text='添加来源并预览后，点击“应用叠加”生效。' if value=='多来源叠加' else '选择来源后，点击“替换当前效果”生效。',text_color=MUTED)

    def _toggle_source(self):
        target=(self.game_state.get('current') or {}).get('id')
        if not self.selected or self.selected==target:return
        if self.selected in self.stack_sources:self.stack_sources.remove(self.selected)
        else:self.stack_sources.add(self.selected)
        self._mark_sources();self._show_combination();self._scope();self._buttons()

    def _show_combination(self):
        self.preview_view='combined';self._render_preview()

    def _show_current(self):
        self.preview_view='current';self._render_preview()

    def _clear_sources(self):
        self.stack_sources.clear();self._mark_sources();self._show_combination();self._scope();self._buttons()

    def _refresh_presets(self):
        items=self.presets.all() if self.presets else []
        self.preset_menu.configure(values=[item.name for item in items] or ['暂无预设'])
        self.preset_menu.set(self.presets.get(self.preset_id).name if self.preset_id else '选择预设' if items else '暂无预设')

    def _preset_failure(self,exc):
        self.preset_error=str(exc);self._scope();self._buttons()
        messagebox.showerror('预设未保存',str(exc),parent=self)

    def _new_preset(self):
        if not self.presets or not self.stack_sources:return
        sources=sorted(self.stack_sources)
        name=simpledialog.askstring('新建预设','为当前叠加组合命名（最多 32 字）：',parent=self)
        if name is None:return
        try:
            preset=self.presets.save(name,sources)
            self.preset_id=preset.id;self.preset_error=None
            self._refresh_presets();self._scope();self._buttons()
        except PresetError as exc:self._preset_failure(exc)

    def _save_preset(self):
        if not self.presets or not self.preset_id:return
        try:
            preset=self.presets.get(self.preset_id)
            self.presets.save(preset.name,sorted(self.stack_sources),preset.id)
            self.preset_error=None;self._scope();self._buttons()
        except PresetError as exc:self._preset_failure(exc)

    def _rename_preset(self):
        if not self.presets or not self.preset_id:return
        preset=self.presets.get(self.preset_id)
        name=simpledialog.askstring('重命名预设','输入新的预设名称（最多 32 字）：',initialvalue=preset.name,parent=self)
        if name is None:return
        try:
            self.presets.rename(preset.id,name);self.preset_error=None
            self._refresh_presets();self._scope();self._buttons()
        except PresetError as exc:self._preset_failure(exc)

    def _select_preset(self,name):
        if not self.presets:return
        preset=next((item for item in self.presets.all() if item.name==name),None)
        if preset is None:return
        self.preset_id=preset.id;self.preset_error=None
        self.preset_menu.set(preset.name)
        target=(self.game_state.get('current') or {}).get('id')
        self.stack_sources=set(preset.sources)-{target}
        self.selected=next((item['id'] for item in self.catalog if item['id'] in self.stack_sources),self.selected)
        self.search_var.set('');self._mark_sources();self._scope();self._buttons()
        self.after_idle(self._show_combination)

    def _apply_preset(self):
        if not self.presets or not self.preset_id or not self.game_state.get('ready'):return
        preset=self.presets.get(self.preset_id)
        # Apply the saved preset, independently of unsaved edits to the draft.
        self._select_preset(preset.name)
        self._apply()

    def _buttons(self):
        ready=bool(self.game_state.get('connected') and self.game_state.get('ready') and not self.busy and not self.closing)
        current=self.game_state.get('current') or {}
        modified=self.game_state.get('modified') or {}
        stacking=self.mode.get()=='多来源叠加'
        known={item['id'] for item in self.catalog}
        available=not (self.stack_sources-known)
        if stacking:
            duplicate=modified.get('mode')=='stack' and set(modified['sources'])=={current.get('id'),*self.stack_sources}
            can_apply=ready and bool(self.stack_sources) and available and not duplicate
        else:
            duplicate=modified.get('mode')=='replace' and modified.get('sources')==[self.selected]
            can_apply=ready and self.selected is not None and self.selected!=current.get('id') and not duplicate
        self.apply_button.configure(text='应用叠加' if stacking else '替换当前效果',state='normal' if can_apply else 'disabled')
        can_add=ready and self.selected is not None and self.selected!=current.get('id')
        self.add_button.configure(text='从组合移除' if self.selected in self.stack_sources else '加入叠加',state='normal' if can_add else 'disabled')
        self.clear_button.configure(state='normal' if self.stack_sources and not self.busy else 'disabled')
        self.combo_button.configure(state='normal' if ready else 'disabled')
        self.current_button.configure(state='normal' if ready else 'disabled')
        self.mode_switch.configure(state='disabled' if self.busy or self.closing else 'normal')
        added_selected=self._is_added(self.selected)
        self.tree_style.map('Minions.Treeview',background=[('selected',ADDED_SELECTED if added_selected else ACCENT)],foreground=[('selected',TEXT if added_selected else 'white')])
        editable=not self.busy and not self.closing and self.presets is not None
        self.preset_menu.configure(state='readonly' if editable and self.presets.all() else 'disabled')
        self.new_preset_button.configure(state='normal' if editable and self.stack_sources and available else 'disabled')
        self.rename_preset_button.configure(state='normal' if editable and self.preset_id else 'disabled')
        saved=set(self.presets.get(self.preset_id).sources)-{current.get('id')} if self.presets and self.preset_id else set()
        self.save_preset_button.configure(state='normal' if editable and self.preset_id and self.stack_sources and available and saved!=self.stack_sources else 'disabled')
        already_saved=modified.get('mode')=='stack' and set(modified['sources'])=={current.get('id'),*saved}
        self.apply_preset_button.configure(state='normal' if ready and saved and not (saved-known) and not already_saved else 'disabled')
        xp=self.game_state.get('experiencePotion') or {}
        can_restore=not self.busy and not self.closing and (self.game_state.get('modified') or xp.get('modified') or self.game_state.get('can_restore'))
        self.restore_button.configure(state='normal' if can_restore else 'disabled')
        try:
            target=parse_bonus(self.xp_input.get())
            valid=not (xp.get('modified') and abs(target-xp.get('base',0))<1e-7)
        except ValueError:valid=False
        xp_ready=self.game_state.get('connected') and xp.get('ready') and xp.get('active') and not self.busy and not self.closing
        self.xp_apply_button.configure(state='normal' if xp_ready and valid else 'disabled')
        xp_restore=(xp.get('modified') or self.game_state.get('xp_can_restore')) and not self.busy and not self.closing
        self.xp_restore_button.configure(state='normal' if xp_restore else 'disabled')
        self.xp_entry.configure(state='disabled' if self.closing else 'normal')

    def _xp_input_changed(self):
        try:
            number=parse_bonus(self.xp_input.get())
            self.xp_hint.configure(text=f'增加 {number*100:g}% · 仅改加成，保留剩余时间',text_color=MUTED)
        except ValueError:
            self.xp_hint.configure(text='请输入 0 至 100 的数字',text_color='#9C362C')
        self._buttons()

    def _render_xp(self):
        xp=self.game_state.get('experiencePotion') or {}
        if not self.game_state.get('connected') or not xp.get('ready') or not xp.get('active') or xp.get('identity')!=self.xp_error_identity:
            self.xp_error=None
            self.xp_error_identity=None
        if self.xp_error:
            self.xp_status.configure(text=self.xp_error,text_color='#9C362C');return
        if not self.game_state.get('connected') or not xp.get('ready'):
            self.xp_status.configure(text=xp.get('reason','等待连接游戏并进入角色。'),text_color=MUTED);return
        if not xp.get('active'):
            self.xp_status.configure(text='药水尚未生效，请先在游戏中使用经验药水。',text_color=MUTED);return
        state='已应用并回读' if xp.get('modified') else '未修改'
        self.xp_status.configure(text=f'当前药水 +{xp["base"]*100:g}%　·　角色总经验加成 +{xp["totalBonus"]*100:g}%　·　{state}',text_color=ACCENT if xp.get('modified') else TEXT)

    def _apply_xp(self):
        xp=self.game_state.get('experiencePotion') or {}
        if not xp.get('ready') or not xp.get('active'):return
        try:target=parse_bonus(self.xp_input.get())
        except ValueError:self._xp_input_changed();return
        self.xp_error=None
        self.xp_status.configure(text='正在应用药水加成并核对属性…',text_color=MUTED)
        self._submit('xp_apply',lambda:self.backend.apply_xp(target,xp['identity']))

    def _restore_xp(self):
        self.xp_error=None
        self.xp_status.configure(text='正在恢复原始药水加成…',text_color=MUTED)
        self._submit('xp_restore',self.backend.restore_xp)

    def _apply(self):
        if not self.game_state.get('ready'):return
        self.operation_error=None
        target=self.game_state['current']['id'];identity=self.game_state['identity']
        if self.mode.get()=='多来源叠加':
            sources=sorted(self.stack_sources)
            if not sources:return
            if set(sources)-{item['id'] for item in self.catalog}:return
            self.message.configure(text='正在叠加并校验效果…',text_color=MUTED)
            self._submit('stack',lambda:self.backend.stack(sources,target,identity));return
        source=self.selected
        if not source:return
        self.message.configure(text='正在替换并校验效果…',text_color=MUTED)
        self._submit('apply',lambda:self.backend.apply(source,target,identity))

    def _restore(self):
        self.operation_error=None
        self.xp_error=None
        self.message.configure(text='正在恢复原效果…',text_color=MUTED);self._submit('restore',self.backend.restore)

    def request_close(self):
        if self.closing:return
        self.closing=True;self.message.configure(text='正在恢复并关闭…',text_color=MUTED)
        if not self.busy:self._submit('close',self.backend.close)

    def _smoke_capture(self):
        from research.capture_window import capture_client
        self.update_idletasks()
        path=Path(self.smoke_output);path.parent.mkdir(parents=True,exist_ok=True)
        capture_client(self.winfo_id(),path)
        (path.with_suffix('.json')).write_text(json.dumps({'current':self.game_state.get('current'),'catalog_count':len(self.catalog),'search':self.search_var.get(),'results':list(self.tree.get_children()),'selected':self.selected,'window':[self.winfo_width(),self.winfo_height()],
            'mode':self.mode.get(),'preset':self.preset_menu.get(),'stack_sources':sorted(self.stack_sources),
            'experiencePotion':self.game_state.get('experiencePotion'),'xp_input':self.xp_input.get(),'xp_status':self.xp_status.cget('text'),
            'saved_presets':[item.name for item in self.presets.all()] if self.presets else [],
            'added_rows':[iid for iid in self.tree.get_children() if 'added' in self.tree.item(iid,'tags')]},ensure_ascii=False,indent=2),encoding='utf-8')
        self.after(100,self.request_close)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--smoke-output');parser.add_argument('--check-output');args=parser.parse_args()
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.restype=ctypes.c_void_p
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    handle=kernel.CreateMutexW(None,0,'Local\\DeskrawlNativeEffectsTool')
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:
        ctypes.windll.user32.MessageBoxW(None,'工具已在运行，请使用已打开的窗口。','仆从效果工具',0x40);return
    try:
        if args.check_output:
            backend=Backend()
            try:
                state=backend.watch()
                Path(args.check_output).write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
            finally:backend.close()
            return
        ctk.set_appearance_mode('light')
        app=App(args.smoke_output);app.mainloop()
    finally:
        kernel.CloseHandle.argtypes=[ctypes.c_void_p];kernel.CloseHandle(handle)


