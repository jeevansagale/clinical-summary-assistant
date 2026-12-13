import re

# Common Indian pharmaceutical brands -> canonical generic name
INDIAN_BRAND_TO_GENERIC: dict[str, str] = {
    "telma": "telmisartan",
    "telmikind": "telmisartan",
    "tazloc": "telmisartan",
    "glycomet": "metformin",
    "glucophage": "metformin",
    "cetapin": "metformin",
    "pan": "pantoprazole",
    "pantocid": "pantoprazole",
    "pan-d": "pantoprazole + domperidone",
    "ecosprin": "aspirin",
    "loprin": "aspirin",
    "atorva": "atorvastatin",
    "lipitor": "atorvastatin",
    "tonact": "atorvastatin",
    "rosuvas": "rosuvastatin",
    "crestor": "rosuvastatin",
    "amlong": "amlodipine",
    "stamlo": "amlodipine",
    "dolo": "paracetamol",
    "dolo 650": "paracetamol",
    "calpol": "paracetamol",
    "crocin": "paracetamol",
    "augmentin": "amoxicillin + clavulanate",
    "moxikind-cv": "amoxicillin + clavulanate",
    "azithral": "azithromycin",
    "thyronorm": "levothyroxine",
    "eltroxin": "levothyroxine",
    "lasix": "furosemide",
    "dytor": "torsemide",
    "zyloric": "allopurinol",
    "shelcal": "calcium + vitamin d3",
    "clopilet": "clopidogrel",
    "plavix": "clopidogrel",
    "metolar": "metoprolol",
    "betaloc": "metoprolol",
    "januvia": "sitagliptin",
    "jalra": "vildagliptin",
    "jardiance": "empagliflozin",
    "forxiga": "dapagliflozin",
}

GENERIC_DRUGS: set[str] = set(INDIAN_BRAND_TO_GENERIC.values()) | {
    "insulin", "glimepiride", "gliclazide", "losartan", "ramipril",
    "enalapril", "bisoprolol", "carvedilol", "spironolactone", "warfarin",
    "apixaban", "rivaroxaban", "omeprazole", "rabeprazole", "domperidone",
    "ondansetron", "levocetirizine", "montelukast", "salbutamol",
    "budesonide", "prednisolone", "methylprednisolone", "diclofenac",
    "aceclofenac", "ibuprofen", "tramadol", "gabapentin", "pregabalin",
    "sertraline", "escitalopram", "alprazolam", "clonazepam", "cefixime",
    "ciprofloxacin", "levofloxacin", "doxycycline", "metronidazole",
}

DOSAGE_FORM_PREFIX = r"(?:tab\.?|tablet|cap\.?|capsule|syp\.?|syrup|inj\.?|injection|oint\.?|drops|inh\.?)"

FREQUENCY_MAP: dict[str, str] = {
    "od": "once daily (OD)",
    "qd": "once daily (OD)",
    "1-0-0": "once daily morning (1-0-0)",
    "0-0-1": "once daily night (0-0-1)",
    "bd": "twice daily (BD)",
    "bid": "twice daily (BD)",
    "1-0-1": "twice daily (1-0-1)",
    "tid": "three times daily (TID)",
    "tds": "three times daily (TDS)",
    "1-1-1": "three times daily (1-1-1)",
    "qid": "four times daily (QID)",
    "hs": "at bedtime (HS)",
    "sos": "as needed (SOS)",
    "prn": "as needed (PRN)",
    "stat": "immediately (STAT)",
}

ROUTE_MAP: dict[str, str] = {
    "po": "oral",
    "oral": "oral",
    "tab": "oral",
    "cap": "oral",
    "syp": "oral",
    "iv": "intravenous",
    "im": "intramuscular",
    "sc": "subcutaneous",
    "subcut": "subcutaneous",
    "topical": "topical",
    "oint": "topical",
    "inh": "inhalation",
    "neb": "nebulization",
    "sl": "sublingual",
}

DISEASE_ALIASES: dict[str, str] = {
    "htn": "Hypertension",
    "hypertension": "Hypertension",
    "high bp": "Hypertension",
    "t2dm": "Type 2 Diabetes Mellitus",
    "dm2": "Type 2 Diabetes Mellitus",
    "dm": "Diabetes Mellitus",
    "diabetes": "Diabetes Mellitus",
    "cad": "Coronary Artery Disease",
    "ihd": "Ischemic Heart Disease",
    "ckd": "Chronic Kidney Disease",
    "aki": "Acute Kidney Injury",
    "copd": "Chronic Obstructive Pulmonary Disease",
    "ba": "Bronchial Asthma",
    "asthma": "Bronchial Asthma",
    "hypothyroidism": "Hypothyroidism",
    "hyperthyroidism": "Hyperthyroidism",
    "gerd": "Gastroesophageal Reflux Disease",
    "uti": "Urinary Tract Infection",
    "lrti": "Lower Respiratory Tract Infection",
    "urti": "Upper Respiratory Tract Infection",
    "pneumonia": "Pneumonia",
    "tb": "Tuberculosis",
    "tuberculosis": "Tuberculosis",
    "cva": "Cerebrovascular Accident (Stroke)",
    "stroke": "Cerebrovascular Accident (Stroke)",
    "chf": "Congestive Heart Failure",
    "hf": "Heart Failure",
    "dyslipidemia": "Dyslipidemia",
    "anemia": "Anemia",
    "anaemia": "Anemia",
    "osteoarthritis": "Osteoarthritis",
    "oa": "Osteoarthritis",
    "ra": "Rheumatoid Arthritis",
}

LAB_ALIASES: dict[str, str] = {
    "hba1c": "HbA1c",
    "glycated hemoglobin": "HbA1c",
    "fbs": "Fasting Blood Sugar",
    "fasting glucose": "Fasting Blood Sugar",
    "ppbs": "Postprandial Blood Sugar",
    "rbs": "Random Blood Sugar",
    "creatinine": "Serum Creatinine",
    "sr. creatinine": "Serum Creatinine",
    "sr creatinine": "Serum Creatinine",
    "egfr": "eGFR",
    "hb": "Hemoglobin",
    "hemoglobin": "Hemoglobin",
    "haemoglobin": "Hemoglobin",
    "wbc": "WBC Count",
    "tlc": "Total Leukocyte Count",
    "platelets": "Platelet Count",
    "plt": "Platelet Count",
    "tsh": "TSH",
    "ldl": "LDL Cholesterol",
    "hdl": "HDL Cholesterol",
    "triglycerides": "Triglycerides",
    "tg": "Triglycerides",
    "sgot": "AST (SGOT)",
    "ast": "AST (SGOT)",
    "sgpt": "ALT (SGPT)",
    "alt": "ALT (SGPT)",
    "sodium": "Serum Sodium",
    "potassium": "Serum Potassium",
    "urea": "Blood Urea",
    "bun": "BUN",
}

# Context guard regexes
NEGATION_RE = re.compile(
    r"\b(?:no|denies|denied|without|negative\s+for|ruled\s+out|r/o|nil|no\s+history\s+of|no\s+h/o|not\s+known\s+to\s+have)\b",
    re.IGNORECASE,
)
NO_ALLERGY_RE = re.compile(
    r"\b(?:nkda|nka|no\s+known\s+(?:drug\s+)?allerg(?:y|ies)|allerg(?:y|ies)\s*[:\-]\s*(?:nil|none|no))\b",
    re.IGNORECASE,
)
FAMILY_HISTORY_RE = re.compile(
    r"\b(?:family\s+history|f/h|fhx|father|mother|sibling|brother|sister|paternal|maternal)\b",
    re.IGNORECASE,
)
UNCERTAINTY_RE = re.compile(
    r"(?:\?\s*[a-zA-Z]|\b(?:suspected|possible|probable|query|to\s+rule\s+out|eval(?:uate)?\s+for|likely|differential)\b)",
    re.IGNORECASE,
)
STOPPED_RE = re.compile(
    r"\b(?:stop(?:ped)?|discontinu(?:ed|e)|withheld|held|off)\b",
    re.IGNORECASE,
)
CHANGED_RE = re.compile(
    r"\b(?:increas(?:ed|e)|decreas(?:ed|e)|titrat(?:ed|e)|chang(?:ed|e)|switch(?:ed)?|tapering|tapered)\b",
    re.IGNORECASE,
)


def canonicalize_drug(raw_name: str) -> str:
    cleaned = re.sub(DOSAGE_FORM_PREFIX, "", raw_name, flags=re.IGNORECASE).strip(" .:-")
    low = cleaned.lower()
    if low in INDIAN_BRAND_TO_GENERIC:
        return INDIAN_BRAND_TO_GENERIC[low]
    for brand, generic in INDIAN_BRAND_TO_GENERIC.items():
        if re.search(rf"\b{re.escape(brand)}\b", low):
            return generic
    return cleaned.lower() if cleaned else "not documented"


def find_candidate_hints(text: str) -> dict:
    """
    Fast rule-based scanner that identifies candidate categories and pre-parsed hints
    for a single chunk. Used both for rules_only baseline and to guide hybrid LLM extraction.
    """
    hints = {
        "has_candidates": False,
        "medications": [],
        "problems": [],
        "allergies": [],
        "labs": [],
        "events": [],
    }
    low = text.lower()

    # 1. Medications (brands + generics + dose/freq patterns)
    all_drug_terms = sorted(
        set(INDIAN_BRAND_TO_GENERIC.keys()) | GENERIC_DRUGS, key=len, reverse=True
    )
    for term in all_drug_terms:
        for m in re.finditer(rf"\b{re.escape(term)}\b", low):
            window = text[max(0, m.start() - 25) : min(len(text), m.end() + 65)]
            dose_m = re.search(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units))\b", window, re.I)
            freq_m = re.search(
                r"\b(od|qd|bd|bid|tid|tds|qid|hs|sos|prn|stat|1-0-1|1-1-1|1-0-0|0-0-1)\b",
                window,
                re.I,
            )
            hints["medications"].append({
                "matched_term": text[m.start() : m.end()],
                "canonical_generic": canonicalize_drug(term),
                "dose_hint": dose_m.group(1) if dose_m else "not documented",
                "frequency_hint": FREQUENCY_MAP.get(freq_m.group(1).lower(), freq_m.group(1))
                if freq_m
                else "not documented",
                "snippet": window.strip(),
            })

    # 2. Problems / Diagnoses
    for alias, canonical in sorted(DISEASE_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
        for m in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", low):
            window = text[max(0, m.start() - 35) : min(len(text), m.end() + 35)]
            hints["problems"].append({
                "matched_term": text[m.start() : m.end()],
                "canonical_name": canonical,
                "snippet": window.strip(),
            })

    # 3. Allergies
    if NO_ALLERGY_RE.search(text):
        hints["allergies"].append({"substance": "No Known Drug Allergies (NKDA)", "snippet": text.strip()})
    elif re.search(r"\ballerg(?:y|ic|ies)\b", low):
        hints["allergies"].append({"substance": "candidate_allergy_mention", "snippet": text.strip()})

    # 4. Labs (e.g., "HbA1c: 8.4 %", "Sr. Creatinine 1.6 mg/dL")
    for alias, canonical in sorted(LAB_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
        pattern = rf"\b{re.escape(alias)}\b\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*(%|mg/dl|g/dl|mmol/l|meq/l|u/l|iu/l|ng/ml|ml/min|/ul|cells/cumm)?"
        for m in re.finditer(pattern, low):
            window = text[max(0, m.start() - 15) : min(len(text), m.end() + 25)]
            hints["labs"].append({
                "test_name": canonical,
                "value": m.group(1),
                "unit": m.group(2) if m.group(2) else "not documented",
                "snippet": window.strip(),
            })

    # 5. Clinical Timeline Events (admission, discharge, surgery, follow-up)
    if re.search(r"\b(?:admitted|admission|discharged|discharge|surgery|operated|procedure|follow[\s\-]?up|er\s+visit|emergency)\b", low):
        hints["events"].append({"snippet": text.strip()})

    hints["has_candidates"] = any(
        len(hints[k]) > 0 for k in ("medications", "problems", "allergies", "labs", "events")
    )
    return hints