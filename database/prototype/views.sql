CREATE OR REPLACE VIEW public.v_albums_details AS
SELECT
    a.id AS album_id,
    a.title AS album_title,
    art.name AS artist_name,
    p.name AS publisher_name,
    a.price,
    a.stock,
    a.rpm_speed,
    a.inch_diameter,
    a.release_date
FROM public.albums a
    JOIN public.publishers p ON p.id = a.publisher_id
    LEFT JOIN public.artist_to_album ata ON ata.album_id = a.id
    LEFT JOIN public.artists art ON art.id = ata.artist_id;

CREATE OR REPLACE VIEW public.v_album_monthly_sales AS
SELECT
    a.id AS album_id,
    a.title AS album_title,
    a.price AS current_price,
    a.stock AS current_stock,
    MAX(p.sold_at) as last_sold,
    COALESCE(
        SUM(pi.amount) FILTER (WHERE
                    p.sold_at >= CURRENT_DATE - INTERVAL '30 days'),
        0
    ) AS sold_copies_last_month,
    COALESCE(
        SUM(a.price::numeric * pi.amount * (1.0 - p.discount / 100.0)) FILTER (WHERE
                    p.sold_at >= CURRENT_DATE - INTERVAL '30 days'
            ),
        0.0
    ) AS revenue_last_month
FROM public.albums a
    LEFT JOIN public.purchase_items pi ON a.id = pi.album_id
    LEFT JOIN public.purchases p ON pi.purchase_id = p.id
GROUP BY
    a.id

CREATE OR REPLACE VIEW public.v_customer_summary AS
SELECT
    c.id AS customer_id,
    c.first_name,
    c.second_name,
    c.phone,
    c.discount AS personal_discount,
    COUNT(p.id) AS total_purchases_count,
    COALESCE(SUM(p.total_cost), '0.00'::money) AS total_spent,
    COALESCE(
        (SUM(p.total_cost::numeric) / NULLIF(COUNT(p.id), 0))::money,
        '0.00'::money) AS avg_receipt,
    MAX(p.sold_at) AS last_purchase_at,
    COALESCE(SUM(pi.amount), 0) AS total_vinyls_bought
FROM public.customers c
    LEFT JOIN public.purchases p ON p.customer_id = c.id
    LEFT JOIN public.purchase_items pi ON pi.purchase_id = p.id
GROUP BY
    c.id;