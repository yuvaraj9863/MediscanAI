"""Dr. MediX: the friendly cartoon doctor component (Aurora Pro 7).

The doctor is SVG only (see assets/doctor.html) — white coat,
stethoscope, glasses, smiling face — sitting at a desk with a laptop.
No external images, fonts or URLs. CSS animations: hands typing on
the laptop, blinking, gentle nodding, mouth moving when speaking.

States, passed in at render time:
  "idle"     — slow bob + blink, bubble "Ask me about your report!"
  "working"  — fast typing, bubble "Working on it…"
  "speaking" — mouth animates, bubble shows the latest MediX reply
               (truncated to ~200 characters).

``compact=True`` renders the small version for the homepage hero.
"""
from __future__ import annotations

import html as _html
from pathlib import Path

_BUBBLES = {
    "idle": "Ask me about your report!",
    "working": "Working on it…",
    "speaking": "",
}

_MAX_BUBBLE = 200


def render_doctor_html(state: str = "idle", bubble: str | None = None,
                       compact: bool = False) -> str:
    """Render the doctor fragment for one of the three states."""
    state = state if state in ("idle", "working", "speaking") else "idle"
    if bubble is None:
        bubble = _BUBBLES[state]
    if state == "speaking":
        bubble = (bubble or "")[:_MAX_BUBBLE]
    path = Path(__file__).resolve().parent.parent / "assets" / "doctor.html"
    fragment = path.read_text(encoding="utf-8")
    cls = f"dr-medix state-{state}" + (" compact" if compact else "")
    return (fragment.replace("__STATE_CLASS__", cls)
                    .replace("__BUBBLE__", _html.escape(bubble)))
