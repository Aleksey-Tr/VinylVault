"""Каталог изданий, физические экземпляры и переоценка."""
from decimal import Decimal
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import db, ui
from .domain import STATUSES, money, number, rounded

COPY_QUERY = """
    SELECT c.*, v.edition_id, v.album_title, v.artists, v.catalog_number
    FROM public.copies c
    JOIN public.delivery_items di ON di.id = c.delivery_item_id
    JOIN public.v_catalog v ON v.edition_id = di.edition_id
"""
COPY_COLS = (
    ("inventory_code", "Инв. код", 107), ("record_condition", "Диск", 55),
    ("sleeve_condition", "Конверт", 65), ("sale_price", "Цена", 90), ("status", "Статус", 108),
)


def copy_values(row):
    return (row["inventory_code"], row["record_condition"], row["sleeve_condition"] or "—",
            money(row["sale_price"]), STATUSES[row["status"]])


def load_catalog():
    return (
        db.query("""SELECT v.*, ARRAY(SELECT ag.genre_id FROM public.album_genres ag
                    WHERE ag.album_id = v.album_id) AS genre_ids
                    FROM public.v_catalog v ORDER BY album_title, edition_id"""),
        db.query(COPY_QUERY + " ORDER BY c.inventory_code"),
        db.query("SELECT id, name FROM public.genres ORDER BY name"),
    )


def reprice_copies(codes, percent, prices):
    if not isinstance(codes, (list, tuple)) or not isinstance(prices, (list, tuple)) or (
        not codes or len(codes) != len(prices)
        or any(not isinstance(code, str) or not code or len(code) > 32 for code in codes)
        or any(not isinstance(price, Decimal) or not price.is_finite() for price in prices)
        or not isinstance(percent, Decimal) or not percent.is_finite()
    ):
        raise ValueError("Проверьте параметры переоценки.")
    codes = list(codes)

    def operation(connection):
        connection.execute("CALL public.adjust_copy_prices(%s, %s)", (codes, percent))
        actual = connection.execute(
            "SELECT inventory_code, sale_price FROM public.copies "
            "WHERE inventory_code = ANY(%s)", (codes,)
        ).fetchall()
        if {row["inventory_code"]: row["sale_price"] for row in actual} != dict(zip(codes, prices)):
            raise ValueError("Цена изменилась. Откройте предварительный просмотр заново.")

    return db.write(operation)


class CatalogPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.editions, self.copies = [], []
        self.by_id = {}
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        edition_tab = ttk.Frame(self.notebook, padding=(0, 8))
        copy_tab = ttk.Frame(self.notebook, padding=(0, 8))
        self.notebook.add(edition_tab, text="Издания")
        self.notebook.add(copy_tab, text="Экземпляры")
        self.notebook.enable_traversal()

        filters = ttk.Frame(edition_tab)
        filters.pack(fill="x", pady=(0, 7))
        self.search = tk.StringVar()
        ttk.Label(filters, text="Поиск").pack(side="left", padx=(0, 6))
        ttk.Entry(filters, textvariable=self.search, width=25).pack(side="left", fill="x", expand=True)
        self.genre = ui.Choice(filters, blank="Все жанры", width=13)
        self.genre.pack(side="left", padx=5)
        self.format = ui.Choice(filters, blank="Все форматы", width=14)
        self.format.fill((x, x) for x in ("LP", "EP", "Single"))
        self.format.pack(side="left", padx=5)
        self.stock = tk.BooleanVar()
        ttk.Checkbutton(filters, text="В наличии", variable=self.stock).pack(side="left", padx=5)
        if app.permissions.get("edition"):
            ui.button(filters, "Добавить издание", self.add_edition, True).pack(side="right", padx=(5, 0))

        area = ttk.Frame(edition_tab)
        area.pack(expand=True, fill="both")
        left, right = ui.panes(area, 53)
        self.edition_table = ui.Table(left, (
            ("album", "Альбом", 167), ("artists", "Исполнители", 175), ("edition", "Издание", 144),
            ("stock", "В наличии", 78),
        ), self.select_edition)
        self.edition_table.pack(fill="both", expand=True)
        self.detail, self.edition_copies = self.card(right)

        copy_filters = ttk.Frame(copy_tab)
        copy_filters.pack(fill="x", pady=(0, 7))
        ttk.Label(copy_filters, text="Инвентарный код").pack(side="left", padx=(0, 8))
        self.copy_search = tk.StringVar()
        ttk.Entry(copy_filters, textvariable=self.copy_search).pack(side="left", fill="x", expand=True)
        copy_area = ttk.Frame(copy_tab)
        copy_area.pack(expand=True, fill="both")
        left, right = ui.panes(copy_area, 55)
        self.copy_table = ui.Table(left, (
            ("album", "Альбом", 144), *COPY_COLS,
        ), self.select_copy)
        self.copy_table.pack(fill="both", expand=True)
        self.copy_detail, self.copy_details_table = self.card(right)

        for variable in (self.search, self.copy_search, self.stock):
            variable.trace_add("write", lambda *_: self.render())
        for choice in (self.genre, self.format):
            choice.bind("<<ComboboxSelected>>", lambda _: self.render())

    def card(self, parent):
        card = ttk.Frame(parent)
        card.pack(fill="x", pady=(0, 10))
        cover = tk.Canvas(card, width=104, height=104, highlightthickness=0, background=ui.SELECT)
        for radius, color in [(37, ui.INK), (29, "#554153"), (24, ui.INK), (14, ui.BERRY), (3, ui.SELECT)]:
            cover.create_oval(52-radius, 52-radius, 52+radius, 52+radius, fill=color, outline="")
        cover.pack(side="left", anchor="n", padx=(0, 10))
        metadata = ttk.Frame(card)
        metadata.pack(side="left", fill="x", expand=True)
        title = ui.heading(metadata, "Выберите издание")
        title.configure(wraplength=300)
        title.pack(anchor="w")
        detail = ttk.Label(metadata, wraplength=300, justify="left")
        detail.pack(anchor="w")
        ui.heading(parent, "Экземпляры").pack(anchor="w", pady=(0, 6))
        table = ui.Table(parent, COPY_COLS, height=3, multiple=True)
        actions = ttk.Frame(parent)
        sale_button = ui.button(actions, "В продажу", lambda: self.sell(table), True)
        price_button = ui.button(actions, "Изменить цену", lambda: self.reprice(table))
        if self.app.permissions.get("trade"):
            sale_button.pack(side="left", padx=(0, 6))
        if self.app.permissions.get("reprice"):
            price_button.pack(side="left")
        actions.pack(side="bottom", fill="x", pady=(7, 0))
        table.pack(fill="both", expand=True)
        return (title, detail), table

    def add_edition(self):
        from .delivery import open_edition_editor

        open_edition_editor(self)

    def set_detail(self, labels, row):
        title, label = labels
        if row is None:
            title.configure(text="Выберите издание")
            label.configure(text="")
            return
        title.configure(text=row["album_title"])
        label.configure(text=(
            f"{row['artists'] or '—'}\n"
            f"Жанры: {row['genres'] or '—'}\nЛейбл: {row['label_name']}\n"
            f"Кат. номер: {row['catalog_number'] or '—'}\n"
            f"{row['edition_year'] or '—'} · {row['country'] or '—'}\n"
            f"{row['format']} · {row['rpm_speed']} об/мин · {row['inch_diameter']}″ · "
            f"{row['disc_count']} диск(ов)\nЦвет: {row['color'] or '—'}"
        ))

    def select_edition(self, row):
        self.set_detail(self.detail, row)
        copies = [c for c in self.copies if row and c["edition_id"] == row["edition_id"]]
        self.edition_copies.fill(copies, "id", copy_values)

    def select_copy(self, row):
        self.set_detail(self.copy_detail, self.by_id.get(row["edition_id"]) if row else None)
        self.copy_details_table.fill([row] if row else [], "id", copy_values)

    def refresh(self):
        self.run(load_catalog, self.loaded)

    def loaded(self, data):
        self.editions, self.copies, genres = data
        self.by_id = {row["edition_id"]: row for row in self.editions}
        self.genre.fill((row["id"], row["name"]) for row in genres)
        self.render()

    def render(self):
        search = self.search.get().strip().casefold()
        genre = self.genre.get_key()
        fmt = self.format.get_key()
        rows = [r for r in self.editions
                if any(search in (r[k] or "").casefold() for k in ("album_title", "artists", "catalog_number"))
                and (genre is None or genre in r["genre_ids"])
                and (fmt is None or r["format"] == fmt)
                and (not self.stock.get() or r["in_stock_count"])]
        self.edition_table.fill(rows, "edition_id", lambda r: (
            r["album_title"], r["artists"] or "—",
            f"{r['catalog_number'] or '—'} · {r['edition_year'] or '—'} · {r['format']}",
            r["in_stock_count"],
        ))
        self.select_edition(self.edition_table.selected())
        copy_search = self.copy_search.get().strip().casefold()
        self.copy_table.fill([r for r in self.copies if copy_search in r["inventory_code"].casefold()],
                             "id", lambda r: (r["album_title"], *copy_values(r)))
        self.select_copy(self.copy_table.selected())
        self.status.set(f"Изданий: {len(rows)} · В наличии: {sum(r['in_stock_count'] for r in rows)}"
                        if rows else "По фильтрам изданий не найдено.")

    def selected_stock(self, table):
        rows = table.selected_rows()
        if not rows or any(row["status"] != "in_stock" for row in rows):
            self.error(ValueError("Выберите экземпляры в наличии."))
            return []
        return rows

    def sell(self, table):
        copies = self.selected_stock(table)
        if copies:
            page = self.app.show("sales")
            if page:
                page.add_copies(copies)

    def reprice(self, table):
        rows = self.selected_stock(table)
        if not rows:
            return
        raw = simpledialog.askstring("Изменить цену", "Процент переоценки", parent=self)
        if raw is None:
            return
        try:
            percent = number(raw, "Процент", minimum=-100)
            if percent in (-100, 0):
                raise ValueError("Процент должен быть больше −100 и отличаться от нуля.")
            prices = [rounded(row["sale_price"] * (1 + percent / 100)) for row in rows]
            if any(price > Decimal("9999999999.99") for price in prices):
                raise ValueError("Новая цена превышает предел PostgreSQL.")
        except (ValueError, ArithmeticError) as error:
            self.error(error)
            return
        preview = tk.Toplevel(self)
        preview.title("Предварительный просмотр")
        preview.transient(self.winfo_toplevel())
        preview.grab_set()
        body = ttk.Frame(preview, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Изменение цены: {percent}%").pack(anchor="w")
        table_preview = ui.Table(body, (("code", "Экземпляр", 130), ("old", "Текущая", 130),
                                        ("new", "Новая", 130)), height=min(8, len(rows)))
        table_preview.pack(fill="both", expand=True, pady=8)
        table_preview.fill(list(zip_prices(rows, prices)), "id", lambda r: (
            r["inventory_code"], money(r["sale_price"]), money(r["new_price"])))
        codes = [row["inventory_code"] for row in rows]

        def save():
            def saved(_):
                preview.destroy()
                self.app.changed("catalog", "sales", "audit")

            self.run(lambda: reprice_copies(codes, percent, prices), saved, button=confirm,
                     on_error=lambda _: self.refresh())

        confirm = ui.button(body, "Подтвердить", save, True)
        confirm.pack(side="left")
        ui.button(body, "Отмена", preview.destroy).pack(side="left", padx=6)


def zip_prices(rows, prices):
    for row, price in zip(rows, prices):
        yield {**row, "new_price": price}

