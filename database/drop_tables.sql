-- Удаляет все таблицы VinylVault вместе с данными из выбранной базы.
BEGIN;

DROP VIEW IF EXISTS
    public.v_catalog,
    public.v_sales_report,
    public.v_customer_summary;

DROP TABLE IF EXISTS
    public.returns,
    public.sale_items,
    public.sales,
    public.copies,
    public.delivery_items,
    public.deliveries,
    public.customers,
    public.employees,
    public.suppliers,
    public.editions,
    public.album_genres,
    public.album_artists,
    public.albums,
    public.labels,
    public.genres,
    public.artists;

COMMIT;
