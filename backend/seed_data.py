"""Realistic, clearly marked [SAMPLE DEMO] initial data for testing NyayAI."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.models import (
    Case,
    Client,
    ClientMeeting,
    Hearing,
    LegalDraft,
    Notification,
    TaskReminder,
    User,
    Workspace,
)
from backend.security import encrypt_sensitive, hash_password
from backend.services.calendar_service import ensure_hearing_reminders


def seed_demo_data(db: Session) -> None:
    """Seed sample workspace & demo data once on an empty database."""
    if db.query(User).first() is not None:
        return

    today = date.today()
    now = datetime.now(timezone.utc)

    # Workspace 1: Primary Demo Advocate Chamber
    ws1 = Workspace(
        name="Sharma & Associates Law Chambers [SAMPLE DEMO]",
        workspace_type="law_firm",
        firm_reg_number="DL/FIRM/2019/0482",
        bar_council_id="D/2145/2014",
        primary_court="High Court of Delhi & District Courts",
        address="Chamber 412, Lawyers Chambers Block-II, Delhi High Court, New Delhi - 110003",
        dpdp_consent_at=now,
        ai_training_opt_in=False,
    )
    db.add(ws1)
    db.flush()

    adv1 = User(
        workspace_id=ws1.id,
        full_name="Adv. Vikramaditya Sharma",
        email="advocate@nyayai.in",
        mobile="+91-9811001122",
        password_hash=hash_password("NyayAI@2026"),
        role="advocate",
        bar_enrolment_no="D/2145/2014",
        specialization="Commercial Litigation, Criminal Bail & Constitutional Writs",
        courts_practiced="Supreme Court of India, High Court of Delhi, Tis Hazari & Saket Courts",
        email_verified=True,
        mobile_verified=True,
    )
    assoc1 = User(
        workspace_id=ws1.id,
        full_name="Adv. Ananya Iyer (Associate)",
        email="associate@nyayai.in",
        mobile="+91-9811003344",
        password_hash=hash_password("NyayAI@2026"),
        role="associate",
        bar_enrolment_no="D/5890/2021",
        specialization="NI Act 138, Civil Injunctions & Legal Research",
        courts_practiced="District Courts Delhi, NCLT New Delhi",
        email_verified=True,
        mobile_verified=True,
    )
    db.add_all([adv1, assoc1])
    db.flush()

    # Workspace 2: Completely Isolated Second Advocate (for multi-tenant privacy testing)
    ws2 = Workspace(
        name="Deshmukh Legal Practice [ISOLATED TEST WORKSPACE]",
        workspace_type="individual",
        bar_council_id="MAH/3912/2017",
        primary_court="Bombay High Court",
        address="Fort, Mumbai - 400001",
        dpdp_consent_at=now,
    )
    db.add(ws2)
    db.flush()
    adv2 = User(
        workspace_id=ws2.id,
        full_name="Adv. Rohan Deshmukh",
        email="advocate2@nyayai.in",
        mobile="+91-9820009988",
        password_hash=hash_password("NyayAI@2026"),
        role="advocate",
        bar_enrolment_no="MAH/3912/2017",
        specialization="Property & Arbitration",
        courts_practiced="High Court of Bombay",
        email_verified=True,
        mobile_verified=True,
    )
    db.add(adv2)
    db.flush()

    # Clients in Workspace 1
    c1 = Client(
        workspace_id=ws1.id,
        full_name="Apex Precision Components Pvt. Ltd. [SAMPLE DEMO]",
        mobile="+91-9818123456",
        email="legal@apexprecision.example.in",
        address="Plot 44, Okhla Industrial Estate Phase-III, New Delhi",
        id_type="PAN / CIN",
        encrypted_id_details=encrypt_sensitive("AABCA9876K / U29100DL2018PTC334120"),
        encrypted_notes=encrypt_sensitive("Retainer client; authorized signatory Sh. Arvind Kapoor (Director)."),
        total_fee_agreed=185000.0,
        fee_paid=125000.0,
        payment_notes="2nd tranche received via NEFT; final balance due on interim injunction order.",
        created_by=adv1.id,
    )
    c2 = Client(
        workspace_id=ws1.id,
        full_name="Mehta Textiles & Exports [SAMPLE DEMO]",
        mobile="+91-9820445566",
        email="rajesh@mehtatextiles.example.in",
        address="302 Kalbadevi Road, Mumbai - 400002",
        id_type="PAN",
        encrypted_id_details=encrypt_sensitive("AFZPM4412Q"),
        encrypted_notes=encrypt_sensitive("Original dishonoured cheques & return memos in chamber locker File #19."),
        total_fee_agreed=95000.0,
        fee_paid=70000.0,
        payment_notes="Balance Rs. 25,000 payable at final arguments.",
        created_by=adv1.id,
    )
    c3 = Client(
        workspace_id=ws1.id,
        full_name="Smt. Kavita Verma [SAMPLE DEMO]",
        mobile="+91-9910778899",
        email="kavita.verma@example.in",
        address="B-18, Greater Kailash Part-I, New Delhi",
        id_type="Aadhaar (Last 4)",
        encrypted_id_details=encrypt_sensitive("XXXX-XXXX-8421"),
        encrypted_notes=encrypt_sensitive("Sensitive family & property partition matter; keep strictly confidential."),
        total_fee_agreed=120000.0,
        fee_paid=120000.0,
        payment_notes="Full professional fee settled.",
        created_by=adv1.id,
    )
    db.add_all([c1, c2, c3])
    db.flush()

    db.add(
        ClientMeeting(
            workspace_id=ws1.id,
            client_id=c1.id,
            meeting_date=(today - timedelta(days=5)).isoformat(),
            summary="Reviewed purchase orders, ledger reconciliation, and WhatsApp delivery acknowledgments.",
            action_items="Prepare BSA Section 63 certificate for electronic invoices before next hearing.",
            created_by=adv1.id,
        )
    )

    # Cases in Workspace 1
    case1 = Case(
        workspace_id=ws1.id,
        client_id=c1.id,
        case_title="Apex Precision Components Pvt. Ltd. v. Horizon InfraTech LLP [SAMPLE DEMO]",
        case_number="CS (COMM) 412/2025",
        cnr_number="DLCT010045122025",
        case_type="Commercial Suit",
        court_name="District Judge (Commercial Court-02), Tis Hazari Courts",
        court_location="New Delhi",
        judge_name="Sh. R.K. Malhotra, DHJS",
        petitioner_name="Apex Precision Components Pvt. Ltd.",
        respondent_name="Horizon InfraTech LLP",
        client_name="Apex Precision Components Pvt. Ltd.",
        opposite_party_name="Horizon InfraTech LLP",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2025, 4, 18),
        previous_hearing_date=today - timedelta(days=14),
        next_hearing_date=today + timedelta(days=3),
        case_status="Hearing Scheduled",
        case_category="Commercial",
        relevant_sections="Order XXXIX Rules 1 & 2 CPC; Indian Contract Act Sec 73; Commercial Courts Act Sec 12A; BSA Sec 63",
        case_description=(
            "Suit for recovery of Rs. 48,60,000/- towards industrial machinery supplied under PO dated 12.01.2025 "
            "along with pendente lite interest and interim injunction restraining alienation of hypothecated plant assets."
        ),
        important_notes="[SAMPLE DEMO] File BSA Sec 63(4) certificate along with email confirmation compilation.",
        retrieval_source="NyayAI Sample Demo Registry",
        retrieved_at=now,
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case2 = Case(
        workspace_id=ws1.id,
        client_id=c2.id,
        case_title="Mehta Textiles & Exports v. Siddharth Garments Pvt. Ltd. [SAMPLE DEMO]",
        case_number="C.C. No. 8931/SS/2024",
        cnr_number="MHMM020089312024",
        case_type="NI Act 138 Complaint",
        court_name="Metropolitan Magistrate Court, Ballard Pier",
        court_location="Mumbai",
        judge_name="Ms. Priya Deshmukh, MM",
        petitioner_name="Mehta Textiles & Exports",
        respondent_name="Siddharth Garments Pvt. Ltd.",
        client_name="Mehta Textiles & Exports",
        opposite_party_name="Siddharth Garments Pvt. Ltd.",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2024, 6, 22),
        previous_hearing_date=today - timedelta(days=10),
        next_hearing_date=today,  # Today's hearing!
        case_status="Active",
        case_category="Criminal / NI Act",
        relevant_sections="Negotiable Instruments Act 1881 Sec 138, Sec 141, Sec 143A",
        case_description=(
            "Cheque dishonour complaint for Rs. 14,50,000/- returned with memo 'Funds Insufficient'. "
            "Statutory demand notice served within 30 days; 20% interim compensation awarded under Sec 143A."
        ),
        important_notes="[SAMPLE DEMO] CW-1 cross-examination scheduled today at 11:30 AM.",
        retrieval_source="NyayAI Sample Demo Registry",
        retrieved_at=now,
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case3 = Case(
        workspace_id=ws1.id,
        client_id=c3.id,
        case_title="Kavita Verma v. State (NCT of Delhi) & Anr. [SAMPLE DEMO]",
        case_number="BAIL APPLN. 1904/2026",
        cnr_number="DLHC010019042026",
        case_type="Anticipatory Bail",
        court_name="High Court of Delhi",
        court_location="New Delhi",
        judge_name="Hon'ble Mr. Justice S.N. Khanna",
        petitioner_name="Smt. Kavita Verma",
        respondent_name="State (NCT of Delhi) & Ors.",
        client_name="Smt. Kavita Verma",
        opposite_party_name="State (NCT of Delhi) / Complainant",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=today - timedelta(days=25),
        previous_hearing_date=today - timedelta(days=6),
        next_hearing_date=today + timedelta(days=7),
        case_status="Pending",
        case_category="Criminal",
        relevant_sections="BNSS Sec 482 (Anticipatory Bail); BNS Sec 318(4), Sec 316; BNSS Sec 35; Article 21",
        case_description=(
            "Pre-arrest bail application arising out of commercial property MoU dispute converted into criminal FIR. "
            "Interim protection granted subject to joining investigation."
        ),
        important_notes="[SAMPLE DEMO] Rely on Sushila Aggarwal (2020) 5 SCC 1 and Arnesh Kumar / BNSS Sec 35 compliance.",
        is_sample_demo=True,
        created_by=adv1.id,
    )

    case4 = Case(
        workspace_id=ws1.id,
        client_id=c3.id,
        case_title="Kavita Verma v. Rajeev Malhotra [SAMPLE DEMO]",
        case_number="RFA 218/2024",
        cnr_number="DLHC010002182024",
        case_type="Regular First Appeal",
        court_name="High Court of Delhi",
        court_location="New Delhi",
        judge_name="Hon'ble Division Bench",
        petitioner_name="Smt. Kavita Verma",
        respondent_name="Rajeev Malhotra",
        client_name="Smt. Kavita Verma",
        opposite_party_name="Rajeev Malhotra",
        advocate_name="Adv. Vikramaditya Sharma",
        filing_date=date(2024, 2, 10),
        previous_hearing_date=today - timedelta(days=30),
        next_hearing_date=None,
        case_status="Disposed",
        case_category="Property / Civil",
        relevant_sections="Transfer of Property Act Sec 54; Specific Relief Act Sec 10; CPC Order XLI",
        case_description="Appeal concerning unregistered Agreement to Sell vs registered Sale Deed; disposed in client's favour relying on Suraj Lamp.",
        important_notes="[SAMPLE DEMO] Certified copy of final decree obtained.",
        is_sample_demo=True,
        created_by=adv1.id,
    )
    db.add_all([case1, case2, case3, case4])
    db.flush()

    # Isolated case in Workspace 2 (must NEVER leak to Workspace 1)
    db.add(
        Case(
            workspace_id=ws2.id,
            case_title="Confidential Matter — Deshmukh Chamber Only",
            case_number="ARB.P. 77/2026",
            cnr_number="MHHC010000772026",
            case_type="Arbitration Petition",
            court_name="High Court of Bombay",
            court_location="Mumbai",
            petitioner_name="Confidential Client A",
            respondent_name="Confidential Party B",
            client_name="Confidential Client A",
            advocate_name="Adv. Rohan Deshmukh",
            case_status="Active",
            case_category="Arbitration",
            relevant_sections="Arbitration & Conciliation Act Sec 11",
            is_sample_demo=True,
            created_by=adv2.id,
        )
    )

    # Hearings
    h1 = Hearing(
        workspace_id=ws1.id,
        case_id=case1.id,
        event_type="court_hearing",
        title="Arguments on Order XXXIX Rules 1 & 2 CPC",
        hearing_date=today + timedelta(days=3),
        hearing_time="10:30 AM",
        court_room="Room 204, Tis Hazari",
        purpose="Interim injunction & BSA Sec 63 compilation",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h2 = Hearing(
        workspace_id=ws1.id,
        case_id=case2.id,
        event_type="court_hearing",
        title="Cross-Examination of CW-1 (NI Act Sec 138)",
        hearing_date=today,
        hearing_time="11:30 AM",
        court_room="Court No. 14, Ballard Pier",
        purpose="Complainant evidence & original cheque verification",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h3 = Hearing(
        workspace_id=ws1.id,
        case_id=case3.id,
        event_type="court_hearing",
        title="Final Hearing on Anticipatory Bail (BNSS 482)",
        hearing_date=today + timedelta(days=7),
        hearing_time="02:15 PM",
        court_room="Court No. 28, Delhi High Court",
        purpose="Status report by IO & arguments on interim protection confirmation",
        source="Manual Entry [SAMPLE DEMO]",
    )
    h_past = Hearing(
        workspace_id=ws1.id,
        case_id=case1.id,
        event_type="court_hearing",
        title="Replication & Admission/Denial of Documents",
        hearing_date=today - timedelta(days=14),
        hearing_time="10:30 AM",
        court_room="Room 204, Tis Hazari",
        purpose="Completion of pleadings",
        outcome_notes="Replication taken on record; matter posted for interim stay arguments.",
        is_completed=True,
        source="Manual Entry [SAMPLE DEMO]",
    )
    db.add_all([h1, h2, h3, h_past])
    db.flush()

    # Auto reminders (7/3/1/0 days) + 1 overdue personal task
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case1, hearing=h1, hearing_date=h1.hearing_date, title_prefix=case1.case_number)
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case2, hearing=h2, hearing_date=h2.hearing_date, title_prefix=case2.case_number)
    ensure_hearing_reminders(db, workspace_id=ws1.id, case=case3, hearing=h3, hearing_date=h3.hearing_date, title_prefix=case3.case_number)

    db.add(
        TaskReminder(
            workspace_id=ws1.id,
            case_id=case1.id,
            title="File BSA Section 63(4) Electronic Evidence Certificate [SAMPLE DEMO]",
            description="Obtain signed certificate from IT Manager of Apex Precision for email invoices.",
            due_date=today - timedelta(days=1),
            priority="High",
            status="Pending",
        )
    )

    db.add(
        LegalDraft(
            workspace_id=ws1.id,
            case_id=case1.id,
            template_type="written_arguments",
            title="Written Submissions on Order XXXIX CPC — CS (COMM) 412/2025 [SAMPLE DEMO]",
            content_markdown=(
                "# IN THE COURT OF DISTRICT JUDGE (COMMERCIAL COURT-02), TIS HAZARI COURTS\n"
                "**CS (COMM) 412/2025** | CNR: `DLCT010045122025`\n\n"
                "## WRITTEN SUBMISSIONS ON BEHALF OF PLAINTIFF\n\n"
                "1. Plaintiff has established a strong *prima facie* case through signed Purchase Orders and GST invoices.\n"
                "2. Balance of convenience and irreparable injury favour preserving hypothecated assets pending trial "
                "(relying on *Wander Ltd. v. Antox India P. Ltd.*, 1990 Supp SCC 727).\n"
            ),
            status="draft_pending_review",
            created_by=adv1.id,
        )
    )

    db.add(
        Notification(
            workspace_id=ws1.id,
            case_id=case2.id,
            category="hearing_reminder",
            title="Today's Court Hearing: C.C. No. 8931/SS/2024",
            message="Cross-Examination of CW-1 at Metropolitan Magistrate Court, Ballard Pier (11:30 AM). [SAMPLE DEMO]",
            is_read=False,
        )
    )
    db.commit()
