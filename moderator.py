"""Core rules for moderating a group where members may post one offer per day
inside a fixed time window.

This module knows nothing about Telegram. It receives (user id, text, time) and
returns a Decision. A bot layer only has to delete the message, warn or restrict
the user, based on that Decision.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
import hashlib
import re
import sqlite3

# Persian and Arabic-Indic digits -> normal digits; Arabic letters -> Persian letters
_CHARS = str.maketrans({
    **{c: str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")},
    **{c: str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")},
    "ي": "ی",
    "ك": "ک",
})
_FIELD_LINE = re.compile(r"^\s*([^:：\n]{1,40}?)\s*[:：]\s*(.*?)\s*$")


@dataclass(frozen=True)
class Config:
    offer_start: time = time(13, 0)
    offer_end: time = time(14, 0)  # end is exclusive
    timezone: str = "Asia/Tehran"
    offer_keyword: str = "#offer"  # a message starting with this is an offer
    required_fields: tuple = ("Model", "Price", "Condition")
    numeric_fields: tuple = ("Price",)
    max_offers_per_day: int = 1
    max_warnings: int = 3
    blocked_patterns: tuple = (r"https?://", r"t\.me/")
    exempt_user_ids: frozenset = frozenset()  # for example the group admins

    def __post_init__(self):
        if self.offer_start >= self.offer_end:
            raise ValueError("offer_start must be earlier than offer_end")
        if self.max_offers_per_day < 1 or self.max_warnings < 1:
            raise ValueError("max_offers_per_day and max_warnings must be at least 1")
        ZoneInfo(self.timezone)  # fails early if the time zone name is unknown


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = "ok"
    details: tuple = ()  # for example the list of format problems
    warnings: int = 0  # how many warnings this user has now
    restrict: bool = False  # True when the user just reached the warning limit


# ---------- text helpers ----------

def normalize_text(text):
    """Lower case, normal digits and letters, single spaces."""
    text = text.translate(_CHARS).lower()
    return re.sub(r"\s+", " ", text).strip()


def parse_number(value):
    """Turn '25,000,000' or '۲۵٬۰۰۰٬۰۰۰' into a number. Returns None if it is not a number."""
    cleaned = re.sub(r"[,\s،٬]", "", value.translate(_CHARS))
    if re.fullmatch(r"\d+(\.\d+)?", cleaned):
        return float(cleaned)
    return None


def is_offer(text, config):
    return normalize_text(text).startswith(normalize_text(config.offer_keyword))


def parse_fields(text):
    """Read 'Label: value' lines into a dictionary with normalized labels."""
    fields = {}
    for line in text.splitlines():
        match = _FIELD_LINE.match(line)
        if match:
            fields[normalize_text(match.group(1))] = match.group(2).strip()
    return fields


def validate_offer(text, config):
    """Return a list of problems. An empty list means the offer format is valid."""
    body = text.strip()[len(config.offer_keyword):]
    fields = parse_fields(body)
    problems = []
    for label in config.required_fields:
        if not fields.get(normalize_text(label)):
            problems.append(f"missing field: {label}")
    for label in config.numeric_fields:
        value = fields.get(normalize_text(label))
        if value and parse_number(value) is None:
            problems.append(f"{label} must be a number")
    return problems


def to_local(now, config):
    if now.tzinfo is None:
        raise ValueError("'now' must be a timezone-aware datetime")
    return now.astimezone(ZoneInfo(config.timezone))


def in_offer_window(now, config):
    return config.offer_start <= to_local(now, config).time() < config.offer_end


# ---------- storage ----------

class Store:
    """Keeps messages, offers, violations and restrictions in SQLite."""

    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS messages(
                user_id INTEGER NOT NULL, day TEXT NOT NULL, text_hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS offers(
                user_id INTEGER NOT NULL, day TEXT NOT NULL, text TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS violations(
                user_id INTEGER NOT NULL, day TEXT NOT NULL, reason TEXT NOT NULL,
                is_warning INTEGER NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS restrictions(
                user_id INTEGER NOT NULL, day TEXT NOT NULL);
        """)

    def close(self):
        self.db.close()

    def _one(self, sql, params=()):
        return self.db.execute(sql, params).fetchone()[0]

    def seen_today(self, user_id, day, text_hash):
        return self._one("SELECT COUNT(*) FROM messages WHERE user_id=? AND day=? AND text_hash=?",
                         (user_id, day, text_hash)) > 0

    def add_message(self, user_id, day, text_hash):
        with self.db:
            self.db.execute("INSERT INTO messages VALUES (?,?,?)", (user_id, day, text_hash))

    def offers_today(self, user_id, day):
        return self._one("SELECT COUNT(*) FROM offers WHERE user_id=? AND day=?", (user_id, day))

    def add_offer(self, user_id, day, text, created_at):
        with self.db:
            self.db.execute("INSERT INTO offers VALUES (?,?,?,?)", (user_id, day, text, created_at))

    def add_violation(self, user_id, day, reason, is_warning, created_at):
        with self.db:
            self.db.execute("INSERT INTO violations VALUES (?,?,?,?,?)",
                            (user_id, day, reason, int(is_warning), created_at))

    def warning_count(self, user_id):
        return self._one("SELECT COUNT(*) FROM violations WHERE user_id=? AND is_warning=1",
                         (user_id,))

    def add_restriction(self, user_id, day):
        with self.db:
            self.db.execute("INSERT INTO restrictions VALUES (?,?)", (user_id, day))

    def is_restricted(self, user_id):
        return self._one("SELECT COUNT(*) FROM restrictions WHERE user_id=?", (user_id,)) > 0

    def forgive(self, user_id):
        """Remove all warnings and restrictions of a user."""
        with self.db:
            self.db.execute("DELETE FROM violations WHERE user_id=? AND is_warning=1", (user_id,))
            self.db.execute("DELETE FROM restrictions WHERE user_id=?", (user_id,))

    def report(self, first_day, last_day):
        a, b = first_day.isoformat(), last_day.isoformat()
        reasons = self.db.execute(
            "SELECT reason, COUNT(*) FROM violations WHERE day BETWEEN ? AND ? "
            "GROUP BY reason ORDER BY reason", (a, b)).fetchall()
        return {
            "from": a,
            "to": b,
            "offers": self._one("SELECT COUNT(*) FROM offers WHERE day BETWEEN ? AND ?", (a, b)),
            "offer_users": self._one(
                "SELECT COUNT(DISTINCT user_id) FROM offers WHERE day BETWEEN ? AND ?", (a, b)),
            "violations": dict(reasons),
            "restricted_users": self._one(
                "SELECT COUNT(DISTINCT user_id) FROM restrictions WHERE day BETWEEN ? AND ?",
                (a, b)),
        }


# ---------- the moderator ----------

class Moderator:
    def __init__(self, config=None, store=None):
        self.config = config or Config()
        self.store = store or Store()

    def handle_message(self, user_id, text, now):
        """Decide what to do with one message."""
        config, store = self.config, self.store
        day = to_local(now, config).date().isoformat()

        if user_id in config.exempt_user_ids:
            return Decision(True, "exempt")
        if store.is_restricted(user_id):
            return Decision(False, "restricted", warnings=store.warning_count(user_id))

        for pattern in config.blocked_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return self._warn(user_id, day, "blocked_content", now)

        text_hash = hashlib.sha256(normalize_text(text).encode()).hexdigest()
        if store.seen_today(user_id, day, text_hash):
            return self._warn(user_id, day, "duplicate", now)

        if not is_offer(text, config):
            store.add_message(user_id, day, text_hash)
            return Decision(True, "ok")

        if not in_offer_window(now, config):
            return self._warn(user_id, day, "outside_offer_window", now)

        problems = validate_offer(text, config)
        if problems:  # a format mistake is not a violation, the user can fix it and retry
            store.add_violation(user_id, day, "invalid_offer_format", False, now.isoformat())
            return Decision(False, "invalid_offer_format", tuple(problems),
                            warnings=store.warning_count(user_id))

        if store.offers_today(user_id, day) >= config.max_offers_per_day:
            return self._warn(user_id, day, "daily_offer_limit", now)

        store.add_offer(user_id, day, text, now.isoformat())
        store.add_message(user_id, day, text_hash)
        return Decision(True, "offer_accepted", warnings=store.warning_count(user_id))

    def _warn(self, user_id, day, reason, now):
        self.store.add_violation(user_id, day, reason, True, now.isoformat())
        count = self.store.warning_count(user_id)
        restrict = count >= self.config.max_warnings
        if restrict:
            self.store.add_restriction(user_id, day)
        return Decision(False, reason, warnings=count, restrict=restrict)

    def forgive(self, user_id):
        self.store.forgive(user_id)

    def daily_report(self, day):
        return self.store.report(day, day)

    def weekly_report(self, last_day):
        return self.store.report(last_day - timedelta(days=6), last_day)


def format_report(report):
    """Turn a report dictionary into readable text."""
    lines = [
        f"Report {report['from']} to {report['to']}",
        f"Offers accepted: {report['offers']} (from {report['offer_users']} users)",
        f"Users restricted: {report['restricted_users']}",
    ]
    if report["violations"]:
        lines.append("Violations:")
        lines += [f"  {reason}: {count}" for reason, count in report["violations"].items()]
    else:
        lines.append("Violations: none")
    return "\n".join(lines)