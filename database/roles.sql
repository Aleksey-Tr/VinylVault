BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'vinylvault_seller') THEN
        CREATE ROLE vinylvault_seller NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'vinylvault_admin') THEN
        CREATE ROLE vinylvault_admin NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'vinylvault_operations') THEN
        CREATE ROLE vinylvault_operations NOLOGIN;
    END IF;
END;
$$;

GRANT vinylvault_seller TO vinylvault_admin;

COMMIT;
