BEGIN;

GRANT USAGE ON SCHEMA public TO vinylvault_seller, vinylvault_operations;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO vinylvault_seller;
REVOKE EXECUTE ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;
GRANT EXECUTE ON ALL PROCEDURES IN SCHEMA public TO vinylvault_seller;

-- Правила для сотрудников оставляют хеши доступными только функции входа.
REVOKE ALL ON public.employees FROM PUBLIC, vinylvault_seller, vinylvault_admin;
GRANT SELECT (id, first_name, last_name, middle_name, position, hire_date, is_active, login),
    INSERT (first_name, last_name, middle_name, position, hire_date, is_active, login),
    UPDATE (first_name, last_name, middle_name, position, hire_date, is_active, login),
    DELETE ON public.employees TO vinylvault_seller;

REVOKE ALL ON SCHEMA audit FROM PUBLIC, vinylvault_seller, vinylvault_admin;
REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM PUBLIC, vinylvault_seller, vinylvault_admin;
GRANT USAGE ON SCHEMA audit TO vinylvault_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA audit TO vinylvault_admin;

COMMIT;
