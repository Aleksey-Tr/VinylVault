-- VinylVault. Учебные примеры: все исполнители, альбомы и организации вымышлены.
-- Выполнять один раз после init.sql. При ошибке вся загрузка отменяется.
-- Статусы экземпляров заданы вручную: триггеры появятся в следующей итерации.
BEGIN;

-- Анонимный блок нужен только для получения сгенерированных id через RETURNING.
-- Он не создаёт хранимую процедуру в базе.
DO $$
DECLARE
    v_artist_north BIGINT;
    v_artist_coast BIGINT;
    v_artist_maria BIGINT;
    v_rock BIGINT;
    v_jazz BIGINT;
    v_electronic BIGINT;
    v_label_vault BIGINT;
    v_label_north BIGINT;
    v_album_night BIGINT;
    v_album_sea BIGINT;
    v_album_city BIGINT;
    v_edition_night BIGINT;
    v_edition_night_color BIGINT;
    v_edition_sea BIGINT;
    v_edition_city BIGINT;
    v_supplier BIGINT;
    v_manager BIGINT;
    v_seller BIGINT;
    v_customer BIGINT;
    v_delivery BIGINT;
    v_line_night BIGINT;
    v_line_color BIGINT;
    v_line_sea BIGINT;
    v_line_city BIGINT;
    v_copy_1 BIGINT;
    v_copy_2 BIGINT;
    v_sale_1 BIGINT;
    v_sale_2 BIGINT;
    v_returned_item BIGINT;
BEGIN
    INSERT INTO public.artists(name) VALUES ('Северный звук') RETURNING id INTO v_artist_north;
    INSERT INTO public.artists(name) VALUES ('Тихий берег') RETURNING id INTO v_artist_coast;
    INSERT INTO public.artists(name) VALUES ('Мария Волна') RETURNING id INTO v_artist_maria;

    INSERT INTO public.genres(name) VALUES ('Рок') RETURNING id INTO v_rock;
    INSERT INTO public.genres(name) VALUES ('Джаз') RETURNING id INTO v_jazz;
    INSERT INTO public.genres(name) VALUES ('Электроника') RETURNING id INTO v_electronic;

    INSERT INTO public.labels(name, country) VALUES ('Vault Records', 'Россия') RETURNING id INTO v_label_vault;
    INSERT INTO public.labels(name, country) VALUES ('North Press', 'Россия') RETURNING id INTO v_label_north;

    INSERT INTO public.albums(title, release_year) VALUES ('Ночные маршруты', 2020) RETURNING id INTO v_album_night;
    INSERT INTO public.albums(title, release_year) VALUES ('У моря', 2022) RETURNING id INTO v_album_sea;
    INSERT INTO public.albums(title, release_year) VALUES ('Город после дождя', 2023) RETURNING id INTO v_album_city;

    INSERT INTO public.album_artists(album_id, artist_id) VALUES
        (v_album_night, v_artist_north), (v_album_sea, v_artist_coast),
        (v_album_city, v_artist_maria), (v_album_city, v_artist_coast);
    INSERT INTO public.album_genres(album_id, genre_id) VALUES
        (v_album_night, v_rock), (v_album_sea, v_jazz),
        (v_album_city, v_jazz), (v_album_city, v_electronic);

    INSERT INTO public.editions(album_id, label_id, catalog_number, release_year, country,
                               format, rpm_speed, inch_diameter, disc_count, color)
    VALUES (v_album_night, v_label_vault, 'VV-001', 2020, 'Россия', 'LP', 33, 12, 1, 'Чёрный')
    RETURNING id INTO v_edition_night;
    INSERT INTO public.editions(album_id, label_id, catalog_number, release_year, country,
                               format, rpm_speed, inch_diameter, disc_count, color)
    VALUES (v_album_night, v_label_vault, 'VV-001-B', 2024, 'Россия', 'LP', 33, 12, 1, 'Синий')
    RETURNING id INTO v_edition_night_color;
    INSERT INTO public.editions(album_id, label_id, catalog_number, release_year, country,
                               format, rpm_speed, inch_diameter, disc_count, color)
    VALUES (v_album_sea, v_label_north, 'NP-010', 2022, 'Россия', 'LP', 33, 12, 1, 'Чёрный')
    RETURNING id INTO v_edition_sea;
    INSERT INTO public.editions(album_id, label_id, catalog_number, release_year, country,
                               format, rpm_speed, inch_diameter, disc_count, color)
    VALUES (v_album_city, v_label_north, 'NP-011', 2023, 'Россия', 'EP', 45, 10, 1, 'Прозрачный')
    RETURNING id INTO v_edition_city;

    INSERT INTO public.suppliers(name, phone, email, address)
    VALUES ('Винил Поставка', '+7 900 000-00-01', 'supply@example.com', 'г. Владивосток, ул. Учебная, д. 1')
    RETURNING id INTO v_supplier;
    INSERT INTO public.employees(first_name, last_name, position, hire_date)
    VALUES ('Анна', 'Морозова', 'Администратор', DATE '2025-01-15') RETURNING id INTO v_manager;
    INSERT INTO public.employees(first_name, last_name, position, hire_date)
    VALUES ('Илья', 'Соколов', 'Продавец', DATE '2025-06-01') RETURNING id INTO v_seller;
    INSERT INTO public.customers(first_name, last_name, phone, discount)
    VALUES ('Алексей', 'Орлов', '+7 900 000-00-02', 10) RETURNING id INTO v_customer;
    INSERT INTO public.customers(first_name, discount) VALUES ('Елена', 0);

    INSERT INTO public.deliveries(supplier_id, employee_id, received_at, document_number)
    VALUES (v_supplier, v_manager, TIMESTAMPTZ '2026-11-20 10:00:00+10', 'ПОСТ-001')
    RETURNING id INTO v_delivery;
    INSERT INTO public.delivery_items(delivery_id, edition_id, purchase_price)
    VALUES (v_delivery, v_edition_night, 600) RETURNING id INTO v_line_night;
    INSERT INTO public.delivery_items(delivery_id, edition_id, purchase_price)
    VALUES (v_delivery, v_edition_night_color, 1600) RETURNING id INTO v_line_color;
    INSERT INTO public.delivery_items(delivery_id, edition_id, purchase_price)
    VALUES (v_delivery, v_edition_sea, 1200) RETURNING id INTO v_line_sea;
    INSERT INTO public.delivery_items(delivery_id, edition_id, purchase_price)
    VALUES (v_delivery, v_edition_city, 800) RETURNING id INTO v_line_city;

    INSERT INTO public.copies(delivery_item_id, inventory_code, record_condition, sleeve_condition, sale_price, status)
    VALUES (v_line_night, 'VV-0001', 'VG+', 'VG', 1200, 'sold') RETURNING id INTO v_copy_1;
    INSERT INTO public.copies(delivery_item_id, inventory_code, record_condition, sleeve_condition, sale_price, status)
    VALUES (v_line_sea, 'VV-0002', 'NM', 'NM', 2000, 'sold') RETURNING id INTO v_copy_2;
    INSERT INTO public.copies(delivery_item_id, inventory_code, record_condition, sleeve_condition, sale_price, status)
    VALUES
        (v_line_night, 'VV-0003', 'VG', NULL, 900, 'withdrawn'),
        (v_line_color, 'VV-0004', 'M', 'M', 2800, 'in_stock'),
        (v_line_sea, 'VV-0005', 'NM', 'VG+', 1900, 'in_stock'),
        (v_line_city, 'VV-0006', 'M', 'M', 1500, 'in_stock');

    -- Первый чек: 1000 + 2000 минус 10% = 2700 рублей.
    INSERT INTO public.sales(employee_id, customer_id, sold_at, discount)
    VALUES (v_seller, v_customer, TIMESTAMPTZ '2026-11-21 12:00:00+10', 10) RETURNING id INTO v_sale_1;
    INSERT INTO public.sale_items(sale_id, copy_id, unit_price)
    VALUES (v_sale_1, v_copy_1, 1000) RETURNING id INTO v_returned_item;
    INSERT INTO public.sale_items(sale_id, copy_id, unit_price) VALUES (v_sale_1, v_copy_2, 2000);

    -- Возврат первой позиции на 900 рублей; исходный чек сохраняется.
    INSERT INTO public.returns(sale_item_id, employee_id, returned_at, reason)
    VALUES (v_returned_item, v_seller, TIMESTAMPTZ '2026-11-22 11:00:00+10', 'Покупатель вернул экземпляр');

    -- Тот же экземпляр продан повторно за 1200 рублей, без регистрации покупателя.
    INSERT INTO public.sales(employee_id, sold_at, discount)
    VALUES (v_seller, TIMESTAMPTZ '2026-11-23 14:00:00+10', 0) RETURNING id INTO v_sale_2;
    INSERT INTO public.sale_items(sale_id, copy_id, unit_price) VALUES (v_sale_2, v_copy_1, 1200);
END;
$$;

COMMIT;
