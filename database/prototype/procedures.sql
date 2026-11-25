CREATE OR REPLACE PROCEDURE public.restock_albums(
    p_album_ids INTEGER[],
    p_amounts INTEGER[]
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_len INTEGER;
BEGIN
    v_len := array_length(p_album_ids, 1);

    IF v_len IS NULL OR v_len = 0 THEN
        RAISE EXCEPTION 'Список альбомов для пополнения не может быть пустым';
    END IF;

    IF v_len != array_length(p_amounts, 1) THEN
        RAISE EXCEPTION 'Длины массивов идентификаторов и количества товаров не совпадают';
    END IF;

    FOR i IN 1..v_len LOOP
        IF p_amounts[i] <= 0 THEN
            RAISE EXCEPTION 'Количество поступающего винила для альбома с ID % должно быть больше нуля (передано: %)', 
                p_album_ids[i], p_amounts[i];
        END IF;

        UPDATE public.albums
        SET stock = stock + p_amounts[i]
        WHERE id = p_album_ids[i];

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Альбом с ID % не найден', p_album_ids[i];
        END IF;
    END LOOP;
END;
$$;

CREATE OR REPLACE PROCEDURE public.create_purchase(
    p_employee_id INTEGER,
    p_album_ids INTEGER[],
    p_amounts INTEGER[],
    p_customer_id INTEGER DEFAULT NULL,
    p_discount NUMERIC DEFAULT NULL,
    INOUT p_purchase_id INTEGER DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_len INTEGER;
    v_discount NUMERIC;
    v_stock INTEGER;
BEGIN
    v_len := array_length(p_album_ids, 1);

    IF v_len IS NULL OR v_len = 0 THEN
        RAISE EXCEPTION 'Список альбомов не может быть пустым';
    END IF;

    IF v_len != array_length(p_amounts, 1) THEN
        RAISE EXCEPTION 'Длины массивов идентификаторов и количества не совпадают';
    END IF;

    -- Проверка сотрудника
    IF NOT EXISTS (SELECT 1 FROM public.employees WHERE id = p_employee_id) THEN
        RAISE EXCEPTION 'Сотрудник с ID % не найден', p_employee_id;
    END IF;

    -- Определение скидки
    IF p_discount IS NOT NULL THEN
        IF p_discount < 0 OR p_discount > 100 THEN
            RAISE EXCEPTION 'Скидка должна быть в диапазоне от 0 до 100%% (передано: %)', p_discount;
        END IF;
        v_discount := p_discount;
    ELSE
        v_discount := 0.0;
    END IF;

    -- Создание записи покупки
    INSERT INTO public.purchases (
        customer_id,
        discount,
        total_cost,
        employee
    )
    VALUES (
        p_customer_id,
        v_discount,
        '0.00'::money,
        p_employee_id
    )
    RETURNING id INTO p_purchase_id;

    -- Вставка позиций чека
    FOR i IN 1..v_len LOOP
        IF p_amounts[i] <= 0 THEN
            RAISE EXCEPTION 'Количество для альбома ID % должно быть больше нуля', p_album_ids[i];
        END IF;

        SELECT stock INTO v_stock
        FROM public.albums
        WHERE id = p_album_ids[i];

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Альбом с ID % не найден', p_album_ids[i];
        END IF;

        IF v_stock < p_amounts[i] THEN
            RAISE EXCEPTION 'Недостаточно остатка для альбома ID % (на складе: %, запрошено: %)',
                p_album_ids[i], v_stock, p_amounts[i];
        END IF;

        -- Вставляем строку позиции; триггер спишет stock и увеличит total_cost
        INSERT INTO public.purchase_items (
            album_id,
            purchase_id,
            amount
        )
        VALUES (
            p_album_ids[i],
            p_purchase_id,
            p_amounts[i]
        );
    END LOOP;
END;
$$;

CREATE OR REPLACE PROCEDURE public.return_purchase_item(
    p_purchase_item_id INTEGER,
    p_return_amount INTEGER
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_album_id INTEGER;
    v_current_amount INTEGER;
BEGIN
    IF p_return_amount <= 0 THEN
        RAISE EXCEPTION 'Возвращаемое количество должно быть больше нуля';
    END IF;

    SELECT album_id, amount
    INTO v_album_id, v_current_amount
    FROM public.purchase_items
    WHERE id = p_purchase_item_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Позиция покупки с ID % не найдена', p_purchase_item_id;
    END IF;

    IF p_return_amount > v_current_amount THEN
        RAISE EXCEPTION 'Нельзя вернуть больше, чем было куплено (куплено: %, запрошен возврат: %)',
            v_current_amount, p_return_amount;
    END IF;

    -- 1. Возвращаем товар на склад
    UPDATE public.albums
    SET stock = stock + p_return_amount
    WHERE id = v_album_id;

    IF p_return_amount = v_current_amount THEN
        DELETE FROM public.purchase_items
        WHERE id = p_purchase_item_id;
    ELSE
        UPDATE public.purchase_items
        SET amount = amount - p_return_amount
        WHERE id = p_purchase_item_id;
    END IF;

END;
$$;