"""AI Legal Document Generator & DOCX/PDF Exporter for Indian Legal Practice.

Supports 15 Indian legal templates populated from case/client/advocate data.
All generated documents remain in 'draft_pending_review' until explicitly approved by an Advocate.
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.models import Case, Client, User, Workspace
from backend.services.i18n_service import get_language_meta, get_regional_labels, normalize_lang

DRAFT_TEMPLATES: dict[str, str] = {
    "legal_notice": "Legal Notice",
    "bail_application": "Regular Bail Application (BNSS Sec 483 / CrPC Sec 439)",
    "anticipatory_bail": "Anticipatory Bail Application (BNSS Sec 482 / CrPC Sec 438)",
    "civil_suit": "Civil Suit / Plaint (Order VII Rule 1 CPC)",
    "written_statement": "Written Statement (Order VIII Rule 1 CPC)",
    "affidavit": "Affidavit (Verification / Evidence)",
    "petition": "Writ / Criminal Miscellaneous Petition",
    "appeal": "Memorandum of Appeal",
    "revision": "Revision Petition",
    "complaint": "Criminal / NI Act Sec 138 Complaint",
    "application": "Interlocutory / Miscellaneous Application",
    "vakalatnama": "Vakalatnama Template",
    "case_summary": "Case Brief & Chronological Summary",
    "written_arguments": "Written Arguments / Submissions",
    "cross_examination": "Cross-Examination Questionnaire",
}


def generate_draft_content(
    *,
    template_type: str,
    case: Case | None,
    client: Client | None,
    user: User,
    workspace: Workspace,
    custom_instructions: str | None = None,
    language: str = "en",
) -> tuple[str, str]:
    """Generate a structured, editable Indian legal draft populated with real case metadata."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    reg = get_regional_labels(lang_code)
    label = DRAFT_TEMPLATES.get(template_type, "Legal Draft")
    today_str = date.today().strftime("%d %B %Y")

    court = case.court_name if case else (workspace.primary_court or "[NAME OF THE HON'BLE COURT]")
    location = case.court_location if case and case.court_location else "[CITY / BENCH]"
    case_no = case.case_number if case else "[CASE NO. ____ / 20__]"
    cnr = case.cnr_number if case and case.cnr_number else "[CNR NO. IF ASSIGNED]"
    petitioner = case.petitioner_name if case else (client.full_name if client else "[PETITIONER / PLAINTIFF / COMPLAINANT]")
    respondent = case.respondent_name if case else (case.opposite_party_name if case and case.opposite_party_name else "[RESPONDENT / DEFENDANT / ACCUSED]")
    client_name = case.client_name if case else (client.full_name if client else "[CLIENT NAME]")
    sections = case.relevant_sections if case and case.relevant_sections else "[APPLICABLE STATUTORY PROVISIONS]"
    facts = case.case_description if case and case.case_description else "[SET OUT MATERIAL FACTS CHRONOLOGICALLY WITH DATES AND DOCUMENTARY REFERENCES]"
    adv_name = case.advocate_name if case else user.full_name
    enrolment = user.bar_enrolment_no or "[BAR COUNCIL ENROLMENT NO.]"
    firm_line = f"{workspace.name}" + (f" | {workspace.address}" if workspace.address else "")

    extra = f"\n\n### ADVOCATE CUSTOM INSTRUCTIONS INCORPORATED\n{custom_instructions}\n" if custom_instructions else ""

    if template_type == "legal_notice":
        heading = reg["draft_notice"] if reg else "LEGAL NOTICE"
        review_note = reg["draft_review_note"] if reg else "DRAFT FOR ADVOCATE REVIEW & APPROVAL ONLY — DO NOT DISPATCH WITHOUT FINAL SIGNATURE & VERIFICATION."
        title = f"{heading} — {client_name} to {respondent}"
        body = f"""# {heading}
**Language / भाषा:** {lang_meta['native_name']} ({lang_meta['name']}) | **Date:** {today_str}
**By Registered Post AD / Speed Post / Email**

**From (Advocate Chamber):**
{adv_name}, Advocate ({enrolment})
{firm_line}

**To:**
{respondent}
{case.court_location if case and case.court_location else "[RECIPIENT FULL ADDRESS]"}

**Subject:** Legal Notice on behalf of my client **{client_name}** regarding {case.case_title if case else "[DISPUTE SUBJECT]"} ({sections})

Sir / Madam,

Under instructions from and on behalf of my client **{client_name}**, I do hereby serve upon you the following Legal Notice:

1. **Background & Material Facts:**
   {facts}

2. **Legal Breach & Liability:**
   Your aforesaid acts and omissions constitute a clear breach of legal obligations attracting civil and/or statutory liability under **{sections}**.

3. **Demand:**
   You are hereby called upon to comply with the lawful demands of my client within **15 / 30 days** (as applicable under statute) from the date of receipt of this Notice, failing which my client shall be constrained to initiate appropriate legal proceedings before the competent Court at your sole risk, cost, and consequences.

4. **Preservation of Rights:**
   This Notice is issued without prejudice to all other rights and remedies available to my client in law and equity.

Yours faithfully,

**{adv_name}**
Advocate for {client_name}
Enrolment No.: {enrolment}
{extra}
---
*{review_note}*
"""
        return title, body

    if template_type in {"bail_application", "anticipatory_bail"}:
        sec_heading = "SECTION 482 OF THE BHARATIYA NAGARIK SURAKSHA SANHITA, 2023 (READ WITH SEC 438 CrPC WHERE TRANSITIONAL)" if template_type == "anticipatory_bail" else "SECTION 483 OF THE BHARATIYA NAGARIK SURAKSHA SANHITA, 2023 (READ WITH SEC 439 CrPC WHERE TRANSITIONAL)"
        bail_label = (reg["draft_abail"] if reg else "ANTICIPATORY BAIL APPLICATION") if template_type == "anticipatory_bail" else (reg["draft_bail"] if reg else "REGULAR BAIL APPLICATION")
        title = f"{bail_label.title()} — {case.case_title if case else client_name}"
        body = f"""# IN THE COURT OF {court.upper()}, {location.upper()}
**{case_no}** | CNR: `{cnr}`

**IN THE MATTER OF:**
{petitioner} ... **APPLICANT / ACCUSED**
VERSUS
{respondent} ... **RESPONDENT / STATE**

## APPLICATION FOR {bail_label} UNDER {sec_heading}

**MOST RESPECTFULLY SHOWETH:**

1. That the Applicant is a law-abiding citizen with deep roots in society and has been falsely implicated / apprehends arrest in connection with the present matter involving **{sections}**.
2. **Brief Facts:**
   {facts}
3. **Grounds for Grant of Bail:**
   a. That the allegations are predominantly documentary/civil in nature and custodial interrogation is wholly unnecessary.
   b. That in light of the Hon'ble Supreme Court's guidelines in *Arnesh Kumar v. State of Bihar*, (2014) 8 SCC 273 and *Satender Kumar Antil v. CBI*, (2022) 10 SCC 51 (and *Sushila Aggarwal v. State*, (2020) 5 SCC 1 for pre-arrest bail), liberty is the rule under Article 21 of the Constitution of India.
   c. That the Applicant undertakes to cooperate fully with investigation/trial, appear on every date fixed, and not tamper with evidence or influence witnesses.
4. That no similar bail application is pending before any other Court (or disclose prior application details truthfully).

**PRAYER:**
It is therefore most respectfully prayed that this Hon'ble Court may graciously be pleased to enlarge the Applicant on bail / grant anticipatory bail on such terms and conditions as this Hon'ble Court may deem fit and proper.

**Applicant**
Through Counsel: **{adv_name}**, Advocate ({enrolment})
Place: {location} | Date: {today_str}
{extra}
---
*DRAFT FOR ADVOCATE REVIEW & APPROVAL ONLY — VERIFY FIR/REMAND DATES & AFFIDAVIT BEFORE FILING.*
"""
        return title, body

    if template_type == "vakalatnama":
        v_head = reg["draft_vakalatnama"] if reg else "VAKALATNAMA"
        title = f"{v_head} — {client_name} ({case_no})"
        body = f"""# {v_head}
## IN THE COURT OF {court.upper()}, {location.upper()}
**Case No.:** {case_no} | **CNR:** {cnr}

**{petitioner}** ... Petitioner / Plaintiff / Appellant
**VERSUS**
**{respondent}** ... Respondent / Defendant

I / We, **{client_name}**, do hereby appoint and retain **{adv_name}**, Advocate (Enrolment No.: `{enrolment}`), of **{firm_line}**, to appear, act, plead, and represent me/us in the above-noted matter, and authorize him/her to file pleadings, applications, affidavits, compromises (with prior written instructions), withdraw sums/documents, and take all necessary steps in connection therewith.

Accepted by:
**{adv_name}** (Advocate) | Enrolment No.: `{enrolment}`

Executed by Client:
**{client_name}** | Date: {today_str} | Place: {location}
{extra}
"""
        return title, body

    if template_type == "cross_examination":
        title = f"Cross-Examination Questionnaire — {case.case_title if case else client_name}"
        body = f"""# CROSS-EXAMINATION QUESTIONNAIRE (CONFIDENTIAL WORK PRODUCT)
**Case:** {case.case_title if case else "[CASE TITLE]"} (`{case_no}`)
**Court:** {court}
**Representing:** {client_name} | **Provisions:** {sections}

## Factual Anchor
{facts}

## Part A: Identity, Authority & Competence
1. Is it correct that you have no personal knowledge of the underlying transaction/incident beyond office records?
2. Did you place any Board Resolution / Power of Attorney / authorization letter on record prior to deposing?

## Part B: Chronology & Statutory Compliance
3. Is it correct that no prior written communication/notice was issued before [KEY DATE]?
4. Please confirm the exact date on which the alleged notice/demand was dispatched and served.

## Part C: Electronic & Documentary Evidence (BSA Sec 63 / IEA Sec 65B)
5. Did you personally operate the computer/server/mobile device from which Exhibit [__] was printed?
6. Is it correct that the mandatory certificate under Section 63(4) BSA / Section 65B(4) IEA accompanying Exhibit [__] does not specify hash value / device serial details?

## Part D: Contradictions & Suggestions
7. I put it to you that the claim/allegation against {client_name} is an afterthought and contrary to contemporaneous records.
{extra}
---
*FOR ADVOCATE BRIEFING ONLY — CUSTOMIZE TO WITNESS DEPOSITION.*
"""
        return title, body

    # General structured Indian court pleading / petition / written statement / arguments / summary
    heading_map = {
        "civil_suit": "PLAINT UNDER ORDER VII RULE 1 OF THE CODE OF CIVIL PROCEDURE, 1908",
        "written_statement": "WRITTEN STATEMENT ON BEHALF OF THE DEFENDANT UNDER ORDER VIII RULE 1 CPC",
        "affidavit": "AFFIDAVIT IN SUPPORT OF PLEADINGS / EVIDENCE",
        "petition": "PETITION ON BEHALF OF THE PETITIONER",
        "appeal": "MEMORANDUM OF APPEAL",
        "revision": "REVISION PETITION",
        "complaint": f"COMPLAINT UNDER {sections}",
        "application": "INTERLOCUTORY APPLICATION",
        "case_summary": "CASE BRIEF & CHRONOLOGICAL SUMMARY",
        "written_arguments": "WRITTEN SUBMISSIONS / ARGUMENTS",
    }
    doc_heading = heading_map.get(template_type, label.upper())
    title = f"{label} — {case.case_title if case else client_name}"
    body = f"""# IN THE COURT OF {court.upper()}, {location.upper()}
**Case No.:** {case_no} | **CNR:** `{cnr}`

**IN THE MATTER OF:**
**{petitioner}** ... Petitioner / Plaintiff / Complainant
**VERSUS**
**{respondent}** ... Respondent / Defendant / Accused

## {doc_heading}

**MOST RESPECTFULLY SHOWETH:**

1. **Parties & Jurisdiction:**
   That the above-captioned proceedings arise under **{sections}** and lie within the territorial and pecuniary jurisdiction of this Hon'ble Court.

2. **Brief Facts of the Case:**
   {facts}

3. **Legal Grounds & Submissions:**
   a. That the rights and obligations of the parties are governed by **{sections}**.
   b. That the documentary and electronic evidence (certified under Section 63 BSA / Section 65B IEA, where applicable) establishes the case of **{client_name}**.
   c. That the balance of convenience, prima facie merits, and ends of justice favour the relief sought herein.

4. **Prayer / Relief Sought:**
   In view of the facts and circumstances stated above, it is most respectfully prayed that this Hon'ble Court may be pleased to pass appropriate orders in favour of **{client_name}** and grant such further relief as this Hon'ble Court deems fit and proper in the interest of justice.

**{client_name}**
Through Counsel:
**{adv_name}**, Advocate ({enrolment})
{firm_line}
Place: {location} | Date: {today_str}

---
### VERIFICATION
Verified at {location} on this {today_str} that the contents of paragraphs 1 to 3 above are true and correct to the best of my knowledge, information received from records, and legal advice believed to be true.

**DEPONENT / {client_name.upper()}**
{extra}
---
*GENERATED BY NYAYAI FOR ADVOCATE REVIEW & APPROVAL ONLY — NEVER AUTO-FILED.*
"""
    return title, body


def export_draft_to_docx(title: str, content_markdown: str) -> bytes:
    """Export an editable legal draft into a formatted Microsoft Word (.docx) file."""
    doc = DocxDocument()
    for raw_line in content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            doc.add_paragraph("")
            continue
        if line.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(line[2:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(14)
        elif line.startswith("## "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(line[3:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(12)
        elif line.startswith("### "):
            p = doc.add_paragraph()
            run = p.add_run(line[4:].replace("**", ""))
            run.bold = True
            run.font.size = Pt(11)
        else:
            clean = line.replace("**", "").replace("`", "")
            p = doc.add_paragraph(clean)
            p.paragraph_format.space_after = Pt(4)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_draft_to_pdf(title: str, content_markdown: str) -> bytes:
    """Export an editable legal draft into a cleanly typeset A4 PDF using ReportLab."""
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
        title=title,
    )
    styles = getSampleStyleSheet()
    font_name = "Helvetica"
    nirmala_path = Path(r"C:\Windows\Fonts\Nirmala.ttc")
    if nirmala_path.exists():
        try:
            if "Nirmala" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("Nirmala", str(nirmala_path), subfontIndex=0))
            font_name = "Nirmala"
        except Exception:
            font_name = "Helvetica"

    title_style = ParagraphStyle(
        "LegalTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=13,
        leading=17,
        alignment=1,
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "LegalHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=11,
        leading=15,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "LegalBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=14,
        spaceAfter=5,
    )

    story = []
    for raw_line in content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 6))
            continue
        escaped = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("**", "")
            .replace("`", "")
        )
        if line.startswith("# "):
            story.append(Paragraph(f"<b>{escaped[2:]}</b>", title_style))
        elif line.startswith("## ") or line.startswith("### "):
            text = escaped[3:] if line.startswith("## ") else escaped[4:]
            story.append(Paragraph(f"<b>{text}</b>", heading_style))
        else:
            story.append(Paragraph(escaped, body_style))

    pdf.build(story)
    return buf.getvalue()
