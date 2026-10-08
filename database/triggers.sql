CREATE OR REPLACE FUNCTION process_purchase_item_insert()
RETURNS TRIGGER AS $$
DECLARE
    v_price MONEY;
    v_amount INTEGER;
    v_discount NUMERIC;
BEGIN
    SELECT amount, price INTO v_amount, v_price FROM public.albums WHERE id = NEW.album_id;
    IF NEW.amount > v_amount THEN
        RAISE EXCEPTION 'Указанного товара нет в нужном количестве!';
    END IF;
    UPDATE public.albums
    SET stock = stock - NEW.amount
    WHERE id = NEW.album_id;

    SELECT COALESCE(discount, 0.0)
    INTO v_discount
    FROM public.purchases
    WHERE id = NEW.purchase_id;

    UPDATE public.purchases
    SET total = total + (v_price * v_amount * (1.0 - v_discount/100.0))::MONEY
    WHERE id = NEW.purchase_id;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_purchase_item_insert
AFTER INSERT ON public.purchase_items
FOR EACH ROW
EXECUTE FUNCTION process_purchase_item_insert();

CREATE OR REPLACE FUNCTION process_purchase_discount_update()
RETURNS TRIGGER AS $$
DECLARE
    v_raw_total MONEY;
    v_discount NUMERIC;
BEGIN
    v_discount := COALESCE(NEW.discount, 0.0);

    SELECT COALESCE(SUM(price*amount), '0.00'::money)
    INTO v_raw_total
    FROM public.purchase_items p LEFT JOIN albums a ON p.album_id = a.id
    WHERE purchase_id = NEW.id;

    NEW.total := (v_raw_total * (1.0 - v_discount / 100.0))::money;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_purchase_discount_update
AFTER UPDATE OF discount ON public.purchases
FOR EACH ROW
EXECUTE FUNCTION process_purchase_discount_update();

CREATE OR REPLACE FUNCTION prevent_old_purchase_modification()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.sold_at < (CURRENT_TIMESTAMP - INTERVAL '72 hours') THEN
        RAISE EXCEPTION 'Изменение или удаление чека старше 72 часов строго запрещено!';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_prevent_old_purchase_modification
BEFORE UPDATE OR DELETE ON public.purchases
FOR EACH ROW
EXECUTE FUNCTION prevent_old_purchase_modification();