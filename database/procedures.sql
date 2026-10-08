CREATE OR REPLACE PROCEDURE public.restock_albums(
    p_album_id INTEGER,
    p_amount INTEGER
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_amount <= 0 THEN
        RAISE EXCEPTION 'Количество поступающего винила должно быть больше нуля';
    END IF;

    UPDATE public.albums
    SET stock = stock + p_amount
    WHERE id = p_album_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Альбом с ID % не найден', p_album_id;
    END IF;
END;
$$;