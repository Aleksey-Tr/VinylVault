BEGIN;

CREATE OR REPLACE PROCEDURE public.register_delivery(
    p_supplier_id BIGINT,
    p_employee_id BIGINT,
    p_edition_id BIGINT,
    p_quantity INTEGER,
    p_purchase_price NUMERIC,
    p_sale_price NUMERIC,
    p_record_condition TEXT,
    p_sleeve_condition TEXT DEFAULT NULL,
    INOUT p_delivery_id BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_delivery_item_id BIGINT;
BEGIN
    IF p_quantity IS NULL OR p_quantity < 1 THEN
        RAISE EXCEPTION 'Количество экземпляров должно быть положительным';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM public.employees WHERE id = p_employee_id AND is_active) THEN
        RAISE EXCEPTION 'Укажите действующего сотрудника';
    END IF;

    IF p_delivery_id IS NULL THEN
        INSERT INTO public.deliveries (supplier_id, employee_id)
        VALUES (p_supplier_id, p_employee_id)
        RETURNING id INTO p_delivery_id;
    ELSE
        PERFORM 1
        FROM public.deliveries
        WHERE id = p_delivery_id AND supplier_id = p_supplier_id
        FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Поставка с ID % не найдена у указанного поставщика', p_delivery_id;
        END IF;
    END IF;

    INSERT INTO public.delivery_items (delivery_id, edition_id, purchase_price)
    VALUES (p_delivery_id, p_edition_id, p_purchase_price)
    RETURNING id INTO v_delivery_item_id;

    FOR v_number IN 1..p_quantity LOOP
        INSERT INTO public.copies (
            delivery_item_id, inventory_code, record_condition, sleeve_condition, sale_price
        )
        VALUES (
            v_delivery_item_id, 'VL' || v_delivery_item_id || '-' || v_number,
            p_record_condition, p_sleeve_condition, p_sale_price
        );
    END LOOP;
END;
$$;

CREATE OR REPLACE PROCEDURE public.complete_sale(
    p_employee_id BIGINT,
    p_inventory_codes TEXT[],
    p_customer_id BIGINT DEFAULT NULL,
    p_discount NUMERIC DEFAULT NULL,
    INOUT p_sale_id BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM id
    FROM public.copies
    WHERE inventory_code = ANY (p_inventory_codes)
    ORDER BY id
    FOR UPDATE;

    INSERT INTO public.sales (employee_id, customer_id, sold_at, discount)
    VALUES (p_employee_id, p_customer_id, clock_timestamp(), p_discount)
    RETURNING id INTO p_sale_id;

    INSERT INTO public.sale_items (sale_id, copy_id, unit_price)
    SELECT p_sale_id, c.id, c.sale_price
    FROM unnest(p_inventory_codes) AS codes(code)
    LEFT JOIN public.copies AS c ON c.inventory_code = codes.code;

    UPDATE public.copies SET status = 'sold'
    WHERE id IN (SELECT copy_id FROM public.sale_items WHERE sale_id = p_sale_id);
END;
$$;

CREATE OR REPLACE PROCEDURE public.return_copy(
    p_sale_item_id BIGINT,
    p_employee_id BIGINT,
    p_reason TEXT,
    INOUT p_return_id BIGINT DEFAULT NULL,
    INOUT p_refund_amount NUMERIC DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_copy_id BIGINT;
BEGIN
    SELECT si.copy_id, ROUND(si.unit_price * (1 - s.discount / 100), 2)
    INTO v_copy_id, p_refund_amount
    FROM public.sale_items AS si
    JOIN public.sales AS s ON s.id = si.sale_id
    WHERE si.id = p_sale_item_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Позиция чека с ID % не найдена', p_sale_item_id;
    END IF;

    INSERT INTO public.returns (sale_item_id, employee_id, returned_at, reason)
    VALUES (p_sale_item_id, p_employee_id, clock_timestamp(), p_reason)
    RETURNING id INTO p_return_id;

    UPDATE public.copies SET status = 'in_stock' WHERE id = v_copy_id;
END;
$$;

CREATE OR REPLACE PROCEDURE public.adjust_copy_prices(
    p_inventory_codes TEXT[],
    p_percent NUMERIC
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_copy RECORD;
    v_copy_ids BIGINT[] := ARRAY[]::BIGINT[];
BEGIN
    IF array_ndims(p_inventory_codes) IS DISTINCT FROM 1 THEN
        RAISE EXCEPTION 'Укажите непустой одномерный список инвентарных кодов';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM unnest(p_inventory_codes) AS codes(code)
        WHERE code IS NULL OR btrim(code) = ''
    ) THEN
        RAISE EXCEPTION 'В списке есть пустой инвентарный код';
    END IF;

    IF cardinality(p_inventory_codes) <> (
        SELECT count(DISTINCT code)
        FROM unnest(p_inventory_codes) AS codes(code)
    ) THEN
        RAISE EXCEPTION 'Инвентарные коды в списке не должны повторяться';
    END IF;

    IF p_percent IS NULL OR p_percent <= -100 OR p_percent = 0
       OR p_percent >= 'Infinity'::NUMERIC THEN
        RAISE EXCEPTION 'Процент должен быть конечным, больше -100 и отличаться от нуля';
    END IF;

    FOR v_copy IN
        SELECT id, inventory_code, status
        FROM public.copies
        WHERE inventory_code = ANY (p_inventory_codes)
        ORDER BY id
        FOR UPDATE
    LOOP
        IF v_copy.status <> 'in_stock' THEN
            RAISE EXCEPTION 'Экземпляр % недоступен для переоценки', v_copy.inventory_code;
        END IF;
        v_copy_ids := array_append(v_copy_ids, v_copy.id);
    END LOOP;

    IF cardinality(v_copy_ids) <> cardinality(p_inventory_codes) THEN
        RAISE EXCEPTION 'Один или несколько инвентарных кодов не найдены';
    END IF;

    UPDATE public.copies
    SET sale_price = round(sale_price * (100 + p_percent) * 0.01, 2)
    WHERE id = ANY (v_copy_ids);
END;
$$;

COMMIT;