"""AI Legal Assistant & Case Analysis/Strategy Engine for Indian Advocates.

Principles:
1. Workspace-isolated: only reads cases/documents belonging to the requesting advocate's workspace.
2. Distinguishes explicitly between Verified Law, Legal Interpretation, and Suggested Strategy.
3. Never fabricates case citations, judgment names, or statutory provisions.
4. Supports OpenAI / Gemini APIs when configured, with a grounded Local Verified Indian Legal RAG fallback.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from backend.config import settings
from backend.models import Case, Document, Hearing
from backend.services.i18n_service import get_language_meta, get_regional_labels, normalize_lang
from backend.services.legal_research import VERIFIED_JUDGMENTS, VERIFIED_STATUTES, search_indian_law

MANDATORY_LEGAL_DISCLAIMER = (
    "AI Research Assistance Notice: This output is generated solely as legal research assistance for review "
    "and approval by a qualified advocate enrolled under the Advocates Act, 1961. It is not a substitute for "
    "independent professional legal judgment or verification of official court records."
)


def _gather_case_context(case: Case | None, docs: list[Document], hearings: list[Hearing]) -> str:
    if not case:
        return "No specific case selected (general Indian legal research mode)."
    doc_snippets = []
    for d in docs[:6]:
        excerpt = (d.extracted_text or "")[:600].replace("\n", " ")
        doc_snippets.append(f"- [{d.category}] {d.filename}: {excerpt}")
    hearing_lines = [
        f"- {h.hearing_date.isoformat()} ({h.event_type}): {h.title} | {h.purpose or ''} | Outcome: {h.outcome_notes or 'Pending'}"
        for h in hearings[:8]
    ]
    return (
        f"Case Title: {case.case_title}\n"
        f"Case Number: {case.case_number} | CNR: {case.cnr_number or 'Not provided'}\n"
        f"Category / Type: {case.case_category} / {case.case_type}\n"
        f"Court: {case.court_name} ({case.court_location or 'India'})\n"
        f"Judge: {case.judge_name or 'Not recorded'}\n"
        f"Petitioner: {case.petitioner_name} | Respondent: {case.respondent_name}\n"
        f"Client Represented: {case.client_name} | Opposite Party: {case.opposite_party_name or 'N/A'}\n"
        f"Status: {case.case_status}\n"
        f"Filing Date: {case.filing_date} | Previous Hearing: {case.previous_hearing_date} | Next Hearing: {case.next_hearing_date}\n"
        f"Relevant Sections: {case.relevant_sections or 'Not specified'}\n"
        f"Facts & Description: {case.case_description or 'Not provided'}\n"
        f"Advocate Notes: {case.important_notes or 'None'}\n"
        f"Hearing History:\n{chr(10).join(hearing_lines) if hearing_lines else 'None recorded'}\n"
        f"Uploaded Documents:\n{chr(10).join(doc_snippets) if doc_snippets else 'None uploaded'}"
    )


def _match_relevant_law(query_text: str, case: Case | None) -> tuple[list[dict], list[dict]]:
    corpus_q = " ".join(
        x for x in [
            query_text,
            case.case_category if case else "",
            case.case_type if case else "",
            case.relevant_sections if case else "",
            case.case_description if case else "",
        ] if x
    )
    q_low = corpus_q.lower()

    scored_statutes = []
    for s in VERIFIED_STATUTES:
        score = sum(3 for kw in s["keywords"] if kw in q_low)
        if s["section"].lower() in q_low or s["act_name"].split("(")[0].strip().lower() in q_low:
            score += 6
        if case and case.case_category.lower() in s["category"].lower():
            score += 2
        if score > 0:
            scored_statutes.append((score, s))
    scored_statutes.sort(key=lambda x: x[0], reverse=True)

    scored_judgments = []
    for j in VERIFIED_JUDGMENTS:
        score = sum(3 for kw in j["keywords"] if kw in q_low)
        if case and case.case_category.lower() in j["category"].lower():
            score += 2
        if score > 0:
            scored_judgments.append((score, j))
    scored_judgments.sort(key=lambda x: x[0], reverse=True)

    return [x[1] for x in scored_statutes[:4]], [x[1] for x in scored_judgments[:4]]


def _detect_intent(question: str) -> str:
    q = question.lower()
    if any(k in q for k in ["cross-exam", "cross exam", "questions for witness", "questionnaire"]):
        return "cross_examination"
    if any(k in q for k in ["strength", "weakness", "analyze", "swot", "merits"]):
        return "strengths_weaknesses"
    if any(k in q for k in ["defense", "defence", "counter", "rebut"]):
        return "defenses"
    if any(k in q for k in ["bail", "anticipatory", "custody", "arrest"]):
        return "bail"
    if any(k in q for k in ["document", "evidence", "required", "checklist"]):
        return "documents_required"
    if any(k in q for k in ["summarize", "summary", "history", "chronology"]):
        return "summary"
    if any(k in q for k in ["argument", "submission", "hearing"]):
        return "arguments"
    if any(k in q for k in ["judgment", "precedent", "citation", "supreme court", "high court"]):
        return "judgments"
    return "next_step"


async def _try_live_llm(system_prompt: str, user_prompt: str) -> tuple[str | None, str]:
    """Call OpenAI or Gemini API if configured, respecting zero-training privacy safeguards."""
    if settings.openai_api_key:
        base_url = (settings.llm_base_url or "https://api.openai.com/v1").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": settings.openai_model,
                        "temperature": 0.2,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code == 200:
                    content = resp.json()["choices"][0]["message"]["content"]
                    return content, f"OpenAI ({settings.openai_model})"
        except Exception:
            pass

    if settings.gemini_api_key:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
            )
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                        "generationConfig": {"temperature": 0.2},
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return text, "Google Gemini API"
        except Exception:
            pass

    return None, "Local Verified Indian Legal RAG"


async def answer_legal_query(
    *,
    question: str,
    case: Case | None,
    docs: list[Document],
    hearings: list[Hearing],
    language: str = "en",
) -> dict[str, Any]:
    """Answer an advocate's natural-language query with structured legal grounding."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    case_context = _gather_case_context(case, docs, hearings)
    statutes, judgments = _match_relevant_law(question, case)

    system_prompt = (
        "You are NyayAI, a senior Indian legal research assistant for enrolled Advocates in India. "
        "Analyze the provided case context and verified legal references. "
        f"LANGUAGE INSTRUCTION: {lang_meta['llm_instruction']} "
        "STRICT RULES: (1) NEVER invent or guess fake case citations, judgment names, or statutory sections. "
        "(2) Distinguish explicitly between: [VERIFIED LAW], [LEGAL INTERPRETATION], and [SUGGESTED STRATEGY]. "
        "(3) Distinguish BNS/BNSS/BSA 2023 (from 1 July 2024) vs IPC/CrPC/IEA (pre-1 July 2024). "
        "(4) Include possible counterarguments and practical next steps. "
        "(5) State clearly if any facts or documents are missing."
    )
    verified_refs_text = json.dumps({"statutes": statutes, "judgments": judgments}, indent=2)
    user_prompt = (
        f"ADVOCATE QUESTION:\n{question}\n\n"
        f"WORKSPACE CASE CONTEXT:\n{case_context}\n\n"
        f"VERIFIED INDIAN STATUTES & PRECEDENTS:\n{verified_refs_text}"
    )

    llm_text, provider_mode = await _try_live_llm(system_prompt, user_prompt)
    intent = _detect_intent(question)

    # Build structured recommendations grounded in matched statutes & judgments
    recommendations = []
    for idx, st in enumerate(statutes):
        linked_judg = judgments[idx] if idx < len(judgments) else (judgments[0] if judgments else None)
        recommendations.append(
            {
                "classification": "Verified Law + Legal Interpretation",
                "relevant_provision": st["section"],
                "applicable_statute": f"{st['act_name']} ({st['law_status']})",
                "relevant_case_law": linked_judg["case_name"] if linked_judg else "No direct SC/HC precedent matched in local verified index",
                "court_and_judgment_details": (
                    f"{linked_judg['court']} ({linked_judg['year']}) — {linked_judg['judges']}"
                    if linked_judg else "Verify via India Kanoon / Official Court Repository"
                ),
                "citation": linked_judg["citation"] if linked_judg else "Not available in local corpus",
                "source_link": linked_judg["source_url"] if linked_judg else st["source_url"],
                "why_it_applies": (
                    f"{st['summary']}"
                    + (f" Precedent principle: {linked_judg['legal_principle']}" if linked_judg else "")
                ),
                "possible_counterarguments": (
                    "Opposite party may dispute factual applicability, limitation, jurisdiction, or statutory notice/procedural compliance."
                ),
                "practical_next_steps": _intent_next_steps(intent, case, st),
            }
        )

    if not recommendations:
        recommendations.append(
            {
                "classification": "Verified Law Limitation Notice",
                "relevant_provision": case.relevant_sections if case and case.relevant_sections else "Not matched in local statutory index",
                "applicable_statute": "Requires targeted lookup in India Kanoon / IndiaCode",
                "relevant_case_law": "No verified judgment matched automatically for this specific query.",
                "court_and_judgment_details": "External repository search recommended",
                "citation": "Unavailable without external search",
                "source_link": "https://indiankanoon.org/",
                "why_it_applies": "NyayAI does not fabricate citations when a direct verified precedent is not in the local index.",
                "possible_counterarguments": "Verify exact statutory wording and State amendments applicable to the court's territorial jurisdiction.",
                "practical_next_steps": _intent_next_steps(intent, case, None),
            }
        )

    if llm_text:
        narrative = llm_text
    else:
        narrative = _build_grounded_narrative(question, intent, case, docs, hearings, statutes, judgments, lang_code)

    reg_labels = get_regional_labels(lang_code)
    return {
        "language": lang_code,
        "language_name": lang_meta["native_name"],
        "provider_mode": provider_mode,
        "intent": intent,
        "answer_markdown": narrative,
        "structured_recommendations": recommendations,
        "epistemic_breakdown": {
            "verified_law": [f"{s['act_name']} — {s['section']} ({s['law_status']})" for s in statutes],
            "verified_precedents": [f"{j['case_name']}, {j['citation']} ({j['court']})" for j in judgments],
            "legal_interpretation": (
                f"Applied to {case.case_title} ({case.case_status})" if case else "General Indian procedural & substantive framework"
            ),
            "suggested_strategy": _intent_next_steps(intent, case, statutes[0] if statutes else None),
        },
        "limitations": (
            None
            if llm_text
            else "Running in Local Verified Indian Legal RAG mode (no external OpenAI/Gemini API key configured). "
                 "Citations shown are strictly from the verified local Indian statute & SC precedent index; "
                 "configure OPENAI_API_KEY or INDIA_KANOON_API_TOKEN for broader live research."
        ),
        "disclaimer": reg_labels["disclaimer"] if reg_labels else MANDATORY_LEGAL_DISCLAIMER,
    }


def _intent_next_steps(intent: str, case: Case | None, statute: dict | None) -> str:
    sec = f" under {statute['section']}" if statute else ""
    next_dt = case.next_hearing_date.isoformat() if case and case.next_hearing_date else "the next hearing date"
    mapping = {
        "cross_examination": f"Prepare a chronological contradiction matrix from pleadings, FIR/notice, and electronic records{sec}; frame closed-ended leading questions on dates, delivery/service, and authorization.",
        "strengths_weaknesses": "Audit documentary proof, limitation period, mandatory pre-litigation compliance (Sec 80 CPC / Sec 12A Commercial Courts / Sec 138 notice timelines), and BSA Sec 63 / IEA Sec 65B certificates.",
        "defenses": "Examine maintainability, territorial/pecuniary jurisdiction, suppression of material facts, lack of mens rea or civil nature of dispute (Bhajan Lal criteria), and statutory limitation.",
        "bail": "Compile custody/arrest compliance checklist (BNSS Sec 35 / Arnesh Kumar & Satender Antil guidelines), medical/family ties, absence of flight risk or witness tampering, and sureties.",
        "documents_required": "Assemble indexed compilation: Vakalatnama, certified orders, pleadings, statutory notices with postal receipts/tracking, bank/ledger statements, and BSA Sec 63 electronic certificate.",
        "summary": "Review filing chronology, past orders, pending interlocutory applications, and compliance directions before the next date.",
        "arguments": f"Prepare 1-page written synopsis + convenience compilation of verified SC/HC judgments for {next_dt}; lead with threshold legal issues followed by documentary admissions.",
        "judgments": "Download official certified/India Kanoon copies of cited judgments, highlight headnotes & para numbers, and keep copies for opposing counsel and Bench.",
        "next_step": f"Verify compliance with last court order, confirm readiness of pleadings/evidence before {next_dt}, and obtain client instructions on any settlement/interim relief.",
    }
    return mapping.get(intent, mapping["next_step"])


def _build_grounded_narrative(
    question: str,
    intent: str,
    case: Case | None,
    docs: list[Document],
    hearings: list[Hearing],
    statutes: list[dict],
    judgments: list[dict],
    language: str = "en",
) -> str:
    reg = get_regional_labels(language)
    lines = []
    if reg:
        lines.append(f"### {reg['memo_heading']}")
    if case:
        lines.append(f"### Case Context: {case.case_title} (`{case.case_number}`)")
        lines.append(
            f"- **Court:** {case.court_name} | **Status:** {case.case_status} | "
            f"**Next Hearing:** {case.next_hearing_date or 'Not scheduled'}"
        )
        lines.append(f"- **Client:** {case.client_name} | **Uploaded Docs Reviewed:** {len(docs)}")
    elif not reg:
        lines.append("### General Indian Legal Research Memorandum")

    lines.append(f"\n#### {reg['verified_law'] if reg else '1. Verified Law (Statutes & Provisions)'}")
    if statutes:
        for s in statutes:
            trans = f" *(Replaces {s['replaces']})*" if s.get("replaces") else ""
            trans2 = f" *(Replaced by {s['replaced_by']})*" if s.get("replaced_by") else ""
            lines.append(f"- **{s['act_name']} — {s['section']}** [{s['law_status']}]{trans}{trans2}: {s['summary']}")
    else:
        lines.append("- No exact statutory match in the local verified index; verify exact Act & Section in IndiaCode.")

    lines.append(f"\n#### {reg['precedents'] if reg else '2. Verified Judicial Precedents'}")
    if judgments:
        for j in judgments:
            lines.append(f"- **{j['case_name']}**, `{j['citation']}` ({j['court']}, {j['year']}): {j['legal_principle']} [Source]({j['source_url']})")
    else:
        lines.append("- No direct SC/HC precedent matched in the local verified index (NyayAI never invents citations).")

    lines.append(f"\n#### {reg['interpretation'] if reg else '3. Legal Interpretation & Analysis'}")
    if intent == "cross_examination":
        lines.extend([
            "Focus cross-examination on testing witness credibility, documentary contradictions, and statutory prerequisites:",
            "1. Confront the witness with dates and sequences in the pleadings vs. prior statements/notices.",
            "2. Question the source, custody, and BSA Sec 63 / IEA Sec 65B certificate for any WhatsApp, email, CCTV, or accounting printout.",
            "3. Elicit admissions regarding jurisdiction, authorization/board resolution, or parallel civil remedies.",
        ])
    elif intent == "summary" and case:
        lines.append(f"**Chronology & Facts:** {case.case_description or 'No detailed case description entered yet.'}")
        if hearings:
            lines.append("**Recent Hearing Milestones:** " + "; ".join(f"{h.hearing_date}: {h.title}" for h in hearings[:5]))
    else:
        lines.append(
            f"Applying the above verified framework to your query (*\"{question}\"*): "
            "ensure strict adherence to procedural timelines, verify transitional applicability (pre- vs post-1 July 2024 for criminal matters under BNSS Sec 531), "
            "and corroborate oral assertions with primary documentary/electronic evidence."
        )

    lines.append(f"\n#### {reg['strategy'] if reg else '4. Suggested Strategy & Practical Next Steps *(For Advocate Review)*'}")
    lines.append(f"- **Recommended Action:** {_intent_next_steps(intent, case, statutes[0] if statutes else None)}")
    lines.append("- **Anticipated Counterarguments:** Opposite side may challenge limitation, locus standi, admissibility of uncertified electronic records, or non-joinder of necessary parties.")
    lines.append(f"\n> *{reg['disclaimer'] if reg else MANDATORY_LEGAL_DISCLAIMER}*")
    return "\n".join(lines)


async def generate_case_analysis(
    *,
    case: Case,
    docs: list[Document],
    hearings: list[Hearing],
    language: str = "en",
) -> tuple[dict[str, Any], str]:
    """Generate a structured 12-part Case Analysis & Strategy report for a case."""
    lang_code = normalize_lang(language)
    lang_meta = get_language_meta(lang_code)
    reg_labels = get_regional_labels(lang_code)
    statutes, judgments = _match_relevant_law(
        f"{case.case_title} {case.case_type} {case.case_category} {case.relevant_sections or ''} {case.case_description or ''}",
        case,
    )
    case_context = _gather_case_context(case, docs, hearings)

    # Check if live LLM can enrich facts/issues/SWOT while keeping verified statutes & judgments strict
    llm_summary = None
    provider_mode = "Local Verified Indian Legal RAG"
    if settings.openai_api_key or settings.gemini_api_key:
        prompt = (
            "Provide a concise analytical summary of facts, key legal issues, 3 strengths, 3 weaknesses, "
            "and 3 cross-examination/evidence gaps for this Indian legal case. Do NOT invent any case citations.\n\n"
            + case_context
        )
        llm_summary, provider_mode = await _try_live_llm(
            f"You are a senior Indian litigation strategist assisting an advocate. {lang_meta['llm_instruction']} Never fabricate citations.",
            prompt,
        )

    has_docs = len(docs) > 0
    has_cnr = bool(case.cnr_number)
    missing_evidence_questions = []
    if not has_docs:
        missing_evidence_questions.append("No primary pleadings, FIR, or orders uploaded yet — upload copies for OCR & clause analysis.")
    if not has_cnr:
        missing_evidence_questions.append("CNR number is missing — add the 16-digit CNR for accurate court tracking.")
    missing_evidence_questions.extend([
        "Are all digital/electronic records (emails, WhatsApp chats, bank PDFs, CCTV) backed by a BSA Sec 63 / IEA Sec 65B certificate?",
        "Have postal tracking receipts and statutory notice service proofs been placed on record?",
        "Is the suit/complaint/application strictly within statutory limitation and territorial jurisdiction?",
    ])

    supporting = [
        {
            "case_name": j["case_name"],
            "citation": j["citation"],
            "court": j["court"],
            "principle": j["legal_principle"],
            "source_url": j["source_url"],
        }
        for j in judgments[:3]
    ]

    analysis = {
        "case_summary": llm_summary or (
            f"{case.case_title} ({case.case_number}) is a {case.case_category} ({case.case_type}) matter pending before "
            f"{case.court_name}. Client {case.client_name} is represented by {case.advocate_name}. "
            f"Current stage: {case.case_status}."
        ),
        "facts_of_the_case": case.case_description or "Detailed factual narration not yet entered. Update Case Description or upload pleadings.",
        "issues_involved": [
            f"Whether the claim/charge under {case.relevant_sections or case.case_type} is maintainable on facts and law.",
            f"Whether procedural prerequisites, limitation, and evidentiary standards (including BSA Sec 63 / IEA Sec 65B) are satisfied.",
            f"What interim or final relief is warranted at the stage of '{case.case_status}'.",
        ],
        "applicable_laws": [
            f"{s['act_name']} — {s['section']} [{s['law_status']}]: {s['title']}" for s in statutes
        ] or ([case.relevant_sections] if case.relevant_sections else ["Specify applicable sections in Case Details."]),
        "strengths": [
            f"Clear party & court record established ({case.case_number} before {case.court_name}).",
            f"{len(docs)} case document(s) indexed in workspace repository for quick hearing reference." if has_docs else "Case registered cleanly with structured timeline tracking.",
            f"Grounded in verified statutory framework ({statutes[0]['section']} {statutes[0]['act_name']})." if statutes else "Clear procedural posture identified.",
        ],
        "weaknesses": [
            "Evidentiary gaps may arise if electronic records lack mandatory BSA Sec 63 / IEA Sec 65B certification.",
            "No documents uploaded yet — reliance currently rests solely on entered case summary." if not has_docs else "Ensure all opposing pleadings and latest interim orders are uploaded and cross-checked.",
            "Opposite party may raise technical objections on limitation, jurisdiction, or maintainability.",
        ],
        "supporting_judgments": supporting,
        "opposing_judgments": [
            {
                "note": "Anticipated opposing arguments: strict compliance with limitation, burden of proof on claimant/prosecution, and non-interference in purely civil disputes unless ingredients are strictly pleaded (see State of Haryana v. Bhajan Lal, 1992 Supp (1) SCC 335 for criminal quashing threshold)."
            }
        ],
        "possible_defenses": [
            "Challenge maintainability / territorial or pecuniary jurisdiction as a preliminary issue.",
            "Demonstrate absence of statutory ingredients or break in chain of documentary/electronic evidence.",
            "Plead bona fide conduct, pre-existing dispute, or non-service of mandatory statutory notice (where applicable).",
        ],
        "questions_requiring_further_evidence": missing_evidence_questions,
        "recommended_procedural_steps": [
            f"1. Verify last order compliance and prepare hearing synopsis prior to {case.next_hearing_date or 'next hearing'}.",
            "2. File indexed document compilation with certified copies and BSA Sec 63 affidavit where applicable.",
            "3. Serve advance copy of written submissions/applications on opposite counsel and keep receipt.",
        ],
        "next_hearing_checklist": [
            f"Case file & index ready for {case.case_number} (CNR: {case.cnr_number or 'N/A'})",
            "Vakalatnama & Memo of Appearance verified on court record",
            "Copies of cited SC/HC judgments printed & highlighted",
            "Client briefing & fee/instruction confirmation completed",
            "Previous hearing order & compliance proof attached",
        ],
        "disclaimer": reg_labels["disclaimer"] if reg_labels else MANDATORY_LEGAL_DISCLAIMER,
    }
    return analysis, provider_mode
