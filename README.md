# Group Offer Moderator

Rules engine and test bot for a Telegram group where members may post **one
offer per day** inside a **fixed time window** (for example 13:00 to 14:00).
For each message it decides: allow it, delete it, warn the user, or restrict
the user.

The rules live in `moderator.py` and know nothing about Telegram, so they can
be tested without a bot. `bot.py` connects them to Telegram.

## What works
- Daily offer window with time zone (default `Asia/Tehran`)
- One offer per user per day
- Offer format check: required fields, numeric fields, Persian digits and labels
- Duplicate messages and blocked content (links by default)
- Warnings, automatic restriction after a limit, exempt users (admins)
- Daily and weekly reports (as data and text, not yet sent in Telegram)
- Data kept in SQLite, tested to survive a restart
- 22 automated tests and a demo that simulates a whole day
- Telegram test bot (aiogram): reads group messages, deletes rule-breaking
  messages and restricts users who reach the warning limit

## Status
Working prototype, tried by hand in a test group with two accounts. **Not a
finished product.**

| Part | State |
|---|---|
| Rules engine (`moderator.py`) | Done, tested automatically |
| Telegram bot (`bot.py`, aiogram) | Works in a test group: delete and restrict were checked by hand |
| Reports inside Telegram, admin commands (for example to forgive a user) | Not built |
| Detecting group admins automatically | Not built (admins must be listed in `ADMIN_IDS`) |
| Edited messages | Not handled |
| Admin web panel | Not built |
| PostgreSQL | Not built (SQLite is used) |
| Running on a server all day | Not done |

## Assumptions to confirm with the group owner
These choices were made by the author, not given by a client:
- An offer is a message that starts with a keyword (default `#offer`).
- The format is `Label: value` lines (default labels: Model, Price, Condition).
- A format mistake is not a violation. The user can fix it and try again.
- Links are blocked by default.
- Warnings never expire.
- "Day" means the calendar day in the configured time zone.
- A duplicate means the same text from the same user on the same day.
- Restriction means the user can no longer send messages.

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
Create a bot with @BotFather and use a **separate test group**. Make the bot an
admin with the rights to delete messages and restrict members. Never put the
token in the code or in git.

```bash
read -s -p "Token: " BOT_TOKEN; export BOT_TOKEN; echo
python bot.py
```

By default the bot only **logs** what it would do (dry run). To really delete
messages and restrict users:
```bash
export LIVE=1
python bot.py
```

Optional settings (environment variables):

| Variable | Meaning |
|---|---|
| `ADMIN_IDS` | Comma separated user ids that are never moderated |
| `OFFER_START`, `OFFER_END` | Offer window, for example `13:00` and `14:00` |
| `TG_PROXY` | Local proxy if Telegram is blocked, for example `http://127.0.0.1:PORT` |

State is kept in `bot.db`. Delete it for a clean start.

## Limitations
- Only tried by hand in a test group. Not tried on a real group of 1200 members.
- Telegram does not allow restricting the group owner or admins. If the
  restriction is refused, the bot still records it in its own database and
  keeps deleting that user's messages. Put admins in `ADMIN_IDS`.
- Messages without text or caption (for example a photo alone) and edited
  messages are ignored.
- The bot must run all day on a server that can reach Telegram.

## Author
Mahdi, [GitHub](https://github.com/mahdiabdi-dev)