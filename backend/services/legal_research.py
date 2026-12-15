"""Indian Legal Research Engine: Verified statutes, BNS/BNSS/BSA transitions, and landmark judgments."""

from __future__ import annotations

from typing import Any

import httpx

from backend.config import settings

# Verified Indian Statutory Provisions & Transitional Mappings (BNS/BNSS/BSA 2023 vs IPC/CrPC/IEA)
VERIFIED_STATUTES: list[dict[str, Any]] = [
    {
        "id": "stat-bns-103",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 103",
        "title": "Punishment for murder",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Section 302",
        "category": "Criminal",
        "summary": "Prescribes death or imprisonment for life, and fine, for murder; sub-section (2) covers mob lynching by 5 or more persons.",
        "keywords": ["murder", "homicide", "bns 103", "ipc 302", "life imprisonment"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ipc-302",
        "act_name": "Indian Penal Code, 1860 (IPC)",
        "section": "Section 302",
        "title": "Punishment for murder",
        "law_status": "Repealed / Transitional (Applies to offences committed before 1 July 2024)",
        "replaced_by": "BNS Section 103",
        "category": "Criminal",
        "summary": "Governs murder offences committed prior to 1 July 2024 under BNSS Section 531 saving clause.",
        "keywords": ["ipc 302", "murder", "repealed", "transitional"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bns-318",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 318",
        "title": "Cheating and dishonestly inducing delivery of property",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Sections 415 & 420",
        "category": "Criminal / Economic Offences",
        "summary": "Defines cheating and aggravated cheating involving inducement to deliver property or valuable security (up to 7 years imprisonment + fine under Sec 318(4)).",
        "keywords": ["cheating", "fraud", "420", "bns 318", "property", "dishonest inducement"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ipc-420",
        "act_name": "Indian Penal Code, 1860 (IPC)",
        "section": "Section 420",
        "title": "Cheating and dishonestly inducing delivery of property",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 FIRs/offences)",
        "replaced_by": "BNS Section 318(4)",
        "category": "Criminal / Economic Offences",
        "summary": "Continues to apply to FIRs, trials, and proceedings for offences committed before 1 July 2024.",
        "keywords": ["ipc 420", "cheating", "fraud", "420"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bns-316",
        "act_name": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "section": "Section 316",
        "title": "Criminal breach of trust",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "IPC Sections 405–409",
        "category": "Criminal / Economic Offences",
        "summary": "Dishonest misappropriation or conversion of entrusted property.",
        "keywords": ["breach of trust", "406", "409", "bns 316", "entrustment"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-482",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 482",
        "title": "Direction for grant of bail to person apprehending arrest (Anticipatory Bail)",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 438",
        "category": "Criminal Procedure",
        "summary": "Empowers High Court or Court of Session to grant pre-arrest bail subject to conditions.",
        "keywords": ["anticipatory bail", "pre-arrest bail", "bnss 482", "crpc 438", "bail"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-crpc-438",
        "act_name": "Code of Criminal Procedure, 1973 (CrPC)",
        "section": "Section 438",
        "title": "Direction for grant of bail to person apprehending arrest",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 pending applications/FIRs)",
        "replaced_by": "BNSS Section 482",
        "category": "Criminal Procedure",
        "summary": "Applies to transitional criminal proceedings instituted before 1 July 2024.",
        "keywords": ["crpc 438", "anticipatory bail", "bail"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-483",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 483",
        "title": "Special powers of High Court or Court of Session regarding bail (Regular Bail)",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 439",
        "category": "Criminal Procedure",
        "summary": "Governs regular bail applications before Sessions Court and High Court.",
        "keywords": ["regular bail", "bnss 483", "crpc 439", "bail", "custody"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-35",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 35",
        "title": "When police may arrest without warrant & notice of appearance",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Sections 41 & 41A",
        "category": "Criminal Procedure",
        "summary": "Requires reasoned satisfaction for arrest in offences punishable up to 7 years and mandates notice of appearance under Sec 35(3).",
        "keywords": ["arrest", "notice of appearance", "41a", "bnss 35", "arnesh kumar", "7 years"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bnss-528",
        "act_name": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "section": "Section 528",
        "title": "Saving of inherent powers of High Court",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "CrPC Section 482",
        "category": "Criminal Procedure",
        "summary": "High Court inherent power to quash FIR/proceedings to prevent abuse of process of court or secure ends of justice.",
        "keywords": ["quashing", "inherent powers", "482 crpc", "bnss 528", "high court"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-bsa-63",
        "act_name": "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
        "section": "Section 63",
        "title": "Admissibility of electronic records",
        "law_status": "Current Law (In Force from 1 July 2024)",
        "replaces": "Indian Evidence Act Section 65B",
        "category": "Evidence",
        "summary": "Mandates certificate under BSA Sec 63(4) (with Schedule format) signed by person in charge of computer/communication device and an expert.",
        "keywords": ["electronic evidence", "65b", "bsa 63", "certificate", "digital evidence", "whatsapp", "cctv"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-iea-65b",
        "act_name": "Indian Evidence Act, 1872 (IEA)",
        "section": "Section 65B",
        "title": "Admissibility of electronic records",
        "law_status": "Repealed / Transitional (Pre-1 July 2024 trials)",
        "replaced_by": "BSA Section 63",
        "category": "Evidence",
        "summary": "Certificate mandatory for secondary electronic evidence per Arjun Panditrao Khotkar (2020) 7 SCC 1.",
        "keywords": ["65b", "electronic evidence", "evidence act", "arjun panditrao"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-const-21",
        "act_name": "Constitution of India",
        "section": "Article 21",
        "title": "Protection of life and personal liberty",
        "law_status": "Current Law (Constitutional Provision)",
        "replaces": None,
        "category": "Constitutional",
        "summary": "No person shall be deprived of life or personal liberty except according to fair, just, and reasonable procedure established by law.",
        "keywords": ["article 21", "liberty", "bail", "speedy trial", "privacy", "fundamental right"],
        "source_url": "https://legislative.gov.in/constitution-of-india/",
    },
    {
        "id": "stat-const-226",
        "act_name": "Constitution of India",
        "section": "Article 226",
        "title": "Power of High Courts to issue certain writs",
        "law_status": "Current Law (Constitutional Provision)",
        "replaces": None,
        "category": "Constitutional",
        "summary": "Empowers High Courts to issue writs of Habeas Corpus, Mandamus, Prohibition, Quo Warranto, and Certiorari for fundamental or legal rights.",
        "keywords": ["writ", "article 226", "mandamus", "certiorari", "habeas corpus", "high court"],
        "source_url": "https://legislative.gov.in/constitution-of-india/",
    },
    {
        "id": "stat-cpc-o39r1",
        "act_name": "Code of Civil Procedure, 1908 (CPC)",
        "section": "Order XXXIX Rules 1 & 2",
        "title": "Temporary injunctions and interlocutory orders",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil Procedure",
        "summary": "Three-fold test for interim injunction: (1) prima facie case, (2) balance of convenience, (3) irreparable injury.",
        "keywords": ["injunction", "stay", "order 39", "cpc", "prima facie", "balance of convenience"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-cpc-s80",
        "act_name": "Code of Civil Procedure, 1908 (CPC)",
        "section": "Section 80",
        "title": "Notice before instituting suit against Government or public officer",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil Procedure",
        "summary": "Mandates 2 months' prior written notice before filing a civil suit against Government or public officer unless urgent relief leave is granted under Sec 80(2).",
        "keywords": ["section 80", "cpc", "government notice", "legal notice", "public officer"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ni-138",
        "act_name": "Negotiable Instruments Act, 1881",
        "section": "Section 138 & Section 142",
        "title": "Dishonour of cheque for insufficiency of funds",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Commercial / Criminal",
        "summary": "Strict statutory timeline: cheque presentation within validity (3 months), demand notice within 30 days of return memo, 15 days for drawer to pay, complaint within 30 days thereafter.",
        "keywords": ["138", "cheque bounce", "ni act", "dishonour", "demand notice", "15 days"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-ica-73",
        "act_name": "Indian Contract Act, 1872",
        "section": "Sections 73 & 74",
        "title": "Compensation for loss or damage caused by breach of contract",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Contract / Commercial",
        "summary": "Provides damages naturally arising from breach (Sec 73) and reasonable compensation not exceeding stipulated penalty/liquidated damages (Sec 74).",
        "keywords": ["contract", "breach", "damages", "section 73", "section 74", "liquidated damages"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-sra-10",
        "act_name": "Specific Relief Act, 1963 (as amended in 2018)",
        "section": "Sections 10, 14 & 20",
        "title": "Specific performance of contracts & substituted performance",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Civil / Property / Commercial",
        "summary": "Post-2018 amendment makes specific performance the rule rather than discretionary exception, subject to Sec 11(2), 14, and 16 readiness and willingness.",
        "keywords": ["specific performance", "specific relief", "readiness and willingness", "property", "contract"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-tpa-54",
        "act_name": "Transfer of Property Act, 1882",
        "section": "Section 54 & Section 53A",
        "title": "Sale of immovable property & Part performance",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Property",
        "summary": "Sale of immovable property valued >= Rs. 100 must be by registered instrument; Agreement to Sell alone does not confer title.",
        "keywords": ["sale deed", "immovable property", "section 54", "53a", "transfer of property", "title"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-arb-11",
        "act_name": "Arbitration and Conciliation Act, 1996",
        "section": "Sections 9, 11 & 34",
        "title": "Interim measures, appointment of arbitrator, and setting aside arbitral award",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Arbitration / Commercial",
        "summary": "Sec 9 provides court interim measures; Sec 11 covers arbitrator appointment; Sec 34 restricts challenge to award within 3 months (+30 days max).",
        "keywords": ["arbitration", "section 9", "section 11", "section 34", "award", "arbitrator"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-hma-13",
        "act_name": "Hindu Marriage Act, 1955",
        "section": "Sections 13, 13B & 24",
        "title": "Divorce, mutual consent divorce, and maintenance pendente lite",
        "law_status": "Current Law (In Force)",
        "replaces": None,
        "category": "Family Law",
        "summary": "Fault grounds under Sec 13, mutual consent under Sec 13B (6-month cooling-off waivable per Amardeep Singh v. Harveen Kaur), interim maintenance under Sec 24.",
        "keywords": ["divorce", "maintenance", "13b", "hindu marriage act", "family", "cruelty", "custody"],
        "source_url": "https://www.indiacode.nic.in/",
    },
    {
        "id": "stat-dpdp-2023",
        "act_name": "Digital Personal Data Protection Act, 2023",
        "section": "Sections 4, 6 & 8",
        "title": "Lawful processing, consent, and security safeguards for digital personal data",
        "law_status": "Current Law (Enacted 2023)",
        "replaces": None,
        "category": "Data Privacy / Technology",
        "summary": "Requires free, specific, informed consent, purpose limitation, reasonable security safeguards against data breaches, and data principal erasure rights.",
        "keywords": ["dpdp", "privacy", "data protection", "consent", "encryption"],
        "source_url": "https://www.meity.gov.in/",
    },
]

# Verified Landmark Supreme Court Judgments (Strictly real, verified citations)
VERIFIED_JUDGMENTS: list[dict[str, Any]] = [
    {
        "id": "judg-arnesh-kumar",
        "case_name": "Arnesh Kumar v. State of Bihar & Anr.",
        "citation": "(2014) 8 SCC 273",
        "court": "Supreme Court of India",
        "judges": "Justice Chandramauli Kr. Prasad, Justice Pinaki Chandra Ghose",
        "year": 2014,
        "acts": ["CrPC Section 41", "CrPC Section 41A", "BNSS Section 35", "IPC Section 498A"],
        "category": "Criminal / Bail",
        "legal_principle": "No automatic arrest for offences punishable with imprisonment up to 7 years; police must record reasons and serve Section 41A CrPC (now Section 35(3) BNSS) notice.",
        "summary": "Landmark ruling curbing mechanical arrests in offences carrying <= 7 years punishment. Magistrates must verify compliance before authorizing detention.",
        "source_url": "https://indiankanoon.org/doc/2982624/",
        "keywords": ["arrest", "41a", "bnss 35", "bail", "498a", "7 years", "arnesh kumar"],
    },
    {
        "id": "judg-satender-antil",
        "case_name": "Satender Kumar Antil v. Central Bureau of Investigation & Anr.",
        "citation": "(2022) 10 SCC 51",
        "court": "Supreme Court of India",
        "judges": "Justice Sanjay Kishan Kaul, Justice M.M. Sundresh",
        "year": 2022,
        "acts": ["CrPC Section 41A", "CrPC Section 439", "BNSS Section 35", "BNSS Section 483", "Constitution Article 21"],
        "category": "Criminal / Bail",
        "legal_principle": "Bail is the rule, jail is the exception; categorizes offences and directs expeditious disposal of bail applications without routine custody upon appearance after charge-sheet.",
        "summary": "Comprehensive bail guidelines across Categories A-D offences; mandates compliance with Section 41/41A CrPC (now BNSS 35) and timely bail hearings.",
        "source_url": "https://indiankanoon.org/doc/124584819/",
        "keywords": ["bail", "satender kumar antil", "439", "483", "custody", "charge sheet"],
    },
    {
        "id": "judg-sushila-aggarwal",
        "case_name": "Sushila Aggarwal & Ors. v. State (NCT of Delhi) & Anr.",
        "citation": "(2020) 5 SCC 1",
        "court": "Supreme Court of India (5-Judge Constitution Bench)",
        "judges": "Justice Arun Mishra, Justice Indira Banerjee, Justice Vineet Saran, Justice M.R. Shah, Justice S. Ravindra Bhat",
        "year": 2020,
        "acts": ["CrPC Section 438", "BNSS Section 482", "Constitution Article 21"],
        "category": "Criminal / Anticipatory Bail",
        "legal_principle": "Anticipatory bail protection need not invariably be limited to a fixed period and normally continues until end of trial unless special conditions justify restriction.",
        "summary": "Constitution Bench settled the law on duration and scope of anticipatory bail under Sec 438 CrPC (now Sec 482 BNSS).",
        "source_url": "https://indiankanoon.org/doc/52546560/",
        "keywords": ["anticipatory bail", "sushila aggarwal", "438", "bnss 482", "duration"],
    },
    {
        "id": "judg-lalita-kumari",
        "case_name": "Lalita Kumari v. Government of Uttar Pradesh & Ors.",
        "citation": "(2014) 2 SCC 1",
        "court": "Supreme Court of India (5-Judge Constitution Bench)",
        "judges": "CJI P. Sathasivam, Justice B.S. Chauhan, Justice Ranjana Prakash Desai, Justice Ranjan Gogoi, Justice S.A. Bobde",
        "year": 2014,
        "acts": ["CrPC Section 154", "BNSS Section 173"],
        "category": "Criminal Procedure",
        "legal_principle": "Registration of FIR is mandatory if information discloses commission of a cognizable offence; preliminary inquiry permitted only in limited categories (matrimonial, commercial, medical negligence, corruption, abnormal delay).",
        "summary": "Authoritative Constitution Bench ruling on mandatory FIR registration and narrow scope of preliminary inquiry.",
        "source_url": "https://indiankanoon.org/doc/10239019/",
        "keywords": ["fir", "cognizable offence", "154", "bnss 173", "preliminary inquiry", "lalita kumari"],
    },
    {
        "id": "judg-bhajan-lal",
        "case_name": "State of Haryana & Ors. v. Ch. Bhajan Lal & Ors.",
        "citation": "1992 Supp (1) SCC 335",
        "court": "Supreme Court of India",
        "judges": "Justice S. Ratnavel Pandian, Justice K. Jayachandra Reddy",
        "year": 1992,
        "acts": ["CrPC Section 482", "BNSS Section 528", "Constitution Article 226"],
        "category": "Criminal / Quashing",
        "legal_principle": "Laid down 7 illustrative categories where High Court may quash an FIR or criminal proceedings under inherent powers (e.g., allegations taken at face value disclose no offence, civil dispute given criminal cloak, mala fide prosecution).",
        "summary": "Foundational test for quashing FIRs under Sec 482 CrPC (now Sec 528 BNSS) / Art 226.",
        "source_url": "https://indiankanoon.org/doc/1033637/",
        "keywords": ["quashing", "fir", "bhajan lal", "482", "bnss 528", "civil dispute", "mala fide"],
    },
    {
        "id": "judg-arjun-panditrao",
        "case_name": "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal & Ors.",
        "citation": "(2020) 7 SCC 1",
        "court": "Supreme Court of India (3-Judge Bench)",
        "judges": "Justice R.F. Nariman, Justice S. Ravindra Bhat, Justice V. Ramasubramanian",
        "year": 2020,
        "acts": ["Indian Evidence Act Section 65B", "BSA Section 63"],
        "category": "Evidence",
        "legal_principle": "Certificate under Sec 65B(4) (now Sec 63(4) BSA) is a mandatory condition precedent for admissibility of secondary electronic evidence unless the original device itself is produced.",
        "summary": "Clarified Anvar P.V. and overruled Shafhi Mohammad on electronic evidence certification requirements.",
        "source_url": "https://indiankanoon.org/doc/172112169/",
        "keywords": ["electronic evidence", "65b", "bsa 63", "arjun panditrao", "certificate"],
    },
    {
        "id": "judg-meters-instruments",
        "case_name": "Meters and Instruments Private Limited & Anr. v. Kanchan Mehta",
        "citation": "(2018) 1 SCC 560",
        "court": "Supreme Court of India",
        "judges": "Justice Adarsh Kumar Goel, Justice Uday Umesh Lalit",
        "year": 2018,
        "acts": ["Negotiable Instruments Act, 1881 Section 138", "Negotiable Instruments Act, 1881 Section 143"],
        "category": "Commercial / NI Act",
        "legal_principle": "Section 138 NI Act cases are primarily compensatory; court may close proceedings upon full payment of cheque amount with reasonable interest/costs even without complainant consent in appropriate cases.",
        "summary": "Guidelines for speedy disposal and compounding/settlement in cheque dishonour cases under Sec 138 NI Act.",
        "source_url": "https://indiankanoon.org/doc/116913514/",
        "keywords": ["138", "cheque bounce", "ni act", "compounding", "settlement", "kanchan mehta"],
    },
    {
        "id": "judg-wander-antox",
        "case_name": "Wander Ltd. & Anr. v. Antox India P. Ltd.",
        "citation": "1990 Supp SCC 727",
        "court": "Supreme Court of India",
        "judges": "Justice M.N. Venkatachaliah, Justice N.D. Ojha, Justice J.S. Verma",
        "year": 1990,
        "acts": ["CPC Order XXXIX Rules 1 & 2", "Specific Relief Act"],
        "category": "Civil / Injunction",
        "legal_principle": "Appellate court will not interfere with trial court's discretionary grant/refusal of interim injunction unless discretion was exercised arbitrarily, capriciously, or perversely.",
        "summary": "Key precedent governing interlocutory injunctions and appellate interference under Order 39 CPC.",
        "source_url": "https://indiankanoon.org/doc/330608/",
        "keywords": ["injunction", "order 39", "cpc", "wander", "antox", "interim relief"],
    },
    {
        "id": "judg-suraj-lamp",
        "case_name": "Suraj Lamp & Industries Pvt. Ltd. v. State of Haryana & Anr.",
        "citation": "(2012) 1 SCC 656",
        "court": "Supreme Court of India",
        "judges": "Justice R.V. Raveendran, Justice A.K. Patnaik, Justice H.L. Gokhale",
        "year": 2012,
        "acts": ["Transfer of Property Act, 1882 Section 54", "Registration Act, 1908 Section 17"],
        "category": "Property",
        "legal_principle": "Immovable property can be legally and lawfully transferred/conveyed only by a registered deed of conveyance; GPA/SA/Will transactions do not convey title.",
        "summary": "Prohibited transfer of title via GPA/Agreement to Sell without registered Sale Deed.",
        "source_url": "https://indiankanoon.org/doc/1249032/",
        "keywords": ["property", "sale deed", "gpa", "suraj lamp", "section 54", "title"],
    },
    {
        "id": "judg-amardeep-singh",
        "case_name": "Amardeep Singh v. Harveen Kaur",
        "citation": "(2017) 8 SCC 746",
        "court": "Supreme Court of India",
        "judges": "Justice Adarsh Kumar Goel, Justice Uday Umesh Lalit",
        "year": 2017,
        "acts": ["Hindu Marriage Act, 1955 Section 13B(2)"],
        "category": "Family Law",
        "legal_principle": "The 6-month statutory waiting period under Section 13B(2) HMA for mutual consent divorce is directory, not mandatory, and can be waived where parties have genuinely settled and lived apart.",
        "summary": "Enabled courts to waive the 6-month cooling-off period in mutual consent divorce petitions.",
        "source_url": "https://indiankanoon.org/doc/44871212/",
        "keywords": ["divorce", "13b", "cooling off", "waiver", "hindu marriage act", "amardeep singh"],
    },
    {
        "id": "judg-puttaswamy",
        "case_name": "Justice K.S. Puttaswamy (Retd.) & Anr. v. Union of India & Ors.",
        "citation": "(2017) 10 SCC 1",
        "court": "Supreme Court of India (9-Judge Constitution Bench)",
        "judges": "CJI J.S. Khehar and 8 Companion Judges",
        "year": 2017,
        "acts": ["Constitution of India Article 21"],
        "category": "Constitutional / Privacy",
        "legal_principle": "Right to privacy is an intrinsic part of Article 21; any invasion must satisfy legality, legitimate State aim, and proportionality.",
        "summary": "9-Judge Bench affirming privacy as a fundamental right under the Constitution of India.",
        "source_url": "https://indiankanoon.org/doc/91938676/",
        "keywords": ["privacy", "article 21", "puttaswamy", "proportionality", "fundamental right"],
    },
]

# Quick IPC/CrPC/IEA -> BNS/BNSS/BSA Equivalence Table
TRANSITION_CROSSWALK: list[dict[str, str]] = [
    {"old_law": "IPC Sec 302 (Murder)", "new_law": "BNS Sec 103", "notes": "Added Sec 103(2) for mob lynching"},
    {"old_law": "IPC Sec 304 (Culpable Homicide)", "new_law": "BNS Sec 105", "notes": "Punishment for culpable homicide not amounting to murder"},
    {"old_law": "IPC Sec 376 (Rape)", "new_law": "BNS Sec 64", "notes": "Sexual offences consolidated in Chapter V"},
    {"old_law": "IPC Sec 406 / 409 (Criminal Breach of Trust)", "new_law": "BNS Sec 316", "notes": "Consolidated under Sec 316(2)–(5)"},
    {"old_law": "IPC Sec 420 (Cheating)", "new_law": "BNS Sec 318(4)", "notes": "Cheating and dishonestly inducing delivery of property"},
    {"old_law": "IPC Sec 498A (Cruelty by Husband/Relatives)", "new_law": "BNS Sec 85 & 86", "notes": "Retained substance with cruelty defined in Sec 86"},
    {"old_law": "IPC Sec 506 (Criminal Intimidation)", "new_law": "BNS Sec 351", "notes": "Criminal intimidation"},
    {"old_law": "CrPC Sec 41 / 41A (Arrest & Notice)", "new_law": "BNSS Sec 35", "notes": "Includes DSP permission safeguard for elderly/infirm in <=3 yr offences"},
    {"old_law": "CrPC Sec 154 (FIR)", "new_law": "BNSS Sec 173", "notes": "Statutory recognition of Zero FIR and e-FIR"},
    {"old_law": "CrPC Sec 156(3) (Magistrate Investigation Order)", "new_law": "BNSS Sec 175(3)", "notes": "Requires affidavit & consideration of police refusal"},
    {"old_law": "CrPC Sec 438 (Anticipatory Bail)", "new_law": "BNSS Sec 482", "notes": "Omitted earlier state-specific provisos"},
    {"old_law": "CrPC Sec 439 (Regular Bail)", "new_law": "BNSS Sec 483", "notes": "Special powers of HC/Sessions Court"},
    {"old_law": "CrPC Sec 482 (Inherent Powers / Quashing)", "new_law": "BNSS Sec 528", "notes": "Inherent powers of High Court"},
    {"old_law": "Indian Evidence Act Sec 65B (Electronic Evidence)", "new_law": "BSA Sec 63", "notes": "Electronic records + prescribed certificate format in Schedule"},
]


def _score_match(text_fields: list[str], query: str) -> int:
    q = query.lower().strip()
    if not q:
        return 1
    tokens = [t for t in q.replace(",", " ").split() if len(t) >= 2]
    joined = " ".join(f or "" for f in text_fields).lower()
    score = 0
    if q in joined:
        score += 10
    for tok in tokens:
        if tok in joined:
            score += 2
    return score


async def search_indian_law(
    *,
    query: str = "",
    act_name: str = "",
    section: str = "",
    court_name: str = "",
    judge_name: str = "",
    year: int | None = None,
    citation: str = "",
    include_live_ik: bool = True,
) -> dict[str, Any]:
    """Search verified Indian statutes, transitional mappings, and landmark judgments."""
    combined_q = " ".join(x for x in [query, act_name, section, citation, court_name, judge_name] if x).strip()

    matched_statutes = []
    for s in VERIFIED_STATUTES:
        if act_name and act_name.lower() not in s["act_name"].lower():
            continue
        if section and section.lower() not in (s["section"] + " " + " ".join(s["keywords"])).lower():
            continue
        score = _score_match(
            [s["act_name"], s["section"], s["title"], s["summary"], s["category"], " ".join(s["keywords"])],
            combined_q or query,
        )
        if not combined_q or score > 0:
            matched_statutes.append((score, s))

    matched_statutes.sort(key=lambda x: x[0], reverse=True)

    matched_judgments = []
    for j in VERIFIED_JUDGMENTS:
        if court_name and court_name.lower() not in j["court"].lower():
            continue
        if judge_name and judge_name.lower() not in j["judges"].lower():
            continue
        if year and j["year"] != year:
            continue
        if citation and citation.lower() not in j["citation"].lower():
            continue
        score = _score_match(
            [j["case_name"], j["citation"], j["court"], j["judges"], j["legal_principle"], j["summary"], " ".join(j["acts"]), " ".join(j["keywords"])],
            combined_q or query,
        )
        if not combined_q or score > 0:
            matched_judgments.append((score, j))

    matched_judgments.sort(key=lambda x: x[0], reverse=True)

    # Optional authorized India Kanoon API lookup if token is configured
    live_ik_results: list[dict[str, Any]] = []
    ik_status = "Not configured (using Verified Local Indian Legal Corpus). Set INDIA_KANOON_API_TOKEN to enable live repository search."
    if include_live_ik and settings.india_kanoon_api_token and combined_q:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.india_kanoon_base_url.rstrip('/')}/search/",
                    headers={"Authorization": f"Token {settings.india_kanoon_api_token}"},
                    data={"formInput": combined_q, "pagenum": 0},
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    for doc in (payload.get("docs") or [])[:5]:
                        doc_id = doc.get("tid")
                        live_ik_results.append(
                            {
                                "case_name": doc.get("title", "Untitled Judgment"),
                                "court": doc.get("docsource", "India Kanoon"),
                                "citation": f"IK Doc #{doc_id}" if doc_id else "India Kanoon",
                                "summary": doc.get("headline", ""),
                                "source_url": f"https://indiankanoon.org/doc/{doc_id}/" if doc_id else "https://indiankanoon.org/",
                                "source": "India Kanoon Authorized API",
                            }
                        )
                    ik_status = f"Live India Kanoon API connected ({len(live_ik_results)} results)"
                else:
                    ik_status = f"India Kanoon API returned HTTP {resp.status_code}; showing Verified Local Corpus."
        except Exception as exc:
            ik_status = f"India Kanoon API unreachable ({type(exc).__name__}); showing Verified Local Corpus."

    return {
        "statutes": [item[1] for item in matched_statutes[:12]],
        "judgments": [item[1] for item in matched_judgments[:12]],
        "live_india_kanoon_results": live_ik_results,
        "transition_crosswalk": TRANSITION_CROSSWALK,
        "india_kanoon_status": ik_status,
        "disclaimer": (
            "Statutory and precedent references distinguish Current Law (BNS/BNSS/BSA 2023 effective 1 July 2024) "
            "from Repealed/Transitional laws (IPC/CrPC/IEA). Always verify latest Gazette notifications and official "
            "Supreme Court/High Court copies before filing."
        ),
    }
