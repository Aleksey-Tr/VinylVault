\getenv admin_password VV_DEMO_ADMIN_PASSWORD
\getenv worker_password VV_DEMO_WORKER_PASSWORD

BEGIN;

CREATE ROLE vv_demo_admin LOGIN PASSWORD:'admin_password';

CREATE ROLE vv_demo_worker LOGIN PASSWORD:'worker_password';

GRANT vinylvault_admin TO vv_demo_admin;

GRANT vinylvault_seller TO vv_demo_worker;

INSERT INTO
    public.employees (
        first_name,
        last_name,
        position,
        hire_date,
        login,
        password_hash
    )
VALUES (
        'Демо',
        'Администратор',
        'Администратор',
        CURRENT_DATE,
        'vv_demo_admin',
        public.crypt (
:'admin_password',
            public.gen_salt ('bf')
        )
    ),
    (
        'Демо',
        'Продавец',
        'Продавец',
        CURRENT_DATE,
        'vv_demo_worker',
        public.crypt (
:'worker_password',
            public.gen_salt ('bf')
        )
    );

COMMIT;