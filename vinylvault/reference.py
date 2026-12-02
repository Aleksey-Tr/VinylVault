"""Справочники каталога и магазина."""
import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from psycopg import errors, sql

from . import db, ui


FIELDS = {
    "artists": (("name", "Имя", 128, True), ("description", "Описание", None, False)),
    "genres": (("name", "Название", 64, True),),
    "labels": (("name", "Название", 128, True), ("country", "Страна", 64, False),
               ("description", "Описание", None, False)),
    "suppliers": (("name", "Название", 128, True), ("phone", "Телефон", 32, False),
                  ("email", "Эл. почта", 128, False), ("address", "Адрес", None, False)),
    "employees": (("first_name", "Имя", 64, True), ("last_name", "Фамилия", 64, True),
                  ("middle_name", "Отчество", 64, False), ("position", "Должность", 64, True),
                  ("hire_date", "Дата найма (ГГГГ-ММ-ДД)", None, True),
                  ("login", "Роль PostgreSQL", 63, False)),
}
TABS = (
    ("artists", "Исполнители"), ("genres", "Жанры"), ("labels", "Лейблы"),
    ("suppliers", "Поставщики"), ("employees", "Сотрудники"),
)
ALBUMS = {
    "artists": "SELECT album_id, artist_id AS ref_id FROM public.album_artists",
    "genres": "SELECT album_id, genre_id AS ref_id FROM public.album_genres",
    "labels": "SELECT DISTINCT album_id, label_id AS ref_id FROM public.editions",
}


def text_value(value, label, limit, required):
    value = value.strip()
    if required and not value:
        raise ValueError(f"Заполните поле «{label}».")
    if limit is not None and len(value) > limit:
        raise ValueError(f"Поле «{label}» допускает не более {limit} символов.")
    return value or None


def save_record(table, record_id, values, duplicate_message):
    def operation(connection):
        if record_id is None:
            return db.insert(connection, table, values)
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(field)) for field in values
        )
        statement = sql.SQL("UPDATE public.{} SET {} WHERE id = %s").format(
            sql.Identifier(table), assignments
        )
        if not connection.execute(statement, (*values.values(), record_id)).rowcount:
            raise ValueError("Запись была удалена. Обновите список.")
        return record_id

    try:
        return db.write(operation)
    except errors.UniqueViolation as error:
        raise ValueError(duplicate_message) from error


def delete_record(table, record_id):
    if table not in FIELDS:
        raise ValueError("Выберите справочник.")
    def operation(connection):
        statement = sql.SQL("DELETE FROM public.{} WHERE id = %s").format(sql.Identifier(table))
        if not connection.execute(statement, (record_id,)).rowcount:
            raise ValueError("Запись уже удалена. Обновите список.")

    try:
        db.write(operation)
    except (errors.ForeignKeyViolation, errors.RestrictViolation) as error:
        raise ValueError("Запись используется в каталоге или документах магазина и не может быть удалена.") from error


def reference_rows(table):
    if table not in FIELDS:
        raise ValueError("Выберите справочник.")
    if table in ALBUMS:
        return db.query(sql.SQL("""
            SELECT r.*, count(a.id) AS album_count FROM public.{} AS r
            LEFT JOIN ({}) AS rel ON rel.ref_id = r.id
            LEFT JOIN public.albums AS a ON a.id = rel.album_id
            GROUP BY r.id ORDER BY lower(r.name), r.id
        """).format(sql.Identifier(table), sql.SQL(ALBUMS[table])))
    if table == "employees":
        return db.query("""
            SELECT id, first_name, last_name, middle_name, position, hire_date, is_active, login,
                concat_ws(' ', first_name, last_name, middle_name) AS name
            FROM public.employees ORDER BY lower(first_name), lower(last_name), id
        """)
    return db.query(sql.SQL("SELECT * FROM public.{} ORDER BY lower(name), id").format(sql.Identifier(table)))


def linked_albums(table, record_id):
    if table not in ALBUMS:
        raise ValueError("Выберите справочник, связанный с альбомами.")
    return db.query(sql.SQL("""
        SELECT a.id, a.title, a.release_year FROM public.albums AS a
        JOIN ({}) AS rel ON rel.album_id = a.id
        WHERE rel.ref_id = %s ORDER BY lower(a.title), a.id
    """).format(sql.SQL(ALBUMS[table])), (record_id,))


def save_reference(table, record_id, values):
    if table not in FIELDS:
        raise ValueError("Выберите справочник.")
    fields = {key for key, *_ in FIELDS[table]}
    if table == "employees":
        fields.add("is_active")
    if set(values) != fields:
        raise ValueError("Проверьте поля карточки справочника.")
    message = ("Эта роль PostgreSQL уже указана у другого сотрудника."
               if table == "employees" else "Запись с таким названием уже существует.")
    return save_record(table, record_id, values, message)


class ReferencePage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.can_edit = app.permissions.get("reference", False)
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.tabs = {}
        for table, title in TABS:
            tab = ReferenceTab(self.notebook, self, table)
            self.tabs[str(tab)] = tab
            self.notebook.add(tab, text=title)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _: self.refresh())

    def refresh(self):
        tab = self.tabs.get(self.notebook.select())
        if tab is not None:
            tab.refresh()


class ReferenceTab(ttk.Frame):
    def __init__(self, parent, page, table):
        super().__init__(parent, padding=(0, 8))
        self.page = page
        self.table_name = table
        self.rows = []
        self.record = None
        self.current_id = None
        self.adding = False
        self.busy = False
        self.list_version = 0
        self.detail_version = 0
        self.preferred_id = None

        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="Поиск по названию" if table != "employees" else "Поиск по имени").pack(side="left")
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(filters, textvariable=self.search)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=8)
        if page.can_edit:
            self.add = ui.button(filters, "＋ Добавить", self.new_record, True)
            self.add.pack(side="right")

        area = ttk.Frame(self)
        area.pack(fill="both", expand=True)
        left, right = ui.panes(area, 52)
        columns = [("name", "Имя / название", 175)]
        if table in ALBUMS:
            columns.append(("albums", "Альбомов", 85))
        elif table == "employees":
            columns.extend((("position", "Должность", 112), ("active", "Статус", 87)))
        else:
            columns.append(("contact", "Контакт", 135))
        self.listing = ui.Table(left, columns, self.select)
        self.listing.pack(fill="both", expand=True)
        self.listing.tree.bind("<Button-1>", self.block_selection, add="+")
        self.listing.tree.bind("<KeyPress>", self.block_selection, add="+")
        self.count = ttk.Label(left, style="Muted.TLabel")
        self.count.pack(anchor="w", pady=(5, 0))

        self.title = ui.heading(right, "Карточка")
        self.title.pack(anchor="w")
        form = ttk.Frame(right)
        form.pack(fill="x", pady=6)
        self.variables = {}
        self.inputs = []
        for index, (key, label, _, required) in enumerate(FIELDS[table]):
            label = label if required else label + " (необяз.)"
            if key in ("description", "address"):
                widget = tk.Text(form, height=3, width=20, wrap="word", background=ui.BG,
                                 font=("Segoe UI", 10), relief="solid", borderwidth=1)
                self.variables[key] = widget
            else:
                variable = tk.StringVar()
                widget = ttk.Entry(form, textvariable=variable, width=16)
                self.variables[key] = variable
            self.inputs.append(ui.field(form, index, label, widget))
        if table == "employees":
            self.active = tk.BooleanVar(value=True)
            active = ttk.Checkbutton(form, text="Работает", variable=self.active)
            active.grid(row=len(FIELDS[table]), column=1, sticky="w")
            self.inputs.append(active)

        if page.can_edit:
            actions = ttk.Frame(right)
            actions.pack(side="bottom", fill="x", pady=(6, 0))
            self.delete = ui.button(actions, "Удалить", self.remove)
            self.delete.pack(side="right")
            self.save = ui.button(actions, "Сохранить", self.save_record, True)
            self.save.pack(side="left")
            self.cancel = ui.button(actions, "Отмена", self.cancel_edit)
            self.cancel.pack(side="left", padx=5)
        self.link_note = ttk.Label(right, style="Muted.TLabel")
        self.link_note.pack(side="bottom", anchor="w")
        if table in ALBUMS:
            ui.heading(right, "Связанные альбомы").pack(anchor="w", pady=(6, 4))
            self.albums = ui.Table(right, (("title", "Название", 185), ("year", "Год", 60)), height=4)
            self.albums.pack(fill="both", expand=True)
        self.search.trace_add("write", lambda *_: self.render_list())
        self.populate(None)

    def block_selection(self, _):
        if self.busy:
            return "break"

    def refresh(self):
        self.list_version += 1
        version = self.list_version

        def loaded(rows):
            if version == self.list_version:
                self.rows = rows
                self.render_list(refresh_details=True)

        self.page.run(lambda: reference_rows(self.table_name), loaded)

    def render_list(self, refresh_details=False):
        search = self.search.get().strip().casefold()
        rows = [r for r in self.rows if search in r["name"].casefold()]
        self.listing.fill(rows, "id", self.list_values)
        if self.preferred_id is not None:
            iid = str(self.preferred_id)
            self.preferred_id = None
            if iid in self.listing.rows:
                self.listing.tree.selection_set(iid)
                self.listing.tree.see(iid)
        self.count.configure(text=f"Записей: {len(rows)}")
        self.select(self.listing.selected(), refresh_details=refresh_details)

    def list_values(self, row):
        if self.table_name in ALBUMS:
            return row["name"], row["album_count"]
        if self.table_name == "employees":
            return row["name"], row["position"], "Работает" if row["is_active"] else "Неактивен"
        return row["name"], row["phone"] or row["email"]

    def select(self, row, refresh_details=False):
        if self.busy:
            return
        selected = row["id"] if row else None
        if selected == self.current_id:
            if row:
                if row != self.record and not self.form_is_edited():
                    self.populate(row)
                    return
                self.record = row
                self.update_state()
                if refresh_details:
                    self.refresh_links(row)
            return
        self.adding = False
        self.current_id = selected
        self.populate(row)

    def form_is_edited(self):
        if self.record is None:
            return self.adding
        for key, widget in self.variables.items():
            value = widget.get("1.0", "end-1c") if isinstance(widget, tk.Text) else widget.get()
            original = self.record[key]
            if value != (str(original) if original is not None else ""):
                return True
        return self.table_name == "employees" and self.active.get() != self.record["is_active"]

    def populate(self, row):
        self.record = row
        if row:
            title = row["name"]
        elif self.adding:
            title = "Новая запись"
        else:
            title = "Выберите запись"
        self.title.configure(text=title)
        for key, variable in self.variables.items():
            value = row.get(key) if row else None
            if isinstance(variable, tk.Text):
                variable.configure(state="normal")
                variable.delete("1.0", "end")
                if value is not None:
                    variable.insert("1.0", value)
            else:
                variable.set("" if value is None else str(value))
        if self.table_name == "employees":
            self.active.set(row["is_active"] if row else True)
        self.update_state()
        self.refresh_links(row)

    def refresh_links(self, row):
        self.detail_version += 1
        version = self.detail_version
        if self.table_name not in ALBUMS:
            return
        self.albums.fill([], "id", lambda _: ())
        if row:
            def loaded(rows):
                if version == self.detail_version:
                    self.albums.fill(rows, "id", lambda r: (r["title"], r["release_year"] or "—"), select_first=False)

            self.page.run(lambda: linked_albums(self.table_name, row["id"]), loaded)

    def update_state(self):
        self.search_entry.state(["disabled" if self.busy else "!disabled"])
        available = self.page.can_edit and not self.busy and (self.record is not None or self.adding)
        linked = bool(self.record and self.record.get("album_count"))
        self.link_note.configure(text="Запись используется в альбомах." if linked else "")
        for widget in self.inputs:
            widget.configure(state="normal" if available else "disabled")
        if self.page.can_edit:
            for widget, enabled in ((self.add, not self.busy), (self.save, available),
                                    (self.cancel, available),
                                    (self.delete, available and not self.adding and not linked)):
                widget.state(["!disabled" if enabled else "disabled"])

    def new_record(self):
        if not self.page.can_edit or self.busy:
            return
        self.listing.tree.selection_remove(*self.listing.tree.selection())
        self.current_id = None
        self.adding = True
        self.populate(None)
        self.inputs[0].focus_set()

    def cancel_edit(self):
        if self.busy:
            return
        self.adding = False
        self.populate(self.record)

    def save_record(self):
        if not self.page.can_edit or self.busy or (not self.record and not self.adding):
            return
        try:
            values = {}
            for key, label, limit, required in FIELDS[self.table_name]:
                variable = self.variables[key]
                raw = variable.get("1.0", "end-1c") if isinstance(variable, tk.Text) else variable.get()
                values[key] = text_value(raw, label, limit, required)
            if self.table_name == "suppliers" and not (values["phone"] or values["email"]):
                raise ValueError("Укажите телефон или электронную почту поставщика.")
            if self.table_name == "employees":
                try:
                    values["hire_date"] = date.fromisoformat(values["hire_date"])
                except ValueError as error:
                    raise ValueError("Введите дату найма в формате ГГГГ-ММ-ДД.") from error
                values["is_active"] = self.active.get()
        except ValueError as error:
            self.page.error(error)
            return
        record_id = self.current_id
        self.run_write(lambda: save_reference(self.table_name, record_id, values), self.save)

    def remove(self):
        if not self.page.can_edit or self.busy or not self.record or self.record.get("album_count"):
            return
        if messagebox.askyesno("Удалить запись", f"Удалить «{self.record['name']}»?", parent=self):
            record_id = self.current_id
            self.run_write(lambda: delete_record(self.table_name, record_id), self.delete)

    def run_write(self, job, button):
        self.busy = True
        self.update_state()

        def failed(_):
            self.busy = False
            self.update_state()

        def saved(record_id):
            self.busy = False
            self.adding = False
            self.current_id = None
            if record_id is not None:
                self.search.set("")
            self.preferred_id = record_id
            self.populate(None)
            self.refresh()
            self.page.app.changed("catalog", "sales", "delivery", "reports", "audit")

        self.page.run(job, saved, button=button, on_error=failed)
