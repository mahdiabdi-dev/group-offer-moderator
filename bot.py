import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import Message


async def main():
    proxy = os.environ.get("TG_PROXY")  # for example http://127.0.0.1:10809
    session = AiohttpSession(proxy=proxy) if proxy else AiohttpSession()
    bot = Bot(token=os.environ["BOT_TOKEN"], session=session)
    dispatcher = Dispatcher()

    @dispatcher.message()
    async def log_message(message: Message):
        user_id = message.from_user.id if message.from_user else None
        print(f"chat={message.chat.id} user={user_id} text={message.text!r}")

    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())