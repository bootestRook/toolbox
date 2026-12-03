"""在应用客户区内展开的选择列表，避免系统菜单越屏与 DPI 偏移。"""
import tkinter as tk
from tkinter import font as tkfont, ttk
import customtkinter as ctk


class BoundedMenu:
    def __init__(self, owner, values, colors, font):
        self.owner = owner
        self.values = list(values)
        self.colors = colors
        self.font = font
        self.panel = None
        self.bindings = []

    def configure(self, **kwargs):
        if 'values' in kwargs:
            self.values = list(kwargs.pop('values'))
            self.close()
        if 'font' in kwargs:
            self.font = kwargs.pop('font')
        self.colors.update(kwargs)

    def cget(self, key):
        return self.font if key == 'font' else self.colors[key]

    def is_open(self):
        return self.panel is not None

    def open(self, *_):
        self.close()
        if not self.values:
            return
        owner = self.owner
        root = owner.winfo_toplevel()
        active = getattr(root, '_choice_popup', None)
        if active:
            active.close()
        root._choice_popup = self
        root.update_idletasks()
        scale = ctk.ScalingTracker.get_widget_scaling(owner)
        font = tkfont.Font(root, family=self.font[0], size=-round(self.font[1]*scale))
        # 同一 Tk 客户区内计算像素坐标，不经过系统菜单的屏幕/DPI 换算。
        x = owner.winfo_rootx() - root.winfo_rootx()
        top = owner.winfo_rooty() - root.winfo_rooty()
        bottom = top + owner.winfo_height()
        width = min(owner.winfo_width(), root.winfo_width())
        row_height = font.metrics('linespace') + 2
        desired = min(8, len(self.values))*row_height + 4
        below = root.winfo_height() - bottom
        above = top
        down = below >= desired or below >= above
        rows = max(1, min(8, len(self.values), ((below if down else above)-4)//row_height))
        height = rows*row_height + 4
        y = bottom if down else top-height
        x = max(0, min(x, root.winfo_width()-width))
        self.panel = tk.Frame(root, bg=self.colors['border'], bd=1, relief='flat')
        self.listbox = tk.Listbox(self.panel, height=rows, font=font, bd=0,
                                 highlightthickness=0, activestyle='none', exportselection=False,
                                 bg=self.colors['fg_color'], fg=self.colors['text_color'],
                                 selectbackground=self.colors['hover_color'],
                                 selectforeground=self.colors['text_color'])
        style = ttk.Style(root)
        style.configure('Choice.Vertical.TScrollbar', background=self.colors['border'],
                        troughcolor=self.colors['fg_color'], bordercolor=self.colors['fg_color'],
                        arrowcolor=self.colors['text_color'], lightcolor=self.colors['border'],
                        darkcolor=self.colors['border'])
        style.map('Choice.Vertical.TScrollbar', background=[('active',self.colors['hover_color'])])
        scroll = ttk.Scrollbar(self.panel, orient='vertical', command=self.listbox.yview,
                               style='Choice.Vertical.TScrollbar')
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.listbox.pack(side='left', fill='both', expand=True, padx=6, pady=1)
        for value in self.values:
            self.listbox.insert('end', value)
        self.panel.place(x=x, y=y, width=width, height=height)
        self.panel.lift()
        selected = self.values.index(owner.get()) if owner.get() in self.values else 0
        self.listbox.selection_set(selected)
        self.listbox.activate(selected)
        self.listbox.see(selected)
        self.listbox.focus_set()
        self.listbox.bind('<ButtonRelease-1>', self._choose_click)
        self.listbox.bind('<Return>', self._choose)
        self.listbox.bind('<Home>', lambda _: self._move(0))
        self.listbox.bind('<End>', lambda _: self._move(len(self.values)-1))
        self.listbox.bind('<Escape>', lambda _: self.close(focus=True))
        self.listbox.bind('<Tab>', lambda _: self.close(focus=True))
        self.bindings = [(root, '<Button-1>', root.bind('<Button-1>', self._outside, add='+')),
                         (root, '<Configure>', root.bind('<Configure>', self._resize, add='+')),
                         (root, '<FocusOut>', root.bind('<FocusOut>', self._focus_out, add='+'))]

    @staticmethod
    def _within(widget, parent):
        while widget is not None:
            if widget == parent:
                return True
            widget = getattr(widget, 'master', None)
        return False

    def _outside(self, event):
        if not self._within(event.widget, self.panel) and not self._within(event.widget, self.owner):
            self.close()

    def _resize(self, event):
        if event.widget == self.owner.winfo_toplevel():
            self.close()

    def _focus_out(self, _):
        self.owner.after_idle(self._check_focus)

    def _check_focus(self):
        if self.panel and not self._within(self.owner.focus_get(), self.panel):
            self.close()

    def _choose_click(self, event):
        index = self.listbox.nearest(event.y)
        box = self.listbox.bbox(index)
        if box and box[1] <= event.y < box[1]+box[3]:
            self._choose()

    def _choose(self, _=None):
        selection = self.listbox.curselection()
        if selection:
            value = self.values[selection[0]]
            self.close(focus=True)
            self.owner._dropdown_callback(value)
        return 'break'

    def _move(self, index):
        self.listbox.selection_clear(0,'end')
        self.listbox.selection_set(index)
        self.listbox.activate(index)
        self.listbox.see(index)
        return 'break'

    def close(self, focus=False):
        for widget, event, token in self.bindings:
            widget.unbind(event, token)
        self.bindings.clear()
        if self.panel:
            self.panel.destroy()
            self.panel = None
            if focus:
                self.owner.focus_set()


class Choice(ctk.CTkComboBox):
    """保留现有输入框绘制，替换无法限高的 Tk Menu。"""
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self._dropdown_menu.destroy()
        self._dropdown_menu = BoundedMenu(self, kwargs.get('values', []), {
            'fg_color': kwargs['dropdown_fg_color'],
            'text_color': kwargs['dropdown_text_color'],
            'hover_color': kwargs['dropdown_hover_color'],
            'border': kwargs['border_color']}, kwargs['font'])
        # 箭头图形同时拥有两个标签，统一绑定画布，避免一次点击触发两次开关。
        for tag in ('right_parts','dropdown_arrow'):
            self._canvas.tag_unbind(tag,'<Button-1>')
        self._canvas.bind('<Button-1>',self._clicked)
        if self._state == 'readonly':
            self._entry.bind('<Button-1>', self._clicked)
        keys=('<Down>', '<Alt-Down>', '<space>', '<Return>') if self._state == 'readonly' else ('<Down>', '<Alt-Down>')
        for key in keys:
            self._entry.bind(key, self._clicked)
        self.bind('<Unmap>', lambda _: self._dropdown_menu.close(), add='+')

    def _clicked(self, event=None):
        if self._state != 'disabled':
            if self._dropdown_menu.is_open():
                self._dropdown_menu.close(focus=True)
            else:
                self._open_dropdown_menu()
        return 'break'

    def destroy(self):
        self._dropdown_menu.close()
        super().destroy()
