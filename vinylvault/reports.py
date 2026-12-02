"""Отчёт по датам продажи и возврата во Владивостоке."""
import tkinter as tk
from tkinter import ttk

from . import db, ui
from .domain import money, period


def sales_report(start=None, end=None, edition_id=None):
    rows = db.query("""
        SELECT * FROM public.v_sales_report
        WHERE (%s::date IS NULL OR report_date >= %s)
          AND (%s::date IS NULL OR report_date <= %s)
          AND (%s::bigint IS NULL OR edition_id = %s)
        ORDER BY report_date, album_title, edition_id
    """, (start, start, end, end, edition_id, edition_id))
    return rows, {
        key: sum(row[key] for row in rows)
        for key in ("sold_count", "returned_count", "sales_amount", "returns_amount", "net_revenue")
    }


def report_editions():
    return db.query("SELECT * FROM public.v_catalog ORDER BY album_title, edition_id")


class ReportsPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.version = 0
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        page = ttk.Frame(self.notebook, padding=(0, 8))
        self.notebook.add(page, text="Продажи и возвраты")

        filters = ttk.Frame(page, padding=(8, 6), style="Card.TFrame")
        filters.pack(fill="x", pady=(0, 10))
        self.start, self.end = tk.StringVar(), tk.StringVar()
        ttk.Label(filters, text="Период (ГГГГ-ММ-ДД)").grid(row=0, column=0, padx=(0, 8))
        for index, variable in enumerate((self.start, self.end), start=1):
            entry = ttk.Entry(filters, textvariable=variable, width=12)
            entry.grid(row=0, column=index, padx=(0, 6))
            entry.bind("<Return>", lambda _: self.load())
        self.edition = ui.Choice(filters, blank="Все издания", width=22)
        filters.columnconfigure(3, weight=1)
        self.edition.grid(row=0, column=3, sticky="ew", padx=6)
        self.edition.bind("<<ComboboxSelected>>", lambda _: self.load())
        ui.button(filters, "Показать", self.load, True).grid(row=0, column=4, padx=(4, 0))

        totals = ttk.Frame(page, padding=10, style="Card.TFrame")
        totals.pack(fill="x", pady=(0, 8))
        self.totals = {}
        for index, (key, title) in enumerate((
            ("sales_amount", "Продажи"), ("returns_amount", "Возвраты"), ("net_revenue", "Чистая выручка"),
        )):
            totals.columnconfigure(index, weight=1, uniform="totals")
            ttk.Label(totals, text=title).grid(row=0, column=index)
            self.totals[key] = ui.heading(totals, "—")
            self.totals[key].grid(row=1, column=index, pady=(4, 0))
        self.count = ttk.Label(page, text="Время Владивостока", style="Muted.TLabel")
        self.count.pack(anchor="w", pady=(0, 8))
        ui.heading(page, "Операции по датам и изданиям").pack(anchor="w", pady=(0, 7))
        self.table = ui.Table(page, (
            ("date", "Дата", 107), ("album", "Альбом", 210), ("catalog", "Кат. номер", 115),
            ("sold", "Продано", 88), ("returned", "Возвращено", 95), ("sales", "Продажи", 105),
            ("returns", "Возвраты", 105), ("net", "Выручка", 105),
        ))
        self.table.pack(fill="both", expand=True)

    def refresh(self):
        def loaded(rows):
            self.edition.fill((r["edition_id"], f"{r['album_title']} · {r['catalog_number'] or '—'}")
                              for r in rows)

        self.run(report_editions, loaded)
        self.load()

    def load(self):
        try:
            start, end = period(self.start.get(), self.end.get())
        except ValueError as error:
            self.error(error)
            return
        edition = self.edition.get_key()
        self.version += 1
        version = self.version

        def loaded(data):
            if version != self.version:
                return
            rows, totals = data
            for key, label in self.totals.items():
                label.configure(text=money(totals[key]))
            self.count.configure(text=f"Продано: {totals['sold_count']}  ·  "
                                      f"Возвращено: {totals['returned_count']}  ·  Время Владивостока")
            table_rows = [{**row, "key": index} for index, row in enumerate(rows)]
            self.table.fill(table_rows, "key", lambda r: (
                r["report_date"].strftime("%d.%m.%Y"), r["album_title"], r["catalog_number"] or "—",
                r["sold_count"], r["returned_count"], money(r["sales_amount"]),
                money(r["returns_amount"]), money(r["net_revenue"]),
            ))
            self.status.set(f"Строк: {len(rows)}" if rows else "За выбранный период операций нет.")

        self.run(lambda: sales_report(start, end, edition), loaded)

