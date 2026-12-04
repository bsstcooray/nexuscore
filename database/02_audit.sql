-- ============================================================================
-- 02_audit.sql  |  Hash-chained, append-only audit ledger
-- ----------------------------------------------------------------------------
-- Every INSERT / UPDATE / DELETE on the core tables writes one AUDIT_LOG row:
--   current_hash = SHA-256( prev_hash | table | record_id | action | old | new | actor | time )
-- so changing, deleting or re-ordering any past row breaks every later hash.
-- The chain is written ONLY by this trigger (the application cannot write it)
-- and is verified ONLY by fn_verify_audit_chain().
-- ============================================================================

-- One canonical hash function, used by BOTH the trigger and the verifier.
CREATE OR REPLACE FUNCTION fn_audit_hash(
    p_prev TEXT, p_table TEXT, p_record INT, p_action TEXT,
    p_old JSONB, p_new JSONB, p_actor TEXT, p_at TIMESTAMPTZ
) RETURNS TEXT
LANGUAGE sql IMMUTABLE
AS $$
    SELECT encode(
        digest(
            p_prev || '|' || p_table || '|' || p_record::TEXT || '|' || p_action || '|' ||
            COALESCE(p_old::TEXT, '') || '|' || COALESCE(p_new::TEXT, '') || '|' ||
            p_actor || '|' || (extract(epoch FROM p_at) * 1000000)::BIGINT::TEXT,
            'sha256'),
        'hex');
$$;

-- Trigger function. SECURITY DEFINER so that a developer saving a task can still
-- append to a ledger that developers are not allowed to read or touch directly.
CREATE OR REPLACE FUNCTION fn_audit_row() RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_prev   TEXT;
    v_old    JSONB;
    v_new    JSONB;
    v_id     INT;
    v_actor  TEXT := COALESCE(NULLIF(current_setting('app.current_username', true), ''), session_user);
    v_now    TIMESTAMPTZ := clock_timestamp();
    v_hash   TEXT;
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN v_old := to_jsonb(OLD) - 'password_hash' - 'mfa_secret'; END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN v_new := to_jsonb(NEW) - 'password_hash' - 'mfa_secret'; END IF;

    -- Primary-key column name is passed as the trigger argument.
    v_id := (COALESCE(v_new, v_old) ->> TG_ARGV[0])::INT;

    -- Serialise chain writers so two concurrent transactions can never fork the chain.
    PERFORM pg_advisory_xact_lock(hashtext('nexuscore.audit_chain'));

    SELECT current_hash INTO v_prev FROM audit_log ORDER BY audit_id DESC LIMIT 1;
    v_prev := COALESCE(v_prev, repeat('0', 64));

    v_hash := fn_audit_hash(v_prev, lower(TG_TABLE_NAME), v_id, TG_OP, v_old, v_new, v_actor, v_now);

    INSERT INTO audit_log (table_name, record_id, action, old_data, new_data, changed_by, changed_at, prev_hash, current_hash)
    VALUES (lower(TG_TABLE_NAME), v_id, TG_OP, v_old, v_new, v_actor, v_now, v_prev, v_hash);

    RETURN NULL;   -- AFTER trigger: return value ignored
END;
$$;

-- Attach the audit trigger to every business table that matters (high-volume telemetry is excluded).
DO $$
DECLARE
    t RECORD;
BEGIN
    FOR t IN
        SELECT * FROM (VALUES
            ('client','client_id'), ('client_interaction','interaction_id'), ('project','project_id'),
            ('employee','employee_id'), ('app_user','user_id'), ('project_assignment','assignment_id'),
            ('task','task_id'), ('bug','bug_id'), ('time_log','log_id'), ('task_dependency','dependency_id'),
            ('github_reference','reference_id')
        ) AS x(tbl, pk)
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%1$s ON %1$s', t.tbl);
        EXECUTE format(
            'CREATE TRIGGER trg_audit_%1$s AFTER INSERT OR UPDATE OR DELETE ON %1$s
             FOR EACH ROW EXECUTE FUNCTION fn_audit_row(%2$L)', t.tbl, t.pk);
    END LOOP;
END $$;

-- ----------------------------------------------------------------------------
-- Append-only enforcement: nobody (not even the API) can UPDATE / DELETE / TRUNCATE the ledger.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_audit_immutable() RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'AUDIT_LOG is append-only: % is not allowed', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$;

CREATE TRIGGER trg_audit_immutable_row
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION fn_audit_immutable();

CREATE TRIGGER trg_audit_immutable_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION fn_audit_immutable();

-- ----------------------------------------------------------------------------
-- Verification: recompute every hash and check every link. One set-based query.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_verify_audit_chain()
RETURNS TABLE (
    total_records   INT,
    valid_records   INT,
    tampered_count  INT,
    is_chain_healthy BOOLEAN,
    broken_audit_ids INT[]
)
LANGUAGE sql STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    WITH chain AS (
        SELECT a.*,
               LAG(a.current_hash) OVER (ORDER BY a.audit_id) AS expected_prev
        FROM audit_log a
    ),
    checked AS (
        SELECT audit_id,
               (current_hash = fn_audit_hash(prev_hash, table_name, record_id, action, old_data, new_data, changed_by, changed_at)
                AND prev_hash = COALESCE(expected_prev, repeat('0', 64))) AS ok
        FROM chain
    )
    SELECT COUNT(*)::INT,
           COUNT(*) FILTER (WHERE ok)::INT,
           COUNT(*) FILTER (WHERE NOT ok)::INT,
           COUNT(*) FILTER (WHERE NOT ok) = 0,
           COALESCE(array_agg(audit_id ORDER BY audit_id) FILTER (WHERE NOT ok), ARRAY[]::INT[])
    FROM checked;
$$;

-- ----------------------------------------------------------------------------
-- DEMO ONLY: simulate an attacker editing the ledger straight in the database,
-- so the tamper detection can be shown live in the viva. It bypasses the
-- immutability trigger the way a superuser could, then the verifier catches it.
-- Reversible so the demo can be repeated. Disabled unless the API enables it.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sp_demo_tamper_audit(p_audit_id INT, p_restore BOOLEAN DEFAULT FALSE)
RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE n INT;
BEGIN
    IF COALESCE(current_setting('app.demo_tools', true), 'off') <> 'on' THEN
        RAISE EXCEPTION 'Demo tamper tool is disabled (set DEMO_TOOLS=true to enable it).';
    END IF;
    ALTER TABLE audit_log DISABLE TRIGGER trg_audit_immutable_row;
    IF p_restore THEN
        UPDATE audit_log SET record_id = record_id - 1000000 WHERE audit_id = p_audit_id AND record_id >= 1000000;
    ELSE
        UPDATE audit_log SET record_id = record_id + 1000000 WHERE audit_id = p_audit_id AND record_id < 1000000;
    END IF;
    GET DIAGNOSTICS n = ROW_COUNT;
    ALTER TABLE audit_log ENABLE TRIGGER trg_audit_immutable_row;
    RETURN CASE WHEN n = 0 THEN 'no change' WHEN p_restore THEN 'restored' ELSE 'tampered' END;
END;
$$;
