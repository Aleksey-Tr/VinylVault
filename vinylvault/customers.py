"""Контакты покупателей, персональные скидки и история чеков."""
import tkinter as tk
from tkinter import ttk

from . import db, sales, ui
from .domain import money, number, when
from .reference import save_record, text_value


CUSTOMER_FIELDS = (
    ("first_name", "Имя", 64, True),
    ("last_name", "Фамилия", 64, False),
    ("phone", "Телефон", 32, False),
)


def list_customers():
    return db.query("""
        SELECT c.id, c.first_name, c.last_name, c.phone, c.discount,
            concat_ws(' ', c.first_name, c.last_name) AS name,
            v.receipt_count, v.sales_amount, v.returns_amount, v.net_spent
        FROM public.customers AS c
        JOIN public.v_customer_summary AS v ON v.customer_id = c.id
        ORDER BY lower(c.first_name), lower(c.last_name), c.id
    """)


def save_customer(record_id, values):
    if set(values) != {"first_name", "last_name", "phone", "discount"}:
        raise ValueError("Проверьте поля карточки покупателя.")
    return save_record("customers", record_id, values, "Покупатель с таким телефоном уже существует.")


def display_percent(value):
    whole, separator, fraction = format(value, "f").partition(".")
    fraction = fraction.rstrip("0")
    return whole + (separator + fraction if fraction else "") + "%"


def receipt_status(receipt):
    if not receipt["returned_count"]:
        return "Продажа"
    if receipt["returned_count"] == receipt["item_count"]:
        return "Полный возврат"
    return "Частичный возврат"


class CustomersPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.can_edit = app.permissions.get("customers", False)
        self.rows = []
        self.current_id = None
        self.list_version = 0
        self.history_version = 0
        self.preferred_id = None
        self.editor = None

        filters = ttk.Frame(self.body)
        filters.pack(fill="x", pady=(0, 10))
        ttk.Label(filters, text="Поиск по имени или телефону").pack(side="left")
        self.search = tk.StringVar()
        ttk.Entry(filters, textvariable=self.search, width=28).pack(side="left", padx=8)
        if self.can_edit:
            ui.button(filters, "＋ Добавить покупателя", lambda: self.edit(None), True).pack(side="right")

        area = ttk.Frame(self.body)
        area.pack(fill="both", expand=True)
        left, right = ui.panes(area, 49)
        self.listing = ui.Table(left, (
            ("name", "Имя", 145), ("phone", "Телефон", 112),
            ("discount", "Скидка", 60), ("count", "Чеков", 48),
        ), self.select)
        self.listing.pack(fill="both", expand=True)
        self.count = ttk.Label(left, style="Muted.TLabel")
        self.count.pack(anchor="w", pady=(5, 0))

        card_head = ttk.Frame(right)
        card_head.pack(fill="x")
        self.title = ui.heading(card_head, "Выберите покупателя")
        self.title.pack(side="left", fill="x", expand=True)
        if self.can_edit:
            self.edit_button = ui.button(card_head, "Изменить", lambda: self.edit(self.listing.selected()))
            self.edit_button.pack(side="right")
            self.edit_button.state(["disabled"])
        self.contact = ttk.Label(right, justify="left")
        self.contact.pack(anchor="w", pady=(8, 3))
        ttk.Label(right, text="Персональная скидка от 0 до 20%.",
                  style="Muted.TLabel").pack(anchor="w")
        ttk.Separator(right).pack(fill="x", pady=10)
        metrics = ttk.Frame(right)
        metrics.pack(fill="x")
        self.metrics = {}
        for index, (key, label) in enumerate((
            ("sales_amount", "Покупки"), ("returns_amount", "Возвраты"), ("net_spent", "Расходы"),
        )):
            metrics.columnconfigure(index, weight=1)
            ttk.Label(metrics, text=label, style="Muted.TLabel").grid(row=0, column=index)
            self.metrics[key] = ui.heading(metrics, "—")
            self.metrics[key].grid(row=1, column=index, pady=(2, 0))

        ttk.Separator(right).pack(fill="x", pady=10)
        ui.heading(right, "История покупок").pack(anchor="w")
        self.open_button = ui.button(right, "Открыть чек", self.open_receipt)
        self.open_button.pack(side="bottom", anchor="e", pady=(6, 0))
        self.open_button.state(["disabled"])
        self.history = ui.Table(right, (
            ("id", "Чек", 46), ("date", "Дата", 85), ("count", "Позиций", 55),
            ("total", "Сумма", 86), ("status", "Статус", 120),
        ), self.select_receipt, height=4)
        self.history.pack(fill="both", expand=True, pady=(5, 0))
        self.history.tree.bind("<Double-1>", lambda _: self.open_receipt())
        self.search.trace_add("write", lambda *_: self.render_list())

    def refresh(self):
        self.list_version += 1
        version = self.list_version

        def loaded(rows):
            if version == self.list_version:
                self.rows = rows
                self.render_list(force=True)

        self.run(list_customers, loaded)

    def render_list(self, force=False):
        search = self.search.get().strip().casefold()
        rows = [r for r in self.rows if search in r["name"].casefold()
                or search in (r["phone"] or "").casefold()]
        self.listing.fill(rows, "id", lambda r: (
            r["name"], r["phone"] or "Не указан", display_percent(r["discount"]), r["receipt_count"],
        ))
        if self.preferred_id is not None:
            iid = str(self.preferred_id)
            self.preferred_id = None
            if iid in self.listing.rows:
                self.listing.tree.selection_set(iid)
                self.listing.tree.see(iid)
        self.count.configure(text=f"Покупателей: {len(rows)}")
        self.select(self.listing.selected(), force=force)

    def select(self, row, force=False):
        record_id = row["id"] if row else None
        if not force and record_id == self.current_id:
            return
        self.current_id = record_id
        self.history_version += 1
        version = self.history_version
        self.title.configure(text=row["name"] if row else "Выберите покупателя")
        self.contact.configure(text=(
            f"Телефон   {row['phone'] or 'Не указан'}\n"
            f"Персональная скидка   {display_percent(row['discount'])}"
        ) if row else "")
        if self.can_edit:
            self.edit_button.state(["!disabled" if row else "disabled"])
        for key, label in self.metrics.items():
            label.configure(text=money(row[key]) if row else "—")
        self.history.fill([], "id", lambda _: ())
        self.select_receipt(None)
        if row:
            def loaded(rows):
                if version == self.history_version:
                    self.history.fill(rows, "id", lambda r: (
                        f"№{r['id']}", r["sold_at"].strftime("%d.%m.%Y"),
                        r["item_count"], money(r["total"]), receipt_status(r),
                    ))
                    self.select_receipt(self.history.selected())
                    if not rows:
                        self.status.set("У покупателя пока нет чеков.")

            self.run(lambda: sales.list_receipts(customer_id=record_id), loaded)

    def select_receipt(self, row):
        self.open_button.state(["!disabled" if row else "disabled"])

    def open_receipt(self):
        receipt = self.history.selected()
        if receipt is None:
            return
        receipt_id = receipt["id"]
        window = tk.Toplevel(self)
        window.title(f"Чек №{receipt_id}")
        window.transient(self.winfo_toplevel())
        content = ttk.Frame(window, padding=12)
        content.pack(fill="both", expand=True)
        ui.heading(content, f"Чек №{receipt_id} · {when(receipt['sold_at'])}").pack(anchor="w")
        ttk.Label(content, text=(
            f"Продавец   {receipt['employee_name']}\n"
            f"Скидка   {display_percent(receipt['discount'])}\n"
            f"Оплачено   {money(receipt['total'])}   ·   Возвращено   {money(receipt['refunded'])}"
        )).pack(anchor="w", pady=5)
        items = ui.Table(content, (
            ("code", "Код", 94), ("title", "Альбом", 180),
            ("paid", "Оплачено", 95), ("status", "Статус", 105),
        ), height=6)
        items.pack(fill="both", expand=True)
        ttk.Button(content, text="Закрыть", command=window.destroy).pack(anchor="e", pady=(6, 0))

        def loaded(rows):
            if window.winfo_exists():
                items.fill(rows, "id", lambda r: (
                    r["inventory_code"], r["album_title"], money(r["paid"]),
                    f"Возврат №{r['return_id']}" if r["return_id"] is not None else "Продан",
                ), select_first=False)

        self.run(lambda: sales.receipt_items(receipt_id), loaded)

    def edit(self, row):
        if not self.can_edit:
            return
        if self.editor is not None:
            self.editor.lift()
            return
        window = tk.Toplevel(self)
        self.editor = window
        window.title("Изменить покупателя" if row else "Добавить покупателя")
        window.transient(self.winfo_toplevel())
        content = ttk.Frame(window, padding=12)
        content.pack(fill="both", expand=True)
        variables = {}
        fields = CUSTOMER_FIELDS + (("discount", "Скидка, %", None, True),)
        for index, (key, label, _, required) in enumerate(fields):
            value = row.get(key) if row else None
            if key == "discount" and value is None:
                value = "0"
            variable = tk.StringVar(value="" if value is None else str(value))
            variables[key] = variable
            widget = ui.field(content, index, label if required else label + " (необяз.)",
                              ttk.Entry(content, textvariable=variable))
            if index == 0:
                widget.focus_set()

        busy = False

        def close():
            if not busy:
                self.editor = None
                window.destroy()

        def apply():
            nonlocal busy
            if busy:
                return
            try:
                values = {key: text_value(variables[key].get(), label, limit, required)
                          for key, label, limit, required in CUSTOMER_FIELDS}
                values["discount"] = number(variables["discount"].get(), "Скидка", minimum=0,
                                            maximum=20, cents=True)
            except ValueError as error:
                self.error(error)
                return
            record_id = row["id"] if row else None
            busy = True
            for child in content.winfo_children():
                if isinstance(child, ttk.Entry):
                    child.state(["disabled"])
            cancel.state(["disabled"])

            def failed(_):
                nonlocal busy
                busy = False
                for child in content.winfo_children():
                    if isinstance(child, ttk.Entry):
                        child.state(["!disabled"])
                cancel.state(["!disabled"])

            def saved(record_id):
                nonlocal busy
                busy = False
                close()
                self.search.set("")
                self.preferred_id = record_id
                self.refresh()
                self.app.changed("sales", "reports", "audit")

            self.run(lambda: save_customer(record_id, values),
                     saved, button=save, on_error=failed)

        save = ui.button(content, "Сохранить", apply, True)
        save.grid(row=len(fields), column=1, sticky="e", pady=(9, 0))
        cancel = ui.button(content, "Отмена", close)
        cancel.grid(row=len(fields), column=0, sticky="w", pady=(9, 0))
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda _: close())
        window.bind("<Return>", lambda _: apply())
        window.grab_set()
