BEGIN;

CREATE TABLE public.artists (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(128) NOT NULL CHECK (btrim(name) <> ''),
    description TEXT
);

CREATE TABLE public.genres (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(64) NOT NULL UNIQUE CHECK (btrim(name) <> '')
);

CREATE TABLE public.labels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(128) NOT NULL CHECK (btrim(name) <> ''),
    country VARCHAR(64),
    description TEXT
);

CREATE TABLE public.albums (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title VARCHAR(256) NOT NULL CHECK (btrim(title) <> ''),
    release_year SMALLINT CHECK (
        release_year BETWEEN 1800 AND 9999
    ),
    description TEXT
);

CREATE INDEX idx_albums_title ON public.albums (title);

CREATE TABLE public.album_artists (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    album_id BIGINT NOT NULL REFERENCES public.albums (id) ON DELETE CASCADE,
    artist_id BIGINT NOT NULL REFERENCES public.artists (id) ON DELETE RESTRICT,
    UNIQUE (album_id, artist_id)
);

CREATE INDEX idx_album_artists_artist ON public.album_artists (artist_id);

CREATE TABLE public.album_genres (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    album_id BIGINT NOT NULL REFERENCES public.albums (id) ON DELETE CASCADE,
    genre_id BIGINT NOT NULL REFERENCES public.genres (id) ON DELETE RESTRICT,
    UNIQUE (album_id, genre_id)
);

CREATE INDEX idx_album_genres_genre ON public.album_genres (genre_id);

CREATE TABLE public.editions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    album_id BIGINT NOT NULL REFERENCES public.albums (id) ON DELETE RESTRICT,
    label_id BIGINT NOT NULL REFERENCES public.labels (id) ON DELETE RESTRICT,
    catalog_number VARCHAR(64),
    release_year SMALLINT CHECK (
        release_year BETWEEN 1800 AND 9999
    ),
    country VARCHAR(64),
    format VARCHAR(8) NOT NULL CHECK (
        format IN ('LP', 'EP', 'Single')
    ),
    rpm_speed SMALLINT NOT NULL CHECK (rpm_speed IN (33, 45, 78)),
    inch_diameter SMALLINT NOT NULL CHECK (inch_diameter IN (7, 10, 12)),
    disc_count SMALLINT NOT NULL DEFAULT 1 CHECK (disc_count > 0),
    color VARCHAR(64)
);

CREATE INDEX idx_editions_album ON public.editions (album_id);

CREATE INDEX idx_editions_label ON public.editions (label_id);

CREATE TABLE public.suppliers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(128) NOT NULL CHECK (btrim(name) <> ''),
    phone VARCHAR(32),
    email VARCHAR(128),
    address TEXT,
    CONSTRAINT suppliers_has_contact CHECK (
        (
            phone IS NOT NULL
            AND btrim(phone) <> ''
        )
        OR (
            email IS NOT NULL
            AND btrim(email) <> ''
        )
    )
);

CREATE TABLE public.employees (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name VARCHAR(64) NOT NULL CHECK (btrim(first_name) <> ''),
    last_name VARCHAR(64) NOT NULL CHECK (btrim(last_name) <> ''),
    middle_name VARCHAR(64),
    position VARCHAR(64) NOT NULL CHECK (btrim(position) <> ''),
    hire_date DATE NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    login VARCHAR(63) UNIQUE CHECK (btrim(login) <> ''),
    password_hash TEXT
);

CREATE TABLE public.customers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name VARCHAR(64) NOT NULL CHECK (btrim(first_name) <> ''),
    last_name VARCHAR(64),
    phone VARCHAR(32) UNIQUE CHECK (btrim(phone) <> ''),
    discount NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (discount BETWEEN 0 AND 20)
);

CREATE TABLE public.deliveries (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_id BIGINT NOT NULL REFERENCES public.suppliers (id) ON DELETE RESTRICT,
    employee_id BIGINT NOT NULL REFERENCES public.employees (id) ON DELETE RESTRICT,
    received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    document_number VARCHAR(64),
    note TEXT
);

CREATE INDEX idx_deliveries_supplier ON public.deliveries (supplier_id);

CREATE INDEX idx_deliveries_employee ON public.deliveries (employee_id);

CREATE INDEX idx_deliveries_received_at ON public.deliveries (received_at);

CREATE TABLE public.delivery_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    delivery_id BIGINT NOT NULL REFERENCES public.deliveries (id) ON DELETE RESTRICT,
    edition_id BIGINT NOT NULL REFERENCES public.editions (id) ON DELETE RESTRICT,
    purchase_price NUMERIC(12, 2) NOT NULL CHECK (
        purchase_price >= 0
        AND purchase_price <> 'NaN'::NUMERIC
    )
);

CREATE INDEX idx_delivery_items_delivery ON public.delivery_items (delivery_id);

CREATE INDEX idx_delivery_items_edition ON public.delivery_items (edition_id);

CREATE TABLE public.copies (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    delivery_item_id BIGINT NOT NULL REFERENCES public.delivery_items (id) ON DELETE RESTRICT,
    inventory_code VARCHAR(32) NOT NULL UNIQUE CHECK (btrim(inventory_code) <> ''),
    record_condition VARCHAR(3) NOT NULL CHECK (
        record_condition IN (
            'M',
            'NM',
            'VG+',
            'VG',
            'G+',
            'G',
            'F',
            'P'
        )
    ),
    sleeve_condition VARCHAR(3) CHECK (
        sleeve_condition IN (
            'M',
            'NM',
            'VG+',
            'VG',
            'G+',
            'G',
            'F',
            'P'
        )
    ),
    sale_price NUMERIC(12, 2) NOT NULL CHECK (
        sale_price >= 0
        AND sale_price <> 'NaN'::NUMERIC
    ),
    status VARCHAR(16) NOT NULL DEFAULT 'in_stock' CHECK (
        status IN (
            'in_stock',
            'sold',
            'withdrawn'
        )
    )
);

CREATE INDEX idx_copies_delivery_item ON public.copies (delivery_item_id);

CREATE INDEX idx_copies_status ON public.copies (status);

CREATE TABLE public.sales (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_id BIGINT NOT NULL REFERENCES public.employees (id) ON DELETE RESTRICT,
    customer_id BIGINT REFERENCES public.customers (id) ON DELETE RESTRICT,
    sold_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    discount NUMERIC(5, 2) NOT NULL CHECK (discount BETWEEN 0 AND 30)
);

CREATE INDEX idx_sales_employee ON public.sales (employee_id);

CREATE INDEX idx_sales_customer ON public.sales (customer_id);

CREATE INDEX idx_sales_sold_at ON public.sales (sold_at);

CREATE TABLE public.sale_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_id BIGINT NOT NULL REFERENCES public.sales (id) ON DELETE RESTRICT,
    copy_id BIGINT NOT NULL REFERENCES public.copies (id) ON DELETE RESTRICT,
    unit_price NUMERIC(12, 2) NOT NULL CHECK (
        unit_price >= 0
        AND unit_price <> 'NaN'::NUMERIC
    ),
    UNIQUE (sale_id, copy_id)
);

CREATE INDEX idx_sale_items_copy ON public.sale_items (copy_id);

-- Возврат сохраняет исходную продажу. Одну позицию можно вернуть только один раз.
CREATE TABLE public.returns (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sale_item_id BIGINT NOT NULL UNIQUE REFERENCES public.sale_items (id) ON DELETE RESTRICT,
    employee_id BIGINT NOT NULL REFERENCES public.employees (id) ON DELETE RESTRICT,
    returned_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reason TEXT NOT NULL CHECK (btrim(reason) <> '')
);

CREATE INDEX idx_returns_employee ON public.returns (employee_id);

COMMENT ON TABLE public.artists IS 'Исполнители и музыкальные коллективы';

COMMENT ON TABLE public.genres IS 'Музыкальные жанры';

COMMENT ON TABLE public.labels IS 'Лейблы, выпускающие издания альбомов';

COMMENT ON TABLE public.albums IS 'Альбомы независимо от конкретного издания';

COMMENT ON TABLE public.album_artists IS 'Связь альбомов с исполнителями';

COMMENT ON TABLE public.album_genres IS 'Связь альбомов с жанрами';

COMMENT ON TABLE public.editions IS 'Конкретные издания альбомов на виниле';

COMMENT ON TABLE public.suppliers IS 'Поставщики магазина';

COMMENT ON TABLE public.employees IS 'Сотрудники магазина';

COMMENT ON TABLE public.customers IS 'Покупатели и их текущие персональные скидки';

COMMENT ON TABLE public.deliveries IS 'Документы поступления товара';

COMMENT ON TABLE public.delivery_items IS 'Издания и закупочные цены в поступлении';

COMMENT ON TABLE public.copies IS 'Отдельные физические экземпляры пластинок';

COMMENT ON TABLE public.sales IS 'Продажи с зафиксированной скидкой';

COMMENT ON TABLE public.sale_items IS 'Проданные экземпляры с зафиксированными ценами';

COMMENT ON TABLE public.returns IS 'Возвраты экземпляров по позициям продаж';

COMMENT ON COLUMN public.editions.rpm_speed IS '33 обозначает скорость 33 1/3 оборота в минуту';

COMMENT ON COLUMN public.copies.sleeve_condition IS 'NULL означает отсутствие конверта';

COMMENT ON COLUMN public.copies.status IS 'in_stock — на складе; sold — продан; withdrawn — снят с продажи';

COMMENT ON COLUMN public.employees.login IS 'Необязательное имя роли PostgreSQL для входа в приложение';
COMMENT ON COLUMN public.employees.password_hash IS 'Хеш bcrypt для проверки входа в приложение';

COMMENT ON COLUMN public.sale_items.unit_price IS 'Историческая цена до скидки; не зависит от текущей copies.sale_price';

COMMIT;
