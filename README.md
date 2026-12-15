# NyayAI – Smart Legal Assistant

AI-Powered Advocate Case Management, Legal Research, Court Calendar & Drafting Platform built specifically for Indian Advocates and Law Firms.

## Key Modules
1. **Authentication & Security**: Individual Advocate & Law Firm workspaces, RBAC (`advocate`, `associate`, `clerk`, `admin`), PBKDF2-SHA256 passwords, signed JWT with automatic session expiry & revocation, Email/Mobile OTP verification, Forgot/Reset Password, Fernet AES encryption for sensitive client identifiers, audit logging, and DPDP Act 2023 backup/consent controls.
2. **Main Dashboard**: Real-time KPIs (active, pending, disposed, clients, today's & upcoming hearings, overdue tasks, notifications) and SVG charts (Cases by Court, Status, Monthly Activity, Upcoming Schedule).
3. **Case Management & Detailed Dossier**: Complete 20-field case intake, case-wise document uploads, hearing history, AI analysis versions, and court retrieval provenance.
4. **Authorized Court Retrieval**: 16-character Indian CNR parser + authorized eCourts/India Kanoon API hooks. **Never bypasses CAPTCHAs or portal security**; falls back honestly to manual entry, document upload, or clearly marked `[SAMPLE DEMO]` records.
5. **AI Legal Assistant & Case Analysis**: Case-context RAG distinguishing **Verified Law**, **Legal Interpretation**, and **Suggested Strategy**. Supports OpenAI/Gemini APIs (with zero external training safeguards) or runs out-of-the-box in **Local Verified Indian Legal RAG** mode without fabricating citations.
6. **Indian Legal Research Engine**: Constitution, BNS, BNSS, BSA, IPC, CrPC, CPC, Evidence Act, Contract Act, Specific Relief Act, TPA, NI Act 138, Arbitration Act, Family Laws, and DPDP Act 2023 — clearly marking **Current Law** vs **Repealed/Transitional** with side-by-side crosswalks.
7. **Court Calendar & 7/3/1/0-Day Reminders**: Monthly, Weekly, Daily views, automatic reminders 7, 3, 1, and 0 days before hearings, `.ics` export, and Google Calendar links.
8. **Document Management & OCR**: Secure workspace-isolated uploads (PDF, DOCX, TXT, Images), text/OCR extraction, legal entity extraction (CNRs, dates, sections), AI summarization, and in-app preview.
9. **AI Legal Document Generator**: 15 Indian legal templates populated from case data, editable, requiring explicit Advocate Approval (never auto-filed), with **DOCX** and **PDF** export.

## Quick Start (Local Development)

```bash
cd nyayai
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:8000` in your browser.

### Demo Accounts (`[SAMPLE DEMO]`)
- **Primary Chamber:** `advocate@nyayai.in` / `NyayAI@2026`
- **Associate Account:** `associate@nyayai.in` / `NyayAI@2026`
- **Isolated Chamber 2 (Isolation Test):** `advocate2@nyayai.in` / `NyayAI@2026`

## Production PostgreSQL + pgvector & External APIs
1. Copy `.env.example` to `.env`.
2. Provision PostgreSQL with `pgvector` and apply `schema.sql`.
3. Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/nyayai_db`.
4. Optionally configure `OPENAI_API_KEY` or `GEMINI_API_KEY`, `ECOURTS_API_KEY`, and `INDIA_KANOON_API_TOKEN`.

## Run Automated Tests
```bash
pytest -v
```
