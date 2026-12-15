"""Local SQLite storage: report history, patient profile, reminders.

FIXED vs Aurora Pro 1 (2026-12-05):
- The old path was always ``<app folder>/database/medical_history.db``.
  From a read-only folder that crashed every save. Now, when the app
  folder is not writable, history moves to the per-user data folder
  (``%APPDATA%\\MediScanAI`` on Windows, ``~/.local/share/MediScanAI``
  elsewhere), which is always writable.

NEW in Aurora Pro 2 (2026-12-05):
- ``get_history_details()`` returns full saved results (needed by report
  comparison, trends and the AI health summary).
- ``patient_profile`` table: one profile row (name, age, sex, blood group,
  conditions, allergies, doctor).
- ``reminders`` table: medicine / appointment reminders with a date, time
  and note. The app cannot push phone notifications by itself, so each
  reminder can be downloaded as an .ics calendar file and imported into
  Google Calendar / Outlook, which does remind you.

NEW in Aurora Pro 5 (2026-12-06):
- ``users`` table: local accounts (name, email UNIQUE, PBKDF2-hashed
  password + per-user salt — see modules/auth.py). No cloud, no email.
- Per-user data isolation: ``analyses``, ``reminders`` and
  ``patient_profile`` all gain a nullable ``user_id`` column.
  * Logged in -> every query filters by that user_id (a new user starts
    empty; a user never sees another user's rows).
  * Not logged in ("Demo mode", the default) -> no filter at all, so
    behaviour is exactly as before and every existing row stays visible.
  * ``patient_profile`` used to be a single row with CHECK (id = 1), so
    it is recreated on migration (old row kept as the demo profile with
    user_id NULL).
"""
import sqlite3
import json
import os
from pathlib import Path

from datetime import datetime, timezone


def _user_db_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "MediScanAI" / "medical_history.db"


def _db_path() -> Path:
    local = Path(__file__).resolve().parent.parent / "database" / "medical_history.db"
    try:
        local.parent.mkdir(parents=True, exist_ok=True)
        probe = local.parent / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return local
    except OSError:
        return _user_db_path()


DB_PATH = _db_path()

PROFILE_FIELDS = ("name", "age", "sex", "blood_group", "conditions", "allergies", "doctor")


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            label TEXT NOT NULL,
            results_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        # Safe migration: older databases gain the new columns on first run.
        cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
        if "qualitative_json" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN qualitative_json TEXT NOT NULL DEFAULT '[]'")
        if "user_id" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN user_id INTEGER")
        _migrate_profile_table(conn)
        conn.execute("""CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            remind_date TEXT NOT NULL,
            remind_time TEXT NOT NULL DEFAULT '09:00',
            note TEXT DEFAULT '',
            done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        # Safe migration: old reminders default to Once / At the time.
        rcols = {r[1] for r in conn.execute("PRAGMA table_info(reminders)")}
        if "repeat" not in rcols:
            conn.execute("ALTER TABLE reminders ADD COLUMN repeat TEXT NOT NULL DEFAULT 'once'")
        if "alarm_minutes" not in rcols:
            conn.execute("ALTER TABLE reminders ADD COLUMN alarm_minutes INTEGER NOT NULL DEFAULT 0")
        if "user_id" not in rcols:
            conn.execute("ALTER TABLE reminders ADD COLUMN user_id INTEGER")


def _migrate_profile_table(conn):
    """patient_profile: one row per user (user_id NULL = demo mode).

    Fresh databases get the new schema directly. An old database has the
    Pro 2 schema (id PRIMARY KEY CHECK (id = 1), no user_id column) — it
    is recreated and the single old row is kept as the demo profile.
    """
    cols = {r[1] for r in conn.execute("PRAGMA table_info(patient_profile)")}
    if not cols:
        conn.execute("""CREATE TABLE patient_profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE,
            name TEXT DEFAULT '',
            age TEXT DEFAULT '',
            sex TEXT DEFAULT '',
            blood_group TEXT DEFAULT '',
            conditions TEXT DEFAULT '',
            allergies TEXT DEFAULT '',
            doctor TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        return
    if "user_id" in cols:
        return
    conn.execute("ALTER TABLE patient_profile RENAME TO patient_profile_old")
    conn.execute("""CREATE TABLE patient_profile (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        name TEXT DEFAULT '',
        age TEXT DEFAULT '',
        sex TEXT DEFAULT '',
        blood_group TEXT DEFAULT '',
        conditions TEXT DEFAULT '',
        allergies TEXT DEFAULT '',
        doctor TEXT DEFAULT '',
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")
    # Defensive: a very old profile table may not have updated_at (Pro 4
    # does, but an older one might not) — then stamp the copied row now
    # instead of crashing the whole migration.
    old_cols = {r[1] for r in conn.execute("PRAGMA table_info(patient_profile_old)")}
    updated_sel = "updated_at" if "updated_at" in old_cols else "CURRENT_TIMESTAMP"
    conn.execute(
        "INSERT INTO patient_profile (user_id, name, age, sex, blood_group, "
        "conditions, allergies, doctor, updated_at) "
        f"SELECT NULL, name, age, sex, blood_group, conditions, allergies, "
        f"doctor, {updated_sel} FROM patient_profile_old")
    conn.execute("DROP TABLE patient_profile_old")


def _user_filter(user_id, column="user_id"):
    """WHERE fragment + params for per-user isolation.

    user_id None = demo mode: no filter (all rows visible, as before).
    A real user id filters to that user's rows only.
    """
    if user_id is None:
        return "", ()
    return f" WHERE {column} = ?", (user_id,)


def save_analysis(label, results, qualitative=None, user_id=None):
    """Save a report; qualitative urine findings ride along in their own
    column so the numeric results list (used by comparison and trends)
    never sees text values."""
    with sqlite3.connect(DB_PATH) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
        if "qualitative_json" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN qualitative_json TEXT NOT NULL DEFAULT '[]'")
        if "user_id" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN user_id INTEGER")
        conn.execute("INSERT INTO analyses(label, results_json, qualitative_json, user_id) VALUES (?, ?, ?, ?)",
                     (label, json.dumps(results), json.dumps(qualitative or []), user_id))


def get_history(user_id=None):
    """Summaries of saved analyses (newest first), counting numeric
    parameters AND qualitative (word) findings together."""
    with sqlite3.connect(DB_PATH) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(analyses)")}
        where, params = _user_filter(user_id)
        if "qualitative_json" in cols:
            rows = conn.execute(
                "SELECT id, label, created_at, results_json, qualitative_json "
                f"FROM analyses{where} ORDER BY id DESC", params
            ).fetchall()
            return [{"id": r[0], "label": r[1], "created_at": r[2],
                     "parameters_detected": len(json.loads(r[3])) + len(json.loads(r[4] or "[]"))}
                    for r in rows]
        rows = conn.execute(
            f"SELECT id, label, created_at, results_json FROM analyses{where} ORDER BY id DESC",
            params,
        ).fetchall()
    return [{"id": r[0], "label": r[1], "created_at": r[2],
             "parameters_detected": len(json.loads(r[3]))} for r in rows]


def get_history_details(user_id=None):
    """Full saved results, oldest first, for comparison / trends / summary."""
    with sqlite3.connect(DB_PATH) as conn:
        where, params = _user_filter(user_id)
        rows = conn.execute(
            "SELECT id, label, created_at, results_json, qualitative_json "
            f"FROM analyses{where} ORDER BY id ASC", params
        ).fetchall()
    out = []
    for r in rows:
        try:
            qualitative = json.loads(r[4] or "[]")
        except (ValueError, TypeError):
            qualitative = []
        out.append({"id": r[0], "label": r[1], "created_at": r[2],
                    "results": json.loads(r[3]), "qualitative": qualitative})
    return out


def delete_analysis(analysis_id: int, user_id=None) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        if user_id is None:
            conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
        else:
            conn.execute("DELETE FROM analyses WHERE id = ? AND user_id = ?",
                         (analysis_id, user_id))


# ---------------- Patient profile ----------------

def get_profile(user_id=None):
    with sqlite3.connect(DB_PATH) as conn:
        if user_id is None:
            row = conn.execute(
                "SELECT name, age, sex, blood_group, conditions, allergies, doctor "
                "FROM patient_profile WHERE user_id IS NULL"
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT name, age, sex, blood_group, conditions, allergies, doctor "
                "FROM patient_profile WHERE user_id = ?", (user_id,)
            ).fetchone()
    if not row:
        return {f: "" for f in PROFILE_FIELDS}
    return dict(zip(PROFILE_FIELDS, [v or "" for v in row]))


def save_profile(profile: dict, user_id=None) -> None:
    values = [str(profile.get(f, "") or "") for f in PROFILE_FIELDS]
    with sqlite3.connect(DB_PATH) as conn:
        if user_id is None:
            cur = conn.execute(
                "UPDATE patient_profile SET name=?, age=?, sex=?, blood_group=?, "
                "conditions=?, allergies=?, doctor=?, updated_at=CURRENT_TIMESTAMP "
                "WHERE user_id IS NULL", values)
            if cur.rowcount == 0:
                conn.execute(
                    "INSERT INTO patient_profile(user_id, name, age, sex, blood_group, "
                    "conditions, allergies, doctor, updated_at) "
                    "VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)", values)
        else:
            cur = conn.execute(
                "UPDATE patient_profile SET name=?, age=?, sex=?, blood_group=?, "
                "conditions=?, allergies=?, doctor=?, updated_at=CURRENT_TIMESTAMP "
                "WHERE user_id = ?", values + [user_id])
            if cur.rowcount == 0:
                conn.execute(
                    "INSERT INTO patient_profile(user_id, name, age, sex, blood_group, "
                    "conditions, allergies, doctor, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                    [user_id] + values)


# ---------------- Reminders ----------------

def to_24h(hour12: int, minute: int, ampm: str) -> str:
    """12-hour clock -> 'HH:MM' (24h) for storage. 12 AM -> 00:xx,
    12 PM -> 12:xx, 1 PM -> 13:xx."""
    hour12 = int(hour12)
    minute = int(minute)
    if ampm.strip().upper() == "AM":
        hour24 = 0 if hour12 == 12 else hour12
    else:
        hour24 = 12 if hour12 == 12 else hour12 + 12
    return f"{hour24:02d}:{minute:02d}"


def to_12h(time24: str) -> str:
    """'HH:MM' (24h) -> 'h:MM AM/PM' for display. 00:30 -> '12:30 AM',
    12:00 -> '12:00 PM', 13:05 -> '1:05 PM'."""
    hour, minute = (int(p) for p in time24.split(":"))
    if hour == 0:
        return f"12:{minute:02d} AM"
    if hour < 12:
        return f"{hour}:{minute:02d} AM"
    if hour == 12:
        return f"12:{minute:02d} PM"
    return f"{hour - 12}:{minute:02d} PM"


def add_reminder(kind, title, remind_date, remind_time="09:00", note="",
                 repeat="once", alarm_minutes=0, user_id=None):
    try:
        alarm = int(alarm_minutes or 0)
    except (TypeError, ValueError):
        alarm = 0
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO reminders(kind, title, remind_date, remind_time, note, repeat, alarm_minutes, user_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, title, remind_date, remind_time, note,
             repeat if repeat in ("once", "daily", "weekly") else "once",
             alarm if alarm in (0, 15, 30, 60) else 0, user_id),
        )
        return cur.lastrowid


def get_reminders(include_done=False, user_id=None):
    with sqlite3.connect(DB_PATH) as conn:
        where, params = _user_filter(user_id)
        if not include_done:
            where += " AND done = 0" if where else " WHERE done = 0"
        rows = conn.execute(
            "SELECT id, kind, title, remind_date, remind_time, note, done, repeat, alarm_minutes "
            f"FROM reminders{where} ORDER BY remind_date ASC, remind_time ASC", params
        ).fetchall()
    return [{"id": r[0], "kind": r[1], "title": r[2], "remind_date": r[3],
             "remind_time": r[4], "note": r[5], "done": bool(r[6]),
             "repeat": r[7] or "once", "alarm_minutes": r[8] or 0} for r in rows]


def set_reminder_done(reminder_id: int, done: bool = True, user_id=None) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        if user_id is None:
            conn.execute("UPDATE reminders SET done = ? WHERE id = ?", (1 if done else 0, reminder_id))
        else:
            conn.execute("UPDATE reminders SET done = ? WHERE id = ? AND user_id = ?",
                         (1 if done else 0, reminder_id, user_id))


def delete_reminder(reminder_id: int, user_id=None) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        if user_id is None:
            conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        else:
            conn.execute("DELETE FROM reminders WHERE id = ? AND user_id = ?",
                         (reminder_id, user_id))


def reminders_due_on(date_str: str, user_id=None):
    """Reminders due on a given YYYY-MM-DD date (for the dashboard banner)."""
    return [r for r in get_reminders(user_id=user_id) if r["remind_date"] == date_str]


def reminders_due_now(date_str: str, time_str: str, user_id=None):
    """Reminders due RIGHT NOW: their date has arrived and their time
    (HH:MM, 24h) is at or before ``time_str``, and they are not done.
    Daily repeats recur every day from their start date; weekly repeats
    recur on the same weekday. A reminder due later today is NOT due now.
    Times compare as strings because both are zero-padded 'HH:MM'."""
    today = datetime.strptime(date_str, "%Y-%m-%d").date()
    out = []
    for r in get_reminders(user_id=user_id):
        rdate = datetime.strptime(r["remind_date"], "%Y-%m-%d").date()
        if rdate > today:
            continue
        repeat = r.get("repeat", "once")
        if repeat == "daily":
            pass
        elif repeat == "weekly":
            if rdate.weekday() != today.weekday():
                continue
        elif rdate != today:
            continue
        if r["remind_time"] <= time_str:
            out.append(r)
    return out


def reminder_to_ics(reminder: dict) -> str:
    """One reminder as an .ics calendar event (import into Google/Outlook).

    Repeats become an RRULE (DAILY, or WEEKLY on the reminder's weekday)
    and the chosen alert becomes a VALARM, so an imported calendar
    actually alerts — the .ics is not just a one-off event. The stored
    time stays 24h 'HH:MM' (the .ics format requires it); the 12-hour
    AM/PM form is shown in the app itself.
    """
    from datetime import timedelta
    start = datetime.strptime(
        f"{reminder['remind_date']} {reminder['remind_time']}", "%Y-%m-%d %H:%M")
    end = start + timedelta(minutes=30)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    repeat = reminder.get("repeat", "once")
    alarm = int(reminder.get("alarm_minutes", 0) or 0)
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MediScan AI//Reminder//EN",
        "BEGIN:VEVENT",
        f"UID:mediscan-{reminder['id']}@mediscan-ai",
        f"DTSTAMP:{stamp}",
        f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
        f"SUMMARY:{'Medicine' if reminder['kind'] == 'Medicine' else 'Appointment'}: {reminder['title']}",
        f"DESCRIPTION:{reminder.get('note', '')} (from MediScan AI)",
    ]
    if repeat == "daily":
        lines.append("RRULE:FREQ=DAILY")
    elif repeat == "weekly":
        weekday = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"][start.weekday()]
        lines.append(f"RRULE:FREQ=WEEKLY;BYDAY={weekday}")
    lines += [
        "BEGIN:VALARM", f"TRIGGER:-PT{alarm}M", "ACTION:DISPLAY",
        f"DESCRIPTION:{reminder['title']}", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
