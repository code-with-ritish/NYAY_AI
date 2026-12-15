-- =============================================================================
-- NyayAI – Smart Legal Assistant
-- Production PostgreSQL + pgvector Relational Database Schema
-- Designed for multi-tenant advocate/law-firm workspace isolation & DPDP 2023
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector"; -- pgvector for RAG embeddings

-- 1. Workspaces (Individual Advocate Chamber or Law Firm)
CREATE TABLE workspaces (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            VARCHAR(200) NOT NULL,
    workspace_type  VARCHAR(30) NOT NULL CHECK (workspace_type IN ('individual', 'law_firm')),
    firm_reg_number VARCHAR(100),
    bar_council_id  VARCHAR(100),
    primary_court   VARCHAR(200),
    address         TEXT,
    dpdp_consent_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Users & RBAC (Advocate, Associate, Clerk, Admin)
CREATE TABLE users (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    full_name           VARCHAR(150) NOT NULL,
    email               VARCHAR(200) NOT NULL UNIQUE,
    mobile              VARCHAR(20) NOT NULL,
    password_hash       TEXT NOT NULL,
    role                VARCHAR(20) NOT NULL CHECK (role IN ('advocate', 'associate', 'clerk', 'admin')),
    bar_enrolment_no    VARCHAR(100),
    specialization      VARCHAR(200),
    courts_practiced    TEXT,
    email_verified      BOOLEAN NOT NULL DEFAULT FALSE,
    mobile_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at       TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Verification Tokens (Email/Mobile OTP & Password Reset)
CREATE TABLE verification_tokens (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose     VARCHAR(30) NOT NULL CHECK (purpose IN ('email_verify', 'mobile_verify', 'password_reset')),
    token_hash  TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Clients (Sensitive IDs & Notes encrypted at application layer)
CREATE TABLE clients (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id            UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    full_name               VARCHAR(200) NOT NULL,
    mobile                  VARCHAR(25) NOT NULL,
    email                   VARCHAR(200),
    address                 TEXT,
    encrypted_id_details    TEXT, -- Fernet AES-encrypted PAN/Aadhaar/ID reference
    id_type                 VARCHAR(50),
    encrypted_notes         TEXT, -- Fernet AES-encrypted confidential client notes
    total_fee_agreed        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    fee_paid                NUMERIC(12, 2) NOT NULL DEFAULT 0,
    dpdp_consent_obtained   BOOLEAN NOT NULL DEFAULT TRUE,
    created_by              UUID REFERENCES users(id),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE client_meetings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    client_id       UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    meeting_date    TIMESTAMPTZ NOT NULL,
    summary         TEXT NOT NULL,
    action_items    TEXT,
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Cases
CREATE TABLE cases (
    id                      UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id            UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    client_id               UUID REFERENCES clients(id) ON DELETE SET NULL,
    case_title              VARCHAR(300) NOT NULL,
    case_number             VARCHAR(100) NOT NULL,
    cnr_number              VARCHAR(32),
    case_type               VARCHAR(100) NOT NULL,
    court_name              VARCHAR(250) NOT NULL,
    court_location          VARCHAR(200),
    judge_name              VARCHAR(150),
    petitioner_name         VARCHAR(250) NOT NULL,
    respondent_name         VARCHAR(250) NOT NULL,
    client_name             VARCHAR(200) NOT NULL,
    opposite_party_name     VARCHAR(250),
    advocate_name           VARCHAR(200) NOT NULL,
    filing_date             DATE,
    next_hearing_date       DATE,
    previous_hearing_date   DATE,
    case_status             VARCHAR(60) NOT NULL DEFAULT 'Pending',
    case_category           VARCHAR(100) NOT NULL,
    relevant_sections       TEXT,
    case_description        TEXT,
    important_notes         TEXT,
    retrieval_source        VARCHAR(200),
    retrieved_at            TIMESTAMPTZ,
    is_sample_demo          BOOLEAN NOT NULL DEFAULT FALSE,
    created_by              UUID REFERENCES users(id),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Case Hearing History & Calendar Events
CREATE TABLE hearings (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE CASCADE,
    event_type          VARCHAR(40) NOT NULL DEFAULT 'court_hearing',
    title               VARCHAR(250) NOT NULL,
    hearing_date        DATE NOT NULL,
    hearing_time        VARCHAR(20),
    court_room          VARCHAR(120),
    purpose             TEXT,
    outcome_notes       TEXT,
    source              VARCHAR(120) DEFAULT 'Manual Entry',
    is_completed        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Tasks & Reminders (7/3/1/0 day court reminders + personal tasks)
CREATE TABLE tasks_reminders (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    hearing_id      UUID REFERENCES hearings(id) ON DELETE CASCADE,
    title           VARCHAR(250) NOT NULL,
    description     TEXT,
    due_date        DATE NOT NULL,
    priority        VARCHAR(20) NOT NULL DEFAULT 'Medium',
    reminder_offset INTEGER, -- 7, 3, 1, or 0 days before hearing
    status          VARCHAR(20) NOT NULL DEFAULT 'Pending',
    assigned_to     UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Legal Documents & RAG Embeddings
CREATE TABLE documents (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE CASCADE,
    client_id           UUID REFERENCES clients(id) ON DELETE SET NULL,
    filename            VARCHAR(255) NOT NULL,
    stored_path         TEXT NOT NULL,
    mime_type           VARCHAR(120),
    file_size_bytes     BIGINT NOT NULL DEFAULT 0,
    sha256_checksum     VARCHAR(64),
    category            VARCHAR(80) NOT NULL,
    notes               TEXT,
    extracted_text      TEXT,
    extracted_entities  JSONB,
    ai_summary          TEXT,
    uploaded_by         UUID REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE document_chunks (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       VECTOR(1536) -- pgvector embedding for semantic RAG
);

-- 9. AI Case Analyses & Conversations
CREATE TABLE case_analyses (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    version_no      INTEGER NOT NULL DEFAULT 1,
    provider_mode   VARCHAR(80) NOT NULL,
    analysis_json   JSONB NOT NULL,
    created_by      UUID REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ai_conversations (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE SET NULL,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant')),
    message_text    TEXT NOT NULL,
    structured_json JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Legal Drafts
CREATE TABLE legal_drafts (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    case_id             UUID REFERENCES cases(id) ON DELETE SET NULL,
    template_type       VARCHAR(100) NOT NULL,
    title               VARCHAR(250) NOT NULL,
    content_markdown    TEXT NOT NULL,
    status              VARCHAR(40) NOT NULL DEFAULT 'draft_pending_review',
    approved_by         UUID REFERENCES users(id),
    approved_at         TIMESTAMPTZ,
    created_by          UUID REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Notifications & Audit Logs
CREATE TABLE notifications (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         UUID REFERENCES users(id) ON DELETE CASCADE,
    case_id         UUID REFERENCES cases(id) ON DELETE CASCADE,
    category        VARCHAR(60) NOT NULL,
    title           VARCHAR(250) NOT NULL,
    message         TEXT NOT NULL,
    is_read         BOOLEAN NOT NULL DEFAULT FALSE,
    channel         VARCHAR(30) NOT NULL DEFAULT 'in_app',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    workspace_id    UUID REFERENCES workspaces(id) ON DELETE SET NULL,
    user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
    action          VARCHAR(100) NOT NULL,
    resource_type   VARCHAR(80) NOT NULL,
    resource_id     VARCHAR(100),
    details         TEXT,
    ip_address      VARCHAR(60),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cases_workspace ON cases(workspace_id);
CREATE INDEX idx_cases_cnr ON cases(workspace_id, cnr_number);
CREATE INDEX idx_clients_workspace ON clients(workspace_id);
CREATE INDEX idx_documents_workspace_case ON documents(workspace_id, case_id);
CREATE INDEX idx_hearings_workspace_date ON hearings(workspace_id, hearing_date);
CREATE INDEX idx_audit_workspace_time ON audit_logs(workspace_id, created_at DESC);
