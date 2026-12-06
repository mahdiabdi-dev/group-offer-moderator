from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import moderator
from moderator import Config, Moderator, Store

TEHRAN = ZoneInfo("Asia/Tehran")
OFFER = "#offer Model: HP ProBook\nPrice: 25,000,000\nCondition: Used"


def at(hour, minute, day=6):
    """A time in Tehran on December `day`, 2026."""
    return datetime(2026, 12, day, hour, minute, tzinfo=TEHRAN)


def make_bot(**config_changes):
    return Moderator(Config(**config_changes))


# ---------- config and time ----------

def test_config_rejects_wrong_window():
    for start, end in [(time(14, 0), time(13, 0)), (time(13, 0), time(13, 0))]:
        try:
            Config(offer_start=start, offer_end=end)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_naive_datetime_is_rejected():
    bot = make_bot()
    try:
        bot.handle_message(1, "hello", datetime(2026, 12, 6, 13, 0))
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_window_boundaries():
    config = Config()
    assert not moderator.in_offer_window(at(12, 59), config)
    assert moderator.in_offer_window(at(13, 0), config)
    assert moderator.in_offer_window(at(13, 59), config)
    assert not moderator.in_offer_window(at(14, 0), config)  # end is exclusive


def test_window_uses_the_configured_time_zone():
    utc = ZoneInfo("UTC")
    # 09:30 UTC is 13:00 in Tehran (UTC+3:30)
    assert moderator.in_offer_window(datetime(2026, 12, 6, 9, 30, tzinfo=utc), Config())
    assert not moderator.in_offer_window(datetime(2026, 12, 6, 13, 0, tzinfo=utc), Config())


# ---------- text helpers ----------

def test_parse_number_handles_persian_digits_and_separators():
    assert moderator.parse_number("25,000,000") == 25000000
    assert moderator.parse_number("۲۵٬۰۰۰٬۰۰۰") == 25000000
    assert moderator.parse_number("12.5") == 12.5
    assert moderator.parse_number("cheap") is None


def test_validate_offer_reports_all_problems():
    config = Config()
    assert moderator.validate_offer(OFFER, config) == []
    problems = moderator.validate_offer("#offer Model: X\nPrice: cheap", config)
    assert "missing field: Condition" in problems
    assert "Price must be a number" in problems


def test_validate_offer_works_with_persian_labels():
    config = Config(offer_keyword="#آفر", required_fields=("مدل", "قیمت"), numeric_fields=("قیمت",))
    assert moderator.validate_offer("#آفر\nمدل: لنوو\nقیمت: ۳۰٬۰۰۰٬۰۰۰", config) == []
    assert moderator.validate_offer("#آفر\nمدل: لنوو", config) == ["missing field: قیمت"]


# ---------- offers ----------

def test_offer_inside_window_is_accepted():
    decision = make_bot().handle_message(1, OFFER, at(13, 5))
    assert decision.allowed and decision.reason == "offer_accepted"


def test_offer_outside_window_is_deleted_and_warned():
    decision = make_bot().handle_message(1, OFFER, at(12, 55))
    assert not decision.allowed
    assert decision.reason == "outside_offer_window"
    assert decision.warnings == 1


def test_second_offer_on_the_same_day_is_deleted():
    bot = make_bot()
    assert bot.handle_message(1, OFFER, at(13, 5)).allowed
    second = bot.handle_message(1, OFFER.replace("HP ProBook", "Dell XPS"), at(13, 10))
    assert not second.allowed and second.reason == "daily_offer_limit"


def test_offer_limit_resets_on_the_next_day():
    bot = make_bot()
    assert bot.handle_message(1, OFFER, at(13, 5, day=6)).allowed
    assert bot.handle_message(1, OFFER, at(13, 5, day=7)).allowed


def test_other_users_have_their_own_limit():
    bot = make_bot()
    assert bot.handle_message(1, OFFER, at(13, 5)).allowed
    assert bot.handle_message(2, OFFER, at(13, 6)).allowed


def test_invalid_format_gives_no_warning_and_can_be_retried():
    bot = make_bot()
    bad = bot.handle_message(1, "#offer Model: X\nPrice: cheap", at(13, 5))
    assert not bad.allowed and bad.reason == "invalid_offer_format"
    assert bad.warnings == 0 and bad.details
    assert bot.handle_message(1, OFFER, at(13, 6)).allowed


# ---------- other rules ----------

def test_normal_message_is_allowed_at_any_time():
    assert make_bot().handle_message(1, "hello", at(9, 0)).allowed


def test_duplicate_message_is_deleted_even_with_different_spacing_or_case():
    bot = make_bot()
    assert bot.handle_message(1, "Hello everyone", at(10, 0)).allowed
    again = bot.handle_message(1, "hello   EVERYONE", at(10, 5))
    assert not again.allowed and again.reason == "duplicate"


def test_same_text_on_another_day_is_not_a_duplicate():
    bot = make_bot()
    assert bot.handle_message(1, "Good morning", at(10, 0, day=6)).allowed
    assert bot.handle_message(1, "Good morning", at(10, 0, day=7)).allowed


def test_blocked_content_is_deleted():
    decision = make_bot().handle_message(1, "see https://example.com", at(10, 0))
    assert not decision.allowed and decision.reason == "blocked_content"


def test_user_is_restricted_after_the_warning_limit():
    bot = make_bot(max_warnings=2)
    first = bot.handle_message(1, "a https://x.com", at(10, 0))
    second = bot.handle_message(1, "b https://x.com", at(10, 1))
    assert not first.restrict and second.restrict
    after = bot.handle_message(1, "a normal message", at(10, 2))
    assert not after.allowed and after.reason == "restricted"


def test_forgive_removes_warnings_and_restriction():
    bot = make_bot(max_warnings=1)
    assert bot.handle_message(1, "https://x.com", at(10, 0)).restrict
    bot.forgive(1)
    assert bot.handle_message(1, "a normal message", at(10, 5)).allowed


def test_exempt_users_can_post_anything():
    bot = make_bot(exempt_user_ids=frozenset({99}))
    assert bot.handle_message(99, "https://x.com", at(3, 0)).allowed
    assert bot.handle_message(99, OFFER, at(3, 0)).allowed


# ---------- reports and storage ----------

def test_daily_and_weekly_reports():
    bot = make_bot()
    bot.handle_message(1, OFFER, at(13, 5, day=6))
    bot.handle_message(2, OFFER, at(13, 6, day=6))
    bot.handle_message(2, "hi https://x.com", at(13, 7, day=6))
    bot.handle_message(1, OFFER, at(13, 5, day=9))

    day = bot.daily_report(date(2026, 12, 6))
    assert day["offers"] == 2 and day["offer_users"] == 2
    assert day["violations"] == {"blocked_content": 1}

    week = bot.weekly_report(date(2026, 12, 9))
    assert week["from"] == "2026-12-03" and week["to"] == "2026-12-09"
    assert week["offers"] == 3 and week["offer_users"] == 2


def test_data_survives_reopening_the_database(tmp_path):
    path = str(tmp_path / "bot.db")
    first = Moderator(store=Store(path))
    assert first.handle_message(1, OFFER, at(13, 5)).allowed
    first.store.close()

    second = Moderator(store=Store(path))
    decision = second.handle_message(1, OFFER.replace("HP ProBook", "Dell"), at(13, 10))
    assert decision.reason == "daily_offer_limit"