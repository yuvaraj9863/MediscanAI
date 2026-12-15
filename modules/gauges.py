"""Interactive parameter gauges for Aurora Pro 5 (3D Body page).

One Plotly go.Indicator gauge per numeric parameter in the latest
report: the value, the built-in reference range as the gauge, green /
amber / red by status. Numeric parameters only — qualitative (word)
findings stay in their table and never get a gauge.

The range comes from the same built-in defaults the analyser uses
(modules.analyzer RANGES / DUAL_RANGES), so a gauge can never disagree
with the status flag. Dual-range tests (CBC differential, Magnesium)
are judged against the range of the form actually printed.
"""
from __future__ import annotations

import plotly.graph_objects as go

from modules.analyzer import DUAL_RANGES, RANGES, _norm_unit

_STATUS_COLOR = {
    "High": "#ff4d6d",
    "Low": "#ff4d6d",
    "Slightly High": "#f59e0b",
    "Slightly Low": "#f59e0b",
    "Normal": "#2ee6a6",
    "Check unit": "#9b8cff",
    "Not assessed": "#8ba6c1",
}


def gauge_range_for(result: dict):
    """(low, high) for one analysed result, or None when the parameter
    has no built-in range (then no gauge is drawn)."""
    name = result.get("parameter", "")
    unit = result.get("unit", "")
    if name in RANGES:
        low, high, _unit = RANGES[name]
        return low, high
    if name in DUAL_RANGES:
        forms = {_norm_unit(u): (lo, hi) for u, (lo, hi) in DUAL_RANGES[name].items()}
        return forms.get(_norm_unit(unit))
    return None


def position_in_range(result: dict):
    """Position of one analysed value inside its own built-in
    reference range, as a percentage: 0 = the low end, 100 = the high
    end. Clamped to [-50, 150] for display, so an extreme value never
    stretches the chart. Returns None when the parameter has no
    built-in range (then it cannot be positioned). This is what the
    Visual Analytics page plots (Pro 6, Bug 2): every parameter on
    the same 0–100 normal band, instead of raw values from different
    units (mg/dL, %, 10^3/uL) on one axis."""
    rng = gauge_range_for(result)
    if rng is None:
        return None
    low, high = rng
    if high == low:
        return None
    try:
        value = float(result.get("value", 0))
    except (TypeError, ValueError):
        return None
    pos = (value - low) / (high - low) * 100.0
    return max(-50.0, min(150.0, pos))


def gauge_figure(result: dict):
    """A Plotly gauge figure for one result, or None when there is no
    built-in range for it. Never raises for odd values: a zero or
    negative value still draws (axis max is forced above the value)."""
    rng = gauge_range_for(result)
    if rng is None:
        return None
    low, high = rng
    try:
        value = float(result.get("value", 0))
    except (TypeError, ValueError):
        return None
    status = result.get("status", "")
    color = _STATUS_COLOR.get(status, "#8ba6c1")
    unit = result.get("unit", "")
    axis_max = max(high * 1.2, value * 1.1, 0.1)
    if axis_max <= 0:
        axis_max = 1.0
    steps = []
    if low > 0:
        steps.append({"range": [0, low], "color": "rgba(255,77,109,.22)"})
    if high > low:
        steps.append({"range": [low, high], "color": "rgba(46,230,166,.22)"})
    steps.append({"range": [high, axis_max], "color": "rgba(255,77,109,.22)"})
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        title={"text": result.get("parameter", ""), "font": {"size": 13, "color": "#eaf4ff"}},
        number={"suffix": (" " + unit) if unit else "", "font": {"size": 20, "color": "#f5fbff"}},
        gauge={
            "axis": {"range": [0, axis_max], "tickcolor": "#9bb5cf"},
            "bar": {"color": color},
            "steps": steps,
            "threshold": {"line": {"color": "#eaf4ff", "width": 2},
                          "thickness": 0.75, "value": high},
        },
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", font_color="#eaf4ff",
        height=230, margin=dict(t=45, b=10, l=15, r=15),
    )
    return fig


def organ_parameters(results: list) -> dict:
    """Map each 3D organ to the related parameters from the latest
    report (each entry: parameter, value, unit, status, reference).

    Only real links are listed: lungs and brain have no lab test in this
    app that measures them directly, so they map to an empty list and
    the viewer says so instead of inventing a link.
    """
    by_name = {r["parameter"]: r for r in results or []}

    def pick(names):
        out = []
        for name in names:
            r = by_name.get(name)
            if r is None:
                continue
            out.append({
                "parameter": name,
                "value": f"{r['value']:g}" if isinstance(r["value"], (int, float)) else str(r["value"]),
                "unit": r.get("unit", ""),
                "status": r.get("status", ""),
                "reference": r.get("reference_range", ""),
            })
        return out

    return {
        "brain": pick([]),
        "thyroid": pick(["Free T3", "Free T4", "Total T3", "Total T4", "TSH"]),
        "heart": pick(["Total Cholesterol", "LDL Cholesterol", "HDL Cholesterol",
                       "Troponin I", "CK-MB", "BNP", "CRP", "hs-CRP"]),
        "lungs": pick([]),
        "liver": pick(["ALT (SGPT)", "AST (SGOT)", "Total Bilirubin", "Direct Bilirubin",
                       "Albumin", "Total Protein", "ALP", "GGT", "LDH"]),
        "stomach": pick([]),
        "pancreas": pick(["Fasting Blood Glucose", "Random Blood Glucose",
                          "Postprandial Blood Sugar", "HbA1c"]),
        "kidneys": pick(["Creatinine", "Urea", "Uric Acid", "BUN"]),
        "bones": pick(["Calcium", "Vitamin D", "Phosphorus", "Magnesium"]),
        "blood": pick(["Hemoglobin", "WBC Count", "RBC Count", "Platelet Count",
                       "Neutrophils", "Lymphocytes", "Monocytes", "Eosinophils",
                       "Basophils", "MCV", "MCH", "MCHC", "RDW", "Hematocrit"]),
    }
