import asyncio
import os
from datetime import datetime, time, timezone

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ChatPermissions, Message

from moderator import Config, Moderator, Store

GROUP_TYPES = {"group", "supergroup"}


def build_config():
    """Settings from environment variables, so no code change is needed to test."""
    admin_ids = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
    changes = {"exempt_user_ids": frozenset(admin_ids)}
    if os.environ.get("OFFER_START"):
        changes["offer_start"] = time.fromisoformat(os.environ["OFFER_START"])
    if os.environ.get("OFFER_END"):
        changes["offer_end"] = time.fromisoformat(os.environ["OFFER_END"])
    return Config(**changes)


async def apply_decision(bot, message, decision):
    """Delete the message and, if needed, restrict the user. Errors are printed, not raised."""
    try:
        await message.delete()
        print("  message deleted")
    except TelegramAPIError as error:
        print(f"  could not delete the message: {error}")

    if decision.restrict:
        try:
            await bot.restrict_chat_member(
                chat_id=message.chat.id,
                user_id=message.from_user.id,
                permissions=ChatPermissions(can_send_messages=False),
            )
            print("  user restricted")
        except TelegramAPIError as error:
            print(f"  could not restrict the user: {error}")


async def main():
    live = os.environ.get("LIVE") == "1"  # off by default: only log what would happen
    proxy = os.environ.get("TG_PROXY")
    session = AiohttpSession(proxy=proxy) if proxy else AiohttpSession()
    bot = Bot(token=os.environ["BOT_TOKEN"], session=session)
    dispatcher = Dispatcher()
    moderator = Moderator(build_config(), Store("bot.db"))
    print("LIVE mode: messages will be deleted" if live else "DRY RUN: log only")

    @dispatcher.message()
    async def handle(message: Message):
        text = message.text or message.caption  # offers with a photo have a caption
        if message.from_user is None or not text:
            return
        decision = moderator.handle_message(
            message.from_user.id, text, datetime.now(timezone.utc))
        action = "ALLOW" if decision.allowed else "DELETE"
        extra = f" {list(decision.details)}" if decision.details else ""
        restrict = " + RESTRICT" if decision.restrict else ""
        print(f"user={message.from_user.id} {action} {decision.reason}{extra}"
              f" (warnings: {decision.warnings}){restrict}")

        if decision.allowed or not live or message.chat.type not in GROUP_TYPES:
            return
        await apply_decision(bot, message, decision)

    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped.")