from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from config import (
    API_TOKEN,
    USE_WEBHOOK,
    WEBHOOK_HOST,
    WEBHOOK_PATH,
    WEBHOOK_SECRET,
    WEBAPP_HOST,
    WEBAPP_PORT
)
from app.bot import setup_bot_handlers
from app.services.database import init_db
from aiogram.fsm.storage.memory import MemoryStorage
from app.utils.logger import logger  # подключаем кастомный логгер

async def start_polling():
    """Запуск бота в режиме polling"""
    logger.info("Запуск бота в режиме polling")

    bot = Bot(
        token=API_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2)
    )
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    await init_db()
    await setup_bot_handlers(dp, bot)

    logger.info("Бот готов к приёму обновлений (polling)")
    await dp.start_polling(bot)


async def start_webhook():
    """Запуск бота в режиме webhook"""
    from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
    from aiohttp import web

    logger.info("Запуск бота в режиме webhook")

    bot = Bot(
        token=API_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2)
    )
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    await setup_bot_handlers(dp, bot)
    await init_db()

    await bot.set_webhook(
        url=f"{WEBHOOK_HOST}{WEBHOOK_PATH}",
        secret_token=WEBHOOK_SECRET
    )

    app = web.Application()
    webhook_requests_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )

    webhook_requests_handler.register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host=WEBAPP_HOST, port=WEBAPP_PORT)
    await site.start()

    logger.info(f"Webhook запущен по адресу {WEBHOOK_HOST}{WEBHOOK_PATH}")
    return site


async def main():
    if USE_WEBHOOK:
        if not WEBHOOK_HOST:
            logger.error("WEBHOOK_HOST не задан при включённом USE_WEBHOOK")
            raise ValueError("WEBHOOK_HOST must be set when USE_WEBHOOK is True")
        await start_webhook()
    else:
        await start_polling()


if __name__ == "__main__":
    import asyncio
    try:
        logger.info("Инициализация главного цикла asyncio")
        asyncio.run(main())
    except Exception as e:
        logger.exception(f"Ошибка при запуске: {e}")
