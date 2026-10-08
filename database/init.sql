CREATE TABLE IF NOT EXISTS public.genres (
    id SERIAL,
    name VARCHAR(32) NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS public.artists (
    id SERIAL,
    name VARCHAR(128) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (name)
);

CREATE TABLE IF NOT EXISTS public.publishers (
    id SERIAL,
    name VARCHAR(256) NOT NULL,
    address TEXT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (name)
);

CREATE TABLE IF NOT EXISTS public.albums (
    id SERIAL,
    title VARCHAR(256) NOT NULL,
    release_date DATE NOT NULL,
    is_compilation BOOLEAN NOT NULL DEFAULT false,
    tracks_count INTEGER NOT NULL,
    description TEXT,
    duration INTEGER NOT NULL,
    cover BYTEA,
    price MONEY NOT NULL,
    stock INTEGER NOT NULL,
    weight INTEGER NOT NULL,
    rpm_speed INTEGER NOT NULL,
    inch_diameter INTEGER NOT NULL,
    publisher_id INTEGER NOT NULL REFERENCES public.publishers (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS public.album_to_genre (
    album_id INTEGER NOT NULL REFERENCES public.albums (id) ON UPDATE CASCADE ON DELETE CASCADE,
    genre_id INTEGER NOT NULL REFERENCES public.genres (id) ON UPDATE CASCADE ON DELETE CASCADE,
    PRIMARY KEY (album_id, genre_id)
);

CREATE TABLE IF NOT EXISTS public.artist_to_album (
    artist_id INTEGER NOT NULL REFERENCES public.artists (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    album_id INTEGER NOT NULL REFERENCES public.albums (id) ON UPDATE CASCADE ON DELETE CASCADE,
    PRIMARY KEY (artist_id, album_id)
);

CREATE TABLE IF NOT EXISTS public.customers (
    id SERIAL,
    first_name VARCHAR(64) NOT NULL,
    second_name VARCHAR(64) NOT NULL,
    third_name VARCHAR(64),
    phone VARCHAR(20) NOT NULL,
    discount NUMERIC NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (phone)
);

CREATE TABLE IF NOT EXISTS public.employees (
    id SERIAL,
    first_name VARCHAR(64) NOT NULL,
    second_name VARCHAR(64) NOT NULL,
    third_name VARCHAR(64),
    position VARCHAR(128) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    hire_date DATE NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS public.sales (
    id SERIAL,
    customer_id INTEGER DEFAULT NULL REFERENCES public.customers (id) ON UPDATE CASCADE ON DELETE SET NULL,
    discount NUMERIC DEFAULT NULL,
    total_cost MONEY NOT NULL DEFAULT 0.00::MONEY,
    sold_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    employee INTEGER NOT NULL REFERENCES public.employees (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS public.sale_items (
    id SERIAL,
    album_id INTEGER NOT NULL REFERENCES public.albums (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    sale_id INTEGER NOT NULL REFERENCES public.sales (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    amount INTEGER NOT NULL,
    total MONEY NOT NULL DEFAULT 0.00::MONEY,
    PRIMARY KEY (id)
);