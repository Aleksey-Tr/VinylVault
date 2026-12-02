BEGIN;

CREATE SCHEMA audit;
REVOKE ALL ON SCHEMA audit FROM PUBLIC;

CREATE TABLE audit.dml_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    login_role NAME NOT NULL DEFAULT session_user,
    operation TEXT NOT NULL CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')),
    schema_name NAME NOT NULL,
    table_name NAME NOT NULL,
    old_row JSONB,
    new_row JSONB
);

CREATE TABLE audit.ddl_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    login_role NAME NOT NULL DEFAULT session_user,
    event_type TEXT NOT NULL CHECK (event_type IN ('ddl_command_end', 'sql_drop')),
    command_tag TEXT NOT NULL,
    object_type TEXT,
    schema_name TEXT,
    object_identity TEXT,
    original_drop BOOLEAN
);

REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA audit FROM PUBLIC;

CREATE FUNCTION audit.log_dml()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    INSERT INTO audit.dml_log (operation, schema_name, table_name, old_row, new_row)
    VALUES (
        TG_OP,
        TG_TABLE_SCHEMA,
        TG_TABLE_NAME,
        CASE WHEN TG_OP IN ('UPDATE', 'DELETE') THEN to_jsonb(OLD) - 'password_hash' END,
        CASE WHEN TG_OP IN ('INSERT', 'UPDATE') THEN to_jsonb(NEW) - 'password_hash' END
    );

    RETURN NULL;
END;
$$;

CREATE FUNCTION audit.log_ddl()
RETURNS EVENT_TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF TG_TAG LIKE 'CREATE %' OR TG_TAG LIKE 'ALTER %' THEN
        INSERT INTO audit.ddl_log (event_type, command_tag, object_type, schema_name, object_identity)
        SELECT TG_EVENT, cmd.command_tag, cmd.object_type, cmd.schema_name, cmd.object_identity
        FROM pg_event_trigger_ddl_commands() AS cmd;
    END IF;
END;
$$;

CREATE FUNCTION audit.log_drop()
RETURNS EVENT_TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    INSERT INTO audit.ddl_log (
        event_type, command_tag, object_type, schema_name, object_identity, original_drop
    )
    SELECT TG_EVENT, TG_TAG, obj.object_type, obj.schema_name, obj.object_identity, obj.original
    FROM pg_event_trigger_dropped_objects() AS obj;
END;
$$;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA audit FROM PUBLIC;

DO $$
DECLARE
    v_table TEXT;
BEGIN
    FOREACH v_table IN ARRAY ARRAY[
        'artists', 'genres', 'labels', 'albums', 'album_artists', 'album_genres',
        'editions', 'suppliers', 'employees', 'customers', 'deliveries',
        'delivery_items', 'copies', 'sales', 'sale_items', 'returns'
    ] LOOP
        EXECUTE format(
            'CREATE TRIGGER trg_audit_dml
             AFTER INSERT OR UPDATE OR DELETE ON public.%I
             FOR EACH ROW EXECUTE FUNCTION audit.log_dml()',
            v_table
        );

        EXECUTE format(
            'CREATE TRIGGER trg_audit_truncate
             AFTER TRUNCATE ON public.%I
             FOR EACH STATEMENT EXECUTE FUNCTION audit.log_dml()',
            v_table
        );
    END LOOP;
END;
$$;

CREATE EVENT TRIGGER trg_audit_ddl ON ddl_command_end
EXECUTE FUNCTION audit.log_ddl();

CREATE EVENT TRIGGER trg_audit_drop ON sql_drop
EXECUTE FUNCTION audit.log_drop();

COMMIT;
