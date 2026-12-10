import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.handlers import router
from app.scheduler import reminder_worker
from config import TOKEN

bot = Bot(TOKEN)
dp = Dispatcher()


async def main() -> None:
    dp.include_router(router)
    worker_task = asyncio.create_task(reminder_worker(bot))
    try:
        await dp.start_polling(bot)
    finally:
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Exit")