-- Campaign Assistant schema (Appendix A). Idempotent.
-- Run as the app owner role, which must not be a superuser or have BYPASSRLS.
CREATE TABLE IF NOT EXISTS brands (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  login_id TEXT NOT NULL,
  email TEXT NOT NULL,
  name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (brand_id, id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_login ON users (lower(login_id));
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email ON users (lower(email));

CREATE TABLE IF NOT EXISTS participants (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (brand_id, id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_participants_brand_email ON participants (brand_id, lower(email));
CREATE INDEX IF NOT EXISTS ix_participants_brand_name ON participants (brand_id, lower(name));

CREATE TABLE IF NOT EXISTS events (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  title TEXT NOT NULL,
  event_date TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_events_brand_date ON events (brand_id, event_date DESC);

CREATE TABLE IF NOT EXISTS attendances (
  brand_id BIGINT NOT NULL,
  participant_id BIGINT NOT NULL,
  event_id BIGINT NOT NULL,
  attended BOOLEAN NOT NULL,
  PRIMARY KEY (participant_id, event_id),
  FOREIGN KEY (brand_id, participant_id) REFERENCES participants (brand_id, id),
  FOREIGN KEY (brand_id, event_id) REFERENCES events (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_attendances_event ON attendances (brand_id, event_id, attended);

CREATE TABLE IF NOT EXISTS reviews (
  brand_id BIGINT NOT NULL,
  participant_id BIGINT NOT NULL,
  event_id BIGINT NOT NULL,
  reviewed_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (participant_id, event_id),
  FOREIGN KEY (brand_id, participant_id) REFERENCES participants (brand_id, id),
  FOREIGN KEY (brand_id, event_id) REFERENCES events (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_reviews_event ON reviews (brand_id, event_id);

CREATE TABLE IF NOT EXISTS tool_calls (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  user_id BIGINT NOT NULL,
  conversation_id UUID,
  trace_id UUID NOT NULL,
  tool_name TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('agent','ui','system')),
  arguments JSONB NOT NULL DEFAULT '{}',
  status TEXT NOT NULL CHECK (status IN ('success','validation_error','blocked','error')),
  error_code TEXT,
  result_summary JSONB,
  duration_ms INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (brand_id, user_id) REFERENCES users (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_tool_calls_brand_time ON tool_calls (brand_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_tool_calls_trace ON tool_calls (trace_id);

CREATE TABLE IF NOT EXISTS history (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  user_id BIGINT NOT NULL,
  conversation_id UUID NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('user','assistant')),
  content TEXT NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (brand_id, user_id) REFERENCES users (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_history_conv ON history (brand_id, conversation_id, id);

CREATE TABLE IF NOT EXISTS campaigns (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL REFERENCES brands(id),
  name TEXT NOT NULL,
  subject TEXT NOT NULL,
  message TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','rejected')),
  version INT NOT NULL DEFAULT 1,
  created_by BIGINT NOT NULL,
  approved_by BIGINT,
  approved_at TIMESTAMPTZ,
  rejected_by BIGINT,
  rejected_at TIMESTAMPTZ,
  idempotency_key TEXT UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (brand_id, id),
  FOREIGN KEY (brand_id, created_by) REFERENCES users (brand_id, id),
  FOREIGN KEY (brand_id, approved_by) REFERENCES users (brand_id, id),
  FOREIGN KEY (brand_id, rejected_by) REFERENCES users (brand_id, id),
  CHECK (status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_campaigns_brand_status ON campaigns (brand_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_campaigns_brand_time ON campaigns (brand_id, created_at DESC);

CREATE TABLE IF NOT EXISTS campaign_recipients (
  brand_id BIGINT NOT NULL,
  campaign_id BIGINT NOT NULL,
  participant_id BIGINT NOT NULL,
  queued_at TIMESTAMPTZ,
  PRIMARY KEY (campaign_id, participant_id),
  FOREIGN KEY (brand_id, campaign_id) REFERENCES campaigns (brand_id, id),
  FOREIGN KEY (brand_id, participant_id) REFERENCES participants (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_cr_participant ON campaign_recipients (brand_id, participant_id);
CREATE INDEX IF NOT EXISTS ix_cr_unqueued ON campaign_recipients (campaign_id) WHERE queued_at IS NULL;

CREATE TABLE IF NOT EXISTS emails (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  brand_id BIGINT NOT NULL,
  campaign_id BIGINT NOT NULL,
  participant_id BIGINT NOT NULL,
  from_address TEXT NOT NULL,
  to_address TEXT NOT NULL,
  subject TEXT NOT NULL,
  message TEXT NOT NULL,
  upstash_message_id TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (campaign_id, participant_id),
  FOREIGN KEY (campaign_id, participant_id) REFERENCES campaign_recipients (campaign_id, participant_id),
  FOREIGN KEY (brand_id, campaign_id) REFERENCES campaigns (brand_id, id)
);
CREATE INDEX IF NOT EXISTS ix_emails_campaign ON emails (brand_id, campaign_id);

-- Triggers
CREATE OR REPLACE FUNCTION campaigns_guard() RETURNS trigger AS $$
BEGIN
  IF OLD.status = 'approved' THEN
    RAISE EXCEPTION 'approved campaigns are immutable';
  END IF;
  IF NEW.status <> OLD.status AND NOT (
       (OLD.status = 'draft' AND NEW.status IN ('approved','rejected')) OR
       (OLD.status = 'rejected' AND NEW.status = 'approved')) THEN
    RAISE EXCEPTION 'invalid campaign transition % -> %', OLD.status, NEW.status;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_campaigns_guard ON campaigns;
CREATE TRIGGER trg_campaigns_guard BEFORE UPDATE ON campaigns
  FOR EACH ROW EXECUTE FUNCTION campaigns_guard();

CREATE OR REPLACE FUNCTION forbid_mutation() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$ LANGUAGE plpgsql;

DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['tool_calls','history','emails'] LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_append_only ON %I', t, t);
    EXECUTE format('CREATE TRIGGER trg_%I_append_only BEFORE UPDATE OR DELETE ON %I
                    FOR EACH ROW EXECUTE FUNCTION forbid_mutation()', t, t);
  END LOOP;
END $$;

-- Row Level Security (fail closed when app.brand_id is unset)
CREATE OR REPLACE FUNCTION app_brand_id() RETURNS bigint LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.brand_id', true), '')::bigint $$;

DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['participants','events','attendances','reviews','tool_calls',
                           'history','campaigns','campaign_recipients','emails'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS brand_isolation ON %I', t);
    EXECUTE format('CREATE POLICY brand_isolation ON %I
                    USING (brand_id = app_brand_id()) WITH CHECK (brand_id = app_brand_id())', t);
  END LOOP;
END $$;
