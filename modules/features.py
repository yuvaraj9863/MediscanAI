"""Feature logic for Aurora Pro 2: report comparison, AI health summary,
doctor consultation preparation.

All functions are pure (they take data in, return data out) so they can be
unit-tested without Streamlit.
"""
from __future__ import annotations

from datetime import datetime

from modules.analyzer import DUAL_RANGES, FLAGGED_STATUSES, RANGES, _norm_unit
from modules.i18n import status_word, t
from modules.report_parser import qualitative_reference


def _fmt(value):
    """Format a result value for display: numbers with %g (198, not
    198.000000), word findings (Absent / +1) as-is."""
    if isinstance(value, (int, float)):
        return f"{value:g}"
    return str(value)


def _distance_from_range(value: float, low: float, high: float) -> float:
    """0 when inside the range, otherwise how far outside it is."""
    if value < low:
        return low - value
    if value > high:
        return value - high
    return 0.0


def _trend_for(parameter: str, old_value: float, old_status: str,
               new_value: float, new_status: str,
               old_unit: str = "", new_unit: str = "") -> str:
    """Improved / Worsened / Unchanged / —, from status + movement.

    - A status moving to Normal is an improvement; moving away from Normal
      is a worsening.
    - Normal -> Normal is Unchanged: a small drift inside the normal range
      is not a worsening, even if the value moved away from the range
      midpoint (an earlier version wrongly called that "Worsened").
    - Same non-Normal status (High -> High): moving closer to the range
      counts as improved, moving further away as worsened.
    - "Check unit" rows cannot be compared reliably, so they get "—".
    - Dual-range tests (CBC differential, magnesium) are compared against
      the range of the unit they were reported in, when both reports used
      the same form.
    """
    if old_status == "Check unit" or new_status == "Check unit":
        return "—"
    if old_status != "Normal" and new_status == "Normal":
        return "Improved"
    if old_status == "Normal" and new_status != "Normal":
        return "Worsened"
    if old_status == "Normal" and new_status == "Normal":
        return "Unchanged"
    if parameter in RANGES:
        low, high, _unit = RANGES[parameter]
        old_dist = _distance_from_range(old_value, low, high)
        new_dist = _distance_from_range(new_value, low, high)
        if new_dist < old_dist - 1e-9:
            return "Improved"
        if new_dist > old_dist + 1e-9:
            return "Worsened"
    elif parameter in DUAL_RANGES:
        old_u, new_u = _norm_unit(old_unit), _norm_unit(new_unit)
        forms = {_norm_unit(u): (lo, hi) for u, (lo, hi) in DUAL_RANGES[parameter].items()}
        if old_u == new_u and old_u in forms:
            low, high = forms[old_u]
            old_dist = _distance_from_range(old_value, low, high)
            new_dist = _distance_from_range(new_value, low, high)
            if new_dist < old_dist - 1e-9:
                return "Improved"
            if new_dist > old_dist + 1e-9:
                return "Worsened"
    if new_value == old_value:
        return "Unchanged"
    return "Unchanged"


def _qualitative_trend(old: dict, new: dict) -> str:
    """Trend for a word finding (never a numeric delta). The trend is by
    status, so a finding clearing to any normal form counts as Improved
    (e.g. urine protein +1 -> Trace, nitrites Positive -> Negative):
    - same value text -> "Unchanged"
    - Present -> Normal (any normal form) -> "Improved"
    - Normal -> Present -> "Worsened"
    - any other change (e.g. +1 -> +2, Absent -> Trace) -> "Changed"."""
    if old["value_text"] == new["value_text"]:
        return "Unchanged"
    if old["status"] == "Present" and new["status"] == "Normal":
        return "Improved"
    if old["status"] == "Normal" and new["status"] == "Present":
        return "Worsened"
    return "Changed"


def compare_reports(older: dict, newer: dict) -> dict:
    """Compare two saved reports (get_history_details() entries).

    Returns rows for parameters present in both reports, plus lists of
    parameters only in one report, and counts. Deltas are None when the
    parameter is missing from either report. Qualitative (word) findings
    are compared in a separate qual_rows table: no numeric delta is ever
    computed for them.
    """
    old_map = {r["parameter"]: r for r in older.get("results", [])}
    new_map = {r["parameter"]: r for r in newer.get("results", [])}
    rows = []
    for name in sorted(set(old_map) & set(new_map)):
        o, n = old_map[name], new_map[name]
        delta = n["value"] - o["value"]
        pct = (delta / o["value"] * 100) if o["value"] else None
        rows.append({
            "parameter": name,
            "old_value": o["value"], "old_unit": o.get("unit", ""), "old_status": o["status"],
            "new_value": n["value"], "new_unit": n.get("unit", ""), "new_status": n["status"],
            "delta": delta, "pct_change": pct,
            "trend": _trend_for(name, o["value"], o["status"], n["value"], n["status"],
                                o.get("unit", ""), n.get("unit", "")),
        })
    only_old = sorted(set(old_map) - set(new_map))
    only_new = sorted(set(new_map) - set(old_map))
    old_q = {q["parameter"]: q for q in older.get("qualitative", [])}
    new_q = {q["parameter"]: q for q in newer.get("qualitative", [])}
    qual_rows = []
    for name in sorted(set(old_q) & set(new_q)):
        o, n = old_q[name], new_q[name]
        qual_rows.append({
            "parameter": name,
            "old_value_text": o["value_text"], "old_status": o["status"],
            "new_value_text": n["value_text"], "new_status": n["status"],
            # The reference is shown in the compare table too (Pro 6):
            # a finding's reference is never left blank. Fall back to
            # the QUALITATIVE table when an old saved row lacks it.
            "reference": o.get("reference") or n.get("reference")
                         or qualitative_reference(name),
            "trend": _qualitative_trend(o, n),
        })
    return {
        "older": older, "newer": newer, "rows": rows,
        "only_in_older": only_old, "only_in_newer": only_new,
        "qual_rows": qual_rows,
        "qual_only_in_older": sorted(set(old_q) - set(new_q)),
        "qual_only_in_newer": sorted(set(new_q) - set(old_q)),
        "improved": sum(r["trend"] == "Improved" for r in rows)
                     + sum(r["trend"] == "Improved" for r in qual_rows),
        "worsened": sum(r["trend"] == "Worsened" for r in rows)
                    + sum(r["trend"] == "Worsened" for r in qual_rows),
        "unchanged": sum(r["trend"] == "Unchanged" for r in rows)
                     + sum(r["trend"] == "Unchanged" for r in qual_rows),
    }


def build_health_summary(profile: dict, history_details: list, lang: str = "en") -> dict:
    """AI-style health summary across ALL saved reports.

    This is a descriptive summary of extracted values only: counts, the
    latest value of every parameter, first-vs-latest movement, and the
    parameters currently flagged. It is not a diagnosis and it never
    recommends treatment.

    ``lang`` is 'en', 'ta', 'hi' or 'te': the summary sentences are
    translated (parameter names, numbers and dates stay as they are —
    parameter names stay English, as on lab reports). The English
    templates are identical to the Pro 4 wording. The doctor-sharing
    questions are deliberately NOT translated here — they are for a
    doctor visit, so they stay English (see consultation_prep).
    """
    if not history_details:
        return {"reports": 0, "parameters": {}, "flagged": [], "lines": [],
                "first_date": "", "last_date": "", "total_parameters": 0}
    first_date = history_details[0]["created_at"]
    last_date = history_details[-1]["created_at"]
    per_param: dict[str, dict] = {}
    for report in history_details:
        for r in report["results"]:
            name = r["parameter"]
            entry = per_param.setdefault(name, {"values": [], "first": None, "latest": None})
            entry["values"].append((report["created_at"], r["value"], r.get("unit", ""), r["status"]))
            entry["latest"] = (report["created_at"], r["value"], r.get("unit", ""), r["status"])
            if entry["first"] is None:
                entry["first"] = (report["created_at"], r["value"], r.get("unit", ""), r["status"])
        # Qualitative (word) findings count as parameters too: a Present
        # finding is flagged, and a change in the word result is reported.
        for q in report.get("qualitative", []):
            name = q["parameter"]
            entry = per_param.setdefault(name, {"values": [], "first": None, "latest": None, "qual": True})
            # 5th element: the finding's reference ("Absent" / "Negative"
            # / "Normal"), so summary lines and the flagged list can
            # always show it (Pro 6). Old saved rows may lack it — the
            # QUALITATIVE table is the fallback (see below).
            ref = q.get("reference") or qualitative_reference(name)
            entry["values"].append((report["created_at"], q["value_text"], "", q["status"], ref))
            entry["latest"] = (report["created_at"], q["value_text"], "", q["status"], ref)
            if entry["first"] is None:
                entry["first"] = (report["created_at"], q["value_text"], "", q["status"], ref)
    flagged = []
    lines = []
    name = (profile.get("name") or "Patient").strip()
    lines.append(t("summary_cover", lang).format(
        name=name, n=len(history_details), d1=first_date[:10], d2=last_date[:10]))
    for pname, entry in sorted(per_param.items()):
        latest = entry["latest"]
        first = entry["first"]
        if entry.get("qual"):
            # Pro 6: the reference is part of the line, so it is never
            # "still not known": "Urine Glucose: +1 (Present; normally
            # Absent)". The reference comes from the saved row, or from
            # the QUALITATIVE table when an old row lacks it.
            ref = (latest[4] if len(latest) > 4 else "") or qualitative_reference(pname)
            if latest[3] == "Present":
                flagged.append({"parameter": pname, "value": latest[1],
                                "unit": "", "status": "Present",
                                "reference": ref,
                                "date": latest[0][:10]})
            if len(entry["values"]) >= 2 and first[1] != latest[1]:
                lines.append(t("summary_qual_changed", lang).format(
                    param=pname, v1=first[1], d1=first[0][:10],
                    v2=latest[1], d2=latest[0][:10],
                    status=status_word(latest[3], lang), reference=ref))
            else:
                lines.append(t("summary_qual_latest", lang).format(
                    param=pname, value=latest[1],
                    status=status_word(latest[3], lang), reference=ref))
            continue
        if latest[3] in FLAGGED_STATUSES:
            flagged.append({"parameter": pname, "value": latest[1],
                            "unit": latest[2], "status": latest[3],
                            "date": latest[0][:10]})
        if len(entry["values"]) >= 2 and first[1] != latest[1]:
            direction = t("rose" if latest[1] > first[1] else "fell", lang)
            lines.append(t("summary_moved", lang).format(
                param=pname, direction=direction,
                v1=f"{first[1]:g}", unit=latest[2], d1=first[0][:10],
                v2=f"{latest[1]:g}", d2=latest[0][:10],
                status=status_word(latest[3], lang)))
        else:
            lines.append(t("summary_latest", lang).format(
                param=pname, value=f"{latest[1]:g}", unit=latest[2],
                date=latest[0][:10], status=status_word(latest[3], lang)))
    if flagged:
        # Qualitative flagged items carry their reference, so the
        # flagged list reads "Urine Protein +1 (Present; normally
        # Absent)" instead of leaving the reference unknown (Pro 6).
        def _flag_text(f):
            if f.get("reference"):
                return (f"{f['parameter']} {_fmt(f['value'])} "
                        f"({status_word(f['status'], lang)}; normally {f['reference']})")
            return f"{f['parameter']} ({status_word(f['status'], lang)})"
        lines.append(t("summary_flagged", lang).format(
            n=len(flagged), items=", ".join(_flag_text(f) for f in flagged)))
    else:
        lines.append(t("summary_no_flagged", lang))
    lines.append(t("summary_disclaimer", lang))
    return {"reports": len(history_details), "parameters": per_param,
            "flagged": flagged, "lines": lines,
            "first_date": first_date, "last_date": last_date,
            "total_parameters": len(per_param)}


def consultation_prep(results: list, label: str = "Latest report", qualitative: list | None = None) -> dict:
    """Doctor-visit preparation: summary + questions from one report.

    ``qualitative`` is the report's word findings (e.g. Urine Glucose +1);
    a Present finding is flagged and listed in the summary, just like a
    Low/High numeric value.
    """
    qualitative = qualitative or []
    flagged = [r for r in results if r.get("status") in FLAGGED_STATUSES]
    flagged += [q for q in qualitative if q.get("status") == "Present"]
    questions = [
        "Which results are most important in the context of my symptoms and medical history?",
        "Do any results need to be repeated or confirmed, and when?",
        "Are there lifestyle, medicine, or other factors that could affect these results?",
        "Do I need any follow-up tests or a specialist review?",
        "What symptoms should prompt me to seek urgent medical attention?",
    ]
    if flagged:
        questions.insert(0, "Could you explain these flagged values and whether they need follow-up: " +
                         ", ".join(r.get("parameter", "") for r in flagged) + "?")
    summary = [f"Report: {label}", f"Recognized parameters: {len(results)}",
               f"Other findings: {len(qualitative)}",
               f"Values flagged for review: {len(flagged)}"]
    for r in results:
        summary.append(f"- {r.get('parameter')}: {_fmt(r.get('value'))} {r.get('unit', '')} | "
                       f"{r.get('status', 'Not assessed')} | Reference range (MediScan default): {r.get('reference_range', 'not provided')}")
    for q in qualitative:
        # Pro 6: the real reference, never a blank or a generic
        # fallback — an old saved row may lack "reference", so the
        # QUALITATIVE table supplies it ("Absent" / "Negative" /
        # "Normal" per finding).
        ref = q.get("reference") or qualitative_reference(q.get("parameter", ""))
        summary.append(f"- {q.get('parameter')}: {q.get('value_text')} | "
                       f"{q.get('status', '')} (normally {ref}) | Reference (MediScan default): {ref}")
    return {"summary": "\n".join(summary), "questions": questions, "flagged": flagged}
