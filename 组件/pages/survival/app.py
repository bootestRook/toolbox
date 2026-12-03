"""《生存日志》实时工具的中文原生桌面界面。"""

from __future__ import annotations

import math
import os
from pathlib import Path
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

import customtkinter as ctk


COLORS = {
    "bg": "#F3F3F8",
    "sidebar": "#EDEEF8",
    "surface": "#FFFFFF",
    "input": "#F6F6FA",
    "line": "#DFE0E9",
    "text": "#191A23",
    "muted": "#595C70",
    "accent": "#5948B7",
    "accent_hover": "#49399F",
    "ink": "#FFFFFF",
    "hover": "#EDEEF8",
    "selected": "#EFEDFD",
    "warning": "#785018",
    "error": "#B22E35",
    "disabled": "#787987",
}
FONT = "Microsoft YaHei UI"
VALUE_COLUMN_WIDTHS = (165, 144, 128, 96, 90)


def configure_value_columns(frame: Any) -> None:
    scale = frame._get_widget_scaling()
    for index, width in enumerate(VALUE_COLUMN_WIDTHS):
        frame.grid_columnconfigure(index, minsize=round(width * scale), weight=1 if index == 0 else 0)


def display_number(value: Any) -> str:
    if value is None:
        return "未读取"
    if isinstance(value, float):
        if not math.isfinite(value):
            return "无效数值"
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:,}"
    return str(value)


def input_number(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_number(text: str, minimum: Any = None, maximum: Any = None) -> int | float:
    text = text.strip().replace(",", "").replace("，", "")
    if not text:
        raise ValueError("请先输入要设置的数值。")
    try:
        value = float(text)
    except ValueError:
        raise ValueError("请输入有效数字，例如 100 或 99.5。") from None
    if not math.isfinite(value):
        raise ValueError("数值必须为有限数字。")
    if minimum is not None and value < float(minimum):
        raise ValueError(f"数值不能小于 {display_number(minimum)}。")
    if maximum is not None and value > float(maximum):
        raise ValueError(f"数值不能大于 {display_number(maximum)}。")
    return int(value) if value.is_integer() else value


class BackendWorker:
    """串行执行游戏请求，工作线程绝不调用 Tk。"""

    def __init__(self, backend: Any):
        self.backend = backend
        self.commands: queue.Queue = queue.Queue()
        self.results: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._run, name="游戏连接", daemon=True)
        self.thread.start()

    def submit(self, token: str, method: str, *args: Any) -> None:
        self.commands.put((token, method, args))

    def _run(self) -> None:
        while True:
            token, method, args = self.commands.get()
            try:
                result = getattr(self.backend, method)(*args)
            except Exception as exc:
                self.results.put((token, False, str(exc) or type(exc).__name__))
            else:
                self.results.put((token, True, result))
                if method == "close" and not (isinstance(result, dict) and result.get("ok") is False):
                    return


class ValueRow(ctk.CTkFrame):
    def __init__(self, master: Any, app: "SurvivalApp", item: dict):
        super().__init__(master, fg_color="transparent", corner_radius=0)
        self.app = app
        self.item = item
        self.key = str(item["key"])
        configure_value_columns(self)
        info = ctk.CTkFrame(self, fg_color="transparent")
        info.grid(row=0, column=0, sticky="ew", padx=(2, 12), pady=7)
        self.title = app.label(info, item.get("label", "人物数值"), 14)
        self.title.pack(anchor="w")
        self.hint = app.label(info, self._range_text(item), 12, color=COLORS["muted"])
        self.hint.pack(anchor="w")
        self.current = app.label(self, display_number(item.get("value")), 17, weight="bold", anchor="e")
        self.current.grid(row=0, column=1, sticky="ew", padx=(0, 20))
        self.input = app.entry(self, width=112)
        self.input.insert(0, input_number(item.get("value")))
        self.input.grid(row=0, column=2, sticky="ew", padx=(0, 12))
        self.input.bind("<Return>", lambda _event: self.apply())
        self.apply_button = app.button(self, "设置", self.apply, primary=False, width=78)
        self.apply_button.grid(row=0, column=3, padx=(0, 12))
        self.lock_var = tk.BooleanVar(value=False)
        self.lock = ctk.CTkCheckBox(
            self, text="锁定", variable=self.lock_var, command=self.set_lock,
            font=(FONT, 13), width=72, checkbox_width=19, checkbox_height=19,
            fg_color=COLORS["accent"], hover_color=COLORS["hover"],
            checkmark_color=COLORS["ink"], text_color=COLORS["text"],
            text_color_disabled=COLORS["disabled"], border_color=COLORS["muted"],
        )
        self.lock.grid(row=0, column=4, sticky="w")

    @staticmethod
    def _range_text(item: dict) -> str:
        low, high = item.get("min"), item.get("max")
        unit = str(item.get("unit") or "")
        if low is not None and high is not None:
            return f"{display_number(low)} 至 {display_number(high)} {unit}".strip()
        if low is not None:
            return f"至少 {display_number(low)} {unit}".strip()
        return unit or "游戏当前值"

    def update_item(self, item: dict, locks: dict, enabled: bool) -> None:
        self.item = item
        self.title.configure(text=item.get("label", "人物数值"))
        self.hint.configure(text=self._range_text(item))
        self.current.configure(text=display_number(item.get("value")) if enabled else "未读取")
        self.lock_var.set(self.key in locks)
        self.set_enabled(enabled and not self.app.busy)

    def set_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.apply_button.configure(state=state)
        self.lock.configure(state=state)
        self.input.configure(state=state)

    def get_value(self) -> int | float | None:
        try:
            return parse_number(self.input.get(), self.item.get("min"), self.item.get("max"))
        except ValueError as exc:
            self.app.feedback(str(exc), "error")
            self.input.focus_set()
            return None

    def apply(self) -> None:
        value = self.get_value()
        if value is not None:
            self.app.execute("set_value", {"key": self.key, "value": value}, f"设置{self.item.get('label', '人物数值')}")

    def set_lock(self) -> None:
        enabled = bool(self.lock_var.get())
        value = self.get_value() if enabled else self.item.get("value", 0)
        self.lock_var.set(self.key in self.app.snapshot_data.get("locks", {}))
        if value is not None:
            self.app.execute("lock", {"key": self.key, "value": value, "enabled": enabled},
                             f"{'锁定' if enabled else '解除锁定'}{self.item.get('label', '人物数值')}")


class SurvivalApp(ctk.CTkFrame):
    PAGE_INFO = {
        "人物与资源": "查看游戏当前值；在编辑框输入新值后设置或锁定。",
        "物品目录": "搜索游戏真实物品，按游戏的物品与背包规则添加。",
        "当前背包": "读取实际物品实例、数量与归属，随游戏状态同步。",
        "进阶功能": "显示当前角色可用的技能与游戏设置。",
        "备份与记录": "保存当前进度、备份本地存档，并查看本次操作结果。",
    }
    TOGGLE_LABELS = {
        "lock_durability": "家具耐久锁定", "lock_exposure": "探索暴露锁定",
    }

    def __init__(self, master, backend: Any = None, *, start_poll: bool = True):
        ctk.set_appearance_mode("light")

        super().__init__(master,corner_radius=0,fg_color=COLORS["bg"])
        if backend is None:
            from .backend import Backend
            backend = Backend()
        self.worker = BackendWorker(backend)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.busy = False
        self.closing = False
        self.snapshot_pending = False
        self.poll_enabled = start_poll
        self.poll_after_id = None
        self.catalog_pending = False
        self.catalog_loaded = False
        self.snapshot_data: dict = {"connected": False, "in_game": False, "connection_state": "waiting", "process_id": 0, "locks": {}}
        self.catalog_data: list[dict] = []
        self.catalog_by_id: dict[str, dict] = {}
        self.value_rows: dict[str, ValueRow] = {}
        self.pending_verifications: dict[str, dict] = {}
        self.command_context: dict[str, dict] = {}
        self.sequence = 0
        self.page_name = "人物与资源"
        self.last_snapshot_error = ""
        self.last_state_message = ""
        self.last_inventory_signature = None
        self.advanced_signature = None
        self.backup_path = ""
        self.log_lines: list[str] = []
        self.pages: dict[str, Any] = {}
        self.nav_buttons: dict[str, Any] = {}
        self.game_controls: list[Any] = []
        self._build_sidebar()
        self._build_header()
        self._build_content()
        self._build_footer()
        self.show_page(self.page_name)
        self._render_snapshot(self.snapshot_data)
        self.after(60, self._drain_results)
        if start_poll:
            self.after(100, self._request_catalog)
            self.poll_after_id = self.after(0, self._poll)

    @staticmethod
    def label(master: Any, text: str, size: int = 14, *, color: str | None = None,
              weight: str = "normal", anchor: str = "w", **kwargs: Any) -> ctk.CTkLabel:
        return ctk.CTkLabel(master, text=text, font=(FONT, size, weight),
                            text_color=color or COLORS["text"], anchor=anchor, **kwargs)

    @staticmethod
    def entry(master: Any, width: int = 160, **kwargs: Any) -> ctk.CTkEntry:
        return ctk.CTkEntry(master, width=width, height=36, font=(FONT, 14),
                           fg_color=COLORS["input"], border_color=COLORS["line"],
                           text_color=COLORS["text"], placeholder_text_color=COLORS["muted"],
                           corner_radius=6, **kwargs)

    @staticmethod
    def button(master: Any, text: str, command: Callable, *, primary: bool = False,
               width: int = 116, **kwargs: Any) -> ctk.CTkButton:
        return ctk.CTkButton(master, text=text, command=command, height=36, width=width,
                            font=(FONT, 14), corner_radius=6,
                            fg_color=COLORS["accent"] if primary else COLORS["surface"],
                            hover_color=COLORS["accent_hover"] if primary else COLORS["hover"],
                            text_color=COLORS["ink"] if primary else COLORS["text"],
                            text_color_disabled=COLORS["disabled"],
                            border_width=0 if primary else 1, border_color=COLORS["line"], **kwargs)

    def _build_sidebar(self) -> None:
        side = ctk.CTkFrame(self, width=206, corner_radius=0, fg_color=COLORS["sidebar"])
        side.grid(row=0, column=0, rowspan=3, sticky="nsew")
        side.grid_propagate(False)
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(8, weight=1)
        self.label(side, "生存日志", 25, weight="bold").grid(row=0, column=0, sticky="w", padx=24, pady=(30, 0))
        self.label(side, "实时工具", 14, color=COLORS["muted"]).grid(row=1, column=0, sticky="w", padx=25, pady=(2, 32))
        for row, name in enumerate(self.PAGE_INFO, 2):
            btn = self.button(side, name, lambda n=name: self.show_page(n), width=174)
            btn.configure(anchor="w", border_width=0, fg_color="transparent", height=44)
            btn.grid(row=row, column=0, padx=16, pady=4, sticky="ew")
            self.nav_buttons[name] = btn
        note = self.label(side, "游戏可能记录修改痕迹\n添加遵循物品与背包规则", 12,
                          color=COLORS["muted"], justify="left", wraplength=166)
        note.grid(row=9, column=0, sticky="sw", padx=22, pady=(24, 24))

    def _build_header(self) -> None:
        head = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], corner_radius=0, height=102)
        head.grid(row=0, column=1, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        info = ctk.CTkFrame(head, fg_color="transparent")
        info.grid(row=0, column=0, sticky="ew", padx=28, pady=20)
        self.connection_label = self.label(info, "等待游戏启动", 17, weight="bold", color=COLORS["warning"])
        self.connection_label.pack(anchor="w")
        self.session_label = self.label(info, "工具正在自动检测游戏，启动后会自动连接", 13,
                                         color=COLORS["muted"], wraplength=620, justify="left")
        self.session_label.pack(anchor="w", pady=(4, 0))
        self.launch_button = self.button(head, "启动游戏", self.launch_game, primary=True, width=116)
        self.launch_button.grid(row=0, column=1, padx=(0, 28))

    def _build_content(self) -> None:
        content = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        content.grid(row=1, column=1, sticky="nsew", padx=28, pady=(24, 0))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(2, weight=1)
        self.page_title = self.label(content, "人物与资源", 23, weight="bold")
        self.page_title.grid(row=0, column=0, sticky="w")
        self.page_description = self.label(content, "", 13, color=COLORS["muted"])
        self.page_description.grid(row=1, column=0, sticky="w", pady=(4, 20))
        self.page_host = ctk.CTkFrame(content, fg_color="transparent", corner_radius=0)
        self.page_host.grid(row=2, column=0, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)
        for name in self.PAGE_INFO:
            page = ctk.CTkFrame(self.page_host, fg_color="transparent", corner_radius=0)
            self.pages[name] = page
        self._build_values_page(self.pages["人物与资源"])
        self._build_catalog_page(self.pages["物品目录"])
        self._build_inventory_page(self.pages["当前背包"])
        self._build_advanced_page(self.pages["进阶功能"])
        self._build_backup_page(self.pages["备份与记录"])

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self, fg_color="transparent", height=72)
        footer.grid(row=2, column=1, sticky="ew", padx=28, pady=(12, 16))
        footer.grid_columnconfigure(0, weight=1)
        self.feedback_label = self.label(footer, "正在自动检测游戏。启动游戏并读取存档后，即可操作当前角色。", 13,
                                         color=COLORS["muted"], justify="left", wraplength=880)
        self.feedback_label.grid(row=0, column=0, sticky="ew")
        self.sync_label = self.label(footer, "尚未读取游戏状态", 11, color=COLORS["muted"])
        self.sync_label.grid(row=1, column=0, sticky="w", pady=(4, 0))
        footer.bind("<Configure>", lambda event: self.feedback_label.configure(wraplength=max(350, event.width)))

    def _build_values_page(self, page: Any) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        toolbar = ctk.CTkFrame(page, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        toolbar.grid_columnconfigure(0, weight=1)
        self.values_notice = self.label(toolbar, "", 13, color=COLORS["warning"], justify="left")
        self.values_notice.grid(row=0, column=0, sticky="w")
        self.restore_button = self.button(toolbar, "恢复五项状态",
                                          lambda: self.execute("restore_status", {}, "恢复五项人物状态至当前上限"), width=140)
        self.restore_button.grid(row=0, column=1, padx=(16, 0))
        self.game_controls.append(self.restore_button)
        self.value_scroll = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0,
                                                scrollbar_button_color=COLORS["line"],
                                                scrollbar_button_hover_color=COLORS["muted"])
        self.value_scroll.grid(row=1, column=0, sticky="nsew")
        self.value_scroll.grid_columnconfigure(0, weight=1)
        self.values_empty = ctk.CTkFrame(self.value_scroll, fg_color="transparent")
        self.values_empty.grid(row=0, column=0, sticky="ew", pady=(48, 0))
        self.label(self.values_empty, "等待游戏中的角色", 20, weight="bold").pack(anchor="w")
        self.label(self.values_empty, "1. 启动游戏，工具会自动连接\n2. 在游戏内读取一个存档\n3. 当前资源与人物状态会自动显示", 14,
                   color=COLORS["muted"], justify="left").pack(anchor="w", pady=(16, 0))

    def _table(self, master: Any, columns: list[tuple[str, str, int]], *, height: int = 12) -> ttk.Treeview:
        style = ttk.Style(self)
        style.theme_use("clam")
        scale = master._get_widget_scaling()
        style.configure("Survival.Treeview", background=COLORS["bg"], fieldbackground=COLORS["bg"],
                        foreground=COLORS["text"], borderwidth=0, rowheight=round(38 * scale),
                        font=(FONT, -round(13 * scale)), bordercolor=COLORS["line"],
                        lightcolor=COLORS["line"], darkcolor=COLORS["line"])
        style.configure("Survival.Treeview.Heading", background=COLORS["surface"],
                        foreground=COLORS["muted"], font=(FONT, -round(12 * scale)), relief="flat",
                        padding=(0, round(9 * scale)))
        style.map("Survival.Treeview", background=[("selected", COLORS["selected"])],
                  foreground=[("selected", COLORS["text"])])
        style.map("Survival.Treeview.Heading", background=[("active", COLORS["hover"])])
        style.configure("Survival.Vertical.TScrollbar", background=COLORS["line"],
                        troughcolor=COLORS["bg"], borderwidth=0, arrowcolor=COLORS["muted"],
                        bordercolor=COLORS["bg"], lightcolor=COLORS["line"], darkcolor=COLORS["line"],
                        arrowsize=round(12 * scale))
        style.map("Survival.Vertical.TScrollbar", background=[("active", COLORS["hover"]), ("!active", COLORS["line"])])
        table = ttk.Treeview(master, columns=[c[0] for c in columns], show="headings", selectmode="browse",
                             style="Survival.Treeview", height=height)
        for index, (key, label, width) in enumerate(columns):
            table.heading(key, text=label, anchor="e" if key == "count" else "w")
            table.column(key, width=round(width * scale), minwidth=round((12 if key == "spacer" else 64) * scale),
                         stretch=index == 1, anchor="e" if key == "count" else "w")
        return table

    def _build_catalog_page(self, page: Any) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        filters = ctk.CTkFrame(page, fg_color="transparent")
        filters.grid(row=0, column=0, sticky="ew")
        filters.grid_columnconfigure(0, weight=1)
        self.label(filters, "搜索名称或物品编号", 12, color=COLORS["muted"]).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.label(filters, "物品分类", 12, color=COLORS["muted"]).grid(row=0, column=1, sticky="w", pady=(0, 6))
        self.catalog_search_var = tk.StringVar()
        self.catalog_search = self.entry(filters, textvariable=self.catalog_search_var, placeholder_text="按中文名称或物品编号搜索")
        self.catalog_search.grid(row=1, column=0, sticky="ew", padx=(0, 12))
        self.catalog_category_var = tk.StringVar(value="全部分类")
        self.catalog_category = ctk.CTkComboBox(filters, values=["全部分类"], variable=self.catalog_category_var,
                                               command=lambda _value: self._filter_catalog(), state="readonly", width=170,
                                               height=36, font=(FONT, 13), dropdown_font=(FONT, 13),
                                               fg_color=COLORS["input"], border_color=COLORS["line"],
                                               button_color=COLORS["line"], button_hover_color=COLORS["hover"],
                                               text_color=COLORS["text"], dropdown_fg_color=COLORS["surface"],
                                               dropdown_text_color=COLORS["text"], dropdown_hover_color=COLORS["hover"])
        self.catalog_category.grid(row=1, column=1)
        self.catalog_search_var.trace_add("write", lambda *_: self._filter_catalog())
        self.catalog_count = self.label(page, "正在读取游戏物品目录…", 12, color=COLORS["muted"])
        self.catalog_count.grid(row=1, column=0, sticky="w", pady=(12, 10))
        table_wrap = ctk.CTkFrame(page, fg_color="transparent")
        table_wrap.grid(row=2, column=0, sticky="nsew")
        table_wrap.grid_columnconfigure(0, weight=1)
        table_wrap.grid_rowconfigure(0, weight=1)
        self.catalog_table = self._table(table_wrap, [("id", "物品编号", 115), ("name", "物品名称", 260),
                                                        ("category", "分类", 135), ("limit", "单格上限", 100)])
        self.catalog_table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.catalog_table.yview, style="Survival.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.catalog_table.configure(yscrollcommand=scroll.set)
        self.catalog_table.bind("<<TreeviewSelect>>", lambda _event: self._catalog_selection_changed())
        self.catalog_table.bind("<Return>", lambda _event: self.item_count_entry.focus_set())
        detail = ctk.CTkFrame(page, fg_color=COLORS["surface"], corner_radius=6)
        detail.grid(row=3, column=0, sticky="ew", pady=(16, 0))
        detail.grid_columnconfigure(0, weight=1)
        self.item_detail_title = self.label(detail, "先选择一件物品", 16, weight="bold")
        self.item_detail_title.grid(row=0, column=0, sticky="w", padx=16, pady=(14, 0))
        self.item_detail_text = self.label(detail, "输入添加数量后，将交由游戏检查并实际放入背包。", 12,
                                            color=COLORS["muted"], wraplength=350, justify="left")
        self.item_detail_text.grid(row=1, column=0, sticky="w", padx=16, pady=(4, 14))
        amount = ctk.CTkFrame(detail, fg_color="transparent")
        amount.grid(row=0, column=1, rowspan=2, padx=(12, 16), pady=14)
        self.label(amount, "数量", 12, color=COLORS["muted"]).grid(row=0, column=0, padx=(0, 8))
        self.item_count_entry = self.entry(amount, width=85)
        self.item_count_entry.insert(0, "1")
        self.item_count_entry.grid(row=0, column=1, padx=(0, 10))
        self.item_count_entry.bind("<Return>", lambda _event: self.add_item())
        self.add_item_button = self.button(amount, "添加到背包", self.add_item, primary=True, width=116)
        self.add_item_button.grid(row=0, column=2)
        detail.bind("<Configure>", lambda event: self.item_detail_text.configure(
            wraplength=max(220, event.width - amount.winfo_reqwidth() - 60)))
        self.game_controls.append(self.add_item_button)

    def _build_inventory_page(self, page: Any) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        self.inventory_search_var = tk.StringVar()
        search_wrap = ctk.CTkFrame(page, fg_color="transparent")
        search_wrap.grid(row=0, column=0, sticky="ew")
        search_wrap.grid_columnconfigure(0, weight=1)
        self.label(search_wrap, "搜索物品名称、编号或归属", 12, color=COLORS["muted"]).grid(row=0, column=0, sticky="w", pady=(0, 6))
        search = self.entry(search_wrap, textvariable=self.inventory_search_var)
        search.grid(row=1, column=0, sticky="ew")
        self.inventory_search_var.trace_add("write", lambda *_: self._render_inventory(force=True))
        self.inventory_count = self.label(page, "读取存档后显示真实背包", 12, color=COLORS["muted"])
        self.inventory_count.grid(row=1, column=0, sticky="w", pady=(12, 10))
        wrap = ctk.CTkFrame(page, fg_color="transparent")
        wrap.grid(row=2, column=0, sticky="nsew")
        wrap.grid_columnconfigure(0, weight=1)
        wrap.grid_rowconfigure(0, weight=1)
        self.inventory_table = self._table(wrap, [("id", "实例编号", 120), ("name", "物品名称", 215),
                                                   ("config_id", "物品编号", 100), ("count", "数量", 70),
                                                   ("spacer", "", 12),
                                                   ("owner", "归属", 170)])
        self.inventory_table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.inventory_table.yview, style="Survival.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.inventory_table.configure(yscrollcommand=scroll.set)
        self.label(page, "这里只显示已回读的实际物品。添加结果同时见「备份与记录」。", 12,
                   color=COLORS["muted"]).grid(row=3, column=0, sticky="w", pady=(14, 0))

    def _build_advanced_page(self, page: Any) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(0, weight=1)
        self.advanced_scroll = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0,
                                                   scrollbar_button_color=COLORS["line"])
        self.advanced_scroll.grid(row=0, column=0, sticky="nsew")
        self.advanced_scroll.grid_columnconfigure(0, weight=1)
        self.skill_widgets: dict[str, dict] = {}
        self.toggle_widgets: dict[str, dict] = {}

    def _build_backup_page(self, page: Any) -> None:
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(6, weight=1)
        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=0, column=0, sticky="w")
        self.backup_button = self.button(actions, "备份本地存档", self.create_backup, primary=True, width=144)
        self.backup_button.grid(row=0, column=0, padx=(0, 12))
        self.save_button = self.button(actions, "保存当前游戏", lambda: self.execute("save", {}, "保存当前游戏"), width=140)
        self.save_button.grid(row=0, column=1, padx=(0, 12))
        self.release_button = self.button(actions, "解除全部锁定", lambda: self.execute("release_locks", {}, "解除全部锁定"), width=140)
        self.release_button.grid(row=0, column=2)
        self.game_controls.extend([self.save_button, self.release_button])
        self.label(page, "首次修改前自动备份本地存档。保存当前游戏会将当前进度写入游戏存档。", 12,
                   color=COLORS["muted"], wraplength=810, justify="left").grid(row=1, column=0, sticky="w", pady=(12, 0))
        self.backup_label = self.label(page, "手动备份：本次尚未创建", 13, color=COLORS["muted"], wraplength=810, justify="left")
        self.backup_label.grid(row=2, column=0, sticky="w", pady=(18, 0))
        self.open_backup_button = self.button(page, "打开备份位置", self.open_backup, width=140, state="disabled")
        self.open_backup_button.grid(row=3, column=0, sticky="w", pady=(10, 22))
        self.label(page, "操作记录", 18, weight="bold").grid(row=4, column=0, sticky="w")
        self.label(page, "“已回读验证”表示真实状态已匹配；失败或不确定的添加不会自动重试。", 12,
                   color=COLORS["muted"]).grid(row=5, column=0, sticky="w", pady=(4, 12))
        self.log_box = ctk.CTkTextbox(page, fg_color=COLORS["input"], text_color=COLORS["text"],
                                     font=(FONT, 13), corner_radius=6, wrap="word", state="disabled",
                                     scrollbar_button_color=COLORS["line"])
        self.log_box.grid(row=6, column=0, sticky="nsew")

    def show_page(self, name: str) -> None:
        self.page_name = name
        for key, page in self.pages.items():
            if key == name:
                page.grid(row=0, column=0, sticky="nsew")
            else:
                page.grid_remove()
            self.nav_buttons[key].configure(fg_color=COLORS["selected"] if key == name else "transparent",
                                             text_color=COLORS["accent"] if key == name else COLORS["text"])
        self.page_title.configure(text=name)
        self.page_description.configure(text=self.PAGE_INFO[name])

    def feedback(self, text: str, kind: str = "info", *, record: bool = True) -> None:
        text = re.sub(r"-?\d+\.\d{4,}", lambda match: display_number(float(match.group())), text)
        color = {"error": COLORS["error"], "warning": COLORS["warning"],
                 "success": COLORS["accent"]}.get(kind, COLORS["muted"])
        self.feedback_label.configure(text=text, text_color=color)
        if record:
            self._log(text)

    def _log(self, text: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {text}\n"
        self.log_lines.append(line)
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line)
        if len(self.log_lines) > 500:
            self.log_lines = self.log_lines[-500:]
            self.log_box.delete("1.0", "end")
            self.log_box.insert("end", "".join(self.log_lines))
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _submit(self, method: str, *args: Any, label: str, context: dict | None = None) -> bool:
        if self.busy or self.closing:
            return False
        self.busy = True
        self.sequence += 1
        token = f"command:{self.sequence}"
        self.command_context[token] = {"method": method, "label": label, **(context or {})}
        self.feedback(f"正在{label}…")
        self._update_controls()
        self.worker.submit(token, method, *args)
        return True

    def launch_game(self) -> None:
        self._submit("launch_game", label="启动游戏")

    def create_backup(self) -> None:
        self._submit("backup", label="备份本地存档")

    def open_backup(self) -> None:
        if self.backup_path:
            path = Path(self.backup_path)
            os.startfile(str(path if path.is_dir() else path.parent))

    def execute(self, action: str, payload: dict, label: str) -> None:
        if not self.snapshot_data.get("connected") or not self.snapshot_data.get("in_game"):
            self.feedback("工具正在自动连接；游戏就绪并读取存档后，即可修改当前角色。", "warning")
            return
        self._submit("execute", action, payload, label=label, context={"action": action, "payload": payload})

    def add_item(self) -> None:
        selected = self.catalog_table.selection()
        if not selected:
            self.feedback("请先在目录中选择一件物品。", "warning")
            return
        item = self.catalog_by_id.get(selected[0])
        if not item:
            return
        try:
            count = parse_number(self.item_count_entry.get(), 1, 9999)
            if not isinstance(count, int):
                raise ValueError("物品数量必须是正整数。")
        except ValueError as exc:
            self.feedback(str(exc), "error")
            self.item_count_entry.focus_set()
            return
        self.execute("add_item", {"id": item["id"], "count": count}, f"添加{item.get('name', '所选物品')} × {count}")

    def _poll(self) -> None:
        if self.closing:
            return
        if not self.snapshot_pending and not self.busy:
            self.snapshot_pending = True
            self.worker.submit("snapshot", "watch")
        self.poll_after_id = self.after(700, self._poll)

    def _request_catalog(self) -> None:
        if not self.catalog_pending and not self.closing:
            self.catalog_pending = True
            self.worker.submit("catalog", "catalog")

    def _drain_results(self) -> None:
        try:
            while True:
                token, succeeded, result = self.worker.results.get_nowait()
                if token == "close":
                    if succeeded and not (isinstance(result, dict) and result.get("ok") is False):
                        self.destroy()
                        return
                    self.closing = False
                    message = result.get("message", "关闭未完成") if isinstance(result, dict) else str(result)
                    self.feedback(f"关闭未完成：{message}。请核对锁定状态后再次关闭。", "error")
                    self._update_controls()
                    if self.poll_enabled:
                        self.poll_after_id = self.after(700, self._poll)
                    continue
                if token == "snapshot":
                    self.snapshot_pending = False
                    if succeeded and isinstance(result, dict):
                        self.last_snapshot_error = ""
                        self._render_snapshot(result)
                    elif not succeeded:
                        self._render_snapshot({"connected": False, "in_game": False, "locks": {},
                                               "connection_state": "retrying", "process_id": self.snapshot_data.get("process_id", 0),
                                               "message": "读取游戏状态暂不可用，工具将自动重试。"})
                        if not self.last_snapshot_error:
                            self.feedback(f"读取游戏状态失败：{result}", "error")
                        self.last_snapshot_error = result
                elif token == "catalog":
                    self.catalog_pending = False
                    if succeeded and isinstance(result, list):
                        self.catalog_data = result
                        self.catalog_loaded = bool(result)
                        self.catalog_by_id = {str(item["id"]): item for item in result if "id" in item}
                        categories = sorted({str(item.get("category") or "未分类") for item in result})
                        self.catalog_category.configure(values=["全部分类", *categories])
                        self._filter_catalog()
                    else:
                        self.catalog_count.configure(text=f"物品目录暂不可用：{result if not succeeded else '未返回有效目录'}")
                else:
                    self._handle_command_result(token, succeeded, result)
        except queue.Empty:
            pass
        if not self.closing or self.winfo_exists():
            self.after(60, self._drain_results)

    def _handle_command_result(self, token: str, succeeded: bool, result: Any) -> None:
        context = self.command_context.pop(token, {})
        self.busy = False
        method, label = context.get("method"), context.get("label", "操作")
        if not succeeded:
            self.feedback(f"{label}失败：{result}", "error")
        elif isinstance(result, dict) and result.get("ok") is False:
            self.feedback(str(result.get("message") or f"{label}未完成。"), "error")
        elif method == "backup":
            self.backup_path = str(result or "")
            if self.backup_path:
                self.backup_label.configure(text=f"最近备份：{self.backup_path}")
                self.open_backup_button.configure(state="normal")
                self.feedback(f"本地存档已备份：{self.backup_path}", "success")
            else:
                self.feedback("备份未返回文件位置，请检查操作记录。", "warning")
        elif method == "launch_game":
            self.feedback(str(result.get("message") or "已发送游戏启动请求，工具会自动检测并连接。") if isinstance(result, dict)
                          else "已发送游戏启动请求，工具会自动检测并连接。")
        elif method == "execute":
            data = result if isinstance(result, dict) else {}
            action, payload = context.get("action"), context.get("payload", {})
            message = str(data.get("message") or f"{label}：游戏接口已返回。")
            verified = data.get("verified") is True
            if verified:
                prefix = "" if "验证" in message else "已回读验证 · "
                self.feedback(prefix + message, "success")
            else:
                self.feedback(message, "warning" if action == "add_item" else "info")
                if action in {"set_value", "lock", "release_locks", "toggle"}:
                    key = str(payload.get("key", "release_locks"))
                    self.pending_verifications[key] = {"action": action, "payload": payload,
                                                        "label": label, "time": time.monotonic()}
            if "snapshot" in data and isinstance(data["snapshot"], dict):
                self._render_snapshot(data["snapshot"])
        self._update_controls()
        if not self.snapshot_pending and not self.closing:
            self.snapshot_pending = True
            self.worker.submit("snapshot", "snapshot")

    def _render_snapshot(self, snapshot: dict) -> None:
        old_connected = bool(self.snapshot_data.get("connected"))
        old_state = self.snapshot_data.get("connection_state", "waiting")
        self.snapshot_data = snapshot
        connected, in_game = bool(snapshot.get("connected")), bool(snapshot.get("in_game"))
        state = snapshot.get("connection_state", "waiting")
        message = str(snapshot.get("message") or "")
        if connected and in_game:
            self.connection_label.configure(text="已连接 · 游戏中", text_color=COLORS["accent"])
            details = [str(snapshot.get("character") or "当前角色"), str(snapshot.get("scene") or "场景未命名")]
            if snapshot.get("game_time"):
                details.append(str(snapshot["game_time"]))
            self.session_label.configure(text="   ·   ".join(details))
            self.values_notice.configure(text=f"数值锁定 {len(snapshot.get('locks') or {})} 项  ·  当前值刷新，编辑值由你提交",
                                         text_color=COLORS["muted"])
        elif connected:
            self.connection_label.configure(text="已连接 · 等待读取存档", text_color=COLORS["warning"])
            self.session_label.configure(text="请在游戏内进入或读取存档，数值随后自动显示")
            self.values_notice.configure(text="当前不在存档中，修改功能暂不可用。", text_color=COLORS["warning"])
        else:
            titles = {"waiting": "等待游戏启动", "connecting": "正在连接游戏",
                      "retrying": "正在重新连接", "incompatible": "游戏版本不匹配",
                      "restart_required": "请重新启动游戏"}
            descriptions = {"waiting": "工具正在自动检测游戏，启动后会自动连接",
                            "connecting": "已检测到游戏，正在读取运行状态",
                            "retrying": "连接暂不可用，工具会自动重试",
                            "incompatible": "当前游戏版本尚未适配，修改功能暂不可用",
                            "restart_required": "锁定清理未能确认，重启游戏后将恢复自动连接"}
            self.connection_label.configure(text=titles.get(state, "正在自动检测游戏"),
                                             text_color=COLORS["error"] if state in {"incompatible", "restart_required"} else COLORS["warning"])
            self.session_label.configure(text=message or descriptions.get(state, "等待游戏就绪，工具会自动连接"))
            self.values_notice.configure(text="启动游戏并读取存档后，即可查看和修改当前状态。", text_color=COLORS["muted"])
        if connected:
            process_id = snapshot.get("process_id")
            self.sync_label.configure(text=f"最近回读 {time.strftime('%H:%M:%S')}" + (f"   ·   游戏进程 {process_id}" if process_id else ""))
        else:
            process_id = snapshot.get("process_id")
            self.sync_label.configure(text="自动检测运行中，修改功能暂不可用" + (f"   ·   游戏进程 {process_id}" if process_id else ""))
        self._render_values()
        self._render_inventory()
        self._render_advanced()
        self._verify_pending()
        self._update_controls()
        if not connected and old_connected:
            self.pending_verifications.clear()
        if state != old_state:
            if state in {"retrying", "incompatible", "restart_required"}:
                self.feedback(message or self.connection_label.cget("text"), "warning" if state == "retrying" else "error")
            elif state == "connected":
                self.feedback("已自动连接游戏。" + ("当前角色数据已就绪。" if in_game else "请在游戏内读取存档。"), "success")
            elif state == "waiting" and old_state != "waiting":
                self.feedback("未检测到运行中的游戏，正在等待游戏再次启动。")
        if connected and message != self.last_state_message and any(word in message for word in ("解除", "失败", "错误", "断开")):
            self.feedback(message, "warning")
        self.last_state_message = message
        if connected and not old_connected:
            self._request_catalog()

    def _render_values(self) -> None:
        enabled = bool(self.snapshot_data.get("connected") and self.snapshot_data.get("in_game"))
        groups = [("当前资源", self.snapshot_data.get("resources") or []),
                  ("人物状态", self.snapshot_data.get("attributes") or [])]
        incoming = {str(item["key"]): item for _name, items in groups for item in items if "key" in item}
        if enabled and set(incoming) != set(self.value_rows):
            for widget in self.value_scroll.winfo_children():
                widget.destroy()
            self.value_rows.clear()
            cursor = 0
            for group_name, items in groups:
                items = [item for item in items if "key" in item]
                if not items:
                    continue
                self.label(self.value_scroll, group_name, 18, weight="bold").grid(row=cursor, column=0, sticky="w", pady=(18 if cursor else 0, 10))
                cursor += 1
                headings = ctk.CTkFrame(self.value_scroll, fg_color=COLORS["surface"], height=32, corner_radius=4)
                headings.grid(row=cursor, column=0, sticky="ew", pady=(0, 4))
                configure_value_columns(headings)
                for i, name in enumerate(["项目", "当前值", "编辑值", "", "持续保持"]):
                    padding = (0, 20) if i == 1 else (0, 12) if i == 2 else (2, 12) if i == 0 else 0
                    self.label(headings, name, 12, color=COLORS["muted"], anchor="e" if i == 1 else "w").grid(
                        row=0, column=i, sticky="ew", padx=padding, pady=6)
                cursor += 1
                for item in items:
                    row = ValueRow(self.value_scroll, self, item)
                    row.grid(row=cursor, column=0, sticky="ew")
                    self.value_rows[str(item["key"])] = row
                    cursor += 1
        for key, row in self.value_rows.items():
            row.update_item(incoming.get(key, row.item), self.snapshot_data.get("locks") or {}, enabled and key in incoming)

    def _filter_catalog(self) -> None:
        query = self.catalog_search_var.get().strip().casefold()
        category = self.catalog_category_var.get()
        selected = self.catalog_table.selection()
        rows = [item for item in self.catalog_data if (not query or query in str(item.get("name", "")).casefold()
                                                        or query in str(item.get("id", "")).casefold())
                and (category == "全部分类" or str(item.get("category") or "未分类") == category)]
        self.catalog_table.delete(*self.catalog_table.get_children())
        for item in rows:
            iid = str(item["id"])
            if self.catalog_table.exists(iid):
                continue
            self.catalog_table.insert("", "end", iid=iid, values=(iid, item.get("name", "未命名物品"),
                                                                  item.get("category") or "未分类", display_number(item.get("stack_limit"))))
        if selected and self.catalog_table.exists(selected[0]):
            self.catalog_table.selection_set(selected[0])
        if self.catalog_data:
            message = f"显示 {len(rows):,} / {len(self.catalog_data):,} 件游戏物品"
            if not rows:
                message += "；没有匹配项，请更换关键词或分类。"
        else:
            message = "游戏物品目录尚不可用。自动连接成功后将读取目录。"
        self.catalog_count.configure(text=message)
        self._catalog_selection_changed()

    def _catalog_selection_changed(self) -> None:
        selection = self.catalog_table.selection()
        item = self.catalog_by_id.get(selection[0]) if selection else None
        if item:
            self.item_detail_title.configure(text=str(item.get("name") or "未命名物品"))
            description = str(item.get("description") or "添加时由游戏检查物品限制与可用空间。")
            self.item_detail_text.configure(text=description[:180])
        else:
            self.item_detail_title.configure(text="先选择一件物品")
            self.item_detail_text.configure(text="输入添加数量后，将交由游戏检查并实际放入背包。")
        self._update_controls()

    def _render_inventory(self, force: bool = False) -> None:
        in_game = bool(self.snapshot_data.get("connected") and self.snapshot_data.get("in_game"))
        data = self.snapshot_data.get("inventory") or [] if in_game else []
        query = self.inventory_search_var.get().strip().casefold()
        data = [item for item in data if not query or query in " ".join(str(item.get(key, ""))
                for key in ("name", "id", "config_id", "owner")).casefold()]
        signature = repr(data)
        if force or signature != self.last_inventory_signature:
            selected = self.inventory_table.selection()
            position = self.inventory_table.yview()
            self.inventory_table.delete(*self.inventory_table.get_children())
            for index, item in enumerate(data):
                iid = f"{item.get('id', '')}:{index}"
                self.inventory_table.insert("", "end", iid=iid, values=(item.get("id", ""), item.get("name", "未命名物品"),
                                                                        item.get("config_id", ""), display_number(item.get("count")),
                                                                        "",
                                                                        item.get("owner", "当前角色")))
            if selected and self.inventory_table.exists(selected[0]):
                self.inventory_table.selection_set(selected[0])
            if position:
                self.inventory_table.yview_moveto(position[0])
            self.last_inventory_signature = signature
        total = len(self.snapshot_data.get("inventory") or [])
        self.inventory_count.configure(text=(f"显示 {len(data):,} / {total:,} 个实际物品实例" if in_game and total else
                                              "当前背包为空" if in_game else "启动游戏并读取存档后，自动显示真实背包"))

    def _render_advanced(self) -> None:
        active = bool(self.snapshot_data.get("connected") and self.snapshot_data.get("in_game"))
        skills = self.snapshot_data.get("skills") or [] if active else []
        toggles = self.snapshot_data.get("toggles") or {} if active else {}
        signature = (tuple(str(item.get("key")) for item in skills), tuple(toggles), active)
        if signature != self.advanced_signature:
            for widget in self.advanced_scroll.winfo_children():
                widget.destroy()
            self.skill_widgets.clear()
            self.toggle_widgets.clear()
            self.advanced_signature = signature
            cursor = 0
            if not active or (not skills and not toggles):
                self.label(self.advanced_scroll, "等待角色的进阶数据" if not active else "当前角色没有可操作的进阶项目", 18,
                           weight="bold").grid(row=cursor, column=0, sticky="w", pady=(36, 8))
                self.label(self.advanced_scroll, "读取存档后，此处自动显示游戏开放的技能和设置。", 14,
                           color=COLORS["muted"]).grid(row=cursor + 1, column=0, sticky="w")
            if skills:
                self.label(self.advanced_scroll, "人物技能", 18, weight="bold").grid(row=cursor, column=0, sticky="w", pady=(0, 12))
                cursor += 1
                for item in skills:
                    key = str(item["key"])
                    row = ctk.CTkFrame(self.advanced_scroll, fg_color="transparent")
                    row.grid(row=cursor, column=0, sticky="ew", pady=5)
                    row.grid_columnconfigure(0, weight=1)
                    self.label(row, str(item.get("label") or "人物技能"), 14).grid(row=0, column=0, sticky="w")
                    current = self.label(row, "", 15, weight="bold")
                    current.grid(row=0, column=1, padx=(16, 26))
                    self.label(row, "熟练经验", 12, color=COLORS["muted"]).grid(row=0, column=2, padx=(0, 8))
                    entry = self.entry(row, width=86)
                    entry.insert(0, "1")
                    entry.grid(row=0, column=3, padx=(0, 12))
                    btn = self.button(row, "增加经验", lambda k=key: self._apply_skill(k), width=112)
                    btn.grid(row=0, column=4, padx=(0, 12))
                    self.skill_widgets[key] = {"current": current, "entry": entry, "button": btn, "item": item}
                    cursor += 1
            if toggles:
                self.label(self.advanced_scroll, "游戏设置", 18, weight="bold").grid(row=cursor, column=0, sticky="w", pady=(28 if skills else 0, 12))
                cursor += 1
                for index, (key, enabled) in enumerate(toggles.items()):
                    var = tk.BooleanVar(value=bool(enabled))
                    label = self.TOGGLE_LABELS.get(str(key)) or (str(key) if any("\u4e00" <= ch <= "\u9fff" for ch in str(key)) else f"游戏设置 {index + 1}")
                    switch = ctk.CTkSwitch(self.advanced_scroll, text=label, variable=var,
                                           command=lambda k=key: self._apply_toggle(k), font=(FONT, 14),
                                           progress_color=COLORS["accent"], button_color=COLORS["text"],
                                           button_hover_color=COLORS["accent_hover"], fg_color=COLORS["line"],
                                           text_color=COLORS["text"], text_color_disabled=COLORS["disabled"])
                    switch.grid(row=cursor, column=0, sticky="w", pady=10)
                    self.toggle_widgets[str(key)] = {"switch": switch, "var": var, "label": label}
                    cursor += 1
        for item in skills:
            widgets = self.skill_widgets.get(str(item["key"]))
            if widgets:
                widgets["item"] = item
                widgets["current"].configure(text=f"{display_number(item.get('value'))} 级" +
                                             (f" · {display_number(item['exp'])} 经验" if "exp" in item else ""))
        for key, widgets in self.toggle_widgets.items():
            widgets["var"].set(bool(toggles.get(key)))

    def _apply_skill(self, key: str) -> None:
        widgets = self.skill_widgets[key]
        try:
            amount = parse_number(widgets["entry"].get(), 1, 100000)
            if not isinstance(amount, int):
                raise ValueError("熟练经验增加量必须是正整数。")
        except ValueError as exc:
            self.feedback(str(exc), "error")
            return
        self.execute("skill", {"key": key, "amount": amount}, f"增加{widgets['item'].get('label', '人物技能')}熟练经验")

    def _apply_toggle(self, key: str) -> None:
        widgets = self.toggle_widgets[str(key)]
        enabled = bool(widgets["var"].get())
        widgets["var"].set(bool((self.snapshot_data.get("toggles") or {}).get(key)))
        self.execute("toggle", {"key": key, "enabled": enabled}, f"{'开启' if enabled else '关闭'}{widgets['label']}")

    def _verify_pending(self) -> None:
        if not self.snapshot_data.get("in_game"):
            return
        values = {str(item["key"]): item.get("value") for group in ("resources", "attributes")
                  for item in (self.snapshot_data.get(group) or []) if "key" in item}
        locks = self.snapshot_data.get("locks") or {}
        for key, pending in list(self.pending_verifications.items()):
            action, payload = pending["action"], pending["payload"]
            matched = False
            if action == "set_value" and values.get(key) is not None:
                try:
                    matched = math.isclose(float(values[key]), float(payload["value"]), rel_tol=1e-6, abs_tol=0.01)
                except (TypeError, ValueError):
                    pass
            elif action == "lock":
                matched = (key in locks) == bool(payload.get("enabled"))
                if matched and payload.get("enabled"):
                    try:
                        matched = math.isclose(float(locks[key]), float(payload["value"]), rel_tol=1e-6, abs_tol=0.01)
                    except (TypeError, ValueError):
                        matched = False
            elif action == "release_locks":
                matched = not locks
            elif action == "toggle":
                matched = key in (self.snapshot_data.get("toggles") or {}) and bool(self.snapshot_data["toggles"][key]) == bool(payload["enabled"])
            if matched:
                self.feedback(f"已回读验证 · {pending['label']}", "success")
                self.pending_verifications.pop(key, None)
            elif time.monotonic() - pending["time"] > 10:
                self.feedback(f"{pending['label']}尚未通过回读验证，请核对当前游戏状态。", "warning")
                self.pending_verifications.pop(key, None)

    def _update_controls(self) -> None:
        active = bool(self.snapshot_data.get("connected") and self.snapshot_data.get("in_game") and not self.busy and not self.closing)
        state = "normal" if active else "disabled"
        for widget in self.game_controls:
            widget.configure(state=state)
        self.add_item_button.configure(state="normal" if active and self.catalog_table.selection() else "disabled")
        has_locks = self.snapshot_data.get("locks") or any((self.snapshot_data.get("toggles") or {}).values())
        self.release_button.configure(state="normal" if active and has_locks else "disabled")
        for row in self.value_rows.values():
            row.set_enabled(active)
        for widgets in self.skill_widgets.values():
            widgets["button"].configure(state=state)
            widgets["entry"].configure(state=state)
        for widgets in self.toggle_widgets.values():
            widgets["switch"].configure(state=state)
        available = "normal" if not self.busy and not self.closing else "disabled"
        game_exists = bool(self.snapshot_data.get("process_id") or self.snapshot_data.get("connected"))
        self.launch_button.configure(state="normal" if available == "normal" and not game_exists else "disabled")
        self.backup_button.configure(state=available)

    def on_close(self) -> None:
        if self.closing:
            return
        self.closing = True
        if self.poll_after_id is not None:
            self.after_cancel(self.poll_after_id)
            self.poll_after_id = None
        self.feedback("正在解除本工具的锁定并关闭连接…", record=False)
        self._update_controls()
        self.worker.submit("close", "close")


def main() -> None:
    app = SurvivalApp()
    app.mainloop()


