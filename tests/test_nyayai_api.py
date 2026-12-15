"""Comprehensive end-to-end API test suite for NyayAI – Smart Legal Assistant."""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use an isolated temporary test database per test run
TEST_DB = ROOT / "test_nyayai_suite.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from backend.database import engine  # noqa: E402
from backend.main import app  # noqa: E402


class SyncASGIClient:
    """Synchronous wrapper over httpx.AsyncClient + ASGITransport with ASGI lifespan."""

    def __init__(self, asgi_app):
        self.app = asgi_app
        self.loop = asyncio.new_event_loop()
        self._lifespan_cm = None
        self._client = None

    def __enter__(self):
        async def _startup():
            self._lifespan_cm = self.app.router.lifespan_context(self.app)
            await self._lifespan_cm.__aenter__()
            self._client = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://testserver",
            )

        self.loop.run_until_complete(_startup())
        return self

    def __exit__(self, exc_type, exc, tb):
        async def _shutdown():
            if self._client is not None:
                await self._client.aclose()
            if self._lifespan_cm is not None:
                await self._lifespan_cm.__aexit__(exc_type, exc, tb)

        self.loop.run_until_complete(_shutdown())
        self.loop.close()

    def get(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.get(url, **kwargs))

    def post(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.post(url, **kwargs))

    def put(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.put(url, **kwargs))

    def patch(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.patch(url, **kwargs))

    def delete(self, url: str, **kwargs):
        return self.loop.run_until_complete(self._client.delete(url, **kwargs))


@pytest.fixture(scope="module")
def client():
    with SyncASGIClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink(missing_ok=True)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_and_spa(client: SyncASGIClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    spa = client.get("/")
    assert spa.status_code == 200
    assert "NyayAI" in spa.text


def test_auth_lifecycle_and_workspace_isolation(client: SyncASGIClient):
    # Login as seeded primary advocate
    r1 = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"})
    assert r1.status_code == 200
    tok1 = r1.json()["access_token"]

    # Login as isolated chamber 2 advocate
    r2 = client.post("/api/auth/login", json={"email": "advocate2@nyayai.in", "password": "NyayAI@2026"})
    assert r2.status_code == 200
    tok2 = r2.json()["access_token"]

    cases1 = client.get("/api/cases", headers=_auth_header(tok1)).json()
    cases2 = client.get("/api/cases", headers=_auth_header(tok2)).json()
    assert len(cases1) >= 4
    assert len(cases2) == 1
    assert cases2[0]["case_number"] == "ARB.P. 77/2026"

    # Advocate 2 MUST NOT access Advocate 1's confidential case
    forbidden = client.get(f"/api/cases/{cases1[0]['id']}", headers=_auth_header(tok2))
    assert forbidden.status_code == 404

    # Register new advocate + verify OTP + forgot/reset password + logout
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Adv. Meera Krishnan",
            "email": "meera@kerala-law.in",
            "mobile": "+91-9447001122",
            "password": "StrongPassword@1",
            "workspace_name": "Krishnan Law Office",
            "workspace_type": "individual",
            "role": "advocate",
            "bar_enrolment_no": "K/1122/2019",
            "dpdp_consent": True,
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    m_tok = reg_data["access_token"]
    email_otp = reg_data["dev_otp_preview"]["email_otp"]

    v = client.post(
        "/api/auth/verify-otp",
        headers=_auth_header(m_tok),
        json={"purpose": "email_verify", "otp_code": email_otp},
    )
    assert v.status_code == 200
    assert v.json()["user"]["email_verified"] is True

    # Logout invalidates token
    lo = client.post("/api/auth/logout", headers=_auth_header(m_tok))
    assert lo.status_code == 200
    me_after = client.get("/api/auth/me", headers=_auth_header(m_tok))
    assert me_after.status_code == 401

    # Forgot & Reset Password flow
    fp = client.post("/api/auth/forgot-password", json={"email": "meera@kerala-law.in"})
    assert fp.status_code == 200
    reset_otp = fp.json()["dev_otp_preview"]
    rp = client.post(
        "/api/auth/reset-password",
        json={"email": "meera@kerala-law.in", "otp_code": reset_otp, "new_password": "NewStrongPassword@2"},
    )
    assert rp.status_code == 200
    relogin = client.post("/api/auth/login", json={"email": "meera@kerala-law.in", "password": "NewStrongPassword@2"})
    assert relogin.status_code == 200

    # DPDP Act 2023 workspace backup export
    dpdp = client.get("/api/auth/dpdp-export", headers=_auth_header(tok1))
    assert dpdp.status_code == 200
    assert "Digital Personal Data Protection Act, 2023" in dpdp.text


def test_dashboard_cases_retrieval_and_analysis(client: SyncASGIClient):
    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    dash = client.get("/api/dashboard", headers=hdr)
    assert dash.status_code == 200
    djson = dash.json()
    assert djson["kpis"]["total_cases"] >= 4
    assert len(djson["charts"]["cases_by_court"]) >= 1

    # CNR parsing & court retrieval (honest demo/manual disclosure, no CAPTCHA bypass)
    ret = client.post(
        "/api/cases/retrieve-court-info",
        headers=hdr,
        json={"cnr_number": "DLCT010045122025", "court_level": "district"},
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "sample_demo"
    assert ret.json()["is_sample_demo"] is True
    assert ret.json()["cnr_metadata"]["state_name"] == "Delhi"

    ret_unknown = client.post(
        "/api/cases/retrieve-court-info",
        headers=hdr,
        json={"cnr_number": "KA01020009992025", "court_level": "high_court"},
    )
    assert ret_unknown.status_code == 200
    assert ret_unknown.json()["status"] == "manual_required"

    # Create a new case + auto reminders
    next_dt = (date.today() + timedelta(days=5)).isoformat()
    created = client.post(
        "/api/cases",
        headers=hdr,
        json={
            "case_title": "Ramesh Kumar v. State of UP",
            "case_number": "CRL.M.C. 901/2026",
            "cnr_number": "UPHC010009012026",
            "case_type": "Quashing Petition",
            "court_name": "High Court of Judicature at Allahabad",
            "court_location": "Prayagraj",
            "petitioner_name": "Ramesh Kumar",
            "respondent_name": "State of Uttar Pradesh",
            "client_name": "Ramesh Kumar",
            "advocate_name": "Adv. Vikramaditya Sharma",
            "next_hearing_date": next_dt,
            "case_status": "Active",
            "case_category": "Criminal",
            "relevant_sections": "BNSS Sec 528; BNS Sec 318(4); CrPC Sec 482",
            "case_description": "Purely civil supply agreement dispute converted into criminal FIR.",
        },
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    # Run AI Case Analysis & check history
    ana = client.post(f"/api/cases/{cid}/analyze", headers=hdr, json={})
    assert ana.status_code == 200
    assert ana.json()["version_no"] == 1
    assert len(ana.json()["analysis"]["strengths"]) >= 1
    assert len(ana.json()["analysis"]["next_hearing_checklist"]) >= 3


def test_clients_documents_ai_research_drafts_calendar_search(client: SyncASGIClient):
    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    # 1. Create Client with encrypted ID & fees
    cl = client.post(
        "/api/clients",
        headers=hdr,
        json={
            "full_name": "Surya Infrastructure Pvt. Ltd.",
            "mobile": "+91-9810998877",
            "email": "legal@suryainfra.in",
            "id_type": "PAN",
            "id_number": "AABCS1234D",
            "notes": "Sensitive arbitration valuation confidential.",
            "total_fee_agreed": 100000,
            "fee_paid": 40000,
        },
    )
    assert cl.status_code == 201
    assert cl.json()["outstanding_fee"] == 60000.0

    # List masks sensitive ID
    cl_list = client.get("/api/clients", headers=hdr).json()
    surya = next(x for x in cl_list if x["id"] == cl.json()["id"])
    assert surya["id_number"].endswith("234D")
    assert "*" in surya["id_number"]

    # 2. Upload TXT document with legal references & test extraction + preview
    cases = client.get("/api/cases", headers=hdr).json()
    case_id = cases[0]["id"]
    up = client.post(
        "/api/documents/upload",
        headers=hdr,
        data={"category": "Notice", "case_id": case_id, "notes": "Demand notice copy"},
        files={"file": ("legal_notice.txt", b"Legal Notice under Section 138 of NI Act dated 12-01-2026 CNR DLCT010045122025.", "text/plain")},
    )
    assert up.status_code == 201
    doc_json = up.json()
    assert "DLCT010045122025" in doc_json["extracted_entities"]["cnr_numbers"]
    assert client.get(f"/api/documents/{doc_json['id']}/preview", headers=hdr).status_code == 200

    # 3. AI Legal Assistant query
    ai_res = client.post(
        "/api/ai/ask",
        headers=hdr,
        json={"case_id": case_id, "question": "What should be my next legal step and what judgments support us?"},
    )
    assert ai_res.status_code == 200
    assert "structured_recommendations" in ai_res.json()
    assert "Verified Law" in ai_res.json()["answer_markdown"]

    # 4. Indian Legal Research Engine
    res = client.get("/api/research/search?q=anticipatory+bail", headers=hdr)
    assert res.status_code == 200
    assert len(res.json()["statutes"]) >= 1
    assert any("Sushila Aggarwal" in j["case_name"] for j in res.json()["judgments"])

    # 5. Legal Draft Generation, Advocate Approval, DOCX & PDF Export
    dr = client.post(
        "/api/drafts/generate",
        headers=hdr,
        json={"case_id": case_id, "template_type": "legal_notice"},
    )
    assert dr.status_code == 201
    did = dr.json()["id"]
    assert dr.json()["status"] == "draft_pending_review"

    app_res = client.put(f"/api/drafts/{did}", headers=hdr, json={"approve": True})
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved_by_advocate"

    docx_res = client.get(f"/api/drafts/{did}/export/docx", headers=hdr)
    assert docx_res.status_code == 200
    assert len(docx_res.content) > 1000

    pdf_res = client.get(f"/api/drafts/{did}/export/pdf", headers=hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 6. Calendar ICS & Global Search & Reports
    ics = client.get("/api/calendar/export.ics", headers=hdr)
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text

    gs = client.get("/api/search?q=DLCT010045122025", headers=hdr)
    assert gs.status_code == 200
    assert len(gs.json()["cases"]) >= 1

    rep = client.get("/api/reports/practice", headers=hdr)
    assert rep.status_code == 200
    assert rep.json()["summary"]["total_cases"] >= 4

    logs = client.get("/api/reports/audit-logs", headers=hdr)
    assert logs.status_code == 200
    assert len(logs.json()) >= 5


def test_regional_languages_hindi_and_indic(client: SyncASGIClient):
    langs = client.get("/api/i18n/languages")
    assert langs.status_code == 200
    codes = {x["code"] for x in langs.json()}
    assert {"en", "hi", "mr", "ta", "te", "bn", "gu", "kn"}.issubset(codes)

    tok = client.post("/api/auth/login", json={"email": "advocate@nyayai.in", "password": "NyayAI@2026"}).json()["access_token"]
    hdr = _auth_header(tok)

    # Update user preferred language to Hindi
    prof = client.put("/api/auth/me", headers=hdr, json={"preferred_language": "hi"})
    assert prof.status_code == 200
    assert prof.json()["preferred_language"] == "hi"

    # Ask AI in Hindi
    cases = client.get("/api/cases", headers=hdr).json()
    ai_hi = client.post(
        "/api/ai/ask",
        headers=hdr,
        json={"case_id": cases[0]["id"], "question": "इस मामले में अगला कानूनी कदम क्या होना चाहिए?", "language": "hi"},
    )
    assert ai_hi.status_code == 200
    assert ai_hi.json()["language"] == "hi"
    assert "प्रमाणित कानून" in ai_hi.json()["answer_markdown"]

    # Generate Hindi Legal Notice and export PDF (Unicode font Nirmala)
    dr_hi = client.post(
        "/api/drafts/generate",
        headers=hdr,
        json={"case_id": cases[0]["id"], "template_type": "legal_notice", "language": "hi"},
    )
    assert dr_hi.status_code == 201
    assert "कानूनी नोटिस" in dr_hi.json()["content_markdown"]

    pdf_hi = client.get(f"/api/drafts/{dr_hi.json()['id']}/export/pdf", headers=hdr)
    assert pdf_hi.status_code == 200
    assert pdf_hi.content.startswith(b"%PDF")

    # Restore preference to English
    client.put("/api/auth/me", headers=hdr, json={"preferred_language": "en"})
