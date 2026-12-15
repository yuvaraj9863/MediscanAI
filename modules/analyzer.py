# MediScan AI built-in reference ranges (Aurora Pro 4).
#
# BEHAVIOUR (changed 2026-12-05 at the user's request): the app compares
# every uploaded value against THESE built-in standard adult reference
# ranges, and shows these ranges in the results. The reference range
# printed on the user's own lab report is IGNORED completely — the analysis
# uses only the uploaded values plus these defaults. The parser still
# extracts the printed range, but analyze_parameters() never uses it.
#
# SOURCES (researched from the internet, 5 Dec 2026):
# - MedlinePlus (U.S. National Library of Medicine), Complete Blood Count:
#   WBC 4,500-11,000/uL; Hemoglobin male 13-18, female 12-16 g/dL;
#   RBC male 4.6-6.2, female 4.2-5.4 million/uL; Platelets 150,000-400,000/uL.
# - Medscape "Lab Values, Normal Adult" / StatPearls "Adult Lab Normals":
#   Sodium 135-145 (136-145) mEq/L; Potassium 3.5-5.0 mEq/L;
#   Total calcium 9-10.5 mg/dL; Albumin 3.5-5.5 g/dL; Total protein
#   6.4-8.3 g/dL; ALT 4-36 U/L; AST 0-35 U/L; ALP 30-120 U/L;
#   Total bilirubin 0.3-1.0 mg/dL; Uric acid male 4-8.5, female 2.7-7.3 mg/dL.
# - Apollo 24|7 / Lupin Diagnostics (Indian lab references):
#   Fasting glucose 70-99 mg/dL; HbA1c <5.7%; Total cholesterol <200 mg/dL;
#   LDL <100 mg/dL; HDL >40 (men) / >50 (women) mg/dL; Triglycerides
#   <150 mg/dL; Creatinine 0.6-1.3 mg/dL; Urea 17-43 mg/dL;
#   ALT (SGPT) 7-56 U/L; AST (SGOT) 10-40 U/L; ALP 44-147 U/L;
#   Bilirubin total 0.1-1.2 mg/dL; Albumin 3.5-5.0 g/dL; Sodium 135-145;
#   Potassium 3.5-5.0; Calcium 8.5-10.5 mg/dL; Uric acid 3.4-7.0 mg/dL.
# - medicoinfo.org "Normal Values of Clinical Biochemistry Parameters":
#   Serum urea 15-45 mg/dL; BUN 7-20 mg/dL; HbA1c 4.0-5.6%.
#
# SOURCES (added Pro 4, researched from the internet, 6 Dec 2026 — full
# table with alternatives is in REFERENCE_RANGES.md):
#
# SEVERITY (added Pro 6, 6 Dec 2026): a value outside its range is
# "Slightly High" / "Slightly Low" when it is within 20% of the range
# edge, and "High" / "Low" when it is more than 20% out (see
# severity_status()). The 20% rule and examples are in
# REFERENCE_RANGES.md. Slightly High/Low count as flagged, exactly
# like High/Low (FLAGGED_STATUSES).
# - MedlinePlus: CBC differential % (neutrophils 40-60, lymphocytes 20-40,
#   monocytes 2-8, eosinophils 1-4, basophils 0.5-1); MCV 80-100 fL;
#   MCH 27-33 pg; MCHC 32-36 g/dL; RDW 11.5-14.5%; Hematocrit male 40-54,
#   female 36-48%; Free T4 0.8-1.8 ng/dL; urinalysis normals (specific
#   gravity 1.005-1.030, pH 4.5-8.0, protein/glucose/ketones/blood/
#   bilirubin/nitrites negative, urobilinogen 0.2-1.0 mg/dL).
# - Medscape / StatPearls: Free T3 2.3-4.2 pg/mL; Total T3 80-200 ng/dL;
#   Total T4 5.0-12.0 ug/dL; Troponin I 0-0.04 ng/mL; CK-MB 0-5 ng/mL;
#   BNP 0-100 pg/mL; CRP 0-10 mg/L; hs-CRP 0-3.0 mg/L; ESR male <15,
#   female <20 mm/hr; Ferritin male 12-300, female 10-150 ng/mL; Serum
#   iron male 65-175, female 50-170 ug/dL; TIBC 250-450 ug/dL; Folate
#   2.7-17.0 ng/mL; Chloride 96-106 mEq/L; Bicarbonate 22-26 mEq/L;
#   Phosphorus 2.5-4.5 mg/dL; Magnesium 1.7-2.2 mg/dL; Direct bilirubin
#   0.0-0.3 mg/dL; GGT male 8-61, female 5-36 U/L; LDH 140-280 U/L;
#   BUN 7-20 mg/dL; VLDL 5-40 mg/dL; PSA 0-4.0 ng/mL; RDW 11.5-15%.
# - Apollo 24|7 / Lupin Diagnostics (Indian lab references): Chloride
#   98-106 mEq/L; Magnesium 1.7-2.2 mg/dL (1.3-2.1 mEq/L); GGT 9-48 U/L;
#   LDH 122-222 U/L; VLDL 5-30 mg/dL; PSA 0-2.5 ng/mL; Free T3 2.0-4.4
#   pg/mL; hs-CRP <1.0 mg/L; BUN 7-20 mg/dL.
#
# Where sources differ slightly, the value used is the one most commonly
# quoted by Indian labs (Apollo/Lupin) for the Indian reports this app
# reads. Where male/female ranges differ, a single combined adult range
# covering both is used (e.g. Hemoglobin 12-17.5, Creatinine 0.6-1.3,
# Uric acid 3.0-7.0), because the app analyses values without sex.
# These are standard adult ranges for education only — they do not replace
# a laboratory's own range or a clinician's judgement.
import re

RANGES = {
    # Blood count
    "Hemoglobin": (12.0, 17.5, "g/dL"),
    "WBC Count": (4.5, 11.0, "10^3/uL"),
    "RBC Count": (4.2, 6.2, "10^6/uL"),
    "Platelet Count": (150, 450, "10^3/uL"),
    # Blood sugar
    "Fasting Blood Glucose": (70, 99, "mg/dL"),
    "Random Blood Glucose": (70, 140, "mg/dL"),
    # Postprandial (2-hour after meal): under 140 is normal, 140-199 is the
    # prediabetes range (impaired glucose tolerance), 200+ is the diabetes
    # range — the bands from the interpretation table printed on postprandial
    # reports (e.g. the 5 Dec 2026 Sunrise Diagnostics demo report).
    "Postprandial Blood Sugar": (0, 139, "mg/dL"),
    "HbA1c": (4.0, 5.6, "%"),
    # Lipids
    "Total Cholesterol": (0, 200, "mg/dL"),
    "HDL Cholesterol": (40, 999, "mg/dL"),
    "LDL Cholesterol": (0, 100, "mg/dL"),
    "Triglycerides": (0, 150, "mg/dL"),
    # Kidney
    "Creatinine": (0.6, 1.3, "mg/dL"),
    "Urea": (15, 45, "mg/dL"),
    "Uric Acid": (3.0, 7.0, "mg/dL"),
    # Liver
    "ALT (SGPT)": (7, 56, "U/L"),
    "AST (SGOT)": (10, 40, "U/L"),
    "Total Bilirubin": (0.1, 1.2, "mg/dL"),
    "Albumin": (3.5, 5.0, "g/dL"),
    "Total Protein": (6.4, 8.3, "g/dL"),
    "ALP": (44, 147, "U/L"),
    # Electrolytes and minerals
    "Sodium": (135, 145, "mEq/L"),
    "Potassium": (3.5, 5.0, "mEq/L"),
    "Calcium": (8.5, 10.5, "mg/dL"),
    # Vitamins and hormones
    "Vitamin D": (20, 100, "ng/mL"),
    "Vitamin B12": (200, 900, "pg/mL"),
    "TSH": (0.4, 4.0, "uIU/mL"),
    # CBC differential and red-cell indices (added Pro 4; see DUAL_RANGES
    # for the five differentials, which have two forms)
    "MCV": (80.0, 100.0, "fL"),
    "MCH": (27.0, 33.0, "pg"),
    "MCHC": (32.0, 36.0, "g/dL"),
    "RDW": (11.5, 14.5, "%"),
    "Hematocrit": (36.0, 54.0, "%"),
    # Thyroid (added Pro 4; TSH already exists)
    "Free T3": (2.3, 4.2, "pg/mL"),
    "Free T4": (0.8, 1.8, "ng/dL"),
    "Total T3": (80.0, 200.0, "ng/dL"),
    "Total T4": (5.0, 12.0, "ug/dL"),
    # Cardiac / inflammation (added Pro 4)
    "Troponin I": (0.0, 0.04, "ng/mL"),
    "CK-MB": (0.0, 5.0, "ng/mL"),
    "BNP": (0.0, 100.0, "pg/mL"),
    "CRP": (0.0, 10.0, "mg/L"),
    "hs-CRP": (0.0, 3.0, "mg/L"),
    "ESR": (0.0, 20.0, "mm/hr"),
    # Iron / vitamins (added Pro 4; B12 and Vitamin D already exist)
    "Ferritin": (10.0, 300.0, "ng/mL"),
    "Serum Iron": (50.0, 175.0, "ug/dL"),
    "TIBC": (250.0, 450.0, "ug/dL"),
    "Folate": (2.7, 17.0, "ng/mL"),
    # Electrolytes / minerals (added Pro 4; Na, K and Ca already exist)
    "Chloride": (98.0, 106.0, "mEq/L"),
    "Bicarbonate": (22.0, 26.0, "mEq/L"),
    "Phosphorus": (2.5, 4.5, "mg/dL"),
    # Liver (added Pro 4; ALT, AST, Total Bilirubin, Albumin, Total
    # Protein and ALP already exist)
    "Direct Bilirubin": (0.0, 0.3, "mg/dL"),
    "GGT": (5.0, 61.0, "U/L"),
    "LDH": (140.0, 280.0, "U/L"),
    # Kidney / other (added Pro 4)
    "BUN": (7.0, 20.0, "mg/dL"),
    "VLDL": (5.0, 40.0, "mg/dL"),
    "PSA": (0.0, 4.0, "ng/mL"),
    # Numeric urine tests (added Pro 4)
    "Urine pH": (4.5, 8.0, ""),
    "Urine Specific Gravity": (1.005, 1.030, ""),
}

# Tests that are reported in TWO legitimate forms, each with its own
# range (added Pro 4). The CBC differential is printed either as a
# percentage of the total white-cell count or as an absolute count in
# 10^3/uL; magnesium is printed either as mg/dL or as mEq/L. A result is
# analysed against the range of the form it was actually reported in —
# never "Check unit" for a valid form.
DUAL_RANGES = {
    "Neutrophils": {"%": (40.0, 60.0), "10^3/uL": (1.5, 8.0)},
    "Lymphocytes": {"%": (20.0, 40.0), "10^3/uL": (1.0, 4.0)},
    "Monocytes": {"%": (2.0, 8.0), "10^3/uL": (0.2, 0.8)},
    "Eosinophils": {"%": (1.0, 4.0), "10^3/uL": (0.0, 0.5)},
    "Basophils": {"%": (0.5, 1.0), "10^3/uL": (0.0, 0.2)},
    "Magnesium": {"mg/dL": (1.7, 2.2), "mEq/L": (1.3, 2.1)},
}


def _norm_unit(unit: str) -> str:
    """Canonical unit for dual-range lookup: lowercased, spaces removed,
    micro signs unified to "u", and caret variants of 10^3 / 10^6 unified
    ("10*3/uL", "103/uL" and "10^3/uL" all become "10^3/uL")."""
    u = unit.lower().replace(" ", "").replace("µ", "u").replace("μ", "u")
    return re.sub(r"^10[\^\*x]?([369])", r"10^\1", u)


def severity_status(value: float, low: float, high: float) -> str:
    """Normal / Slightly High / High / Slightly Low / Low (Pro 6).

    Above the range by <= 20% of the high end -> "Slightly High";
    above by > 20% -> "High". Below the range by <= 20% of the low
    end -> "Slightly Low"; below by > 20% -> "Low". Exactly at the
    20% boundary counts as Slightly (<= 20%). Guard: low == 0 means
    no low-side deviation is possible (a value cannot go below 0
    and still be a real lab value), and high == 0 means any value
    above 0 is High. Examples: FBG 104 vs 70–99 (5% over) ->
    Slightly High; LDL 138 vs 0–100 (38% over) -> High; Vitamin D
    15 vs 20–100 (25% below) -> Low."""
    if low <= value <= high:
        return "Normal"
    if value > high:
        if high == 0:
            return "High"
        # The 1e-9 epsilon keeps a value that is exactly 20% out
        # (e.g. Hemoglobin 9.6 vs a low of 12) on the Slightly side
        # despite binary floating-point noise.
        return "Slightly High" if (value - high) / high <= 0.20 + 1e-9 else "High"
    # value < low
    if low == 0:
        return "Low"
    return "Slightly Low" if (low - value) / low <= 0.20 + 1e-9 else "Low"


# Every status that counts as "flagged for review" (dashboard, health
# summary, doctor pack): High/Low AND the Slightly bands — a value
# outside its range is flagged even when it is only slightly outside.
FLAGGED_STATUSES = ("Low", "Slightly Low", "High", "Slightly High", "Check unit")


def _units_match(detected: str, expected: str) -> bool:
    """True when the detected unit agrees with the expected unit.

    mmol/L and mEq/L are the same number for sodium and potassium
    (monovalent ions), so they are treated as equivalent. The micro
    signs µ and μ are the same as "u" ("µg/dL" == "ug/dL").
    """
    detected = detected.lower().replace(" ", "").replace("µ", "u").replace("μ", "u")
    expected = expected.lower().replace(" ", "").replace("µ", "u").replace("μ", "u")
    detected = detected.replace("mmol/l", "meq/l")
    expected = expected.replace("mmol/l", "meq/l")
    return not detected or detected in expected or expected in detected


def analyze_parameters(parameters):
    """Flag each uploaded value against the built-in default ranges only.

    The reference range printed on the report (item["reported_reference_range"])
    is deliberately ignored. The displayed reference_range is always the
    built-in default, so the user sees exactly what the value was judged by.
    """
    results = []
    for item in parameters:
        name, value = item["parameter"], item["value"]
        if name in DUAL_RANGES:
            # A dual-range test is analysed against the range of the form
            # it was actually reported in (%, 10^3/uL, mg/dL or mEq/L).
            # Keys are compared in normalised form ("mg/dl" == "mg/dL",
            # "10^3/ul" == "10^3/uL"); the display keeps the original key.
            forms = {_norm_unit(u): (lo, hi, u) for u, (lo, hi) in DUAL_RANGES[name].items()}
            unit_norm = _norm_unit(item.get("unit", ""))
            if unit_norm in forms:
                low, high, display_unit = forms[unit_norm]
                status = severity_status(value, low, high)
                default_range = f"{low:g}–{high:g} {display_unit}".strip()
            else:
                status = "Check unit"
                default_range = " / ".join(
                    f"{lo:g}–{hi:g} {u}" for u, (lo, hi) in DUAL_RANGES[name].items())
        elif name not in RANGES:
            status, default_range = "Not assessed", "Use laboratory range"
        else:
            low, high, expected_unit = RANGES[name]
            status = severity_status(value, low, high)
            default_range = f"{low:g}–{high:g} {expected_unit}".strip()
            if not _units_match(item.get("unit", ""), expected_unit):
                status = "Check unit"
        # Postprandial bands (from the interpretation table on the report
        # itself): 140-199 prediabetes, 200+ diabetes. Shown as a note
        # under the results table; the flag above is still High either way.
        note = ""
        if name == "Postprandial Blood Sugar":
            if value >= 200:
                note = ("200 mg/dL or higher is the diabetes range (as per the "
                        "report's own interpretation table). Discuss this with "
                        "your clinician promptly.")
            elif value >= 140:
                note = ("140–199 mg/dL is the prediabetes range (impaired glucose "
                        "tolerance, as per the report's own interpretation table). "
                        "Discuss this with your clinician.")
        # hs-CRP cardiovascular risk bands (American Heart Association):
        # under 1.0 mg/L low risk, 1.0–3.0 average risk, over 3.0 high risk.
        if name == "hs-CRP" and value >= 1.0:
            band = "average risk" if value <= 3.0 else "high risk"
            note = (f"hs-CRP {value:g} mg/L falls in the {band} band for "
                    "cardiovascular risk (under 1.0 low, 1.0–3.0 average, "
                    "over 3.0 high). Discuss this with your clinician.")
        results.append({
            "parameter": name, "value": value, "unit": item.get("unit", ""),
            "reference_range": default_range, "status": status,
            "reported_line": item.get("reported_line", ""), "note": note,
        })
    return results
