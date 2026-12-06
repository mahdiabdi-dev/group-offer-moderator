"""Simulates one day in the group, without Telegram."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from moderator import Config, Moderator, format_report

TEHRAN = ZoneInfo("Asia/Tehran")
ADMIN = 99


def at(hour, minute):
    return datetime(2026, 12, 6, hour, minute, tzinfo=TEHRAN)


def main():
    bot = Moderator(Config(exempt_user_ids=frozenset({ADMIN})))

    messages = [
        (1, at(12, 55), "#offer Model: HP ProBook\nPrice: 25,000,000\nCondition: Used"),
        (1, at(13, 5), "#offer Model: HP ProBook\nPrice: 25,000,000\nCondition: Used"),
        (1, at(13, 10), "#offer Model: Dell XPS\nPrice: 40000000\nCondition: New"),
        (2, at(13, 12), "#offer Model: Lenovo ThinkPad\nPrice: cheap"),
        (2, at(13, 15), "#offer Model: Lenovo ThinkPad\nPrice: ۳۰٬۰۰۰٬۰۰۰\nCondition: New"),
        (3, at(13, 20), "Great deals here: https://example.com"),
        (4, at(13, 25), "Hello everyone"),
        (4, at(13, 26), "hello   everyone"),
        (3, at(13, 30), "More deals: t.me/somechannel"),
        (3, at(13, 40), "Click https://example.com/now"),
        (3, at(13, 50), "Normal message after restriction"),
        (ADMIN, at(15, 0), "#offer admin can post anytime"),
    ]

    for user_id, when, text in messages:
        decision = bot.handle_message(user_id, text, when)
        first_line = text.splitlines()[0][:40]
        status = "ALLOW" if decision.allowed else "DELETE"
        extra = f" {list(decision.details)}" if decision.details else ""
        restrict = " -> RESTRICT USER" if decision.restrict else ""
        print(f"{when:%H:%M} user {user_id:<3} {status:<6} {decision.reason}{extra}"
              f" (warnings: {decision.warnings}){restrict}   | {first_line}")

    print()
    print(format_report(bot.daily_report(date(2026, 12, 6))))


if __name__ == "__main__":
    main()