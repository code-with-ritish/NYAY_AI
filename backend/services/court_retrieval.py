"""Authorized Indian Court Case Information Retrieval (eCourts / High Court / SC / India Kanoon).

IMPORTANT SECURITY & COMPLIANCE RULE:
- Uses only authorized APIs or permitted public metadata parsing.
- NEVER bypasses CAPTCHAs, authentication gates, or portal security controls.
- NEVER invents missing case data.
- Clearly marks retrieval source, timestamp, and any sample/demo records.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.config import settings

# Standard 2-letter Indian State/UT codes used in 16-character CNR numbers
CNR_STATE_CODES: dict[str, str] = {
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "DD": "Dadra & Nagar Haveli and Daman & Diu",
    "DL": "Delhi",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu & Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "OR": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "TS": "Telangana",
    "UK": "Uttarakhand",
    "UP": "Uttar Pradesh",
    "WB": "West Bengal",
}

# Clearly labeled Sample Demonstration Registry (NOT real-time court scraping!)
SAMPLE_DEMO_COURTS: dict[str, dict[str, Any]] = {
    "DLCT010045122025": {
        "cnr_number": "DLCT010045122025",
        "case_number": "CS (COMM) 412/2025",
        "case_title": "Apex Precision Components Pvt. Ltd. v. Horizon InfraTech LLP",
        "case_type": "Commercial Suit",
        "court_name": "District Judge (Commercial Court-02), Tis Hazari Courts, Delhi",
        "court_location": "Central Delhi, Tis Hazari",
        "judge_name": "Sh. R.K. Malhotra, DHJS",
        "petitioner_name": "Apex Precision Components Pvt. Ltd.",
        "respondent_name": "Horizon InfraTech LLP",
        "filing_date": "2025-04-18",
        "previous_hearing_date": "2026-11-12",
        "next_hearing_date": "2026-12-10",
        "case_status": "Pending - Arguments on Order XXXIX Rules 1 & 2 CPC",
        "relevant_sections": "Commercial Courts Act 2015 Sec 12A; CPC Order XXXIX Rules 1 & 2; Indian Contract Act Sec 73",
        "hearing_history": [
            {"date": "2025-04-18", "purpose": "Fresh Suit Registration & Summons Issued", "order": "Summons returnable on 2025-07-09"},
            {"date": "2025-07-09", "purpose": "Appearance & Written Statement", "order": "Defendant appeared; 30 days granted for WS"},
            {"date": "2026-11-12", "purpose": "Replication & Interim Injunction", "order": "Adjourned for final arguments on interim stay"},
        ],
        "orders": [
            {"date": "2025-07-09", "title": "Notice & Status Quo Order (Sample Demo Record)", "url": None}
        ],
    },
    "MHMM020089312024": {
        "cnr_number": "MHMM020089312024",
        "case_number": "C.C. No. 8931/SS/2024",
        "case_title": "Mehta Textiles & Exports v. Siddharth Garments Pvt. Ltd.",
        "case_type": "NI Act 138 Complaint",
        "court_name": "Metropolitan Magistrate Court, Ballard Pier, Mumbai",
        "court_location": "Mumbai, Maharashtra",
        "judge_name": "Ms. Priya Deshmukh, MM",
        "petitioner_name": "Mehta Textiles & Exports (Proprietor: Rajesh Mehta)",
        "respondent_name": "Siddharth Garments Pvt. Ltd. & Ors.",
        "filing_date": "2024-06-22",
        "previous_hearing_date": "2026-11-20",
        "next_hearing_date": "2026-12-08",
        "case_status": "Pending - Cross-Examination of Complainant (CW-1)",
        "relevant_sections": "Negotiable Instruments Act 1881 Sec 138, Sec 141, Sec 143A; BSA Sec 63",
        "hearing_history": [
            {"date": "2024-06-22", "purpose": "Verification & Process Issued", "order": "Process issued u/s 138 NI Act"},
            {"date": "2025-09-14", "purpose": "Plea Recorded & Interim Compensation", "order": "Accused pleaded not guilty; 20% u/s 143A ordered"},
            {"date": "2026-11-20", "purpose": "Complainant Evidence (CW-1)", "order": "Part cross-examined; deferred to 2026-12-08"},
        ],
        "orders": [
            {"date": "2025-09-14", "title": "Order under Section 143A NI Act (Sample Demo Record)", "url": None}
        ],
    },
}


def parse_cnr_number(cnr: str) -> dict[str, Any]:
    """Decode structural metadata from a 16-character Indian eCourts CNR number."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", cnr or "").upper()
    if len(cleaned) != 16:
        return {
            "valid_format": False,
            "normalized_cnr": cleaned,
            "message": "Indian CNR numbers are 16 alphanumeric characters (e.g., DLCT010045122025).",
        }
    match = re.match(r"^([A-Z]{2})([A-Z]{2})([0-9]{2})([0-9]{6})([0-9]{4})$", cleaned)
    if not match:
        return {
            "valid_format": False,
            "normalized_cnr": cleaned,
            "message": "CNR does not match standard pattern [2-letter State][2-letter District][2-digit Court][6-digit Serial][4-digit Year].",
        }
    state_code, district_code, est_code, serial_no, year_str = match.groups()
    return {
        "valid_format": True,
        "normalized_cnr": cleaned,
        "state_code": state_code,
        "state_name": CNR_STATE_CODES.get(state_code, f"State Code {state_code}"),
        "district_code": district_code,
        "establishment_code": est_code,
        "serial_number": serial_no,
        "filing_year": int(year_str),
        "message": f"Valid CNR format ({CNR_STATE_CODES.get(state_code, state_code)}, Year {year_str}).",
    }


async def retrieve_case_information(
    *,
    cnr_number: str | None = None,
    case_number: str | None = None,
    court_name: str | None = None,
    court_level: str = "district",
    year: int | None = None,
) -> dict[str, Any]:
    """Attempt authorized retrieval from Indian judicial data sources without bypassing CAPTCHAs or security."""
    retrieved_at = datetime.now(timezone.utc).isoformat()
    cnr_info = parse_cnr_number(cnr_number or "") if cnr_number else None
    normalized_cnr = cnr_info["normalized_cnr"] if cnr_info else None

    official_portal_urls = {
        "district": "https://services.ecourts.gov.in/ecourtindia_v6/",
        "ecourts": "https://services.ecourts.gov.in/ecourtindia_v6/",
        "high_court": "https://hcservices.ecourts.gov.in/hcservices/",
        "supreme_court": "https://www.sci.gov.in/case-status-case-no/",
        "india_kanoon": "https://indiankanoon.org/",
    }
    portal_url = official_portal_urls.get(court_level, official_portal_urls["ecourts"])

    # 1. Check if authorized eCourts API credentials are configured
    if settings.ecourts_api_key and settings.ecourts_api_base_url and (normalized_cnr or case_number):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{settings.ecourts_api_base_url.rstrip('/')}/cases/lookup",
                    headers={"Authorization": f"Bearer {settings.ecourts_api_key}"},
                    params={
                        "cnr": normalized_cnr or "",
                        "case_number": case_number or "",
                        "court_name": court_name or "",
                        "year": year or "",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "status": "verified_live",
                        "is_sample_demo": False,
                        "source": f"Authorized eCourts API ({settings.ecourts_api_base_url})",
                        "retrieved_at": retrieved_at,
                        "portal_url": portal_url,
                        "cnr_metadata": cnr_info,
                        "case_data": data,
                        "notice": "Retrieved via authorized court data API.",
                    }
        except Exception as exc:
            # Never fabricate data on live failure; fall through cleanly
            api_error = f"Authorized eCourts API error: {type(exc).__name__}"
    else:
        api_error = None

    # 2. Check if India Kanoon API is configured for judgment/order search
    ik_matches: list[dict[str, Any]] = []
    if settings.india_kanoon_api_token and (case_number or court_name):
        try:
            q = " ".join(x for x in [case_number, court_name] if x)
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.india_kanoon_base_url.rstrip('/')}/search/",
                    headers={"Authorization": f"Token {settings.india_kanoon_api_token}"},
                    data={"formInput": q, "pagenum": 0},
                )
                if resp.status_code == 200:
                    for doc in (resp.json().get("docs") or [])[:3]:
                        tid = doc.get("tid")
                        ik_matches.append(
                            {
                                "title": doc.get("title"),
                                "court": doc.get("docsource"),
                                "url": f"https://indiankanoon.org/doc/{tid}/" if tid else None,
                            }
                        )
        except Exception:
            pass

    # 3. Check clearly-marked Sample Demo Registry (only for known demonstration CNRs)
    if normalized_cnr and normalized_cnr in SAMPLE_DEMO_COURTS:
        demo = SAMPLE_DEMO_COURTS[normalized_cnr]
        return {
            "status": "sample_demo",
            "is_sample_demo": True,
            "source": "NyayAI Sample Demo Registry (Simulated eCourts Structure — NOT Live Court Data)",
            "retrieved_at": retrieved_at,
            "portal_url": portal_url,
            "cnr_metadata": cnr_info,
            "case_data": demo,
            "related_judgments": ik_matches,
            "notice": (
                "Live eCourts/High Court portals enforce CAPTCHA verification and require authorized API partner "
                "credentials (ECOURTS_API_KEY). Displaying clearly marked SAMPLE DEMO case data for testing. "
                "Verify directly on the official portal or enter details manually."
            ),
        }

    # 4. Honest unavailability disclosure (no CAPTCHA bypass, no invented fields!)
    return {
        "status": "manual_required",
        "is_sample_demo": False,
        "source": f"Official Portal Reference ({portal_url})",
        "retrieved_at": retrieved_at,
        "portal_url": portal_url,
        "cnr_metadata": cnr_info,
        "case_data": None,
        "related_judgments": ik_matches,
        "notice": (
            (f"{api_error}. " if api_error else "")
            + "Automatic live scraping of eCourts, High Courts, and Supreme Court portals is restricted by "
            "CAPTCHA and portal access controls, which NyayAI strictly respects and never bypasses. "
            "Configure an authorized ECOURTS_API_KEY in .env for automated sync, or enter the case details "
            "manually / upload the court order PDF below."
        ),
    }
