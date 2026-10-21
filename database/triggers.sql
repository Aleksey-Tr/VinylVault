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

CREATE OR REPLACE FUNCTION public.recalculate_purchase_total()
RETURNS TRIGGER AS $$
DECLARE
    v_purchase_id INTEGER := COALESCE(NEW.purchase_id, OLD.purchase_id);
BEGIN
    UPDATE public.purchases p
    SET total_cost = (
        SELECT COALESCE(
            SUM(a.price::numeric * pi.amount * (1.0 - COALESCE(p.discount) / 100.0)),
            0.0
        )::money
        FROM public.purchase_items pi
        JOIN public.albums a ON a.id = pi.album_id
        WHERE pi.purchase_id = v_purchase_id
    )
    WHERE p.id = v_purchase_id;

    RETURN NULL; -- для AFTER-триггера возвращаемое значение не имеет значения
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_recalculate_purchase_total
AFTER INSERT OR UPDATE OR DELETE ON public.purchase_items
FOR EACH ROW
EXECUTE FUNCTION public.recalculate_purchase_total();