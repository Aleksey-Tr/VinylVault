"""Просмотр журналов изменений PostgreSQL."""
import json
import tkinter as tk
from tkinter import ttk

from psycopg import sql

from . import db, ui
from .domain import period, when


PAGE_SIZE = 150


def log_rows(kind, start, end, role, operation, object_name, before=None):
    if kind not in ("dml", "ddl"):
        raise ValueError("Выберите журнал изменений.")
    operation_column = "operation" if kind == "dml" else "command_tag"
    if kind == "dml":
        display_columns = sql.SQL(
            "operation, schema_name, table_name, "
            "coalesce(new_row->>'id', old_row->>'id') AS record_id"
        )
        object_expression = sql.SQL("concat_ws('.', schema_name, table_name)")
    else:
        display_columns = sql.SQL("command_tag, object_identity, event_type, object_type, schema_name, original_drop")
        object_expression = sql.SQL("coalesce(object_identity, '')")
    cursor_time, cursor_id = before or (None, None)
    statement = sql.SQL("""
        SELECT id, occurred_at, login_role, {} FROM audit.{}
        WHERE (%s::date IS NULL OR (occurred_at AT TIME ZONE 'Asia/Vladivostok')::date >= %s)
          AND (%s::date IS NULL OR (occurred_at AT TIME ZONE 'Asia/Vladivostok')::date <= %s)
          AND strpos(lower(login_role::text), lower(%s)) > 0
          AND strpos(lower({}::text), lower(%s)) > 0
          AND strpos(lower({}), lower(%s)) > 0
          AND (%s::timestamptz IS NULL OR (occurred_at, id) < (%s, %s))
        ORDER BY occurred_at DESC, id DESC LIMIT %s
    """).format(display_columns, sql.Identifier(kind + "_log"),
                sql.Identifier(operation_column), object_expression)
    return db.query(statement, (start, start, end, end, role, operation, object_name,
                                cursor_time, cursor_time, cursor_id, PAGE_SIZE + 1))


def row_snapshots(record_id):
    rows = db.query("SELECT old_row, new_row FROM audit.dml_log WHERE id = %s", (record_id,))
    return rows[0] if rows else None


class AuditPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.tabs = []
        for kind, title in (("dml", "Изменения данных"), ("ddl", "Изменения структуры")):
            tab = LogTab(self.notebook, self, kind)
            self.tabs.append(tab)
            self.notebook.add(tab, text=title)
        self.notebook.enable_traversal()
        self.notebook.bind("<<NotebookTabChanged>>", lambda _: self.refresh())

    def refresh(self):
        if self.app.permissions.get("audit") and self.notebook.select():
            self.tabs[self.notebook.index("current")].load()


class LogTab(ttk.Frame):
    def __init__(self, parent, page, kind):
        super().__init__(parent, padding=(0, 8))
        self.page, self.kind = page, kind
        self.version = 0
        self.detail_version = 0
        self.filters = ()
        self.pages = [None]
        self.next_cursor = None
        form = ttk.Frame(self, padding=6, style="Card.TFrame")
        form.pack(fill="x")
        self.fields = []
        for col, (title, width) in enumerate((
            ("С (ГГГГ-ММ-ДД)", 12), ("По (ГГГГ-ММ-ДД)", 12), ("Роль", 15),
            ("Операция" if kind == "dml" else "Команда", 14), ("Таблица" if kind == "dml" else "Объект", 18),
        )):
            ttk.Label(form, text=title).grid(row=0, column=col, sticky="w", padx=3)
            field = ttk.Entry(form, width=width)
            field.grid(row=1, column=col, sticky="ew", padx=3, pady=(3, 0))
            field.bind("<Return>", lambda _: self.load())
            form.columnconfigure(col, weight=1)
            self.fields.append(field)
        ui.button(form, "Показать", self.load, True).grid(row=1, column=5, padx=4)
        ttk.Label(self, text="Время Владивостока", style="Muted.TLabel").pack(anchor="w", pady=(4, 8))

        columns = (
            ("time", "Время", 153), ("role", "Роль PostgreSQL", 150),
            ("op", "Операция" if kind == "dml" else "Команда", 155), ("object", "Объект", 260),
            ("detail", "ID строки" if kind == "dml" else "Событие", 130),
        )
        self.table = ui.Table(self, columns, self.select_row, height=4 if kind == "dml" else 6)
        self.table.pack(fill="both", expand=kind == "ddl")
        paging = ttk.Frame(self)
        paging.pack(fill="x", pady=(4, 0))
        self.previous_button = ui.button(paging, "Назад", self.previous_page)
        self.previous_button.pack(side="left")
        self.page_number = ttk.Label(paging)
        self.page_number.pack(side="left", padx=8)
        self.next_button = ui.button(paging, "Далее", self.next_page)
        self.next_button.pack(side="left")
        self.detail = ui.heading(self, "Подробности события")
        self.detail.pack(anchor="w", pady=(10, 4))
        if kind == "dml":
            frames = ttk.Frame(self)
            frames.pack(fill="both", expand=True)
            left, right = ui.panes(frames, 50)
            self.before = self.json_view(left, "До изменения")
            self.after = self.json_view(right, "После изменения")
        else:
            self.structure = ttk.Label(self, text="Выберите событие", justify="left", wraplength=770)
            self.structure.pack(fill="x", pady=6)

    def json_view(self, parent, label):
        ttk.Label(parent, text=label).grid(row=0, column=0, sticky="w")
        text = tk.Text(parent, height=6, width=28, wrap="word", background=ui.SURFACE,
                       foreground=ui.INK, font=("Consolas", 10), state="disabled", takefocus=True)
        scroll = ttk.Scrollbar(parent, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.grid(row=1, column=0, sticky="nsew")
        scroll.grid(row=1, column=1, sticky="ns")
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        return text

    def load(self):
        try:
            start, end = period(self.fields[0].get(), self.fields[1].get())
        except ValueError as error:
            self.page.error(error)
            return
        self.filters = (start, end, *(field.get().strip() for field in self.fields[2:]))
        self.pages = [None]
        self.load_page()

    def previous_page(self):
        if len(self.pages) > 1:
            self.pages.pop()
            self.load_page()

    def next_page(self):
        if self.next_cursor:
            self.pages.append(self.next_cursor)
            self.load_page()

    def load_page(self):
        self.version += 1
        version = self.version
        filters, cursor = self.filters, self.pages[-1]
        self.next_cursor = None
        for control in (self.previous_button, self.next_button):
            control.state(["disabled"])
        self.page_number.configure(text=f"Страница {len(self.pages)}")

        def loaded(rows):
            if version != self.version:
                return
            if len(rows) > PAGE_SIZE:
                rows = rows[:PAGE_SIZE]
                self.next_cursor = (rows[-1]["occurred_at"], rows[-1]["id"])
                self.next_button.state(["!disabled"])
            if len(self.pages) > 1:
                self.previous_button.state(["!disabled"])
            self.table.fill(rows, "id", self.values)
            self.select_row(self.table.selected())
            self.page.status.set(f"На странице: {len(rows)} · Только чтение" if rows
                                 else "Событий по заданным фильтрам нет.")

        self.page.run(lambda: log_rows(self.kind, *filters, before=cursor), loaded)

    def values(self, row):
        common = (when(row["occurred_at"]), row["login_role"])
        if self.kind == "dml":
            return (*common, row["operation"], f"{row['schema_name']}.{row['table_name']}",
                    row["record_id"] or "—")
        return (*common, row["command_tag"], row["object_identity"] or "—", row["event_type"])

    def select_row(self, row):
        self.detail.configure(text=f"Событие №{row['id']} · {when(row['occurred_at'])}"
                              if row else "Подробности события")
        if self.kind == "dml":
            self.detail_version += 1
            version = self.detail_version
            self.show_snapshots(None, "Загрузка…" if row else "Выберите событие.")
            if row:
                def loaded(snapshots):
                    if version == self.detail_version:
                        self.show_snapshots(snapshots, "Снимок отсутствует.")

                def failed(error):
                    if version == self.detail_version:
                        self.show_snapshots(None, db.error_message(error))

                self.page.app.worker.run(lambda: row_snapshots(row["id"]), loaded, failed, lambda: None)
        elif row:
            original = row["original_drop"]
            deletion = f"\nИсходное удаление: {'Да' if original else 'Нет'}" if original is not None else ""
            self.structure.configure(text=f"{row['command_tag']} · {row['object_type'] or '—'}\n"
                                          f"Объект: {row['object_identity'] or '—'}\n"
                                          f"Схема: {row['schema_name'] or '—'}{deletion}")
        else:
            self.structure.configure(text="Выберите событие")

    def show_snapshots(self, snapshots, empty):
        for widget, field in ((self.before, "old_row"), (self.after, "new_row")):
            snapshot = snapshots[field] if snapshots else None
            text = json.dumps(snapshot, ensure_ascii=False, indent=2) if snapshot is not None else empty
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", text)
            widget.configure(state="disabled")

