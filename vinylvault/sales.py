"""Новая продажа, история чеков и возврат экземпляров."""
from datetime import date
from decimal import Decimal
import tkinter as tk
from tkinter import messagebox, ttk

from . import db, ui
from .catalog import COPY_QUERY
from .domain import amount, money, number, period, when


def _positive_id(value):
    return type(value) is int and 0 < value <= 2**63 - 1


def list_receipts(customer_id=None, *, search="", start=None, end=None, receipt_id=None):
    """Загрузить исходные суммы чеков и суммы возвратов."""
    if not isinstance(search, str) or any(
        value is not None and not _positive_id(value) for value in (customer_id, receipt_id)
    ) or any(value is not None and type(value) is not date for value in (start, end)):
        raise ValueError("Проверьте фильтры чеков.")
    where, params = [], []
    for value, condition in (
        (customer_id, "s.customer_id = %s"),
        (receipt_id, "s.id = %s"),
        (start, "(s.sold_at AT TIME ZONE 'Asia/Vladivostok')::date >= %s"),
        (end, "(s.sold_at AT TIME ZONE 'Asia/Vladivostok')::date <= %s"),
    ):
        if value is not None:
            where.append(condition)
            params.append(value)
    search = search.strip().lstrip("№#").strip()
    if search:
        where.append("""(strpos(s.id::text, %s) > 0 OR EXISTS (
            SELECT 1 FROM public.sale_items mi JOIN public.copies mc ON mc.id = mi.copy_id
            WHERE mi.sale_id = s.id AND strpos(lower(mc.inventory_code), lower(%s)) > 0))""")
        params.extend((search, search))
    filters = " WHERE " + " AND ".join(where) if where else ""
    return db.query("""
        SELECT s.id, s.sold_at, s.customer_id, s.discount,
            concat_ws(' ', c.first_name, c.last_name) AS customer_name,
            concat_ws(' ', e.first_name, e.last_name, e.middle_name) AS employee_name,
            x.subtotal, x.total, x.refunded, x.item_count, x.returned_count
        FROM public.sales s
        JOIN public.employees e ON e.id = s.employee_id
        LEFT JOIN public.customers c ON c.id = s.customer_id
        CROSS JOIN LATERAL (
            SELECT coalesce(sum(i.unit_price), 0) AS subtotal,
                coalesce(sum(round(i.unit_price * (1 - s.discount / 100), 2)), 0) AS total,
                coalesce(sum(round(i.unit_price * (1 - s.discount / 100), 2))
                    FILTER (WHERE r.id IS NOT NULL), 0) AS refunded,
                count(*) AS item_count, count(r.id) AS returned_count
            FROM public.sale_items i
            LEFT JOIN public.returns r ON r.sale_item_id = i.id
            WHERE i.sale_id = s.id
        ) x
    """ + filters + " ORDER BY s.sold_at DESC, s.id DESC", tuple(params))


def receipt_items(receipt_id):
    if not _positive_id(receipt_id):
        raise ValueError("Укажите номер чека.")
    return db.query("""
        SELECT i.id, c.inventory_code, a.title AS album_title, i.unit_price,
            round(i.unit_price * (1 - s.discount / 100), 2) AS paid,
            r.id AS return_id, r.returned_at, r.reason
        FROM public.sale_items i
        JOIN public.sales s ON s.id = i.sale_id
        JOIN public.copies c ON c.id = i.copy_id
        JOIN public.delivery_items di ON di.id = c.delivery_item_id
        JOIN public.editions ed ON ed.id = di.edition_id
        JOIN public.albums a ON a.id = ed.album_id
        LEFT JOIN public.returns r ON r.sale_item_id = i.id
        WHERE i.sale_id = %s ORDER BY i.id
    """, (receipt_id,))


def load_sale_options():
    return (
        db.query(COPY_QUERY + " WHERE c.status = 'in_stock' ORDER BY c.inventory_code"),
        db.query("""SELECT id, concat_ws(' ', first_name, last_name) AS name, discount
                    FROM public.customers ORDER BY name, id"""),
        db.employees(),
    )


def commit_sale(employee, expected_prices, customer, explicit, expected_discount):
    if not _positive_id(employee) or (customer is not None and not _positive_id(customer)):
        raise ValueError("Проверьте продавца и покупателя.")
    if not isinstance(expected_prices, dict) or not expected_prices or any(
        not isinstance(code, str) or not code or len(code) > 32
        or not isinstance(price, Decimal) or not price.is_finite()
        for code, price in expected_prices.items()
    ):
        raise ValueError("Проверьте позиции чека.")
    discounts = (expected_discount,) if explicit is None else (explicit, expected_discount)
    if any(not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= 30
           for value in discounts):
        raise ValueError("Проверьте скидку чека.")

    def operation(connection):
        sale_id = connection.execute(
            "CALL public.complete_sale(%s, %s, %s, %s)", (employee, list(expected_prices), customer, explicit)
        ).fetchone()["p_sale_id"]
        rows = connection.execute(
            """SELECT c.inventory_code, si.unit_price FROM public.sale_items si
               JOIN public.copies c ON c.id = si.copy_id WHERE si.sale_id = %s""", (sale_id,)
        ).fetchall()
        current = {row["inventory_code"]: row["unit_price"] for row in rows}
        if current != expected_prices:
            raise ValueError("Наличие или цена изменились. Проверьте обновлённый чек.")
        actual_discount = connection.execute(
            "SELECT discount FROM public.sales WHERE id = %s", (sale_id,)
        ).fetchone()["discount"]
        if actual_discount != expected_discount:
            raise ValueError("Скидка покупателя изменилась. Проверьте обновлённый чек.")
        return sale_id

    sale_id = db.write(operation)
    try:
        receipts = list_receipts(receipt_id=sale_id)
    except Exception:
        # The sale is committed even if the follow-up read fails.
        receipts = []
    return sale_id, receipts[0] if receipts else None


def commit_return(item_id, employee, reason):
    if not _positive_id(item_id) or not _positive_id(employee) or (
        not isinstance(reason, str) or not reason.strip()
    ):
        raise ValueError("Выберите проданную позицию, сотрудника и укажите причину.")

    def operation(connection):
        return connection.execute(
            "CALL public.return_copy(%s, %s, %s)", (item_id, employee, reason)
        ).fetchone()

    return db.write(operation)


class SalesPage(ui.Page):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.can_trade = app.permissions.get("trade", False)
        self.draft = {}
        self.available = {}
        self.customer_discounts = {}
        self.busy = False
        self.options_version = 0
        self.history_version = 0
        self.detail_version = 0
        self.current_receipt = None
        self.return_drafts = {}
        self.reason_item = None

        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.new_tab = ttk.Frame(self.notebook, padding=(0, 8))
        history = ttk.Frame(self.notebook, padding=(0, 8))
        self.notebook.add(self.new_tab, text="Новая продажа")
        self.notebook.add(history, text="История продаж")
        self.notebook.enable_traversal()
        self.build_new()
        self.build_history(history)
        self.render_draft()

    def build_new(self):
        left, right = ui.panes(self.new_tab, 53)
        self.search = tk.StringVar()
        ttk.Label(left, text="Инвентарный код или название").pack(anchor="w")
        search = ttk.Entry(left, textvariable=self.search)
        search.pack(fill="x", pady=(3, 10))
        ui.heading(left, "Доступные экземпляры").pack(anchor="w")
        self.stock_table = ui.Table(left, (
            ("code", "Код", 77), ("title", "Название", 173), ("record", "Диск", 40),
            ("sleeve", "Конверт", 65), ("price", "Цена", 80), ("draft", "Чек", 48),
        ), multiple=True)
        ui.heading(right, "Текущий чек").pack(anchor="w")
        fields = ttk.Frame(right)
        fields.pack(fill="x", pady=6)
        self.sale_employee = ui.field(fields, 0, "Продавец", ui.Choice(fields, blank="Выберите сотрудника", width=16))
        self.customer = ui.field(fields, 1, "Покупатель", ui.Choice(fields, blank="Без покупателя", width=16))
        self.personal = ttk.Label(fields, style="Muted.TLabel")
        self.personal.grid(row=2, column=1, sticky="w")
        self.discount = tk.StringVar()
        self.discount_entry = ui.field(fields, 3, "Скидка на чек, %",
                                       ttk.Entry(fields, textvariable=self.discount, width=8))
        ttk.Label(right, text="0–30%. Пусто — скидка покупателя.",
                  style="Muted.TLabel", wraplength=350).pack(anchor="w")

        self.cart = ui.Table(right, (
            ("title", "Название", 120), ("code", "Код", 81), ("price", "Цена", 85),
        ), height=3, multiple=True)
        self.cart_actions = ttk.Frame(right)
        self.cart_actions.pack(side="bottom", fill="x", pady=(6, 0))
        self.final_total = ttk.Label(right, style="Total.TLabel")
        self.final_total.pack(side="bottom", fill="x", pady=4)
        self.totals = ttk.Label(right)
        self.totals.pack(side="bottom", anchor="w")
        if self.can_trade:
            self.add_button = ui.button(left, "Добавить в чек", self.add_selected, True)
            self.add_button.pack(side="bottom", anchor="w", pady=(7, 0))
            self.sale_button = ui.button(self.cart_actions, "Оформить продажу", self.save_sale, True)
            self.sale_button.pack(side="left", fill="x", expand=True)
            self.remove_button = ui.button(self.cart_actions, "Убрать", self.remove_selected)
            self.remove_button.pack(side="left", padx=5)
            self.clear_button = ui.button(self.cart_actions, "Очистить чек", self.clear_draft)
            self.clear_button.pack(side="left")
            self.stock_table.tree.bind("<Double-1>", lambda _: self.add_selected())
        self.stock_table.pack(fill="both", expand=True, pady=(5, 0))
        self.cart.pack(fill="both", expand=True, pady=5)
        self.search.trace_add("write", lambda *_: self.render_stock())
        self.discount.trace_add("write", lambda *_: self.render_draft())
        self.customer.bind("<<ComboboxSelected>>", lambda _: self.render_draft())
        self.sale_employee.bind("<<ComboboxSelected>>", lambda _: self.update_buttons())

    def build_history(self, tab):
        filters = ttk.Frame(tab)
        filters.pack(fill="x", pady=(0, 8))
        self.history_search = tk.StringVar()
        self.start = tk.StringVar()
        self.end = tk.StringVar()
        for label, variable, width in (
            ("Чек или код", self.history_search, 15),
            ("С (ГГГГ-ММ-ДД)", self.start, 11),
            ("По", self.end, 11),
        ):
            ttk.Label(filters, text=label).pack(side="left", padx=(0, 5))
            entry = ttk.Entry(filters, textvariable=variable, width=width)
            entry.pack(side="left", padx=(0, 8))
            entry.bind("<Return>", lambda _: self.refresh_history(True))
        ui.button(filters, "Найти", lambda: self.refresh_history(True), True).pack(side="left")
        area = ttk.Frame(tab)
        area.pack(fill="both", expand=True)
        left, right = ui.panes(area, 42)
        self.receipts = ui.Table(left, (
            ("id", "Чек", 46), ("date", "Дата", 137), ("customer", "Покупатель", 132),
            ("total", "Сумма", 92),
        ), self.select_receipt)
        self.receipts.pack(fill="both", expand=True)
        self.receipt_title = ui.heading(right, "Выберите чек")
        self.receipt_title.pack(anchor="w")
        self.receipt_summary = ttk.Label(right, wraplength=380)
        self.receipt_summary.pack(anchor="w", pady=(3, 6))

        return_area = ttk.Frame(right)
        return_area.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Separator(return_area).pack(fill="x", pady=(0, 6))
        ui.heading(return_area, "Возврат выбранного экземпляра").pack(anchor="w")
        self.return_info = ttk.Label(return_area, wraplength=420, justify="left")
        self.return_info.pack(anchor="w", pady=(3, 0))
        self.return_employee = ui.Choice(return_area, blank="Выберите сотрудника", width=17)
        self.reason = tk.StringVar()
        if self.can_trade:
            form = ttk.Frame(return_area)
            form.pack(fill="x")
            self.return_employee.destroy()
            self.return_employee = ui.field(form, 0, "Сотрудник", ui.Choice(form, blank="Выберите сотрудника", width=17))
            self.reason_entry = ui.field(form, 1, "Причина возврата",
                                         ttk.Entry(form, textvariable=self.reason, width=16))
            self.return_button = ui.button(return_area, "Оформить возврат", self.save_return, True)
            self.return_button.pack(anchor="w")
            self.return_employee.bind("<<ComboboxSelected>>", lambda _: self.update_buttons())
        self.reason.trace_add("write", lambda *_: self.reason_changed())
        self.items = ui.Table(right, (
            ("title", "Название", 150), ("code", "Код", 74), ("price", "До скидки", 85),
            ("paid", "Оплачено", 85), ("status", "Статус", 108),
        ), self.select_item, height=3)
        self.items.pack(fill="both", expand=True)

    def refresh(self):
        self.refresh_options()
        self.refresh_history()

    def refresh_options(self):
        self.options_version += 1
        version = self.options_version

        def loaded(data):
            if version != self.options_version:
                return
            copies, customers, employees = data
            self.available = {row["inventory_code"]: row for row in copies}
            for code in self.draft.keys() & self.available.keys():
                self.draft[code] = self.available[code]
            self.customer_discounts = {row["id"]: row["discount"] for row in customers}
            self.customer.fill((row["id"], row["name"]) for row in customers)
            for choice in (self.sale_employee, self.return_employee):
                choice.fill((row["id"], row["name"]) for row in employees)
            self.render_draft()

        self.run(load_sale_options, loaded)

    def render_stock(self):
        search = self.search.get().strip().casefold()
        rows = [r for r in self.available.values() if search in r["inventory_code"].casefold()
                or search in r["album_title"].casefold()]
        self.stock_table.fill(rows, "inventory_code", lambda r: (
            r["inventory_code"], r["album_title"], r["record_condition"], r["sleeve_condition"] or "—",
            money(r["sale_price"]), "В чеке" if r["inventory_code"] in self.draft else "",
        ))

    def add_selected(self):
        self.add_copies(self.stock_table.selected_rows())

    def add_copies(self, rows):
        if not self.can_trade or self.busy:
            return
        self.notebook.select(self.new_tab)
        for row in rows:
            if row["status"] == "in_stock":
                code = row["inventory_code"]
                self.draft.setdefault(code, self.available.get(code, row))
        self.render_draft()

    def remove_selected(self):
        if self.busy:
            return
        for row in self.cart.selected_rows():
            self.draft.pop(row["inventory_code"], None)
        self.render_draft()

    def clear_draft(self):
        if self.busy:
            return
        self.draft.clear()
        self.customer.choose(None)
        self.discount.set("")

    def explicit_discount(self):
        return number(self.discount.get(), "Скидка на чек", minimum=0, maximum=30,
                      optional=True, cents=True)

    def render_draft(self):
        self.render_stock()
        self.cart.fill(self.draft.values(), "inventory_code", lambda r: (
            r["album_title"], r["inventory_code"],
            money(r["sale_price"]) if r["inventory_code"] in self.available else "Недоступен",
        ))
        personal = self.customer_discounts.get(self.customer.get_key(), Decimal(0))
        self.personal.configure(text=f"Персональная скидка {personal:.2f}%")
        try:
            explicit = self.explicit_discount()
        except ValueError:
            self.totals.configure(text="Введите скидку от 0 до 30%.")
            self.final_total.configure(text="К оплате —")
        else:
            discount = personal if explicit is None else explicit
            subtotal = sum(r["sale_price"] for r in self.draft.values())
            total = sum(amount(r["sale_price"], discount) for r in self.draft.values())
            self.totals.configure(text=f"Сумма {money(subtotal)}\nСкидка {discount:.2f}% · {money(subtotal - total)}")
            self.final_total.configure(text=f"К оплате  {money(total)}")
        self.update_buttons()

    def update_buttons(self):
        if not self.can_trade or not hasattr(self, "items"):
            return
        item = self.items.selected()
        for button, enabled in (
            (self.add_button, True),
            (self.remove_button, bool(self.draft)),
            (self.clear_button, bool(self.draft)),
            (self.sale_button, bool(self.draft) and self.sale_employee.get_key() is not None
             and self.draft.keys() <= self.available.keys()),
            (self.return_button, item is not None and item["return_id"] is None
             and self.return_employee.get_key() is not None and bool(self.reason.get().strip())),
        ):
            button.state(["!disabled" if enabled and not self.busy else "disabled"])

    def save_sale(self):
        if not self.can_trade or self.busy:
            return
        try:
            explicit = self.explicit_discount()
            employee = self.sale_employee.get_key()
            if employee is None or not self.draft:
                raise ValueError("Выберите продавца и добавьте экземпляры в чек.")
        except ValueError as error:
            self.error(error)
            return
        customer = self.customer.get_key()
        expected_prices = {code: row["sale_price"] for code, row in self.draft.items()}
        expected_discount = self.customer_discounts.get(customer, Decimal(0)) if explicit is None else explicit

        def saved(result):
            sale_id, receipt = result
            self.clear_draft()
            self.notify_changes()
            detail = f"Продажа сохранена. Чек №{sale_id}."
            if receipt:
                detail += (f"\nСумма {money(receipt['subtotal'])} · Скидка {receipt['discount']:.2f}%"
                           f"\nОплачено {money(receipt['total'])}")
            else:
                detail += "\nИтоги доступны в истории продаж после обновления."
            messagebox.showinfo("Продажа оформлена", detail, parent=self)

        self.write(lambda: commit_sale(employee, expected_prices, customer, explicit, expected_discount),
                   saved)

    def refresh_history(self, validate=False):
        try:
            start, end = period(self.start.get(), self.end.get())
        except ValueError as error:
            if validate:
                self.error(error)
            return
        search = self.history_search.get()
        self.history_version += 1
        version = self.history_version

        def loaded(rows):
            if version != self.history_version:
                return
            self.receipts.fill(rows, "id", lambda r: (
                f"№{r['id']}", when(r["sold_at"]), r["customer_name"] or "Без покупателя", money(r["total"]),
            ))
            self.select_receipt(self.receipts.selected(), force=True)
            if not rows:
                self.status.set("По заданным фильтрам чеков нет.")

        self.run(lambda: list_receipts(search=search, start=start, end=end), loaded)

    def select_receipt(self, row, force=False):
        receipt_id = row["id"] if row else None
        if not force and receipt_id == self.current_receipt:
            return
        if receipt_id != self.current_receipt:
            self.items.fill([], "id", lambda _: ())
            self.select_item(None)
        self.current_receipt = receipt_id
        self.detail_version += 1
        version = self.detail_version
        if not row:
            self.receipt_title.configure(text="Выберите чек")
            self.receipt_summary.configure(text="")
            return
        self.receipt_title.configure(text=f"Чек №{receipt_id} · {when(row['sold_at'])}")
        self.receipt_summary.configure(text=(
            f"Продавец {row['employee_name']} · Скидка {row['discount']:.2f}%\n"
            f"Оплачено {money(row['total'])} · Возвращено {money(row['refunded'])}"
        ))

        def loaded(rows):
            if version != self.detail_version:
                return
            self.items.fill(rows, "id", lambda r: (
                r["album_title"], r["inventory_code"], money(r["unit_price"]), money(r["paid"]),
                f"Возврат №{r['return_id']}" if r["return_id"] is not None else "Продан",
            ))
            self.select_item(self.items.selected())

        self.run(lambda: receipt_items(receipt_id), loaded)

    def select_item(self, item):
        self.reason_item = item["id"] if item else None
        self.reason.set(self.return_drafts.get(self.reason_item, ""))
        if not item:
            text = "Выберите позицию чека."
        elif item["return_id"] is not None:
            text = (f"Возврат №{item['return_id']} · {when(item['returned_at'])} · {money(item['paid'])}"
                    f"\nПричина: {item['reason']}")
        else:
            text = f"К возврату  {money(item['paid'])}"
        self.return_info.configure(text=text)
        self.update_buttons()

    def reason_changed(self):
        if self.reason_item is not None:
            self.return_drafts[self.reason_item] = self.reason.get()
        self.update_buttons()

    def save_return(self):
        if not self.can_trade or self.busy:
            return
        item = self.items.selected()
        employee = self.return_employee.get_key()
        reason = self.reason.get().strip()
        if item is None or item["return_id"] is not None or employee is None or not reason:
            self.error(ValueError("Выберите проданную позицию, сотрудника и укажите причину."))
            return
        item_id = item["id"]

        def saved(result):
            if self.reason_item == item_id:
                self.reason.set("")
            self.return_drafts.pop(item_id, None)
            self.notify_changes()
            messagebox.showinfo("Возврат оформлен",
                                f"Возврат №{result['p_return_id']} · {money(result['p_refund_amount'])}",
                                parent=self)

        self.write(lambda: commit_return(item_id, employee, reason), saved)

    def write(self, job, success):
        self.busy = True
        self.status.set("Сохранение…")
        self.update_buttons()
        fields = (self.customer, self.sale_employee, self.return_employee,
                  self.discount_entry, self.reason_entry)
        for field in fields:
            field.state(["disabled"])

        def done():
            self.busy = False
            for field in fields:
                field.state(["!disabled"])
            self.update_buttons()

        def failure(error):
            self.refresh()
            self.status.set(db.error_message(error))
            messagebox.showerror("Операция не выполнена или требует проверки",
                                 db.error_message(error), parent=self)

        self.app.worker.run(job, success, failure, done)

    def notify_changes(self):
        self.app.changed("catalog", "sales", "customers", "reports", "audit")
