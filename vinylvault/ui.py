"""Виджеты, общая тема и доставка результатов в поток Tk."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import tkinter as tk
from tkinter import font
from tkinter import messagebox, ttk

from .db import error_message

BG = "#FAF7F2"
SURFACE = "#FFFDFA"
INK = "#392B3A"
BERRY = "#A83267"
SELECT = "#F4E3E9"
MUTED = "#786B73"
LINE = "#E5DCD8"


def theme(root):
    root.configure(background=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 10), background=BG, foreground=INK,
                    bordercolor=LINE, focuscolor=BERRY)
    style.configure("TEntry", fieldbackground=SURFACE, padding=4)
    style.configure("TCombobox", fieldbackground=SURFACE, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)])
    style.configure("Title.TLabel", font=("Segoe UI", 24, "bold"))
    style.configure("Heading.TLabel", font=("Segoe UI", 14, "bold"))
    style.configure("Total.TLabel", font=("Segoe UI", 14, "bold"), background=SELECT,
                    foreground=BERRY, padding=(7, 4))
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Card.TFrame", background=SURFACE, borderwidth=1, relief="solid")
    style.configure("TButton", padding=(9, 6), background=SURFACE)
    style.map("TButton", background=[("active", SELECT), ("focus", SELECT)])
    style.configure("Primary.TButton", background=BERRY, foreground="white")
    style.map("Primary.TButton", background=[("disabled", LINE), ("active", "#892653"),
                                             ("focus", "#892653")],
              foreground=[("disabled", MUTED), ("!disabled", "white")])
    style.configure("Nav.TButton", background=INK, foreground="white",
                    bordercolor=INK, lightcolor=INK, darkcolor=INK, anchor="w", padding=(12, 9))
    style.map("Nav.TButton", background=[("active", "#694455"), ("focus", "#694455")])
    style.configure("Active.Nav.TButton", background="#75485E")
    style.configure("TNotebook", borderwidth=0)
    style.configure("TNotebook.Tab", padding=(12, 7))
    style.map("TNotebook.Tab", background=[("selected", BERRY)], foreground=[("selected", "white")])
    row_height = font.Font(root, family="Segoe UI", size=10).metrics("linespace") + 12
    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, rowheight=row_height)
    style.configure("Treeview.Heading", padding=(4, 6), background=BG)
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", INK)])


class Worker:
    def __init__(self, root):
        self.root = root
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="postgres")
        self.pending = 0

    def run(self, job, success, failure, done):
        future = self.pool.submit(copy_context().run, job)
        self.pending += 1

        def poll():
            if not future.done():
                self.root.after(35, poll)
                return
            self.pending -= 1
            done()
            try:
                result = future.result()
            except Exception as error:
                failure(error)
            else:
                success(result)

        self.root.after(20, poll)


class Page(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.status = tk.StringVar(self)
        self.body = ttk.Frame(self)
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel").pack(side="bottom", fill="x", pady=(5, 0))
        self.body.pack(fill="both", expand=True)

    def run(self, job, success, *, button=None, on_error=None, empty="Готово"):
        self.status.set("Сохранение…" if button else "Загрузка…")
        if button:
            button.state(["disabled"])

        def done():
            if button and button.winfo_exists():
                button.state(["!disabled"])

        def ok(result):
            if self.winfo_exists():
                self.status.set(empty)
                success(result)

        def fail(error):
            if not self.winfo_exists():
                return
            self.status.set(error_message(error))
            if button:
                messagebox.showerror("Операция не выполнена или требует проверки",
                                     error_message(error), parent=self)
            if on_error:
                on_error(error)

        self.app.worker.run(job, ok, fail, done)

    def error(self, error):
        self.status.set(error_message(error))
        messagebox.showwarning("Проверьте ввод", error_message(error), parent=self)


def button(parent, text, command, primary=False, **kwargs):
    return ttk.Button(parent, text=text, command=command,
                      style="Primary.TButton" if primary else "TButton", **kwargs)


def heading(parent, text):
    return ttk.Label(parent, text=text, style="Heading.TLabel")


def panes(parent, left=55):
    parent.columnconfigure(0, weight=left, uniform="panes")
    parent.columnconfigure(1, weight=100-left, uniform="panes")
    parent.rowconfigure(0, weight=1)
    result = []
    for index in range(2):
        frame = ttk.Frame(parent, padding=10, style="Card.TFrame")
        frame.grid(row=0, column=index, sticky="nsew", padx=(0, 5) if index == 0 else (5, 0))
        result.append(frame)
    return result


class Table(ttk.Frame):
    def __init__(self, parent, columns, select=None, *, height=8, multiple=False):
        super().__init__(parent)
        self.rows = {}
        self.tree = ttk.Treeview(self, columns=[key for key, _, _ in columns], show="headings",
                                 selectmode="extended" if multiple else "browse", height=height)
        for key, label, width in columns:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=min(width, 65), stretch=True)
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)

        def horizontal_view(first, last):
            horizontal.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                horizontal.grid_remove()
            else:
                horizontal.grid()

        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal_view)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        if select:
            self.tree.bind("<<TreeviewSelect>>", lambda _: select(self.selected()))

    def fill(self, rows, key, values, *, select_first=True):
        selected = self.tree.selection()
        self.rows = {}
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            iid = str(row[key])
            self.rows[iid] = row
            self.tree.insert("", "end", iid=iid, values=values(row))
        keep = [iid for iid in selected if iid in self.rows]
        if not keep and self.rows and select_first:
            keep = [next(iter(self.rows))]
        if keep:
            self.tree.selection_set(keep)

    def selected(self):
        values = self.selected_rows()
        return values[0] if values else None

    def selected_rows(self):
        return [self.rows[iid] for iid in self.tree.selection() if iid in self.rows]


class Choice(ttk.Combobox):
    def __init__(self, parent, *, blank=None, **options):
        super().__init__(parent, state="readonly", **options)
        self.blank = blank
        self.keys = []

    def fill(self, entries):
        old = self.get_key()
        pairs = ([(None, self.blank)] if self.blank is not None else []) + list(entries)
        self.keys = [key for key, _ in pairs]
        counts = Counter(label for _, label in pairs)
        self.configure(values=[f"{label} · №{key}" if counts[label] > 1 else label
                               for key, label in pairs])
        self.choose(old)
        if self.keys and self.current() < 0:
            self.current(0)

    def choose(self, key):
        if key in self.keys:
            self.current(self.keys.index(key))
        else:
            self.set("")

    def get_key(self):
        index = self.current()
        return self.keys[index] if index >= 0 else None


class Scroller(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        canvas = tk.Canvas(self, background=BG, highlightthickness=0, takefocus=False)
        self.content = ttk.Frame(canvas, padding=(0, 0, 6, 0))
        scroll = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        item = canvas.create_window((0, 0), window=self.content, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.content.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(item, width=event.width))

        def follow(event):
            widget = event.widget
            if str(widget).startswith(str(self.content) + "."):
                top = widget.winfo_rooty() - self.content.winfo_rooty()
                bottom = top + widget.winfo_height()
                height = max(self.content.winfo_height(), 1)
                visible = canvas.winfo_height()
                offset = canvas.canvasy(0)
                if top < offset:
                    canvas.yview_moveto(top / height)
                elif bottom > offset + visible:
                    canvas.yview_moveto((bottom - visible) / height)

        def wheel(event):
            widget = self.winfo_containing(event.x_root, event.y_root)
            if (widget and str(widget).startswith(str(self.content) + ".")
                    and widget.winfo_class() not in ("Treeview", "Text", "TCombobox")):
                canvas.yview_scroll(-int(event.delta / 120), "units")
                return "break"

        top = self.winfo_toplevel()
        focus_binding = top.bind("<FocusIn>", follow, add="+")
        wheel_binding = top.bind("<MouseWheel>", wheel, add="+")

        def unbind(_):
            top.unbind("<FocusIn>", focus_binding)
            top.unbind("<MouseWheel>", wheel_binding)

        self.bind("<Destroy>", unbind)


def field(parent, row, label, widget):
    ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
    widget.grid(row=row, column=1, sticky="ew", pady=3)
    parent.columnconfigure(1, weight=1)
    return widget

