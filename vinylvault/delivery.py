"""Приёмка, история поставок и общая форма создания издания."""
from decimal import Decimal
from itertools import count
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import db, domain, ui


_draft_album_ids = count(-1, -1)
_EDITION_FIELDS = {
    "catalog_number": str, "release_year": int, "country": str, "format": str,
    "rpm_speed": int, "inch_diameter": int, "disc_count": int, "color": str,
}


def _positive_id(value):
    return type(value) is int and 0 < value <= 2**63 - 1


def _reference(connection, table, value):
    if _positive_id(value):
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Укажите запись справочника или её название.")
    statements = {
        "artists": "SELECT id FROM public.artists WHERE lower(name) = lower(%s) ORDER BY id LIMIT 1",
        "genres": "SELECT id FROM public.genres WHERE lower(name) = lower(%s) ORDER BY id LIMIT 1",
        "labels": "SELECT id FROM public.labels WHERE lower(name) = lower(%s) ORDER BY id LIMIT 1",
    }
    existing = connection.execute(statements[table], (value,)).fetchone()
    return existing["id"] if existing else db.insert(connection, table, {"name": value})


def _create_edition(connection, draft, album_ids=None):
    if not isinstance(draft, dict) or "album_id" not in draft:
        raise ValueError("Проверьте черновик издания.")
    fields = draft.get("fields")
    if not isinstance(fields, dict) or fields.keys() - _EDITION_FIELDS.keys() or any(
        value is not None and type(value) is not _EDITION_FIELDS[name]
        for name, value in fields.items()
    ):
        raise ValueError("Проверьте поля издания.")

    album_id = draft["album_id"]
    draft_id = draft.get("draft_album_id")
    if (album_id is not None and not _positive_id(album_id)) or (
        draft_id is not None and (type(draft_id) is not int or draft_id >= 0)
    ):
        raise ValueError("Проверьте альбом издания.")
    if album_id is None and album_ids is not None and draft_id is not None:
        album_id = album_ids.get(draft_id)
    if album_id is None:
        title = draft.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 256:
            raise ValueError("Укажите название альбома длиной до 256 символов.")
        if any(not isinstance(draft.get(key), (tuple, list)) for key in ("artists", "genres")):
            raise ValueError("Проверьте исполнителей и жанры альбома.")
        album_id = db.insert(connection, "albums", {"title": title})
        if album_ids is not None and draft_id is not None:
            album_ids[draft_id] = album_id
        for table, field, values in (
            ("artists", "artist_id", draft["artists"]),
            ("genres", "genre_id", draft["genres"]),
        ):
            reference_ids = dict.fromkeys(_reference(connection, table, value) for value in values)
            for reference_id in reference_ids:
                db.insert(connection, f"album_{table}", {"album_id": album_id, field: reference_id})
    label_id = _reference(connection, "labels", draft.get("label"))
    return db.insert(connection, "editions", dict(fields, album_id=album_id, label_id=label_id))


def create_edition(draft):
    return db.write(lambda connection: _create_edition(connection, draft))


def save_delivery(supplier_id, employee_id, document, batches):
    """Сохранить партии одной транзакцией и вернуть ID поставки."""
    if not _positive_id(supplier_id) or not _positive_id(employee_id) or (
        not isinstance(batches, (tuple, list)) or not batches
    ):
        raise ValueError("Укажите поставщика и сотрудника и добавьте хотя бы одну партию.")
    if document is not None and (not isinstance(document, str) or len(document) > 64):
        raise ValueError("Номер документа — до 64 символов.")

    def operation(connection):
        delivery_id = None
        created = []
        album_ids = {}
        for batch in batches:
            if not isinstance(batch, dict) or not _positive_id(batch.get("quantity")) or (
                batch["quantity"] > 2**31 - 1
                or not isinstance(batch.get("record_condition"), str)
                or (batch.get("sleeve_condition") is not None
                    and not isinstance(batch["sleeve_condition"], str))
                or any(not isinstance(batch.get(key), (int, Decimal))
                       or isinstance(batch[key], bool) or not Decimal(batch[key]).is_finite()
                       for key in ("purchase_price", "sale_price"))
            ):
                raise ValueError("Проверьте параметры партии.")
            edition_id = batch.get("edition_id")
            if edition_id is None:
                draft = batch.get("edition")
                edition_id = next((key for previous, key in created if previous == draft), None)
                if edition_id is None:
                    edition_id = _create_edition(connection, draft, album_ids)
                    created.append((draft, edition_id))
            elif not _positive_id(edition_id):
                raise ValueError("Укажите издание партии.")
            params = (supplier_id, employee_id, edition_id, batch["quantity"],
                      batch["purchase_price"], batch["sale_price"],
                      batch["record_condition"], batch.get("sleeve_condition"))
            if delivery_id is None:
                result = connection.execute(
                    "CALL public.register_delivery(%s,%s,%s,%s,%s,%s,%s,%s)", params)
            else:
                result = connection.execute(
                    "CALL public.register_delivery(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (*params, delivery_id))
            delivery_id = result.fetchone()["p_delivery_id"]
        connection.execute("UPDATE public.deliveries SET document_number=%s WHERE id=%s",
                           (document, delivery_id))
        return delivery_id

    return db.write(operation)


def _choices(rows, label="name"):
    return [(row["id"], row[label]) for row in rows]


def _edition_references():
    albums = db.query("""
        SELECT a.id, a.title,
            (SELECT string_agg(ar.name, ', ' ORDER BY ar.name, ar.id)
             FROM public.album_artists aa JOIN public.artists ar ON ar.id=aa.artist_id
             WHERE aa.album_id=a.id) AS artists,
            (SELECT string_agg(g.name, ', ' ORDER BY g.name, g.id)
             FROM public.album_genres ag JOIN public.genres g ON g.id=ag.genre_id
             WHERE ag.album_id=a.id) AS genres
        FROM public.albums a ORDER BY a.title, a.id
    """)
    return albums, *(db.query(f"SELECT id, name FROM public.{table} ORDER BY name, id")
                     for table in ("artists", "genres", "labels"))


def _integer(value, label, minimum, maximum, optional=False):
    parsed = domain.number(value, label, minimum=minimum, maximum=maximum, optional=optional)
    if parsed is None:
        return None
    if parsed != int(parsed):
        raise ValueError(f"Введите целое число в поле «{label}».")
    return int(parsed)


def _named_draft(parent, title, maximum, rows, label="name"):
    name = simpledialog.askstring(title, "Название", parent=parent)
    if name is None:
        return None
    name = name.strip()
    if not name or len(name) > maximum:
        messagebox.showwarning(title, f"Введите название длиной до {maximum} символов.", parent=parent)
        return None
    existing = next((row for row in rows if row[label].casefold() == name.casefold()), None)
    if existing is not None:
        if messagebox.askyesno(title, f"Уже есть «{existing[label]}». Использовать эту запись?",
                               parent=parent):
            return existing["id"], existing[label]
        return None
    return name, name


class AlbumLinks(ttk.Frame):
    def __init__(self, parent, rows, create_title, maximum):
        super().__init__(parent)
        self.rows = rows
        self.values = {}
        self.summary = ttk.Label(self, wraplength=320)
        self.summary.pack(fill="x")
        self.tools = ttk.Frame(self)
        self.choice = ui.Choice(self.tools, blank="Выберите", width=16)
        self.choice.fill(_choices(rows))
        self.choice.pack(side="left", fill="x", expand=True)
        ui.button(self.tools, "+", self.add, width=2).pack(side="left", padx=2)
        ui.button(self.tools, "Создать", self.create, width=7).pack(side="left")
        ui.button(self.tools, "−", self.remove, width=2).pack(side="left", padx=(2, 0))
        self.create_title = create_title
        self.maximum = maximum

    def display(self, existing=None):
        self.tools.pack_forget()
        if existing is None:
            self.summary.configure(text=", ".join(self.values.values()) or "—")
            self.tools.pack(fill="x")
        else:
            self.summary.configure(text=existing or "—")

    def add(self):
        key = self.choice.get_key()
        if key is not None:
            self.values[key] = next(row["name"] for row in self.rows if row["id"] == key)
            self.display()

    def create(self):
        pair = _named_draft(self, self.create_title, self.maximum, self.rows)
        if pair:
            self.values[pair[0]] = pair[1]
            self.display()

    def remove(self):
        if not self.values:
            return
        if len(self.values) == 1:
            self.values.clear()
            self.display()
            return
        dialog = tk.Toplevel(self)
        dialog.title("Убрать из альбома")
        dialog.transient(self.winfo_toplevel())
        previous_grab = self.grab_current()
        dialog.grab_set()
        choice = ui.Choice(dialog, width=32)
        choice.fill(self.values.items())
        choice.pack(padx=10, pady=10)

        def finish(remove=False):
            if remove:
                self.values.pop(choice.get_key(), None)
                self.display()
            dialog.destroy()
            if previous_grab and previous_grab.winfo_exists():
                previous_grab.grab_set()

        ui.button(dialog, "Убрать", lambda: finish(True)).pack(pady=(0, 10))
        dialog.protocol("WM_DELETE_WINDOW", finish)


class EditionForm(ttk.Frame):
    def __init__(self, parent, references, batches=()):
        super().__init__(parent)
        self.albums, artists, genres, self.labels = references
        self.albums_by_id = {row["id"]: row for row in self.albums}
        self.album_entries = _choices(self.albums, "title")
        self.pending_albums = {}
        self.local_links = {}
        for batch in batches:
            edition = batch.get("edition", {})
            key = edition.get("draft_album_id")
            if key is not None and key not in self.pending_albums:
                self.pending_albums[key] = edition
                self.album_entries.append((key, edition["title"]))
        self.label_entries = _choices(self.labels)
        self.album = self.reference(0, "Альбом", self.album_entries, self.new_album)
        self.album.bind("<<ComboboxSelected>>", self.show_album)
        self.artists = ui.field(self, 1, "Исполнители",
                                AlbumLinks(self, artists, "Новый исполнитель", 128))
        self.genres = ui.field(self, 2, "Жанры", AlbumLinks(self, genres, "Новый жанр", 64))
        self.label = self.reference(3, "Лейбл", self.label_entries, self.new_label)
        self.fields = {}
        fields = ttk.Frame(self)
        fields.grid(row=4, column=0, columnspan=2, sticky="ew")
        for index, (key, title, options) in enumerate((
            ("catalog_number", "Кат. номер", None),
            ("release_year", "Год издания", None),
            ("country", "Страна", None),
            ("format", "Формат", ("LP", "EP", "Single")),
            ("rpm_speed", "Скорость", ("33", "45", "78")),
            ("inch_diameter", "Диаметр", ("12", "10", "7")),
            ("disc_count", "Дисков", None),
            ("color", "Цвет", None),
        )):
            group = index < 3
            column, row = (index * 5, 0) if group else ((index - 3) * 3, 2)
            span = 5 if group else 3
            ttk.Label(fields, text=title).grid(row=row, column=column, columnspan=span, sticky="w")
            if options:
                widget = ttk.Combobox(fields, values=options, state="readonly", width=6)
                widget.current(0)
            else:
                widget = ttk.Entry(fields, width=9)
                if key == "disc_count":
                    widget.insert(0, "1")
            widget.grid(row=row + 1, column=column, columnspan=span, sticky="ew",
                        padx=(0, 5), pady=(0, 3))
            self.fields[key] = widget
        fields.columnconfigure(tuple(range(15)), weight=1, uniform="edition")
        self.show_album()

    def reference(self, row, label, entries, create):
        frame = ui.field(self, row, label, ttk.Frame(self))
        choice = ui.Choice(frame, blank="Выберите", width=16)
        choice.fill(entries)
        choice.pack(side="left", fill="x", expand=True)
        if entries:
            choice.choose(entries[0][0])
        ui.button(frame, "+ Создать", create).pack(side="left", padx=(5, 0))
        return choice

    def show_album(self, _=None):
        key = self.album.get_key()
        existing = self.albums_by_id.get(key, {})
        for attribute in ("artists", "genres"):
            links = getattr(self, attribute)
            if key in self.local_links:
                links.values = self.local_links[key][attribute]
                links.display()
            elif key in self.pending_albums:
                names = dict(_choices(links.rows))
                values = self.pending_albums[key][attribute]
                links.display(", ".join(str(names.get(value, value)) for value in values) or "—")
            else:
                links.display(existing.get(attribute) or "—")

    def new_album(self):
        title = simpledialog.askstring("Новый альбом", "Название", parent=self)
        if title is None:
            return
        title = title.strip()
        if not title or len(title) > 256:
            messagebox.showwarning("Новый альбом", "Введите название длиной до 256 символов.", parent=self)
            return
        if any(name.casefold() == title.casefold() for _, name in self.album_entries):
            if not messagebox.askyesno("Новый альбом",
                    "Альбом с таким названием уже есть в списке. Создать другой одноимённый альбом?",
                    parent=self):
                return
        key = next(_draft_album_ids)
        self.local_links[key] = {"artists": {}, "genres": {}}
        self.album_entries.append((key, title))
        self.album.fill(self.album_entries)
        self.album.choose(key)
        self.show_album()

    def new_label(self):
        self.new_reference(self.label, self.label_entries, self.labels, "Новый лейбл", 128)

    def new_reference(self, choice, entries, rows, title, maximum, label="name"):
        pair = _named_draft(self, title, maximum, rows, label)
        if pair:
            if pair[0] not in dict(entries):
                entries.append(pair)
                choice.fill(entries)
            choice.choose(pair[0])

    def draft(self):
        album, label = self.album.get_key(), self.label.get_key()
        if album is None or label is None:
            raise ValueError("Укажите альбом и лейбл.")
        fields = {key: control.get().strip() or None for key, control in self.fields.items()}
        fields["release_year"] = _integer(fields["release_year"] or "", "Год издания", 1800, 9999, True)
        fields["disc_count"] = _integer(fields["disc_count"] or "", "Дисков", 1, 32767)
        fields["rpm_speed"] = int(fields["rpm_speed"])
        fields["inch_diameter"] = int(fields["inch_diameter"])
        for key in ("catalog_number", "country", "color"):
            if fields[key] and len(fields[key]) > 64:
                raise ValueError("Каталожный номер, страна и цвет допускают до 64 символов.")
        existing = self.albums_by_id.get(album)
        links = self.pending_albums.get(album, self.local_links.get(album, {}))
        return {"album_id": existing["id"] if existing else None,
                "draft_album_id": None if existing else album,
                "title": dict(self.album_entries)[album],
                "artists": tuple(links.get("artists", ())), "genres": tuple(links.get("genres", ())),
                "label": label, "fields": fields}


def open_edition_editor(page):
    if not page.app.permissions.get("edition"):
        return

    def loaded(references):
        dialog = tk.Toplevel(page)
        dialog.title("Новое издание")
        dialog.transient(page.winfo_toplevel())
        dialog.grab_set()
        form = EditionForm(dialog, references)
        form.pack(fill="x", padx=12, pady=12)
        busy = False

        def close():
            if not busy:
                dialog.destroy()

        def save():
            nonlocal busy
            try:
                draft = form.draft()
            except ValueError as error:
                messagebox.showwarning("Проверьте ввод", str(error), parent=dialog)
                return
            busy = True
            button.state(["disabled"])

            def success(_):
                dialog.destroy()
                page.app.changed("catalog", "delivery", "reference")

            def failure(error):
                nonlocal busy
                busy = False
                messagebox.showerror("Издание", db.error_message(error), parent=dialog)
                if not isinstance(error, db.CommitUnknown):
                    button.state(["!disabled"])

            page.app.worker.run(lambda: create_edition(draft),
                                success, failure, lambda: None)

        button = ui.button(dialog, "Сохранить издание", save, True)
        button.pack(anchor="e", padx=12, pady=(0, 12))
        dialog.protocol("WM_DELETE_WINDOW", close)

    page.run(_edition_references, loaded)


def _receive_data():
    return (
        db.query("SELECT id, name FROM public.suppliers ORDER BY name, id"),
        db.employees(),
        db.query("SELECT edition_id, album_title, artists, catalog_number, format, color "
                 "FROM public.v_catalog ORDER BY album_title, edition_id"),
        _edition_references(),
    )


def _history():
    return db.query("""
        SELECT d.id, d.document_number, d.received_at, s.name AS supplier,
               concat_ws(' ', e.first_name, e.last_name, e.middle_name) AS employee
        FROM public.deliveries d JOIN public.suppliers s ON s.id=d.supplier_id
        JOIN public.employees e ON e.id=d.employee_id ORDER BY d.received_at DESC, d.id DESC
    """)


def _batches(delivery_id):
    if not _positive_id(delivery_id):
        raise ValueError("Укажите номер поставки.")
    return db.query("""
        SELECT di.id, v.album_title, v.catalog_number, di.purchase_price,
               (SELECT count(*) FROM public.copies c WHERE c.delivery_item_id=di.id) AS quantity
        FROM public.delivery_items di JOIN public.v_catalog v ON v.edition_id=di.edition_id
        WHERE di.delivery_id=%s ORDER BY di.id
    """, (delivery_id,))


def _copies(batch_id):
    if not _positive_id(batch_id):
        raise ValueError("Укажите номер партии.")
    return db.query("""
        SELECT id, inventory_code, record_condition, sleeve_condition, sale_price
        FROM public.copies WHERE delivery_item_id=%s ORDER BY id
    """, (batch_id,))


def _labeled(label, widget):
    frame = widget.master
    ttk.Label(frame, text=label).pack(anchor="w")
    widget.pack(fill="x")
    frame.pack(side="left", fill="x", expand=True, padx=(0, 5))
    return widget


class DeliveryPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.writable = app.permissions.get("trade", False)
        self.can_create = app.permissions.get("edition", False)
        self.busy = False
        self.commit_unknown = False
        self.entries = []
        self.editions = []
        self.references = None
        self.edition = None
        self.form = None
        self.active = None
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        self.receive_tab = ttk.Frame(notebook, padding=(0, 7))
        self.history_tab = ttk.Frame(notebook, padding=(0, 7))
        notebook.add(self.receive_tab, text="Принять пластинки")
        notebook.add(self.history_tab, text="История поступлений")
        notebook.enable_traversal()
        self.build_receive()
        self.build_history()
        if not self.writable:
            notebook.select(self.history_tab)
            notebook.tab(self.receive_tab, state="disabled")

    def build_receive(self):
        tab = self.receive_tab
        header = ttk.Frame(tab, style="Card.TFrame", padding=8)
        header.pack(fill="x")
        self.supplier = _labeled("Поставщик",
                                 ui.Choice(ttk.Frame(header), blank="Выберите", width=16))
        self.document = _labeled("Документ", ttk.Entry(ttk.Frame(header), width=16))
        self.staff = _labeled("Сотрудник",
                              ui.Choice(ttk.Frame(header), blank="Выберите", width=16))

        search_bar = ttk.Frame(tab)
        search_bar.pack(fill="x", pady=6)
        self.search = tk.StringVar(self)
        self.search_entry = ttk.Entry(search_bar, textvariable=self.search)
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.new_button = ui.button(search_bar, "+ Новое издание", self.new_edition)
        self.new_button.pack(side="right", padx=(6, 0))
        ttk.Label(tab, text="Поиск по названию альбома, исполнителю или каталожному номеру",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 5))
        self.search.trace_add("write", self.filter_editions)

        footer = ttk.Frame(tab)
        footer.pack(side="bottom", fill="x", pady=(7, 0))
        self.cancel_button = ui.button(footer, "Отмена", self.cancel)
        self.cancel_button.pack(side="right", padx=(6, 0))
        self.receive_button = ui.button(footer, "Принять поставку", self.receive, True)
        self.receive_button.pack(side="right")
        ttk.Label(footer, text="Инвентарные коды присваиваются автоматически",
                  style="Muted.TLabel").pack(side="left")

        area = ttk.Frame(tab)
        area.pack(fill="both", expand=True)
        left, right = ui.panes(area, 60)
        self.results = ttk.Frame(left)
        self.results.pack(fill="both", expand=True)
        self.matches = ui.Table(self.results, [
            ("title", "Альбом", 130), ("artist", "Исполнители", 110),
            ("number", "Кат. номер", 85), ("variant", "Издание", 85)])
        self.matches.pack(fill="both", expand=True)
        self.matches.tree.bind("<Double-1>", lambda _: self.select_edition())
        self.pick_button = ui.button(self.results, "Выбрать издание", self.select_edition)
        self.pick_button.pack(anchor="w", pady=(5, 0))
        self.editor = ui.Scroller(left)
        self.batch_actions = ttk.Frame(left)
        self.repeat_button = ui.button(self.batch_actions, "Повторить параметры", self.repeat)
        self.repeat_button.pack(side="left")
        self.add_button = ui.button(self.batch_actions, "+ Добавить в поставку", self.add, True)
        self.add_button.pack(side="left", padx=5)
        self.discard_button = ui.button(self.batch_actions, "Отмена", self.close_batch)
        self.discard_button.pack(side="left")

        ui.heading(right, "В поставке").pack(anchor="w", pady=(0, 6))
        self.listing = ui.Table(right, [
            ("title", "Альбом / издание", 145), ("quantity", "Шт.", 45),
            ("cost", "Закупка", 85)], height=6)
        self.remove_button = ui.button(right, "Убрать партию", self.remove)
        self.total = ttk.Label(right)
        self.total.pack(side="bottom", anchor="w")
        self.remove_button.pack(side="bottom", anchor="w", pady=4)
        self.listing.pack(fill="both", expand=True)
        self.show_entries()

    def build_history(self):
        tab = self.history_tab
        self.documents = ui.Table(tab, [
            ("id", "№", 45), ("date", "Принято", 125), ("document", "Документ", 120),
            ("supplier", "Поставщик", 130), ("employee", "Сотрудник", 150)],
            self.select_document, height=5)
        self.documents.pack(fill="both", expand=True, pady=(0, 6))
        details = ttk.Frame(tab)
        details.pack(fill="both", expand=True)
        left, right = ui.panes(details, 50)
        ui.heading(left, "Партии").pack(anchor="w")
        self.history_batches = ui.Table(left, [
            ("title", "Альбом", 110), ("catalog", "Кат. номер", 85),
            ("quantity", "Шт.", 45), ("price", "Закупка за шт.", 110)],
            self.select_batch, height=4)
        self.history_batches.pack(fill="both", expand=True)
        ui.heading(right, "Экземпляры").pack(anchor="w")
        self.history_copies = ui.Table(right, [
            ("inventory", "Код", 85), ("record", "Пластинка", 80), ("sleeve", "Конверт", 70),
            ("price", "Цена", 80)], height=4)
        self.history_copies.pack(fill="both", expand=True)

    def refresh(self):
        if self.writable:
            self.run(_receive_data, self.load_receive)
        self.run(_history, lambda rows: self.documents.fill(rows, "id", lambda row: (
            row["id"], domain.when(row["received_at"]), row["document_number"] or "—",
            row["supplier"], row["employee"])))

    def load_receive(self, data):
        suppliers, staff, self.editions, self.references = data
        self.supplier.fill(_choices(suppliers))
        self.staff.fill(_choices(staff))
        self.filter_editions()
        self.update_buttons()

    def filter_editions(self, *_):
        needle = self.search.get().strip().casefold()
        rows = [row for row in self.editions if any(
            needle in (row[key] or "").casefold()
            for key in ("album_title", "artists", "catalog_number"))]
        self.matches.fill(rows, "edition_id", lambda row: (
            row["album_title"], row["artists"] or "—", row["catalog_number"] or "—",
            " · ".join(filter(None, (row["format"], row["color"])))))

    def select_document(self, row):
        self.history_batches.fill([], "id", lambda row: ())
        self.history_copies.fill([], "id", lambda row: ())
        if row is None:
            return

        def loaded(rows):
            if self.documents.selected() == row:
                self.history_batches.fill(rows, "id", lambda batch: (
                    batch["album_title"], batch["catalog_number"] or "—",
                    batch["quantity"], domain.money(batch["purchase_price"])))

        self.run(lambda: _batches(row["id"]), loaded)

    def select_batch(self, row):
        self.history_copies.fill([], "id", lambda row: ())
        if row is None:
            return

        def loaded(rows):
            if self.history_batches.selected() == row:
                self.history_copies.fill(rows, "id", lambda copy: (
                    copy["inventory_code"], copy["record_condition"], copy["sleeve_condition"] or "—",
                    domain.money(copy["sale_price"])))

        self.run(lambda: _copies(row["id"]), loaded)

    def select_edition(self):
        row = self.matches.selected()
        if row and not self.busy and self.writable:
            self.open_batch(row)

    def new_edition(self):
        if not self.busy and self.writable and self.can_create and self.references and self.active is None:
            self.open_batch(None)

    def open_batch(self, edition):
        self.results.pack_forget()
        self.batch_actions.pack(side="bottom", fill="x", pady=(5, 0))
        self.editor.pack(fill="both", expand=True)
        self.edition = edition
        panel = self.editor.content
        self.active = ttk.Frame(panel)
        self.active.pack(fill="x")
        title = edition["album_title"] if edition else "Новое издание"
        ui.heading(self.active, title).pack(anchor="w")
        if edition is None:
            ttk.Label(self.active, text="Будет создано при приёмке", style="Muted.TLabel").pack(anchor="w")
            self.form = EditionForm(self.active, self.references, self.entries)
            self.form.pack(fill="x", pady=(3, 5))
        else:
            ttk.Label(self.active, text=" · ".join(filter(None, (edition["artists"],
                                                               edition["catalog_number"])))).pack(anchor="w")
        ui.heading(self.active, "Экземпляры").pack(anchor="w")
        params = ttk.Frame(self.active)
        params.pack(fill="x", pady=(0, 4))
        self.batch_fields = {}
        for index, (key, label) in enumerate((
            ("quantity", "Количество"), ("purchase_price", "Закупка за шт."),
            ("sale_price", "Продажа за шт."), ("record_condition", "Пластинка"),
            ("sleeve_condition", "Конверт"),
        )):
            ttk.Label(params, text=label).grid(row=0, column=index, padx=(0, 5), sticky="w")
            params.columnconfigure(index, weight=1)
            if index < 3:
                control = ttk.Entry(params, width=6)
                if index == 0:
                    control.insert(0, "1")
            else:
                conditions = domain.CONDITIONS if index == 3 else ("Без конверта", *domain.CONDITIONS)
                control = ttk.Combobox(params, values=conditions, state="readonly", width=6)
                control.current(0)
            control.grid(row=1, column=index, sticky="ew", padx=(0, 5))
            self.batch_fields[key] = control
        self.update_buttons()

    def repeat(self):
        if self.busy or not self.entries:
            return
        last = self.entries[-1]
        for key, control in self.batch_fields.items():
            value = last[key]
            if isinstance(control, ttk.Combobox):
                control.set(value or "Без конверта")
            else:
                control.delete(0, "end")
                control.insert(0, str(value))

    def close_batch(self):
        if self.busy or self.active is None:
            return
        self.active.destroy()
        self.active = self.form = self.edition = None
        self.editor.pack_forget()
        self.batch_actions.pack_forget()
        self.results.pack(fill="both", expand=True)
        self.update_buttons()

    def add(self):
        if self.busy or self.active is None:
            return False
        values = {key: control.get() for key, control in self.batch_fields.items()}
        try:
            values["quantity"] = _integer(values["quantity"], "Количество", 1, 2147483647)
            for key, label in (("purchase_price", "Закупка за шт."), ("sale_price", "Продажа за шт.")):
                values[key] = domain.number(values[key], label, minimum=0, maximum=Decimal("9999999999.99"),
                                            cents=True)
            if self.edition:
                values["edition_id"] = self.edition["edition_id"]
                title = self.edition["album_title"]
                number = self.edition["catalog_number"]
            else:
                values["edition"] = self.form.draft()
                title = values["edition"]["title"]
                number = values["edition"]["fields"]["catalog_number"]
        except ValueError as error:
            self.error(error)
            return False
        if values["sleeve_condition"] == "Без конверта":
            values["sleeve_condition"] = None
        values["title"] = " · ".join(filter(None, (title, number)))
        self.entries.append(values)
        self.close_batch()
        self.show_entries()
        return True

    def show_entries(self):
        self.listing.fill([dict(batch, index=index) for index, batch in enumerate(self.entries)],
                          "index", lambda batch: (batch["title"], batch["quantity"],
                                                  domain.money(batch["purchase_price"] * batch["quantity"])))
        count = sum(batch["quantity"] for batch in self.entries)
        total = sum(batch["purchase_price"] * batch["quantity"] for batch in self.entries)
        self.total.configure(text=f"Партий: {len(self.entries)}  ·  Экземпляров: {count}\n"
                                  f"Закупка: {domain.money(total)}")
        self.update_buttons()

    def remove(self):
        row = self.listing.selected()
        if row is not None and not self.busy:
            del self.entries[row["index"]]
            self.show_entries()

    def update_buttons(self):
        editable = self.writable and not self.busy
        for button, available in (
            (self.receive_button, not self.commit_unknown and (self.entries or self.active)),
            (self.cancel_button, True),
            (self.remove_button, self.entries),
            (self.pick_button, self.active is None),
            (self.new_button, self.can_create and self.references and self.active is None),
        ):
            button.state(["!disabled" if editable and available else "disabled"])
        self.search_entry.state(["!disabled" if editable and self.active is None else "disabled"])
        for control in (self.supplier, self.document, self.staff):
            control.state(["!disabled" if editable else "disabled"])
        if self.active is not None:
            self.repeat_button.state(["!disabled" if editable and self.entries else "disabled"])

    def clear(self):
        self.close_batch()
        self.commit_unknown = False
        self.entries.clear()
        self.supplier.choose(None)
        self.staff.choose(None)
        self.document.delete(0, "end")
        self.search.set("")
        self.show_entries()

    def cancel(self):
        if not self.busy and messagebox.askyesno(
            "Отмена поставки", "Удалить черновик поставки?", parent=self
        ):
            self.clear()

    def receive(self):
        if self.busy or self.commit_unknown or not self.writable:
            return
        supplier, staff = self.supplier.get_key(), self.staff.get_key()
        document = self.document.get().strip() or None
        if not supplier or not staff or (document and len(document) > 64):
            self.error(ValueError("Укажите поставщика и сотрудника. Номер документа — до 64 символов."))
            return
        if self.active is not None:
            choice = messagebox.askyesnocancel(
                "Незавершённая партия",
                "Добавить открытую партию?\nДа — добавить, Нет — отбросить, Отмена — продолжить ввод.",
                parent=self)
            if choice is None or (choice and not self.add()):
                return
            if not choice:
                self.close_batch()
        if not self.entries:
            self.error(ValueError("Добавьте хотя бы одну партию."))
            return
        batches = tuple(self.entries)
        self.busy = True
        self.update_buttons()

        def saved(delivery_id):
            self.busy = False
            self.update_buttons()
            self.clear()
            self.app.changed("catalog", "delivery", "sales", "reference", "reports", "audit")
            messagebox.showinfo("Поставка принята", f"Сохранена поставка № {delivery_id}.", parent=self)

        def failed(error):
            self.busy = False
            self.commit_unknown = isinstance(error, db.CommitUnknown)
            self.update_buttons()
            messagebox.showerror("Приёмка", db.error_message(error), parent=self)

        self.run(lambda: save_delivery(supplier, staff, document, batches), saved, on_error=failed)
