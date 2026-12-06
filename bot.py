import asyncio
import os
from datetime import datetime, time, timezone

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import Message

from moderator import Config, Moderator, Store


def build_config():
    """Settings from environment variables, so no code change is needed to test."""
    admin_ids = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
    changes = {"exempt_user_ids": frozenset(admin_ids)}
    if os.environ.get("OFFER_START"):
        changes["offer_start"] = time.fromisoformat(os.environ["OFFER_START"])
    if os.environ.get("OFFER_END"):
        changes["offer_end"] = time.fromisoformat(os.environ["OFFER_END"])
    return Config(**changes)


async def main():
    proxy = os.environ.get("TG_PROXY")
    session = AiohttpSession(proxy=proxy) if proxy else AiohttpSession()
    bot = Bot(token=os.environ["BOT_TOKEN"], session=session)
    dispatcher = Dispatcher()
    moderator = Moderator(build_config(), Store("bot.db"))

    @dispatcher.message()
    async def handle(message: Message):
        text = message.text or message.caption  # offers with a photo have a caption
        if message.from_user is None or not text:
            return
        decision = moderator.handle_message(
            message.from_user.id, text, datetime.now(timezone.utc))
        action = "ALLOW" if decision.allowed else "WOULD DELETE"
        extra = f" {list(decision.details)}" if decision.details else ""
        restrict = " + WOULD RESTRICT" if decision.restrict else ""
        print(f"user={message.from_user.id} {action} {decision.reason}{extra}"
              f" (warnings: {decision.warnings}){restrict}")

    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped.")