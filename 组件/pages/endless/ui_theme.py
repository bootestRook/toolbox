"""统一的桌面控件、字号和表格缩放。"""
import customtkinter as ctk
from tkinter import ttk
from .ui_choice import Choice

FONT = 'Microsoft YaHei UI'
C = {'bg':'#F3F3F8','panel':'#FFFFFF','card':'#F6F6FA','line':'#DFE0E9',
     'text':'#191A23','muted':'#595C70','accent':'#5948B7','hover':'#49399F',
     'dark':'#FFFFFF','warn':'#785018','error':'#B22E35','selected':'#EFEDFD'}


class Tabs(ctk.CTkTabview):
    _button_height = 36
    _segmented_button_border_width = 2

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color=C['bg'], anchor='nw', corner_radius=6,
                         segmented_button_fg_color=C['panel'],
                         segmented_button_selected_color=C['selected'],
                         segmented_button_selected_hover_color='#E3DFF7',
                         segmented_button_unselected_color=C['panel'],
                         segmented_button_unselected_hover_color=C['card'],
                         segmented_button_font=(FONT,14), text_color=C['text'], **kwargs)

    def set(self, name):
        # 原组件的延迟隐藏会在快速切页时把新页面隐藏；同步切换即可。
        if name not in self._tab_dict:
            raise ValueError(f'不存在的页签：{name}')
        self._current_name = name
        self._segmented_button.set(name)
        self._grid_forget_all_tabs(exclude_name=name)
        self._set_grid_current_tab()


def choice(parent, values=None, command=None, width=240, editable=False):
    return Choice(parent, values=values or [], command=command, state='normal' if editable else 'readonly',
                           width=width, height=38, corner_radius=6, border_width=1,
                           fg_color=C['panel'], border_color=C['line'],
                           button_color=C['line'], button_hover_color='#E3DFF7',
                           text_color=C['text'], text_color_disabled=C['muted'],
                           dropdown_fg_color=C['panel'], dropdown_hover_color=C['selected'],
                           dropdown_text_color=C['text'], font=(FONT,14), dropdown_font=(FONT,14))


def style_tables(root):
    scale = ctk.ScalingTracker.get_widget_scaling(root)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.layout('Dark.Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
    style.configure('Dark.Treeview', background=C['panel'], fieldbackground=C['panel'],
                    foreground=C['text'], borderwidth=0, rowheight=round(38*scale),
                    font=(FONT,-round(14*scale)))
    style.configure('Dark.Treeview.Heading', background=C['card'], foreground=C['muted'],
                    relief='flat', font=(FONT,-round(12*scale)),
                    padding=(round(10*scale),round(10*scale)))
    style.map('Dark.Treeview', background=[('selected', C['selected'])],
              foreground=[('selected', C['text'])])
    style.map('Dark.Treeview.Heading', background=[('active',C['card'])])


def table(parent, columns, widths, flexible):
    host = ctk.CTkFrame(parent, fg_color=C['panel'], corner_radius=6)
    host.pack(fill='both', expand=True)
    tree = ttk.Treeview(host, columns=columns, show='headings', style='Dark.Treeview',
                        selectmode='browse', height=5)
    scale = ctk.ScalingTracker.get_widget_scaling(parent)
    tree.logical_columns = dict(zip(columns, widths))
    for col, width in zip(columns,widths):
        tree.heading(col, text=col, anchor='w')
        tree.column(col, width=round(width*scale), minwidth=round(width*scale),
                    anchor='w', stretch=col==flexible)
    scroll = ctk.CTkScrollbar(host, command=tree.yview, width=12,
                             fg_color=C['panel'], button_color=C['line'],
                             button_hover_color=C['muted'])
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y',padx=(0,4),pady=4)
    tree.pack(side='left',fill='both',expand=True,padx=(4,0),pady=4)
    return tree
