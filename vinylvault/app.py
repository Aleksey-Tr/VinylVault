"""Главное окно и связь между разделами."""
from importlib import import_module
import tkinter as tk
from tkinter import font, ttk

from . import db, ui


SECTIONS = (
    ("catalog", "Каталог", "Альбомы, издания и экземпляры", "CatalogPage"),
    ("sales", "Продажи", "Оформление и история продаж", "SalesPage"),
    ("delivery", "Поступления", "Приёмка и история поступлений", "DeliveryPage"),
    ("customers", "Покупатели", "Контакты, скидки и история покупок", "CustomersPage"),
    ("reports", "Отчёты", "Продажи, возвраты и выручка", "ReportsPage"),
    ("reference", "Справочники", "Данные каталога и магазина", "ReferencePage"),
    ("audit", "Логи", "Журналы изменений PostgreSQL", "AuditPage"),
)


class App:
    def __init__(self, root):
        self.root = root
        self.worker = ui.Worker(root)
        self.permissions = {}
        self.pages = {}
        self.buttons = {}
        self.current = None
        ui.theme(root)
        root.title("VinylVault — учёт виниловых пластинок")
        root.geometry(f"{min(1320, root.winfo_screenwidth()-30)}x"
                      f"{min(720, root.winfo_screenheight()-70)}")
        root.minsize(890, 560)
        root.protocol("WM_DELETE_WINDOW", self.close)

        logo_font = font.Font(root, family="Segoe UI", size=16, weight="bold")
        nav_width = max(170, logo_font.measure("◉  VinylVault") + 30)
        self.nav = tk.Frame(root, background=ui.INK, width=nav_width)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        tk.Label(self.nav, text="◉  VinylVault", background=ui.INK, foreground="white",
                 font=logo_font, anchor="w", padx=12).pack(fill="x", pady=(17, 16))
        self.account = tk.Frame(self.nav, background=ui.INK)
        self.account.pack(side="bottom", fill="x", pady=12)
        self.login = tk.Label(self.account, background=ui.INK, foreground="white", anchor="w",
                              wraplength=nav_width-24, justify="left", padx=12)
        self.login.pack(fill="x")
        self.logout_button = ttk.Button(self.account, text="Выйти", style="Nav.TButton",
                                        command=self.sign_out)
        content = ttk.Frame(root, padding=(16, 10))
        content.pack(side="left", fill="both", expand=True)
        self.title = ttk.Label(content, text="VinylVault", style="Title.TLabel")
        self.title.pack(anchor="w")
        self.subtitle = ttk.Label(content, style="Muted.TLabel")
        self.subtitle.pack(anchor="w", pady=(0, 9))
        self.host = ttk.Frame(content)
        self.host.pack(fill="both", expand=True)
        self.startup = ttk.Frame(self.host, padding=18, style="Card.TFrame")
        ui.heading(self.startup, "Вход в VinylVault").grid(row=0, columnspan=2, sticky="w", pady=(0, 10))
        self.username = ui.field(self.startup, 1, "Логин", ttk.Entry(self.startup, width=28))
        self.password = ui.field(self.startup, 2, "Пароль", ttk.Entry(self.startup, width=28, show="•"))
        self.startup_status = ttk.Label(self.startup, wraplength=350)
        self.startup_status.grid(row=3, columnspan=2, sticky="w", pady=(8, 4))
        self.submit = ui.button(self.startup, "Войти", self.sign_in, True)
        self.submit.grid(row=4, column=1, sticky="e")
        for field in (self.username, self.password):
            field.bind("<Return>", lambda _: self.sign_in())
        self.show_login()

    def show_login(self, message=""):
        self.title.configure(text="VinylVault")
        self.subtitle.configure(text="Учёт виниловых пластинок")
        self.startup_status.configure(text=message)
        self.startup.place(relx=0.5, rely=0.42, anchor="center")
        self.username.focus_set()

    def sign_in(self):
        if self.submit.instate(["disabled"]):
            return
        username, password = self.username.get().strip(), self.password.get()
        if not username or not password:
            self.startup_status.configure(text="Введите логин и пароль.")
            return
        self.password.delete(0, "end")
        for widget in (self.submit, self.username, self.password):
            widget.state(["disabled"])
        self.startup_status.configure(text="Вход…")

        def ready():
            for widget in (self.submit, self.username, self.password):
                widget.state(["!disabled"])

        def failed(error):
            self.startup_status.configure(text=db.error_message(error))
            self.password.focus_set()

        self.worker.run(lambda: db.authenticate(username, password),
                        lambda result: self.connected(result, (username, password)), failed, ready)

    def connected(self, result, credentials):
        account, permissions = result
        db.credentials.set(credentials)
        self.permissions = permissions
        self.startup.place_forget()
        role = "Администратор" if permissions["audit"] else "Работник" if permissions["trade"] else "Читатель"
        self.login.configure(text=f"{account['employee_name']}\n{role}")
        self.logout_button.pack(fill="x", padx=7, pady=(5, 0))
        for key, title, _, _ in SECTIONS:
            if key == "audit" and not permissions.get("audit"):
                continue
            item = ttk.Button(self.nav, text=title, style="Nav.TButton",
                              command=lambda key=key: self.show(key))
            item.pack(fill="x", padx=7, pady=2)
            self.buttons[key] = item
        self.show("catalog")

    def sign_out(self):
        if self.worker.pending:
            self.root.bell()
            return
        db.credentials.set(None)
        self.permissions = {}
        for page in self.pages.values():
            page.destroy()
        for button in self.buttons.values():
            button.destroy()
        self.pages.clear()
        self.buttons.clear()
        self.current = None
        self.login.configure(text="")
        self.logout_button.pack_forget()
        self.show_login("Вы вышли из учётной записи.")

    def show(self, key):
        if key not in self.buttons:
            return None
        _, title, subtitle, class_name = next(section for section in SECTIONS if section[0] == key)
        if key not in self.pages:
            cls = getattr(import_module(f".{key}", __package__), class_name)
            self.pages[key] = cls(self.host, self)
        if self.current:
            self.pages[self.current].pack_forget()
            self.buttons[self.current].configure(style="Nav.TButton")
        self.current = key
        self.title.configure(text=title)
        self.subtitle.configure(text=subtitle)
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        self.buttons[key].configure(style="Active.Nav.TButton")
        page.refresh()
        return page

    def changed(self, *sections):
        for key in sections:
            if key in self.pages:
                self.pages[key].refresh()

    def close(self):
        db.credentials.set(None)
        self.worker.pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()

