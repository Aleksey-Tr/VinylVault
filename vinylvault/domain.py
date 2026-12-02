"""Проверка пользовательского ввода и денежные расчёты."""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
CONDITIONS = ("M", "NM", "VG+", "VG", "G+", "G", "F", "P")
STATUSES = {"in_stock": "В наличии", "sold": "Продан", "withdrawn": "Снят с продажи"}


def rounded(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def amount(price, discount):
    return rounded(price * (1 - discount / Decimal(100)))


def number(value, label, *, minimum=None, maximum=None, optional=False, cents=False):
    value = value.strip().replace(",", ".").replace(" ", "").replace("\u00a0", "")
    if optional and not value:
        return None
    try:
        result = Decimal(value)
        if not result.is_finite() or (minimum is not None and result < minimum) or (
            maximum is not None and result > maximum
        ):
            raise InvalidOperation
        return rounded(result) if cents else result
    except InvalidOperation as error:
        detail = f" от {minimum} до {maximum}" if minimum is not None and maximum is not None else ""
        raise ValueError(f"Введите число{detail} в поле «{label}».") from error


def period(first, last):
    def parse(value):
        if not value.strip():
            return None
        try:
            return date.fromisoformat(value.strip())
        except ValueError as error:
            raise ValueError("Введите дату в формате ГГГГ-ММ-ДД.") from error

    start, end = parse(first), parse(last)
    if start and end and start > end:
        raise ValueError("Начало периода должно быть раньше окончания или совпадать с ним.")
    return start, end


def money(value):
    return "—" if value is None else f"{value:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def when(value):
    return value.strftime("%d.%m.%Y %H:%M") if value is not None else "—"

