# bot.py
import logging
from aiogram import Dispatcher, Bot
from aiogram.filters import Command
from aiogram.types import BotCommand, BotCommandScopeDefault, MenuButtonCommands

from app.handlers import admin, common, training, user
from app.utils.keyboards import (
    get_gender_keyboard,
    get_goal_keyboard,
    get_training_location_keyboard,
    get_training_type_keyboard,
    get_intensity_keyboard,
    get_muscle_groups_keyboard,
    get_functional_level_keyboard,
    get_stretching_groups_keyboard,
    get_training_duration_keyboard,
    get_post_generation_keyboard
)
from app.utils.states import UserState, ClientRegistration, AdminStates
from app.services.database import (
    cleanup_inactive_users,
)

async def setup_bot_handlers(dp: Dispatcher, bot: Bot):
    """Настройка всех обработчиков"""
    await set_bot_commands(bot)


    # Handlers
    dp.include_router(admin.admin_router)
    dp.include_router(common.router)
    dp.include_router(training.router)
    dp.include_router(user.router)

    # Очистка неактивных пользователей
    await cleanup_inactive_users(30)


async def set_bot_commands(bot: Bot):
    """Установка команд бота"""
    await bot.delete_my_commands()
    commands = [
        BotCommand(command="start", description="Начать сначала"),
        BotCommand(command="begin", description="Настроить тренировочный профиль"),
        BotCommand(command="get_training", description="План тренировки"),
        BotCommand(command="contact", description="Контакты"),
        BotCommand(command="info", description="Текущий профиль"),
    ]
    await bot.set_my_commands(commands, scope=BotCommandScopeDefault())
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())