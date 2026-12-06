# Group Offer Moderator

Rules engine for a Telegram group where members may post **one offer per day**
inside a **fixed time window** (for example 13:00 to 14:00). It decides what to
do with each message: allow it, delete it, warn the user, or restrict the user.

The rules live in `moderator.py` and know nothing about Telegram, so they can
be tested without a bot. `bot.py` is the Telegram side (see Status).

## What works
- Daily offer window with time zone (default `Asia/Tehran`)
- One offer per user per day
- Offer format check: required fields, numeric fields, Persian digits and labels
- Duplicate messages and blocked content (links by default)
- Warnings, automatic restriction after a limit, exempt users (admins)
- Daily and weekly reports
- Data kept in SQLite, tested to survive a restart
- 22 automated tests and a demo that simulates a whole day

## Status
Early prototype, not a finished bot.

| Part | State |
|---|---|
| Rules engine (`moderator.py`) | Done, tested |
| Telegram connection (`bot.py`, aiogram) | Connects and prints incoming messages. It does **not** apply the rules yet |
| Deleting messages / restricting users in Telegram | Not built |
| Admin web panel | Not built |
| PostgreSQL | Not built (SQLite is used) |

## Assumptions to confirm with the group owner
These choices were made by the author, not given by a client:
- An offer is a message that starts with a keyword (default `#offer`).
- The format is `Label: value` lines (default labels: Model, Price, Condition).
- A format mistake is not a violation. The user can fix it and try again.
- Links are blocked by default.
- Warnings never expire.
- "Day" means the calendar day in the configured time zone.
- A duplicate means the same text from the same user on the same day.

## Installation
```bash
python -m pip install -r requirements.txt
```
`tzdata` is needed on Windows for time zone names such as `Asia/Tehran`.

## Demo (no Telegram needed)
```bash
python demo.py
```
Simulates one day and prints what the moderator decides for every message:

```
12:55 user 1   DELETE outside_offer_window (warnings: 1)
13:05 user 1   ALLOW  offer_accepted (warnings: 1)
13:10 user 1   DELETE daily_offer_limit (warnings: 2)
13:12 user 2   DELETE invalid_offer_format ['missing field: Condition', 'Price must be a number']
13:15 user 2   ALLOW  offer_accepted (warnings: 0)
13:40 user 3   DELETE blocked_content (warnings: 3) -> RESTRICT USER
```

## Tests
```bash
python -m pip install pytest
python -m pytest -v
```

## Telegram test bot
Create a bot with @BotFather and test it in a **separate test group**.
Never put the token in the code or in git.

```bash
read -s -p "Token: " BOT_TOKEN; export BOT_TOKEN; echo
python bot.py
```
If Telegram is blocked on your network, set a local proxy before starting:
```bash
export TG_PROXY="http://127.0.0.1:PORT"
```

## Limitations
- The Telegram layer is a prototype and was only tried by hand in a test group.
- Tested only with generated messages. Not tried on a real group of 1200 members.
- Reports are plain text, not yet sent anywhere.
- The bot must run all day on a server that can reach Telegram.

## Author
Mahdi, [GitHub](https://github.com/mahdiabdi-dev)# group-offer-moderator