BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;

CREATE OR REPLACE FUNCTION public.check_employee_login(p_password text)
RETURNS TABLE (employee_id bigint, employee_name text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT id, concat_ws(' ', first_name, last_name, middle_name)
    FROM public.employees
    WHERE login = session_user::text AND is_active
      AND octet_length(p_password) <= 72
      AND password_hash = public.crypt(p_password, password_hash);
$$;

GRANT SELECT (id, first_name, last_name, middle_name, is_active, login, password_hash)
    ON public.employees TO vinylvault_operations;
ALTER FUNCTION public.check_employee_login(text) OWNER TO vinylvault_operations;
REVOKE EXECUTE ON FUNCTION public.check_employee_login(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.check_employee_login(text) TO vinylvault_seller;

COMMIT;
