"""《无休仙途》外置修改器的中文桌面界面。"""
from __future__ import annotations

import difflib
import queue
import re
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import ttk

import customtkinter as ctk

from .backend import Trainer
from .catalog import GROUPS, MAX_AMOUNT
from .affix_values import parse_values,with_values


from .ui_theme import FONT, C, Tabs, choice, style_tables, table

GROUP_KEY = {'货币':'currency','材料':'materials','图纸':'drawings','丹药':'pills',
             '功法':'gongs','其他':'others','装备':'equipment'}
KIND_NAME = {'basic':'基础属性','main':'随机属性','addition':'附加属性','skill':'技能效果'}
RANK_NAME = ['普通','精良','稀有','史诗','传说','神话']


def bundled_root():
    return Path(__file__).resolve().parent


def output_root():
    return Path(__import__("os").environ["TRAVELER_HOME"])/"资料"/"无休仙途"


def formatted(value):
    try:
        return f'{int(value):,}'
    except (TypeError, ValueError):
        return str(value)


def search_match(query, entry):
    q = query.strip().lower()
    if not q:
        return True
    name = f"{entry.get('name','')} {entry.get('alias','')} {entry.get('id','')} {entry.get('description','')}".lower()
    return q in name or difflib.SequenceMatcher(None, q, name[:max(len(q)*2, 12)]).ratio() >= 0.55


class Worker:
    def __init__(self, trainer):
        self.trainer = trainer
        self.commands = queue.Queue()
        self.results = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name='游戏连接').start()

    def submit(self, tag, method, *args):
        self.commands.put((tag, method, args))

    def _run(self):
        while True:
            tag, method, args = self.commands.get()
            try:
                value = getattr(self.trainer, method)(*args)
                self.results.put((tag, value, None))
            except Exception as exc:
                if '请返回游戏界面后重试' not in str(exc):
                    log=self.trainer.output_root/'logs'/'错误.log'
                    log.parent.mkdir(parents=True,exist_ok=True)
                    with log.open('a',encoding='utf-8') as out:
                        out.write(f'\n[{tag}]\n{traceback.format_exc()}')
                self.results.put((tag, None, str(exc)))


def error_text(raw):
    first=raw.splitlines()[0].removeprefix('Error: ').strip()
    return first if re.search(r'[\u4e00-\u9fff]',first) else '游戏连接组件异常，详情见项目日志'


class App(ctk.CTkFrame):
    def __init__(self, master):
        ctk.set_appearance_mode("light")

        super().__init__(master, corner_radius=0)
        self.configure(fg_color=C['bg'])
        self.trainer = Trainer(bundled_root(), output_root())
        self.worker = Worker(self.trainer)
        self.snapshot = {'loaded':False}
        self.polling = False
        self.closing = False
        self.speed_pending = False
        self.speed_reason = ''
        self.currency_widgets = {}
        self.locked = set()
        self.item_trees = {}
        self.selected_item = None
        self.selected_char = None
        self.selected_equip = None
        self.selected_affix = None
        self.refresh_detail = False
        self.preview_serial = 0
        self.preview_tag = None
        self.value_rows_tag = None
        self.affix_value_model = None
        self.talent_selected_char = None
        self.page_feedback = {}
        self._native_scale = None
        style_tables(self)
        self._build()
        self.after(100, self._drain)
        self.after(150, self._poll)

    def label(self, parent, text, size=14, color=None, bold=False, **kw):
        return ctk.CTkLabel(parent, text=text, font=(FONT,size,'bold' if bold else 'normal'),
                            text_color=color or C['text'], **kw)

    def button(self, parent, text, command, width=120, secondary=False):
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=38,
                             corner_radius=6, fg_color=C['line'] if secondary else C['accent'],
                             hover_color=C['selected'] if secondary else C['hover'],
                             text_color=C['text'] if secondary else C['dark'], font=(FONT,14,'bold'))

    def entry(self, parent, placeholder='', width=170):
        return ctk.CTkEntry(parent, placeholder_text=placeholder, width=width, height=38,
                            corner_radius=6, border_width=1, fg_color=C['panel'], border_color=C['line'],
                            text_color=C['text'], placeholder_text_color=C['muted'], font=(FONT,14))

    def _build(self):
        head = ctk.CTkFrame(self, fg_color=C['panel'], corner_radius=0)
        head.pack(fill='x')
        self.label(head, '无休仙途', 20, bold=True).pack(side='left',padx=(24,12),pady=16)
        self.label(head, '外置修改器', 12, C['muted']).pack(side='left')
        self.status = self.label(head, '正在寻找游戏…', 12, C['warn'])
        self.status.pack(side='right', padx=24)
        self.tabs = Tabs(self,command=self._page_changed)
        self.tabs.pack(fill='both', expand=True, padx=20, pady=(8,0))
        for name in ('基础功能','添加物品','装备词缀','角色天赋'):
            self.tabs.add(name)
        self._currency_tab(self.tabs.tab('基础功能'))
        self._items_tab(self.tabs.tab('添加物品'))
        self._equipment_tab(self.tabs.tab('装备词缀'))
        self._talents_tab(self.tabs.tab('角色天赋'))
        foot=ctk.CTkFrame(self,fg_color=C['panel'],corner_radius=0)
        foot.pack(fill='x',pady=(10,0))
        self.feedback = self.label(foot, '启动游戏并进入存档后，自动读取当前数据。', 12, C['muted'],anchor='w')
        self.feedback.pack(fill='x',padx=24,pady=8)
        self.after(1000,self._sync_native_scale)

    def _sync_native_scale(self):
        scale=ctk.ScalingTracker.get_widget_scaling(self)
        if scale != self._native_scale:
            self._native_scale=scale
            style_tables(self)
            for tree in [*self.item_trees.values(),self.affix_tree]:
                for col,width in tree.logical_columns.items():
                    tree.column(col,width=round(width*scale),minwidth=round(width*scale))
        self.after(1000,self._sync_native_scale)

    def _page_changed(self):
        text,color=self.page_feedback.get(self.tabs.get(),('修改前自动备份存档；提交后读取游戏中的实际结果。',C['muted']))
        self.feedback.configure(text=text,text_color=color)

    def _notice(self,text,color=None,page=None):
        page=page or self.tabs.get()
        self.page_feedback[page]=(text,color or C['muted'])
        if self.tabs.get()==page:
            self.feedback.configure(text=text,text_color=color or C['muted'])

    def _section(self,parent,heading,note):
        box=ctk.CTkFrame(parent,fg_color='transparent')
        box.pack(fill='x',pady=(8,14))
        self.label(box,heading,18,bold=True).pack(side='left',padx=(0,18))
        self.label(box,note,12,C['muted'],justify='left').pack(side='left')

    def _currency_tab(self,parent):
        self._section(parent,'货币与资源','输入目标数量或增加量；开启锁定后，在当前存档中持续保持目标数量。')
        grid=ctk.CTkFrame(parent,fg_color=C['panel'],corner_radius=6)
        grid.pack(fill='x')
        weights=[0,1,1,0,0,0,0]
        for i,w in enumerate(weights):grid.grid_columnconfigure(i,weight=w)
        for i,title in enumerate(('资源','当前数量','目标数量 / 增加量','方式','持续锁定','操作','')):
            self.label(grid,title,12,C['muted']).grid(row=0,column=i,sticky='w',padx=12,pady=(12,4))
        entries=[x for x in self.trainer.catalog.items.values() if x['group']=='货币']
        for n,entry in enumerate(entries,1):
            self.label(grid,entry['name'],14,bold=True).grid(row=n,column=0,padx=12,pady=10,sticky='w')
            current=self.label(grid,'未读取',14,C['accent'],anchor='w')
            current.grid(row=n,column=1,padx=12,sticky='ew')
            inp=self.entry(grid,'输入数量',210)
            inp.grid(row=n,column=2,padx=12,sticky='ew')
            mode=choice(grid,['设置为','增加'],width=96);mode.set('设置为')
            mode.grid(row=n,column=3,padx=8)
            lock=ctk.CTkCheckBox(grid,text='锁定',width=64,checkbox_width=20,checkbox_height=20,
                                 border_width=1,fg_color=C['accent'],checkmark_color=C['dark'],
                                 text_color=C['text'],font=(FONT,13))
            lock.grid(row=n,column=4,padx=12)
            self.button(grid,'应用',lambda e=entry,i=inp,m=mode,l=lock:self._currency_apply(e,i,m,l),64).grid(row=n,column=5,padx=8)
            self.button(grid,'解锁',lambda id=entry['id']:self._unlock_currency(id),64,True).grid(row=n,column=6,padx=(0,12))
            self.currency_widgets[entry['id']]=(current,inp,lock)
        self.label(parent,f'游戏存储上限  {MAX_AMOUNT:,}   ·   适用于上述六种货币',12,C['muted']).pack(anchor='w',pady=12)
        speed=ctk.CTkFrame(parent,fg_color=C['panel'],corner_radius=6)
        speed.pack(fill='x',pady=(2,0));speed.grid_columnconfigure(1,weight=1)
        self.label(speed,'全局游戏加速',15,bold=True).grid(row=0,column=0,padx=(12,20),pady=(12,0),sticky='w')
        self.speed_status=self.label(speed,'等待进入存档',12,C['muted'],anchor='w')
        self.speed_status.grid(row=0,column=1,padx=(0,16),pady=(12,0),sticky='ew')
        self.label(speed,'倍率',12,C['muted']).grid(row=0,column=2,pady=(12,0),padx=(0,8))
        self.speed_input=choice(speed,['1','2','3','5','10'],width=108,editable=True);self.speed_input.set('2')
        self.speed_input.bind('<Return>',lambda _:self._apply_speed())
        self.speed_input.grid(row=0,column=3,padx=(0,12),pady=(12,0))
        self.speed_apply=self.button(speed,'应用加速',self._apply_speed,94)
        self.speed_apply.grid(row=0,column=4,padx=(0,10),pady=(12,0))
        self.speed_restore=self.button(speed,'恢复原速',lambda:self._apply_speed(1),94,True)
        self.speed_restore.grid(row=0,column=5,padx=(0,12),pady=(12,0))
        self.speed_note=self.label(speed,'日历、宗门生产、炼制与战斗一同加速；范围 1～10 倍，建议 2～5 倍。',12,C['muted'],anchor='w')
        self.speed_note.grid(row=1,column=0,columnspan=6,padx=12,pady=(4,10),sticky='ew')
        self.speed_apply.configure(state='disabled');self.speed_restore.configure(state='disabled')

    def _apply_speed(self, value=None):
        if self.speed_pending or self.closing:return
        self.speed_pending=True
        self.speed_apply.configure(state='disabled');self.speed_restore.configure(state='disabled')
        self._send('游戏加速','set_game_speed',self.speed_input.get() if value is None else value)

    def _show_speed(self, value=None):
        value=value or self.snapshot.get('speed',{})
        loaded=self.snapshot.get('loaded',False)
        state='normal' if loaded and not self.speed_pending and not self.closing else 'disabled'
        self.speed_apply.configure(state=state);self.speed_restore.configure(state=state)
        if not loaded:
            text='等待进入存档';color=C['muted']
        elif 'actual' not in value:
            text='正在读取倍率…';color=C['muted']
        elif value['actual']<=0:
            text='游戏已暂停';color=C['warn']
        else:
            text=f"当前 {value['actual']:g} 倍"+(' · 已加速' if value.get('active') else ' · 原速')
            color=C['accent'] if value.get('active') else C['muted']
        self.speed_status.configure(text=text,text_color=color)
        if value.get('reason') and value['reason']!=self.speed_reason:
            self._notice(value['reason'],C['muted'],'基础功能')
        self.speed_reason=value.get('reason','')

    def _unlock_currency(self,item_id):
        self.currency_widgets[item_id][2].deselect()
        self._send('解锁','unlock',item_id)

    def _items_tab(self,parent):
        self._section(parent,'添加物品','按分类查找游戏物品，支持名称、描述和编号模糊搜索。')
        body=ctk.CTkFrame(parent,fg_color='transparent');body.pack(fill='both',expand=True)
        body.grid_columnconfigure(0,weight=1);body.grid_rowconfigure(0,weight=1)
        left=ctk.CTkFrame(body,fg_color='transparent');left.grid(row=0,column=0,sticky='nsew',padx=(0,16))
        self.item_search=self.entry(left,'搜索当前分类的物品',320)
        self.item_search.pack(fill='x',pady=(0,4))
        self.item_search.bind('<KeyRelease>',lambda _e:self._filter_items())
        self.item_tabs=Tabs(left,command=self._item_group_changed)
        self.item_tabs.pack(fill='both',expand=True)
        for group in GROUPS:
            tab=self.item_tabs.add(group)
            tree=table(tab,('编号','名称','当前拥有'),(64,220,120),'名称')
            tree.bind('<<TreeviewSelect>>',lambda e,g=group:self._select_item(g))
            self.item_trees[group]=tree
        right=ctk.CTkFrame(body,fg_color=C['panel'],corner_radius=6,width=320)
        right.grid(row=0,column=1,sticky='nsew');right.grid_propagate(False)
        right.grid_columnconfigure(0,weight=1);right.grid_rowconfigure(8,weight=1)
        self.item_info=self.label(right,'选择物品',17,bold=True,wraplength=282,justify='left',anchor='w')
        self.item_info.grid(row=0,column=0,padx=18,pady=(18,2),sticky='ew')
        self.item_meta=self.label(right,'从左侧目录选择',12,C['muted'],anchor='w')
        self.item_meta.grid(row=1,column=0,padx=18,sticky='ew')
        self.item_description=self.label(right,'物品效果会显示在这里。',13,C['muted'],wraplength=282,justify='left',anchor='nw')
        self.item_description.grid(row=2,column=0,padx=18,pady=(16,18),sticky='ew')
        self.item_gear_form=ctk.CTkFrame(right,fg_color='transparent')
        self.item_gear_form.grid(row=3,column=0,padx=18,pady=(0,12),sticky='ew')
        self.item_gear_form.grid_columnconfigure((0,1),weight=1)
        self.label(self.item_gear_form,'品质',12,C['muted']).grid(row=0,column=0,sticky='w')
        self.label(self.item_gear_form,'阶数',12,C['muted']).grid(row=0,column=1,sticky='w',padx=(10,0))
        self.item_rank=choice(self.item_gear_form,RANK_NAME,width=120);self.item_rank.set('精良')
        self.item_level=choice(self.item_gear_form,[str(i) for i in range(1,11)],width=110);self.item_level.set('1')
        self.item_rank.grid(row=1,column=0,sticky='ew',pady=(4,0))
        self.item_level.grid(row=1,column=1,sticky='ew',padx=(10,0),pady=(4,0))
        self.item_gear_form.grid_remove()
        self.label(right,'本次添加数量',12,C['muted']).grid(row=4,column=0,padx=18,sticky='w')
        self.item_qty=self.entry(right,'输入添加数量');self.item_qty.insert(0,'1')
        self.item_qty.grid(row=5,column=0,padx=18,pady=(4,12),sticky='ew')
        self.button(right,'添加到当前存档',self._add_item).grid(row=6,column=0,padx=18,sticky='ew')
        self.item_limit=self.label(right,'提交后自动核对新增数量。',12,C['muted'])
        self.item_limit.grid(row=7,column=0,padx=18,pady=12,sticky='w')
        self._filter_items()

    def _equipment_tab(self,parent):
        self._section(parent,'装备词缀','从穿戴装备中选择一个词条，在右侧查看来源、效果和合法数值。')
        selector=ctk.CTkFrame(parent,fg_color='transparent');selector.pack(fill='x',pady=(0,16))
        selector.grid_columnconfigure(1,weight=1)
        self.label(selector,'上阵角色',12,C['muted']).grid(row=0,column=0,sticky='w')
        self.label(selector,'穿戴装备',12,C['muted']).grid(row=0,column=1,sticky='w',padx=(16,0))
        self.equip_char=choice(selector,command=lambda _:self._equip_char_changed(),width=256)
        self.equip_char.grid(row=1,column=0,sticky='ew',pady=(4,0))
        self.equip_choice=choice(selector,command=lambda _:self._equip_changed(),width=380)
        self.equip_choice.grid(row=1,column=1,sticky='ew',padx=(16,0),pady=(4,0))
        body=ctk.CTkFrame(parent,fg_color='transparent');body.pack(fill='both',expand=True)
        body.grid_columnconfigure(0,weight=1);body.grid_rowconfigure(0,weight=1)
        left=ctk.CTkFrame(body,fg_color='transparent');left.grid(row=0,column=0,sticky='nsew',padx=(0,16))
        self.affix_kind=ctk.CTkSegmentedButton(left,values=list(KIND_NAME.values()),height=36,
                     command=lambda _:self._show_affixes(),fg_color=C['panel'],border_width=2,
                     selected_color=C['selected'],selected_hover_color='#E3DFF7',
                     unselected_color=C['panel'],unselected_hover_color=C['card'],text_color=C['text'],font=(FONT,14))
        self.affix_kind.pack(fill='x',pady=(0,10));self.affix_kind.set('基础属性')
        self.affix_tree=table(left,('位置','词缀','实际值'),(48,210,145),'词缀')
        self.affix_tree.bind('<<TreeviewSelect>>',lambda _:self._select_affix())
        self.equip_summary=self.label(left,'尚未选择装备',12,C['muted'],anchor='w')
        self.equip_summary.pack(fill='x',pady=(8,0))
        form=ctk.CTkFrame(body,fg_color=C['panel'],corner_radius=6,width=372)
        form.grid(row=0,column=1,sticky='nsew');form.grid_propagate(False)
        form.grid_columnconfigure(0,weight=1);form.grid_rowconfigure(5,weight=1)
        self.affix_current=self.label(form,'选择词条',17,bold=True,anchor='w',wraplength=316,justify='left')
        self.affix_current.grid(row=0,column=0,sticky='ew',padx=16,pady=(14,0))
        self.affix_source=self.label(form,'右侧只列出该槽位可用的词缀。',12,C['muted'],wraplength=316,justify='left',anchor='w')
        self.affix_source.grid(row=1,column=0,padx=16,pady=(0,8),sticky='ew')
        self.affix_source_choice=choice(form,command=lambda _:self._source_changed())
        self.affix_source_choice.grid(row=1,column=0,padx=16,pady=(4,8),sticky='ew')
        self.affix_source_choice.grid_remove()
        self.skill_source_choices=[]
        search_row=ctk.CTkFrame(form,fg_color='transparent')
        search_row.grid(row=2,column=0,padx=16,pady=(0,8),sticky='ew')
        self.label(search_row,'搜索',12,C['muted']).pack(side='left',padx=(0,10))
        self.affix_search=self.entry(search_row,'名称 / 编号 / 效果')
        self.affix_search.pack(side='left',fill='x',expand=True)
        self.affix_search.bind('<KeyRelease>',lambda _:self._filter_affix_combo())
        self.affix_combo=choice(form,command=lambda _:self._affix_effect())
        self.affix_combo.grid(row=3,column=0,padx=16,sticky='ew')
        self.affix_count=self.label(form,'尚未选择词条',12,C['muted'],anchor='w')
        self.affix_count.grid(row=4,column=0,padx=16,pady=(2,4),sticky='ew')
        self.affix_effect=ctk.CTkTextbox(form,font=(FONT,13),text_color=C['text'],fg_color=C['panel'],
                                       wrap='word',height=72,corner_radius=0,border_width=0,
                                       scrollbar_button_color=C['line'])
        self.affix_effect.grid(row=5,column=0,padx=12,pady=(0,8),sticky='nsew')
        self._set_affix_text('选择词条后显示游戏配置中的效果。')
        self.label(form,'目标实际值',12,C['muted'],height=20).grid(row=6,column=0,padx=16,sticky='w')
        self.affix_value=self.entry(form,'输入上方合法范围内的数值')
        self.affix_value.grid(row=7,column=0,padx=16,pady=(4,4),sticky='ew')
        self.affix_value.bind('<KeyRelease>',lambda _:self._preview_affix_values())
        self.affix_hint=self.label(form,'数值范围由游戏规则决定。',12,C['muted'],wraplength=338,justify='left',anchor='w',height=20)
        self.affix_hint.grid(row=8,column=0,padx=16,pady=(0,10),sticky='ew')
        self.affix_apply=self.button(form,'应用词缀并读回',self._apply_affix)
        self.affix_apply.grid(row=9,column=0,padx=16,pady=(0,16),sticky='ew')

    def _set_affix_text(self,text):
        self.affix_effect.configure(state='normal')
        self.affix_effect.delete('1.0','end')
        self.affix_effect.insert('1.0',text)
        self.affix_effect.configure(state='disabled')

    def _talents_tab(self,parent):
        self._section(parent,'角色天赋','每名角色最多 3 个天赋，不可重复；候选受角色品阶限制，按品质从高到低排列。')
        bar=ctk.CTkFrame(parent,fg_color='transparent');bar.pack(fill='x',pady=(0,16))
        self.talent_char=choice(bar,command=lambda _:self._talent_char_changed(),width=256)
        self.talent_char.pack(side='left')
        self.rank_label=self.label(bar,'尚未读取角色',12,C['muted']);self.rank_label.pack(side='left',padx=16)
        self.talent_search=self.entry(bar,'搜索名称 / 品质，如：传说',290);self.talent_search.pack(side='right')
        self.label(bar,'搜索天赋',12,C['muted']).pack(side='right',padx=(0,10))
        self.talent_search.bind('<KeyRelease>',lambda _:self._filter_talent_combos())
        self.talent_combos=[];self.talent_effects=[]
        self.talent_card=ctk.CTkFrame(parent,fg_color=C['panel'],corner_radius=6)
        self.talent_card.pack(fill='x')
        self.talent_card.grid_columnconfigure(1,weight=1)
        self.talent_apply=self.button(parent,'应用天赋并读回',self._apply_talents,180)
        self.talent_apply.pack(anchor='e',pady=(12,0))
        self._build_talent_rows(0)

    def _build_talent_rows(self,count):
        card=self.talent_card
        for widget in card.winfo_children():widget.destroy()
        self.talent_combos=[];self.talent_effects=[]
        self.talent_apply.configure(state='normal' if count else 'disabled')
        self.talent_search.configure(state='normal' if count else 'disabled')
        if not count:
            self.label(card,'当前没有可编辑的天赋槽位',13,C['muted']).grid(row=0,column=1,padx=18,pady=20,sticky='w')
        for i in range(count):
            self.label(card,f'天赋 {i+1}',14,bold=True).grid(row=i*2,column=0,padx=18,pady=(18,6),sticky='nw')
            combo=choice(card,command=lambda _:self._talent_effect(),width=360)
            combo.set('空');combo.grid(row=i*2,column=1,padx=(0,18),pady=(16,4),sticky='ew')
            effect=self.label(card,'空槽位',13,C['muted'],wraplength=820,justify='left',anchor='w')
            effect.grid(row=i*2+1,column=1,padx=(0,18),pady=(0,10),sticky='ew')
            effect.bind('<Configure>',lambda e,w=effect:w.configure(wraplength=max(300,e.width/ctk.ScalingTracker.get_widget_scaling(w)-8)))
            self.talent_combos.append(combo);self.talent_effects.append(effect)

    def _send(self,tag,method,*args):
        self._notice('正在向游戏提交并读回…',C['warn'])
        self.worker.submit(tag,method,*args)

    def _poll(self):
        if self.closing:return
        if not self.polling:
            self.polling=True
            self.worker.submit('快照','snapshot')
        self.after(2300,self._poll)

    def _drain(self):
        while True:
            try: tag,value,error=self.worker.results.get_nowait()
            except queue.Empty: break
            if tag=='关闭':
                self.destroy();return
            if tag=='游戏加速':
                self.speed_pending=False
                if error:
                    self._notice(f'游戏加速失败：{error_text(error)}',C['error'],'基础功能')
                    self._show_speed()
                else:
                    self.snapshot['speed']=value;self._show_speed(value)
                    text=f"已应用 {value['actual']:g} 倍全局加速。" if value['active'] else '已恢复游戏原速。'
                    self._notice(text,C['accent'],'基础功能')
            elif tag.startswith('词缀预览:'):
                if tag==self.preview_tag:
                    if error:
                        self.affix_value_model=None
                        self.affix_apply.configure(state='disabled')
                        self._set_affix_text(f'数值读取失败：{error_text(error)}')
                    else:
                        self.affix_value_model=value
                        self.affix_value.configure(state='normal')
                        self.affix_value.delete(0,'end');self.affix_value.insert(0,value['input'] or '固定效果')
                        self.affix_value.configure(state='normal' if value['editable'] else 'disabled')
                        hint='固定数值，无需填写。'
                        if value['editable']:
                            hint=('按参数顺序填写，用逗号分隔；% 填百分数。' if len(value['fields'])>1 else
                                  '按百分数填写，例如 95 表示 95%。' if value['fields'][0]['unit']=='%' else
                                  '直接填写上方范围内的实际数值。')
                        self.affix_hint.configure(text=hint)
                        self._preview_affix_values()
            elif tag.startswith('词缀列表:'):
                if tag==self.value_rows_tag:
                    for i,node in enumerate(self.affix_tree.get_children()):
                        values=list(self.affix_tree.item(node,'values'))
                        values[-1]='读取失败' if error else value[i]['summary']
                        self.affix_tree.item(node,values=values)
            elif tag=='快照':
                self.polling=False
                if error:
                    detail=error_text(error)
                    self.speed_status.configure(text='连接中断，等待重新读取',text_color=C['warn'])
                    self.speed_apply.configure(state='disabled');self.speed_restore.configure(state='disabled')
                    if '请返回游戏界面后重试' in detail:
                        self.status.configure(text='游戏加载中…',text_color=C['warn'])
                        self.feedback.configure(text='正在等待游戏进入主界面。',text_color=C['muted'])
                    else:
                        self.status.configure(text='连接失败',text_color=C['error'])
                        self.feedback.configure(text=f'读取失败：{detail}',text_color=C['error'])
                else: self._receive(value)
            elif error:
                detail=error_text(error)
                self._notice(f'{tag}失败：{detail}',C['error'],self._operation_page(tag))
            else:
                self._notice(f'{tag}成功；已向游戏读回当前结果。',C['accent'],self._operation_page(tag))
                self.refresh_detail = tag in ('装备词缀修改','角色天赋修改','物品添加')
                self.worker.submit('快照','snapshot')
        self.after(100,self._drain)

    @staticmethod
    def _operation_page(tag):
        return {'货币修改':'基础功能','解锁':'基础功能','物品添加':'添加物品',
                '装备词缀修改':'装备词缀','角色天赋修改':'角色天赋'}.get(tag,'基础功能')

    def _receive(self,value):
        old=self.snapshot
        self.snapshot=value
        self._show_speed()
        if not value.get('loaded'):
            if old.get('loaded'):
                for label,_,lock in self.currency_widgets.values():
                    label.configure(text='未读取')
                    lock.deselect()
                self.locked.clear()
                self._filter_items()
                self._team_choices()
            waiting_game = value.get('status') == '等待游戏启动'
            self.status.configure(text=value.get('status','游戏已启动 · 等待进入存档'),text_color=C['warn'])
            self.feedback.configure(text=('启动游戏后会自动连接。' if waiting_game else
                                          '游戏已启动，进入存档后会自动读取当前数据。'),text_color=C['muted'])
            return
        self.status.configure(text=f"已连接 · 存档 {value['slot']+1} · 角色 {len(value['characters'])} 人",text_color=C['accent'])
        if not old.get('loaded'):
            self.feedback.configure(text='已读取当前存档，可开始修改。',text_color=C['accent'])
        owned={x['id']:x['amount'] for x in value['currency']}
        for id,(label,_,_) in self.currency_widgets.items():
            label.configure(text=formatted(owned.get(id,0)))
        if old.get('saveIdentity') != value.get('saveIdentity') or old.get('teamIds') != value.get('teamIds'):
            self.locked.clear()
            if old.get('saveIdentity')!=value.get('saveIdentity'):
                for _,_,lock in self.currency_widgets.values():lock.deselect()
                self.page_feedback.clear()
            self._team_choices()
        self._filter_items()
        chars={c['uid']:c for c in value['characters']}
        self.team_chars=[chars[uid] for uid in value['teamIds'] if uid in chars]
        if self.talent_selected_char:
            current=chars.get(self.talent_selected_char['uid'])
            if current is None or any(current[k]!=self.talent_selected_char[k] for k in ('rank','talents','talentSlots')):
                self._talent_char_changed()
        if self.refresh_detail:
            if self.selected_equip:
                self.selected_equip=next((e for e in value['equipment'] if e['uid']==self.selected_equip['uid']),None)
                self._show_affixes()
            if self.talent_selected_char:
                self.talent_selected_char=next((c for c in value['characters'] if c['uid']==self.talent_selected_char['uid']),None)
                if self.talent_selected_char:
                    self.team_chars=[self.talent_selected_char if c['uid']==self.talent_selected_char['uid'] else c for c in self.team_chars]
                    self._talent_char_changed()
            self.refresh_detail=False

    def _currency_apply(self,entry,inp,mode,lock):
        text=inp.get().replace(',','').replace('，','').strip()
        self._send('货币修改','set_currency',entry['id'],text,'cover' if mode.get()=='设置为' else 'add',bool(lock.get()))

    def _filter_items(self):
        q=self.item_search.get() if hasattr(self,'item_search') else ''
        state=self.snapshot
        for group,tree in self.item_trees.items():
            wanted=[]
            base=list(self.trainer.catalog.equipment.values()) if group=='装备' else [x for x in self.trainer.catalog.items.values() if x['group']==group]
            current={x['id']:str(x.get('amount',1)) for x in state.get(GROUP_KEY[group],[])}
            if group=='装备':
                current={}
                for x in state.get('equipment',[]):current[x['id']]=str(int(current.get(x['id'],0))+1)
            for x in base:
                if search_match(q,x):
                    wanted.append(x['id'])
                    amount = formatted(current.get(x['id'],0)) if state.get('loaded') else '—'
                    values=(x['id'],x['name'],amount)
                    if tree.exists(x['id']):
                        if tuple(str(v) for v in tree.item(x['id'],'values'))!=values:tree.item(x['id'],values=values)
                    else:tree.insert('', 'end', iid=x['id'],values=values)
            for node in tree.get_children():
                if node not in wanted:tree.delete(node)
            for i,node in enumerate(wanted):tree.move(node,'',i)

    def _item_group_changed(self):
        self.selected_item=None
        self.item_info.configure(text='选择物品')
        self.item_meta.configure(text='从左侧目录选择')
        self.item_description.configure(text='物品效果会显示在这里。')
        self.item_limit.configure(text='提交后自动核对新增数量。')
        self.item_gear_form.grid_remove()
        self._select_item(self.item_tabs.get())

    def _select_item(self,group):
        if group!=self.item_tabs.get():return
        tree=self.item_trees[group]
        if not tree.selection():return
        id=tree.selection()[0]
        self.selected_item=id
        entry=self.trainer.catalog.item(id)
        self.item_info.configure(text=entry['name'])
        self.item_meta.configure(text=f'{group} · 编号 {id}')
        self.item_description.configure(text=entry.get('description') or '游戏配置未提供额外说明。')
        if group=='装备':
            self.item_limit.configure(text='装备每次最多添加 100 件。')
            self.item_gear_form.grid()
            levels=entry['tier'].split('|')
            self.item_level.configure(values=levels)
            if self.item_level.get() not in levels:self.item_level.set(levels[0])
        else:
            self.item_limit.configure(text='提交后自动核对新增数量。')
            self.item_gear_form.grid_remove()

    def _add_item(self):
        if not self.selected_item:
            self.feedback.configure(text='请先选择要添加的物品。',text_color=C['warn']);return
        self._send('物品添加','add_item',self.selected_item,self.item_qty.get().strip(),
                   RANK_NAME.index(self.item_rank.get()),int(self.item_level.get()))

    def _team_choices(self):
        state=self.snapshot
        chars={x['uid']:x for x in state.get('characters',[])}
        self.team_chars=[chars[uid] for uid in state.get('teamIds',[]) if uid in chars]
        labels=[f"{x['name'] or x['id'].replace('玩家_','')} · {x['uid']}" for x in self.team_chars]
        for combo in (self.equip_char,self.talent_char):
            combo.configure(values=labels)
            combo.set(labels[0] if labels else '')
        self._equip_char_changed()
        self._talent_char_changed()

    def _current_team_char(self,combo):
        labels=combo.cget('values')
        i=labels.index(combo.get()) if combo.get() in labels else -1
        return self.team_chars[i] if 0<=i<len(getattr(self,'team_chars',[])) else None

    def _equip_char_changed(self):
        c=self._current_team_char(self.equip_char)
        self.selected_char=c
        self.worn=[]
        if c:
            owned={e['uid']:e for e in self.snapshot.get('equipment',[])}
            for i,uid in enumerate(c['equipment']):
                if uid in owned:self.worn.append((i,owned[uid]))
        labels=[f"槽位 {i+1} · {self.trainer.catalog.equipment.get(e['id'],{}).get('name',e['id'])} · {e['uid']}" for i,e in self.worn]
        self.equip_choice.configure(values=labels)
        self.equip_choice.set(labels[0] if labels else '')
        self._equip_changed()

    def _equip_changed(self):
        labels=self.equip_choice.cget('values')
        idx=labels.index(self.equip_choice.get()) if self.equip_choice.get() in labels else -1
        self.selected_equip=self.worn[idx][1] if 0<=idx<len(getattr(self,'worn',[])) else None
        self._show_affixes()

    def _current_kind(self):
        value=self.affix_kind.get()
        return next(k for k,v in KIND_NAME.items() if v==value)

    def _show_affixes(self):
        self.preview_tag=None
        self.value_rows_tag=None
        self.affix_value_model=None
        tree=self.affix_tree
        previous=tree.selection()
        for node in tree.get_children():tree.delete(node)
        e=self.selected_equip
        self.selected_affix=None
        self.affix_options=[]
        self.affix_combo.configure(values=[])
        self.affix_combo.set('')
        self.affix_value.configure(state='normal')
        self.affix_value.delete(0,'end')
        self.affix_search.delete(0,'end')
        self.affix_apply.configure(state='disabled')
        self.affix_current.configure(text='选择词条')
        self.affix_count.configure(text='尚未选择词条')
        self.affix_source.configure(text='右侧只列出该槽位可用的词缀。')
        self.skill_source_choices=[]
        self.affix_source_choice.grid_remove()
        self.affix_source.grid()
        self.affix_hint.configure(text='数值范围由游戏规则决定。')
        if not e:
            self.selected_affix=None
            self.affix_combo.set('')
            self.affix_value.delete(0,'end')
            self._set_affix_text('请先选择穿戴装备。')
            self.equip_summary.configure(text='尚未选择装备')
            return
        kind=self._current_kind()
        self.equip_summary.configure(text=f"{RANK_NAME[min(e['rank'],5)]} · {e['level']} 阶 · {len(e[kind])} 条{KIND_NAME[kind]}")
        self._set_affix_text('该装备没有此类词条。')
        for i,a in enumerate(e[kind]):
            name=self.trainer.catalog.affixes.get(a['id'],{}).get('name',a['id'])
            tree.insert('', 'end',iid=str(i),values=(i+1,f"{name}（{a['id']}）",'读取中…'))
        if e[kind]:
            self.preview_serial+=1
            self.value_rows_tag=f'词缀列表:{self.preview_serial}'
            self.worker.submit(self.value_rows_tag,'affix_value_rows',e['uid'],kind)
            tree.selection_set(previous[0] if previous and tree.exists(previous[0]) else '0')
            self._select_affix()

    def _select_affix(self):
        if not self.affix_tree.selection() or not self.selected_equip:return
        kind=self._current_kind();idx=int(self.affix_tree.selection()[0])
        self.selected_affix=(kind,idx)
        a=self.selected_equip[kind][idx]
        self.skill_source_choices=self.trainer.catalog.skill_source_options(self.selected_equip,idx) if kind=='skill' else []
        if self.skill_source_choices:
            values=[self._source_display(s) for s in self.skill_source_choices]
            self.affix_source_choice.configure(values=values)
            current=next(s for s in self.skill_source_choices if s['id']==s['original_id'])
            self.affix_source_choice.set(self._source_display(current))
            self.affix_source.grid_remove()
            self.affix_source_choice.grid()
        else:
            self.affix_source_choice.grid_remove()
            self.affix_source.grid()
        self.affix_options=self.trainer.catalog.legal_affixes(self.selected_equip,kind,idx)
        self.affix_search.delete(0,'end')
        self._filter_affix_combo()
        self.affix_combo.set(self._affix_display(a['id']))
        self.affix_current.configure(text=f"当前 · {self.trainer.catalog.affixes.get(a['id'],{}).get('name',a['id'])}")
        sources=self.trainer.catalog.skill_sources(self.selected_equip,idx) if kind=='skill' else []
        self.affix_source.configure(text=('来源：'+'、'.join(p['id'] for p in sources)) if sources else
                                    ('固定槽位，保留原词条' if kind=='basic' else '按当前装备与槽位筛选'))
        self._affix_effect()

    @staticmethod
    def _source_display(source):
        category=source['group'].replace('灵质技能组_','').replace('魂魄技能组_','')
        return f"{category} · {source['name']}"

    def _selected_medium_id(self):
        return next((s['id'] for s in self.skill_source_choices
                     if self._source_display(s)==self.affix_source_choice.get()),None)

    def _source_changed(self):
        if not self.selected_affix:return
        kind,idx=self.selected_affix
        self.affix_options=self.trainer.catalog.legal_affixes(self.selected_equip,kind,idx,self._selected_medium_id())
        self.affix_search.delete(0,'end')
        self._filter_affix_combo()
        old=self._selected_affix_id()
        self.affix_combo.set(self._affix_display(old or self.affix_options[0]) if self.affix_options else '')
        self.affix_apply.configure(state='normal' if self.affix_options else 'disabled')
        self._affix_effect()

    def _affix_display(self,id):
        a=self.trainer.catalog.affixes.get(id,{})
        return f"{a.get('name',id)}（{id}）"

    def _filter_affix_combo(self):
        q=self.affix_search.get().lower().strip()
        values=[self._affix_display(i) for i in getattr(self,'affix_options',[])
                if search_match(q,self.trainer.catalog.affixes.get(i,{'id':i}))]
        self.affix_combo.configure(values=values)
        self.affix_count.configure(text=f"显示 {len(values)} / {len(getattr(self,'affix_options',[]))} 个合法候选")

    def _selected_affix_id(self):
        text=self.affix_combo.get().strip()
        return next((i for i in getattr(self,'affix_options',[]) if text==self._affix_display(i)),None)

    def _affix_effect(self):
        self.preview_tag=None
        self.affix_value_model=None
        self.affix_apply.configure(state='disabled')
        self.affix_value.configure(state='normal')
        self.affix_value.delete(0,'end');self.affix_value.configure(state='disabled')
        id=self._selected_affix_id()
        if not id or not self.selected_affix:
            self._set_affix_text('请选择合法候选词缀。');return
        self.preview_serial+=1
        self.preview_tag=f'词缀预览:{self.preview_serial}'
        self.affix_hint.configure(text='正在读取当前装备的实际数值…')
        self._set_affix_text('正在读取实际数值与合法范围…')
        kind,index=self.selected_affix
        self.worker.submit(self.preview_tag,'affix_value_model',self.selected_equip['uid'],kind,index,id,self._selected_medium_id())

    def _preview_affix_values(self):
        model=self.affix_value_model
        if not model:return
        try:
            values=parse_values(self.affix_value.get()) if model['fields'] else []
            preview=with_values(model,values)
        except ValueError as error:
            self._set_affix_text(f"合法范围\n{model['rangeText']}\n\n{error}")
            self.affix_apply.configure(state='disabled');return
        self._set_affix_text(f"合法范围\n{model['rangeText']}\n\n{preview['description']}")
        self.affix_apply.configure(state='normal')

    def _apply_affix(self):
        if not self.selected_equip or not self.selected_affix:return
        id=self._selected_affix_id()
        if not id:
            self.feedback.configure(text='请选择候选列表中的完整词缀。',text_color=C['warn']);return
        if not self.affix_value_model:return
        try:
            values=parse_values(self.affix_value.get()) if self.affix_value_model['fields'] else []
            with_values(self.affix_value_model,values)
        except ValueError as error:
            self.feedback.configure(text=str(error),text_color=C['warn']);return
        kind,idx=self.selected_affix
        self._send('装备词缀修改','set_affix_values',self.selected_equip['uid'],kind,idx,id,values,self._selected_medium_id())

    def _talent_char_changed(self):
        char=self._current_team_char(self.talent_char)
        self.talent_selected_char=char
        self.talent_search.configure(state='normal')
        self.talent_search.delete(0,'end')
        self._build_talent_rows(char['talentSlots'] if char else 0)
        if not char:
            self.rank_label.configure(text='未读取角色')
            self.available_talents=[]
            return
        self.rank_label.configure(text=f"品阶：{RANK_NAME[min(char['rank'],5)]} · 天赋 {len(char['talents'])}/{char['talentSlots']}")
        self.available_talents=self.trainer.catalog.legal_talents(char['rank'])
        for i,combo in enumerate(self.talent_combos):
            combo.configure(values=['空']+[self._talent_display(t) for t in self.available_talents])
            id=char['talents'][i] if i<len(char['talents']) else None
            combo.set(self._talent_display(self.trainer.catalog.talents[id]) if id in self.trainer.catalog.talents else '空')
        self._talent_effect()

    @staticmethod
    def _talent_display(t):
        name=t['name'] if t['name']==t['id'] else f"{t['name']}（{t['id']}）"
        return f"【{RANK_NAME[t['rank']]}】{name}"

    def _filter_talent_combos(self):
        q=self.talent_search.get().strip()
        values=['空']+[self._talent_display(t) for t in getattr(self,'available_talents',[])
                      if q.lower() in self._talent_display(t).lower() or search_match(q,t)]
        for combo in self.talent_combos:combo.configure(values=values)

    def _talent_effect(self):
        for combo,effect in zip(self.talent_combos,self.talent_effects):
            name=combo.get()
            t=next((x for x in getattr(self,'available_talents',[]) if name==self._talent_display(x)),None)
            if t:
                effect.configure(text=t['description'] or '；'.join(t['effects']))
            else:effect.configure(text='空槽位，可从下拉框选择天赋。')

    def _apply_talents(self):
        char=self.talent_selected_char
        if not char or not char['talentSlots']:return
        ids=[]
        for combo in self.talent_combos:
            text=combo.get().strip()
            if text in ('','空'):continue
            t=next((x for x in self.available_talents if text==self._talent_display(x)),None)
            if not t:
                self.feedback.configure(text='请从天赋候选列表中选择完整名称。',text_color=C['warn']);return
            ids.append(t['id'])
        self._send('角色天赋修改','set_talents',char['uid'],ids)

    def _close(self):
        if self.closing:return
        self.closing=True
        self.status.configure(text='正在恢复原速并关闭…',text_color=C['warn'])
        self._show_speed()
        self.worker.submit('关闭','close')


