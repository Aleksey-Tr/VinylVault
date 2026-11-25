BEGIN;

CREATE OR REPLACE VIEW public.v_catalog AS
WITH
    artists_by_album AS (
        SELECT aa.album_id, string_agg(
                a.name, ', '
                ORDER BY a.name, a.id
            ) AS artists
        FROM public.album_artists AS aa
            JOIN public.artists AS a ON a.id = aa.artist_id
        GROUP BY
            aa.album_id
    ),
    genres_by_album AS (
        SELECT ag.album_id, string_agg(
                g.name, ', '
                ORDER BY g.name
            ) AS genres
        FROM public.album_genres AS ag
            JOIN public.genres AS g ON g.id = ag.genre_id
        GROUP BY
            ag.album_id
    ),
    stock_by_edition AS (
        SELECT di.edition_id, count(*) AS in_stock_count
        FROM public.delivery_items AS di
            JOIN public.copies AS c ON c.delivery_item_id = di.id
        WHERE
            c.status = 'in_stock'
        GROUP BY
            di.edition_id
    )
SELECT
    e.id AS edition_id,
    a.id AS album_id,
    a.title AS album_title,
    ar.artists,
    g.genres,
    l.name AS label_name,
    e.catalog_number,
    e.release_year AS edition_year,
    e.country,
    e.format,
    e.rpm_speed,
    e.inch_diameter,
    e.disc_count,
    e.color,
    COALESCE(st.in_stock_count, 0) AS in_stock_count
FROM
    public.editions AS e
    JOIN public.albums AS a ON a.id = e.album_id
    JOIN public.labels AS l ON l.id = e.label_id
    LEFT JOIN artists_by_album AS ar ON ar.album_id = a.id
    LEFT JOIN genres_by_album AS g ON g.album_id = a.id
    LEFT JOIN stock_by_edition AS st ON st.edition_id = e.id;

-- Продажу учитываем в день чека, возврат — в день возврата.
CREATE OR REPLACE VIEW public.v_sales_report AS
WITH
    sold_items AS (
        SELECT si.id AS sale_item_id, di.edition_id, s.sold_at, round(
                si.unit_price * (1 - s.discount / 100), 2
            ) AS amount
        FROM public.sale_items AS si
            JOIN public.sales AS s ON s.id = si.sale_id
            JOIN public.copies AS c ON c.id = si.copy_id
            JOIN public.delivery_items AS di ON di.id = c.delivery_item_id
    ),
    movements AS (
        SELECT (
                si.sold_at AT TIME ZONE 'Asia/Vladivostok'
            )::date AS report_date,
            si.edition_id,
            1 AS sold_count,
            0 AS returned_count,
            si.amount AS sales_amount,
            0 AS returns_amount
        FROM sold_items AS si
        UNION ALL
        SELECT (
                r.returned_at AT TIME ZONE 'Asia/Vladivostok'
            )::date, si.edition_id, 0, 1, 0, si.amount
        FROM public.returns AS r
            JOIN sold_items AS si ON si.sale_item_id = r.sale_item_id
    )
SELECT
    m.report_date,
    m.edition_id,
    a.title AS album_title,
    e.catalog_number,
    sum(m.sold_count) AS sold_count,
    sum(m.returned_count) AS returned_count,
    sum(m.sales_amount) AS sales_amount,
    sum(m.returns_amount) AS returns_amount,
    sum(
        m.sales_amount - m.returns_amount
    ) AS net_revenue
FROM movements AS m
    JOIN public.editions AS e ON e.id = m.edition_id
    JOIN public.albums AS a ON a.id = e.album_id
GROUP BY
    m.report_date,
    m.edition_id,
    a.title,
    e.catalog_number;

CREATE OR REPLACE VIEW public.v_customer_summary AS
WITH
    receipt_totals AS (
        SELECT
            s.id AS sale_id,
            s.customer_id,
            sum(
                round(
                    si.unit_price * (1 - s.discount / 100),
                    2
                )
            ) AS sales_amount,
            sum(
                round(
                    si.unit_price * (1 - s.discount / 100),
                    2
                )
            ) FILTER (
                WHERE
                    r.id IS NOT NULL
            ) AS returns_amount
        FROM public.sales AS s
            LEFT JOIN public.sale_items AS si ON si.sale_id = s.id
            LEFT JOIN public.returns AS r ON r.sale_item_id = si.id
        WHERE
            s.customer_id IS NOT NULL
        GROUP BY
            s.id,
            s.customer_id
    )
SELECT
    c.id AS customer_id,
    c.first_name,
    c.last_name,
    c.discount AS personal_discount,
    count(rt.sale_id) AS receipt_count,
    COALESCE(sum(rt.sales_amount), 0) AS sales_amount,
    COALESCE(sum(rt.returns_amount), 0) AS returns_amount,
    COALESCE(sum(rt.sales_amount), 0) - COALESCE(sum(rt.returns_amount), 0) AS net_spent
FROM public.customers AS c
    LEFT JOIN receipt_totals AS rt ON rt.customer_id = c.id
GROUP BY
    c.id,
    c.first_name,
    c.last_name,
    c.discount;

COMMIT;