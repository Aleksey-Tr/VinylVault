"""Подключение через libpq и границы транзакций."""
from contextlib import closing
from contextvars import ContextVar
import os

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


credentials = ContextVar("vinylvault_credentials", default=None)
database = {}


class CommitUnknown(RuntimeError):
    """Соединение прервалось в момент фиксации."""


def configure(values):
    database.clear()
    database.update({
        "host": values.get("PGHOST"),
        "port": values.get("PGPORT"),
        "dbname": values.get("POSTGRES_DB"),
        "connect_timeout": values.get("PGCONNECT_TIMEOUT") or "5",
        "sslmode": "disable",
        "gssencmode": "disable",
        "options": "-c timezone=Asia/Vladivostok",
    })
    # libpq otherwise reads inherited PG defaults absent from a connection string.
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]


def connect():
    login = credentials.get()
    if login is None:
        raise ValueError("Войдите в VinylVault.")
    if not all(database.get(key) for key in ("host", "port", "dbname")):
        raise ValueError("Укажите PGHOST, PGPORT и POSTGRES_DB в файле .env.")
    user, password = login
    return psycopg.connect(user=user, password=password, row_factory=dict_row, **database)


def authenticate(login, password):
    context = credentials.set((login, password))
    try:
        with connect() as connection:
            employee = connection.execute(
                "SELECT employee_id, employee_name FROM public.check_employee_login(%s)",
                (password,),
            ).fetchone()
            if employee is None:
                raise ValueError("Неверный логин или пароль. Для входа нужен активный сотрудник.")
            return employee, permissions(connection)
    except psycopg.errors.UndefinedFunction as error:
        raise ValueError("В базе отсутствует настройка входа. Примените database/login.sql.") from error
    except psycopg.OperationalError as error:
        if error.sqlstate in ("28000", "28P01") or "password authentication failed" in str(error).casefold():
            raise ValueError("Неверный логин или пароль.") from error
        raise
    finally:
        credentials.reset(context)


def _uncertain_commit_message():
    return ("Связь потеряна при сохранении. Проверьте результат в истории "
            "или связанном разделе перед повтором.")


def query(statement, params=()):
    with connect() as connection:
        return connection.execute(statement, params).fetchall()


def write(operation):
    with closing(connect()) as connection:
        result = operation(connection)
        try:
            connection.commit()
        except psycopg.OperationalError as error:
            if connection.broken or connection.closed or not error.sqlstate or error.sqlstate.startswith("08"):
                raise CommitUnknown(_uncertain_commit_message()) from error
            raise
        return result


def insert(connection, table, values):
    fields = sql.SQL(", ").join(map(sql.Identifier, values))
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in values)
    statement = sql.SQL("INSERT INTO public.{} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(table), fields, placeholders
    )
    return connection.execute(statement, tuple(values.values())).fetchone()["id"]


def permissions(connection):
    return connection.execute("""
        SELECT current_user AS login,
            has_schema_privilege(current_user, to_regnamespace('audit'), 'USAGE')
            AND has_table_privilege(current_user, to_regclass('audit.dml_log'), 'SELECT')
            AND has_table_privilege(current_user, to_regclass('audit.ddl_log'), 'SELECT') AS audit,
            has_function_privilege(current_user,
                'public.complete_sale(bigint,text[],bigint,numeric,bigint)', 'EXECUTE') AS trade,
            has_function_privilege(current_user,
                'public.adjust_copy_prices(text[],numeric)', 'EXECUTE') AS reprice,
            has_table_privilege(current_user, 'public.editions', 'INSERT') AS edition,
            has_table_privilege(current_user, 'public.customers', 'INSERT') AS customers,
            has_column_privilege(current_user, 'public.employees', 'first_name', 'INSERT') AS reference
    """).fetchone()


def employees():
    return query("""
        SELECT id, concat_ws(' ', first_name, last_name, middle_name) AS name
        FROM public.employees WHERE is_active ORDER BY name, id
    """)


def error_message(error):
    if isinstance(error, psycopg.errors.UniqueViolation):
        return "Запись с таким уникальным значением уже существует."
    if isinstance(error, (psycopg.errors.ForeignKeyViolation, psycopg.errors.RestrictViolation)):
        return "Операция невозможна: запись уже используется или связанная запись была удалена."
    if isinstance(error, psycopg.errors.InsufficientPrivilege):
        return "У роли PostgreSQL недостаточно прав для этой операции."
    if isinstance(error, psycopg.errors.CheckViolation):
        return "Проверьте значения полей. " + (error.diag.constraint_name or "")
    if isinstance(error, psycopg.OperationalError) and not error.sqlstate:
        return "Нет связи с PostgreSQL. Проверьте Docker и параметры подключения в .env."
    if isinstance(error, psycopg.Error):
        return error.diag.message_primary or str(error)
    return str(error)

