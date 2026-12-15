"""Conservative parser for common lab-result rows and multi-line PDF/OCR layouts.

FIXED / ADDED 2026-12-06 (Pro 6, Bug 1):
- Bare/raw units ("/uL", "/µL", "cells/uL", "cells/cumm", "/cumm",
  "mm3", "ul", or no unit) now divide by 1000 (1,000,000 for RBC)
  ONLY when the magnitude proves a raw count (value >= 1000, or
  >= 1,000,000 for RBC), with the printed reference range's low end
  as the tiebreak for ambiguous magnitudes. "Platelet Count
  2,45,000 /µL" -> 245 Normal; "Platelet 380 10*3/uL" (Tesseract
  misread, unit "/uL") still stays 380 Normal.
- qualitative_reference(): the real reference ("Absent" / "Negative"
  / "Normal") for every qualitative finding, so no view ever renders
  a blank or "Use laboratory range" reference for one.

FIXED 2026-12-05 (Indian-number bug, found from the user's demo report):
- "7,200 cells/uL" was read as 7200 and flagged High, with the reference
  range mangled to "000-11". "2.5 lakh/uL" was read as 2.5 and flagged Low.
  The old NUMBER_RE only accepted Western comma groups (",ddd"), so
  "1,45,000" read as 1.0; the old RANGE_RE could not see commas at all, so
  "4,000-11,000" matched as "000-11"; and "lakh" was not a known unit, so
  no scaling happened. This version:
  * accepts Indian comma grouping (1,45,000 = 145000) by stripping commas
    from a number token instead of requiring groups of exactly three;
  * parses ranges with commas ("4,000-11,000" -> 4000-11000), with a
    lookbehind that stops "000-11" matching inside "4,000-11,000";
  * recognises lakh / lac / crore / million / thousand / cells-per-uL and
    converts cell counts (WBC, Platelet, RBC) into the analyser's canonical
    scale (10^3/uL for WBC and Platelet, 10^6/uL for RBC), scaling the
    reference range by the same factor, so 7,200 cells/uL -> 7.2 Normal
    and 2.5 lakh/uL -> 250 Normal.

FIXED / ADDED 2026-12-06 (Pro 4):
- Decimal commas: _to_float now treats "5,6" / "1,25" / "0,04" as a
  decimal comma (5.6 / 1.25 / 0.04), while "12,500" and "1,45,000"
  stay thousands grouping. The same rule applies inside _parse_range.
- 36 new numeric tests (CBC differential % and absolute, red-cell
  indices, thyroid, cardiac/inflammation, iron/vitamins, electrolytes,
  liver, kidney) and 2 numeric urine tests (pH, specific gravity),
  with EXCLUDE guards so "Free T3" is never claimed by Total T3's bare
  "t3", "hs-CRP" never by CRP, "Blood Urea Nitrogen" never by Urea, etc.
- 6 new qualitative urine findings (Protein, Blood, Leukocytes, Nitrites,
  Bilirubin, Urobilinogen) with per-test normal sets — "Trace" is normal
  for protein and urobilinogen but Present for glucose.
"""
import re

ALIASES = {
    "Hemoglobin": ["hemoglobin", "haemoglobin", "hgb", "hb"],
    "Fasting Blood Glucose": ["fasting blood sugar", "fasting blood glucose", "fasting glucose", "fbs"],
    "Random Blood Glucose": ["random blood sugar", "random blood glucose", "random glucose", "rbs"],
    "Postprandial Blood Sugar": ["postprandial blood glucose", "postprandial blood sugar",
                                 "after meal blood sugar", "postprandial glucose",
                                 "after food blood sugar", "after eat blood sugar",
                                 "postprandial sugar", "2-hour postprandial",
                                 "2 hour postprandial", "post meal blood sugar",
                                 "pp sugar", "ppbs"],
    "Total Cholesterol": ["total cholesterol", "cholesterol total", "cholesterol"],
    "HDL Cholesterol": ["hdl cholesterol", "hdl-c", "hdl"],
    "LDL Cholesterol": ["ldl cholesterol", "ldl-c", "ldl"],
    "Triglycerides": ["triglycerides", "triglyceride", "tg"],
    "Creatinine": ["serum creatinine", "creatinine"],
    "Urea": ["blood urea", "serum urea", "urea"],
    "WBC Count": ["total wbc count", "wbc count", "white blood cell count", "white blood cells", "total leukocyte count", "tlc"],
    "RBC Count": ["red blood cell count", "rbc count", "total rbc", "rbc"],
    "Platelet Count": ["platelet count", "platelets", "thrombocyte count"],
    "Vitamin D": ["25-oh vitamin d", "25 oh vitamin d", "25-hydroxy vitamin d", "vitamin d"],
    "Vitamin B12": ["vitamin b12", "vit b12", "cobalamin"],
    "TSH": ["thyroid stimulating hormone", "tsh"],
    "HbA1c": ["glycated hemoglobin", "glycosylated hemoglobin", "hba1c", "hb a1c"],
    # Liver, kidney, electrolytes and minerals (added Pro 2.2)
    "ALT (SGPT)": ["alt (sgpt)", "sgpt", "alanine aminotransferase", "alt"],
    "AST (SGOT)": ["ast (sgot)", "sgot", "aspartate aminotransferase", "ast"],
    "Total Bilirubin": ["total bilirubin", "bilirubin total", "bilirubin (total)"],
    "Albumin": ["serum albumin", "albumin"],
    "Total Protein": ["total protein", "serum protein", "protein total"],
    "ALP": ["alkaline phosphatase", "alk phos", "alp"],
    "Sodium": ["serum sodium", "sodium"],
    "Potassium": ["serum potassium", "potassium"],
    "Calcium": ["serum calcium", "total calcium", "calcium"],
    "Uric Acid": ["serum uric acid", "uric acid"],
    # CBC differential (both % and absolute 10^3/uL — dual-range tests) and
    # red-cell indices (added Pro 4). "anc"/"alc" are the printed shorthand
    # for the absolute neutrophil / lymphocyte counts.
    "Neutrophils": ["absolute neutrophil count", "neutrophil count", "neutrophils", "neutrophil", "anc"],
    "Lymphocytes": ["absolute lymphocyte count", "lymphocyte count", "lymphocytes", "lymphocyte", "alc"],
    "Monocytes": ["absolute monocyte count", "monocyte count", "monocytes", "monocyte"],
    "Eosinophils": ["absolute eosinophil count", "eosinophil count", "eosinophils", "eosinophil"],
    "Basophils": ["absolute basophil count", "basophil count", "basophils", "basophil"],
    "MCV": ["mean corpuscular volume", "mcv"],
    "MCHC": ["mean corpuscular hemoglobin concentration", "mchc"],
    "MCH": ["mean corpuscular hemoglobin", "mch"],
    "RDW": ["red cell distribution width", "rdw-cv", "rdw"],
    "Hematocrit": ["hematocrit", "haematocrit", "packed cell volume", "pcv"],
    # Thyroid (added Pro 4). Free T3/T4 come BEFORE Total T3/T4 so a
    # "Free T3" row is never claimed by the bare "t3" alias of Total T3.
    "Free T3": ["free triiodothyronine", "free t3", "ft3"],
    "Free T4": ["free thyroxine", "free t4", "ft4"],
    "Total T3": ["total t3", "triiodothyronine", "t3"],
    "Total T4": ["total t4", "thyroxine", "t4"],
    # Cardiac / inflammation (added Pro 4). hs-CRP comes before CRP so an
    # "hs-CRP" row is never claimed by the bare "crp" alias.
    "Troponin I": ["cardiac troponin i", "troponin i", "troponin-i", "ctni"],
    "CK-MB": ["creatine kinase mb", "creatine kinase-mb", "ck-mb", "ckmb"],
    "BNP": ["b-type natriuretic peptide", "brain natriuretic peptide", "bnp"],
    "hs-CRP": ["high sensitivity c-reactive protein", "high-sensitivity c-reactive protein",
               "high sensitivity crp", "high-sensitivity crp", "hs-crp"],
    "CRP": ["c-reactive protein", "crp"],
    "ESR": ["erythrocyte sedimentation rate", "esr", "westergren"],
    # Iron / vitamins (added Pro 4). B12 and Vitamin D already exist.
    "Ferritin": ["serum ferritin", "ferritin"],
    "TIBC": ["total iron binding capacity", "iron binding capacity", "tibc"],
    "Serum Iron": ["serum iron", "iron, serum", "iron (serum)", "iron"],
    "Folate": ["serum folate", "folate", "folic acid", "vitamin b9"],
    # Electrolytes / minerals (added Pro 4). Na, K and Ca already exist.
    "Chloride": ["serum chloride", "chloride"],
    "Bicarbonate": ["serum bicarbonate", "bicarbonate", "hco3", "total co2"],
    "Phosphorus": ["inorganic phosphate", "serum phosphorus", "phosphorus", "phosphate"],
    "Magnesium": ["serum magnesium", "magnesium"],
    # Liver (added Pro 4). ALT, AST, Total Bilirubin, Albumin, Total
    # Protein and ALP already exist.
    "Direct Bilirubin": ["direct bilirubin", "bilirubin direct", "conjugated bilirubin"],
    "GGT": ["gamma glutamyl transferase", "gamma-glutamyl transferase",
            "gamma glutamyl transpeptidase", "gamma-gt", "ggt"],
    "LDH": ["lactate dehydrogenase", "lactic dehydrogenase", "ldh"],
    # Kidney / other (added Pro 4).
    "BUN": ["blood urea nitrogen", "urea nitrogen", "bun"],
    "VLDL": ["vldl cholesterol", "vldl"],
    "PSA": ["prostate specific antigen", "prostate-specific antigen", "total psa", "psa"],
    # Numeric urine tests (added Pro 4).
    "Urine pH": ["urine ph", "urinary ph", "ph (urine)", "ph, urine"],
    "Urine Specific Gravity": ["urine specific gravity", "specific gravity", "urine sg"],
}

# Qualitative (non-numeric) urine findings. These are NOT laboratory
# values — they are words like Absent / +1 / Trace — so they are never
# put into the numeric results table or compared as numbers. Each entry
# carries its own normal set, because "Trace" is normal for protein and
# urobilinogen but counts as Present for glucose. Reference values are
# the standard dipstick normals (MedlinePlus urinalysis; Apollo / Lupin
# dipstick reference ranges): glucose, ketones, protein, blood,
# leukocytes, bilirubin and nitrites are normally absent/negative;
# urobilinogen is normally reported as Normal (0.2–1.0 mg/dL).
QUALITATIVE = {
    "Urine Glucose": {
        "aliases": ["urine glucose", "urine sugar", "glycosuria"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Absent",
    },
    "Urine Ketone Bodies": {
        "aliases": ["urine ketone", "ketone bodies", "urine ketones", "ketonuria"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Absent",
    },
    "Urine Protein": {
        "aliases": ["urine protein", "protein in urine", "proteinuria", "urine albumin", "albumin in urine"],
        "normal": {"absent", "nil", "negative", "not detected", "trace"},
        "reference": "Absent",
    },
    "Urine Blood": {
        "aliases": ["urine blood", "blood in urine", "occult blood", "hematuria"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Absent",
    },
    "Urine Leukocytes": {
        "aliases": ["urine leukocytes", "leukocytes in urine", "leukocyte esterase", "pus cells", "urine pus cells"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Absent",
    },
    "Urine Nitrites": {
        "aliases": ["urine nitrites", "nitrites", "nitrite"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Negative",
    },
    "Urine Bilirubin": {
        "aliases": ["urine bilirubin", "bilirubin in urine"],
        "normal": {"absent", "nil", "negative", "not detected"},
        "reference": "Negative",
    },
    "Urobilinogen": {
        "aliases": ["urobilinogen", "urine urobilinogen"],
        "normal": {"absent", "nil", "negative", "not detected", "normal", "trace"},
        "reference": "Normal",
    },
}

# First word-like result token after a qualitative test name. "not detected"
# must come before "detected"; "normal" and the 1+/2+/3+/4+ grades are
# needed because dipsticks report urobilinogen as "Normal" and grades as
# "1+", "2+" (or "+1", "+2").
_VALUE_TOKEN_RE = re.compile(
    r"(?i)(not\s+detected|absent|negative|nil|trace|present|positive|normal|detected|\+[1234]|[1234]\+|\+\+\+|\+\+|\+)"
)

# Lines containing these phrases are NOT this test (e.g. "Direct bilirubin"
# is a different test from Total Bilirubin; "Ionized calcium" differs from
# total Calcium; an Albumin/Creatinine ratio is not serum Albumin).
EXCLUDE = {
    "Total Bilirubin": ["direct bilirubin"],
    "Albumin": ["ratio", "urine albumin", "albumin in urine"],
    "Calcium": ["ionized"],
    "Hemoglobin": ["mean corpuscular", "glycated", "glycosylated"],
    "Urea": ["nitrogen"],
    "Creatinine": ["ratio"],
    "MCH": ["concentration"],
    "Total T3": ["free", "uptake"],
    "Total T4": ["free", "uptake"],
    "Total Cholesterol": ["ldl", "hdl", "vldl"],  # Pro 6: the bare
    # "cholesterol" alias must not claim an "LDL Cholesterol" /
    # "HDL Cholesterol" / "VLDL" row when that row comes first.
    "CRP": ["hs-crp", "high sensitivity", "high-sensitivity"],
    "BNP": ["nt-probnp"],
    "Serum Iron": ["binding capacity", "tibc", "saturation"],
    "RDW": ["rdw-sd"],
    "PSA": ["free psa"],
}

UNIT_RE = re.compile(
    r"(?i)(g\s*/\s*dl|g/l|mg\s*/\s*dl|mg/l|mmol\s*/\s*l|meq\s*/\s*l|"
    # ESR is reported per hour; iron and T4 per decilitre in micrograms
    # / nanograms. "ug/dL" and "µg/dL" are the same unit (see _norm_unit).
    r"mm\s*/\s*(?:1st\s+)?hr|"
    r"(?:u|µ|μ)g\s*/\s*dl|ng\s*/\s*dl|"
    # 10^3 / 10^6 / 10^9 per uL: Tesseract often reads the caret as "*"
    # ("10*3/uL") or drops it ("103/uL"), so ^, *, x or nothing are accepted.
    r"10\s*[\^\*x]?\s*[369]\s*/\s*(?:u|µ|μ)l|"
    r"10\s*[\^\*x]?\s*[369]\s*/\s*mm3|"
    r"ng\s*/\s*ml|pg\s*/\s*ml|u\s*/\s*l|iu\s*/\s*l|u?iu\s*/\s*ml|"
    r"(?:lakh|lac|crore|million|thousand)s?\s*/\s*(?:u|µ|μ)l|"
    r"lakh?s?\s*/\s*cumm|"
    r"cells\s*/\s*(?:u|µ|μ)l|cells\s*/\s*cumm|cells\s*/\s*mm3|"
    r"/\s*(?:u|µ|μ)l|(?:u|µ|μ)l|/cumm|%|fl|pg)"
)
# Numbers with Indian or Western comma grouping: 1,45,000 / 7,200 / 14.2.
# Commas are stripped by _to_float; a trailing comma ("12,") is dropped too.
NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?")
# Ranges with commas: 4,000-11,000 / 1,50,000-4,50,000. The (?<![\d,])
# lookbehind stops the "000-11" inside "4,000-11,000" from matching.
RANGE_RE = re.compile(r"(?<![\d,])(\d[\d,]*(?:\.\d+)?)\s*[-–—]\s*(\d[\d,]*(?:\.\d+)?)(?!\d)")


def _to_float(token):
    """Parse a number token, handling Indian grouping and decimal commas.

    Some Indian labs print a decimal comma ("Vitamin D 25,5 ng/mL"). Rule:
    - exactly ONE comma followed by 1–2 digits at the end ("5,6", "1,25",
      "0,04") -> DECIMAL comma: replace it with ".".
    - a single comma followed by exactly 3 digits ("12,500") -> thousands
      grouping: strip the comma.
    - multiple commas ("1,45,000") -> grouping: strip all commas.
    A token that already contains a dot ("12,500.5") is a dotted decimal
    whose commas are grouping, so they are stripped.
    """
    token = token.strip().strip(",")
    if "." in token:
        return float(token.replace(",", ""))
    if "," in token:
        parts = token.split(",")
        if len(parts) == 2 and len(parts[1]) == 3:
            return float(parts[0] + parts[1])
        if len(parts) == 2:
            return float(parts[0] + "." + parts[1])
        return float(token.replace(",", ""))
    return float(token)


def _parse_range(segment):
    """Return (low, high, raw_text) for the first 'a-b' range, or None."""
    match = RANGE_RE.search(segment)
    if not match:
        return None
    try:
        return _to_float(match.group(1)), _to_float(match.group(2)), match.group(0)
    except ValueError:
        return None


def _normalise(text):
    text = text.replace("\r", "\n").replace("\t", " ")
    text = text.replace("−", "-").replace("–", "-").replace("—", "-")
    # Preserve line breaks; collapse only horizontal whitespace.
    return [re.sub(r"[ ]+", " ", line).strip(" |") for line in text.splitlines() if line.strip()]


def _alias_regex(alias):
    parts = [re.escape(p) for p in alias.split()]
    return re.compile(r"(?i)(?<![A-Za-z0-9])" + r"\s+".join(parts) + r"(?![A-Za-z0-9])")


def _candidate_segment(lines, index, alias_match_end):
    # Include the rest of the current row plus a small following window for wrapped tables.
    current = lines[index]
    segment = current[alias_match_end:] + " "
    for extra in lines[index + 1:index + 4]:
        # Stop when the next line clearly begins another recognized test
        # (numeric or qualitative) — otherwise the next test's word or
        # number could be mistaken for this row's value.
        if any(_alias_regex(a).search(extra) for aliases in ALIASES.values() for a in aliases):
            break
        if any(_alias_regex(a).search(extra) for entry in QUALITATIVE.values() for a in entry["aliases"]):
            break
        segment += extra + " "
    return segment.strip()


def _strip_duration_parens(segment):
    """Remove parenthetical qualifiers that only carry a duration, e.g.
    "(2 hrs)" or "(2 Hours After Meal)" — the number inside is a time,
    not a result. A parenthetical that also contains a unit (e.g.
    "(PPBS, 2 ... 198 ... mg/dL ... hrs)") is left alone; the qualifier
    number inside it is handled by _in_paren_qualifier instead."""
    def _drop(match):
        inner = match.group(1)
        if re.search(r"(?i)\b(hrs?|hours?|mins?|minutes?)\b", inner) \
                and not UNIT_RE.search(inner):
            return " "
        return match.group(0)
    return re.sub(r"\(([^()]*)\)", _drop, segment)


def _in_paren_qualifier(segment, pos):
    """True when the number at ``pos`` is the first number inside a
    parenthetical qualifier, e.g. the 2 in "(PPBS, 2 hrs)" or in
    "(2 Hours After Meal)". Such a number describes the test, not the
    result, so it must never be picked as the value. A number that has
    another number before it inside the same parentheses (the 198 in
    "(PPBS, 2 ... 198 ...") is NOT a qualifier and is kept."""
    open_idx = segment.rfind("(", 0, pos)
    if open_idx == -1:
        return False
    between = segment[open_idx + 1:pos]
    if ")" in between:
        return False
    # Only letters, spaces, commas and hyphens between "(" and the number:
    # "(PPBS, 2", "(2", "(Fasting, 8" — a qualifier, not a value.
    return re.fullmatch(r"[A-Za-z ,\-]*", between) is not None


def _is_heading_match(line, match_end):
    """A numbered section heading such as
    "1. Postprandial Blood Glucose (2 Hours After Meal)" names a test but
    carries no result on its own line. It is a heading only when nothing
    but a parenthetical follows the name on that line — a real numbered
    result row ("1. Hemoglobin 13.5 g/dL") still parses normally."""
    if not re.match(r"\s*\d+\.\s", line):
        return False
    rest = re.sub(r"\([^)]*\)", "", line[match_end:])
    return not re.search(r"\d", rest)


def _parse_value(segment):
    # Ignore common row numbering / specimen IDs by only accepting a numeric token
    # near the analyte name and rejecting a leading interval as the result.
    # Duration-only parentheticals ("(2 hrs)") are removed first so their
    # number cannot be mistaken for the result.
    segment = _strip_duration_parens(segment)
    nums = list(NUMBER_RE.finditer(segment))
    if not nums:
        return None
    value_match = None
    for m in nums:
        # A range is two numbers joined by a hyphen; skip both endpoints as result candidates.
        if (m.end() < len(segment) and re.match(r"\s*[-–—]\s*\d", segment[m.end():])):
            continue
        if (m.start() > 0 and re.search(r"\d\s*[-–—]\s*$", segment[:m.start()])):
            continue
        # A signed token whose minus is the range hyphen itself ("12.0-15.5"
        # matches "-15.5" as one token): it is the range end, not a value.
        # A genuinely negative value ("-2.5" after a space) is kept.
        if m.group(0).startswith("-") and m.start() > 0 and segment[m.start() - 1].isdigit():
            continue
        # The 2 in "(PPBS, 2 hrs)" or "(2 Hours After Meal)" is a duration, not a value.
        if _in_paren_qualifier(segment, m.start()):
            continue
        # A number directly followed by a duration word ("2 hrs", "30 min").
        if re.match(r"\s*(hrs?|hours?|mins?|minutes?)\b", segment[m.end():], re.IGNORECASE):
            continue
        # A list number ("2. Postprandial ...") — a section number, not a value.
        if re.match(r"\.\s+[A-Z]", segment[m.end():]):
            continue
        value_match = m
        break
    if value_match is None:
        return None
    try:
        value = _to_float(value_match.group(0))
    except ValueError:
        return None
    tail = segment[value_match.end():]
    unit_match = UNIT_RE.search(tail) or UNIT_RE.search(segment)
    unit = re.sub(r"\s+", "", unit_match.group(0)) if unit_match else ""
    parsed_range = _parse_range(segment)
    if parsed_range:
        ref_low, ref_high, ref_range = parsed_range
    else:
        ref_low = ref_high = None
        ref_range = ""
    return {"value": value, "unit": unit,
            "ref_low": ref_low, "ref_high": ref_high, "ref_range": ref_range}


def _is_bare_raw_unit(unit_norm: str) -> bool:
    """True for a unit that carries no scale of its own — a bare
    "/uL" / "/µL", "cells/uL", "cells/cumm", "/cumm", "mm3", "ul",
    or no unit at all. The lakh/crore/million/thousand and 10^N
    branches are checked before this one, so by the time it is
    reached the unit has no scale information in it."""
    if not unit_norm:
        return True
    return unit_norm in ("/ul", "ul", "cells/ul", "cells/cumm",
                         "/cumm", "mm3", "cells/mm3")


def _normalize_counts(name, parsed):
    """Convert cell counts to the analyser's canonical scale.

    WBC and Platelet are assessed in 10^3/uL; RBC in 10^6/uL. Indian labs
    write these as raw counts (7,200 cells/uL), lakh (2.5 lakh/uL) or
    millions, so the value AND the reference range are scaled by the same
    factor and the unit is normalised. Returns a new dict; the original
    value/unit are kept as reported_value / reported_unit for transparency.
    """
    value, unit = parsed["value"], parsed["unit"]
    ref_low, ref_high, ref_range = parsed["ref_low"], parsed["ref_high"], parsed["ref_range"]
    # The five differential counts share the WBC/Platelet scale (10^3/uL);
    # a "%" differential is left untouched (no scaling branch matches "%").
    if name not in ("WBC Count", "Platelet Count", "RBC Count",
                    "Neutrophils", "Lymphocytes", "Monocytes", "Eosinophils", "Basophils"):
        return {"value": value, "unit": unit, "reference_range": ref_range,
                "reported_value": value, "reported_unit": unit}
    unit_norm = re.sub(r"\s+", "", unit).lower().replace("µ", "u").replace("μ", "u")
    is_rbc = name == "RBC Count"
    # Target scale: 10^3/uL for WBC/Platelet, 10^6/uL for RBC.
    target_unit = "10^6/uL" if is_rbc else "10^3/uL"
    factor = None
    if "lakh" in unit_norm or "lac" in unit_norm:
        factor = 0.1 if is_rbc else 100.0        # 1 lakh = 100 x 10^3 = 0.1 x 10^6
    elif "crore" in unit_norm:
        factor = 10.0 if is_rbc else 10000.0     # 1 crore = 10,000 x 10^3
    elif "million" in unit_norm:
        factor = 1.0 if is_rbc else 1000.0
    elif "thousand" in unit_norm:
        factor = 0.001 if is_rbc else 1.0
    elif re.search(r"10[\^\*x]?[36]", unit_norm):
        factor = None                            # already in 10^3 or 10^6 scale
        # Normalise OCR caret variants ("10*3", "103") to the canonical unit.
        unit = "10^3/uL" if re.search(r"10[\^\*x]?3", unit_norm) else "10^6/uL"
    elif _is_bare_raw_unit(unit_norm):
        # FIXED 2026-12-06 (Pro 6, Bug 1): a BARE / raw unit — "/uL",
        # "/µL", "cells/uL", "cells/cumm", "/cumm", "mm3", "ul", or no
        # unit at all — i.e. no 10^N and no lakh/crore/million/thousand
        # in the unit. The value is divided by 1000 (WBC/Platelet and
        # the differentials) or 1,000,000 (RBC) ONLY when the magnitude
        # proves it is a raw count: value >= 1000 (or >= 1,000,000 for
        # RBC). A small value is already in thousands and stays as-is:
        # "Platelet Count 2,45,000 /µL" -> 245 Normal, while
        # "Platelet 380 /uL" stays 380 Normal. (Pro 4 divided NOTHING
        # with a bare "/uL", because OCR often drops the "10^3" of
        # "10^3/uL" — "Platelet 380 10*3/uL" misread as "/uL" with
        # value 380 — and dividing that gave a false 0.38. That case
        # still works: 380 < 1000, so it is left alone.)
        # TIEBREAK: if the PRINTED reference range's low end is itself
        # a raw count (>= 1000, or >= 1,000,000 for RBC), the value is
        # a raw count even when its magnitude is ambiguous — divide the
        # value AND the printed range by the same factor. The printed
        # range is used ONLY for this scale tiebreak; flagging still
        # uses the built-in defaults (see modules/analyzer.py).
        threshold = 1_000_000 if is_rbc else 1000
        divisor = 1e6 if is_rbc else 1000.0
        if value >= threshold or (ref_low is not None and ref_low >= threshold):
            factor = 1.0 / divisor
    if factor is None:
        return {"value": value, "unit": unit, "reference_range": ref_range,
                "reported_value": value, "reported_unit": unit}
    new_value = value * factor
    if ref_low is not None and ref_high is not None:
        new_low, new_high = ref_low * factor, ref_high * factor
        new_range = f"{new_low:g}–{new_high:g}"
    else:
        new_range = ref_range
    return {"value": new_value, "unit": target_unit, "reference_range": new_range,
            "reported_value": value, "reported_unit": unit}


def extract_parameters(text: str):
    lines = _normalise(text)
    found = {}
    for idx, line in enumerate(lines):
        for canonical, aliases in ALIASES.items():
            if canonical in found:
                continue
            if any(phrase in line.lower() for phrase in EXCLUDE.get(canonical, [])):
                continue
            for alias in sorted(aliases, key=len, reverse=True):
                match = _alias_regex(alias).search(line)
                if not match:
                    continue
                # Numbered section headings ("1. Postprandial Blood Glucose
                # (2 Hours After Meal)") name a test but carry no result.
                if _is_heading_match(line, match.end()):
                    continue
                segment = _candidate_segment(lines, idx, match.end())
                parsed = _parse_value(segment)
                # If no number follows on the same line, search the next two
                # lines — but stop at a line that begins another test, so a
                # neighbouring row's value is never claimed (e.g. a wrapped
                # row followed by "Urine Albumin Negative").
                if parsed is None:
                    following_parts = []
                    for extra in lines[idx+1:idx+3]:
                        if any(_alias_regex(a).search(extra) for aliases in ALIASES.values() for a in aliases):
                            break
                        if any(_alias_regex(a).search(extra) for entry in QUALITATIVE.values() for a in entry["aliases"]):
                            break
                        following_parts.append(extra)
                    if following_parts:
                        parsed = _parse_value(" ".join(following_parts))
                if parsed is None:
                    continue
                norm = _normalize_counts(canonical, parsed)
                found[canonical] = {
                    "parameter": canonical,
                    "value": norm["value"],
                    "unit": norm["unit"],
                    "reported_line": " | ".join(lines[idx:idx+3])[:300],
                    "reported_reference_range": norm["reference_range"],
                    "reported_value": norm["reported_value"],
                    "reported_unit": norm["reported_unit"],
                }
                break
    return list(found.values())


def qualitative_reference(parameter: str) -> str:
    """The real reference for a qualitative (word) finding, from the
    QUALITATIVE table — "Absent", "Negative" or "Normal". Use this
    wherever a finding's reference is rendered, instead of a generic
    fallback: a missing reference must never render as blank or as
    "Use laboratory range" for a qualitative finding."""
    entry = QUALITATIVE.get(parameter)
    return entry["reference"] if entry else ""


def extract_qualitative_findings(text: str):
    """Word-like (non-numeric) urine findings, e.g. Urine Glucose +1 and
    Urine Protein Trace. Returns dicts with parameter, value_text,
    reference and status ("Normal" when the value text is in that test's
    normal set — Absent/Nil/Negative/Not detected, plus Trace for protein
    and Normal/Trace for urobilinogen — otherwise "Present"). Only the
    tests in QUALITATIVE are recognised. A line whose name matches but
    carries no result token (a section heading, or a notes sentence such
    as "absent urine ketones") is skipped, not guessed."""
    lines = _normalise(text)
    found = {}
    for line in lines:
        for canonical, entry in QUALITATIVE.items():
            if canonical in found:
                continue
            for alias in sorted(entry["aliases"], key=len, reverse=True):
                match = _alias_regex(alias).search(line)
                if not match:
                    continue
                token = _VALUE_TOKEN_RE.search(line[match.end():])
                if not token:
                    break
                raw = token.group(0).strip()
                value_text = "Not detected" if raw.lower().startswith("not") else raw
                # The word "Normal" itself always means normal, whatever the
                # test; "Trace" is normal only for protein and urobilinogen.
                status = ("Normal" if value_text.lower() in entry["normal"]
                          or value_text.lower() == "normal"
                          else "Present")
                found[canonical] = {
                    "parameter": canonical,
                    "value_text": value_text,
                    "reference": entry["reference"],
                    "status": status,
                }
                break
    return list(found.values())
