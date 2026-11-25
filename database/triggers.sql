BEGIN;

-- На ранее созданных базах убираем DEFAULT 0, чтобы триггер видел пропущенную скидку.
ALTER TABLE public.sales ALTER COLUMN discount DROP DEFAULT;

CREATE OR REPLACE FUNCTION public.check_sale_item()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status TEXT;
    v_inventory_code TEXT;
    v_sale_price NUMERIC;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Оформленную позицию чека нельзя изменить или удалить';
    END IF;

    IF NEW.copy_id IS NULL THEN
        RAISE EXCEPTION 'В чеке есть пустой или неизвестный инвентарный код';
    END IF;

    SELECT status, inventory_code, sale_price
    INTO v_status, v_inventory_code, v_sale_price
    FROM public.copies
    WHERE id = NEW.copy_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Экземпляр с ID % не найден', NEW.copy_id;
    END IF;

    IF v_status <> 'in_stock' THEN
        RAISE EXCEPTION 'Экземпляр % недоступен для продажи', v_inventory_code;
    END IF;

    IF NEW.unit_price IS DISTINCT FROM v_sale_price THEN
        RAISE EXCEPTION 'Цена позиции должна совпадать с текущей ценой экземпляра %', v_inventory_code;
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER trg_check_sale_item
BEFORE INSERT OR UPDATE OR DELETE ON public.sale_items
FOR EACH ROW EXECUTE FUNCTION public.check_sale_item();

CREATE OR REPLACE FUNCTION public.check_sale_items_not_empty()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM inserted_items) THEN
        RAISE EXCEPTION 'Добавьте в чек хотя бы один экземпляр';
    END IF;

    RETURN NULL;
END;
$$;

CREATE OR REPLACE TRIGGER trg_check_sale_items_not_empty
AFTER INSERT ON public.sale_items
REFERENCING NEW TABLE AS inserted_items
FOR EACH STATEMENT EXECUTE FUNCTION public.check_sale_items_not_empty();

CREATE OR REPLACE FUNCTION public.check_return()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status TEXT;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Оформленный возврат нельзя изменить или удалить';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM public.employees WHERE id = NEW.employee_id AND is_active) THEN
        RAISE EXCEPTION 'Укажите действующего сотрудника';
    END IF;

    SELECT c.status INTO v_status
    FROM public.sale_items AS si
    JOIN public.copies AS c ON c.id = si.copy_id
    WHERE si.id = NEW.sale_item_id
    FOR UPDATE OF c;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Позиция чека с ID % не найдена', NEW.sale_item_id;
    END IF;

    IF EXISTS (SELECT 1 FROM public.returns WHERE sale_item_id = NEW.sale_item_id) THEN
        RAISE EXCEPTION 'По этой позиции уже оформлен возврат';
    END IF;

    IF v_status <> 'sold' THEN
        RAISE EXCEPTION 'Вернуть на склад можно только проданный экземпляр';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER trg_check_return
BEFORE INSERT OR UPDATE OR DELETE ON public.returns
FOR EACH ROW EXECUTE FUNCTION public.check_return();

CREATE OR REPLACE FUNCTION public.protect_sale()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_customer_discount NUMERIC := 0;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Оформленный чек нельзя изменить или удалить';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM public.employees WHERE id = NEW.employee_id AND is_active) THEN
        RAISE EXCEPTION 'Укажите действующего сотрудника';
    END IF;

    IF NEW.customer_id IS NOT NULL THEN
        SELECT discount INTO v_customer_discount
        FROM public.customers WHERE id = NEW.customer_id;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Покупатель с ID % не найден', NEW.customer_id;
        END IF;
    END IF;

    IF NEW.discount IS NULL THEN
        NEW.discount := v_customer_discount;
    END IF;

    IF NEW.discount NOT BETWEEN 0 AND 30 THEN
        RAISE EXCEPTION 'Скидка в чеке должна быть от 0 до 30 процентов';
    END IF;

    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER trg_protect_sale
BEFORE INSERT OR UPDATE OR DELETE ON public.sales
FOR EACH ROW EXECUTE FUNCTION public.protect_sale();

COMMIT;
