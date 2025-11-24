# common.py
from aiogram import Router, types, Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from app.services.database import (
    get_rate_limit_settings, get_user_request_count,
    is_user_registered,  get_db
)
from app.utils.keyboards import (
    get_training_location_keyboard, get_training_type_keyboard,
    get_intensity_keyboard,
    get_muscle_groups_keyboard,
    get_functional_level_keyboard,
    get_stretching_groups_keyboard,
    get_training_duration_keyboard,
)
from app.handlers.training import generate_plan, format_duration, ask_next_detail
from app.utils.states import TrainingFlow

import logging

router = Router()
logger = logging.getLogger(__name__)

from aiogram import Router, Bot
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext

from app.services.database import (
    get_client_by_encoded_id, ensure_user_exists, get_user_with_client,
    get_client_by_id, update_user_activity
)
from app.utils.states import UserRegistration

import logging

router = Router()
logger = logging.getLogger(__name__)

DEFAULT_CONTACT_URL = "https://t.me/+GqUnOTVmMFpjZGE6"


async def extract_client_info(args: list[str]):
    if len(args) > 1:
        encoded_id = args[1][5:] if args[1].startswith("club_") else args[1]
        client = await get_client_by_encoded_id(encoded_id)
        return dict(client) if client else None
    return None


def compose_start_message(user: dict, client_info: dict | None) -> str:
    client_name = user.get("client_name") if user else None
    custom_start = (client_info.get("start_message") or "").strip() if client_info else ""
    optional_start = f"\n\n{custom_start}" if custom_start else ""

    greeting = (
        f"""🔥 Вас приветствует {client_name}!

ℹ️ Это Ваш персональный нейросетевой фитнес-ассистент!{optional_start}"""
        if client_name else
        "🔥 Привет! Я твой персональный нейросетевой фитнес-ассистент!"
    )

    full_message = f"""{greeting}

🏋️‍♂️ Готов начать тренировку? Составим план на сегодня, учитывая Ваши цели и уровень подготовки.

📋 Пара шагов - и Вы получите индивидуальный план!
Мне нужно немного информации, чтобы программа была максимально эффективной.

🚀 Начнем прямо сейчас!
🔹 /begin – настроить тренировочный профиль
🔹 /get_training – план тренировки
🔹 /contact – контакты  
🔹 /info – текущий профиль"""
    return full_message


@router.message(Command("start"))
async def start(message: Message, bot: Bot, state: FSMContext):
    args = message.text.split()
    user_id = message.from_user.id

    client_info = await extract_client_info(args)
    client_id = client_info['id'] if client_info else None

    await ensure_user_exists(user_id, client_id)

    user = await get_user_with_client(user_id)
    if user and user.get("client_id"):
        client_info = await get_client_by_id(user["client_id"])
        if client_info:
            client_info = dict(client_info)

    full_message = compose_start_message(user, client_info)

    if client_info and client_info.get("logo_file_id"):
        try:
            await bot.send_photo(
                chat_id=user_id,
                photo=client_info["logo_file_id"],
                caption=full_message,
                parse_mode=ParseMode.HTML
            )
            return
        except Exception as e:
            logger.error(f"Ошибка отправки фото: {e}")

    await message.reply(full_message, parse_mode=ParseMode.HTML)
    await update_user_activity(user_id)



@router.message(Command("begin"))
async def begin(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user = await get_user_with_client(user_id) or {}

    await state.clear()
    await state.set_state(UserRegistration.name)
    await state.update_data(
        client_id=user.get("client_id"),
        client_name=user.get("client_name"),
        training_details={},
        training_types=[],
        training_duration=None,
        name=None
    )

    await message.reply("""Давай начнём с короткой настройки, чтобы подобрать подходящий план.
    
Как я могу к тебе обращаться?""", parse_mode=ParseMode.HTML)
    await update_user_activity(user_id)


@router.message(Command("get_training"))
async def get_training(message: Message, state: FSMContext):
    user_id = message.from_user.id

    settings = await get_rate_limit_settings()
    if settings and settings['is_active']:
        request_count = await get_user_request_count(user_id)
        if request_count >= settings['max_requests_per_day']:
            await message.answer(
                f"🚫 Вы достигли дневного лимита запросов ({settings['max_requests_per_day']} в день).\n"
                "Попробуйте завтра или обратитесь к администратору.",parse_mode = None
            )
            return

    if not await is_user_registered(user_id):
        await message.answer("🚨 Для получения плана тренировки нужно настроить тренировочный профиль через /begin")
        return

    user = await get_user_with_client(user_id)
    if not user:
        await message.answer("🚨 Сначала зарегистрируйтесь через /begin")
        return

    await state.clear()
    await state.set_state(TrainingFlow.location)
    await state.update_data(
        name=user['name'],
        gender=user['gender'],
        age=user['age'],
        height=user['height'],
        weight=user['weight'],
        goal=user['goal'],
        training_types=[],
        training_details={},
        training_duration=None,
        location=None,
        client_name=user.get("client_name")
    )

    await message.answer(
        f"🏋️ {user['name']}, где сегодня пройдёт твоя тренировка?",
        reply_markup=get_training_location_keyboard(),
        parse_mode=ParseMode.HTML
    )
    await update_user_activity(user_id)



@router.message(Command("contact"))
async def contact_command(message: Message, bot: Bot):
    user_id = message.from_user.id

    async with get_db() as conn:
        client_data = await conn.fetchrow("""
            SELECT c.contact_message, c.contact_photo_id, c.contact_link
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE u.user_id = $1
        """, user_id)

    keyboard = None

    if client_data:
        contact_link = client_data.get("contact_link")

        if contact_link:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📎 Свяжитесь с нами", url=contact_link)]
            ])

        contact_message = client_data.get("contact_message") or "📞 Свяжитесь с нами по указанным ниже контактам"
        contact_photo = client_data.get("contact_photo_id")

        if contact_photo and contact_message:
            await bot.send_photo(user_id, contact_photo, caption=contact_message, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        elif contact_photo:
            await bot.send_photo(user_id, contact_photo, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        else:
            await message.answer(contact_message, parse_mode=ParseMode.HTML, reply_markup=keyboard)
    else:
        # Пользователь не привязан к клиенту — показываем ссылку на твой канал
        fallback_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📎 Перейти в Telegram-канал", url=DEFAULT_CONTACT_URL)]
        ])
        await message.answer("📣 Присоединяйтесь к нашему Telegram-каналу!", reply_markup=fallback_keyboard)


@router.message(Command("info"))
async def user_info(message: Message):
    user_id = message.from_user.id
    if not await is_user_registered(user_id):
        await message.reply("ℹ️ Для просмотра информации нужно завершить регистрацию через /begin")
        return

    user = await get_user_with_client(user_id)
    if not user:
        await message.reply("ℹ️ Вы еще не взаимодействовали с ботом")
        return

    response = [
        "📋 Ваши данные:",
        f"▪ Статус: {'Зарегистрирован' if user['is_registered'] else 'Не зарегистрирован'}"
    ]

    if user['is_registered']:
        response.extend([
            f"▪ Имя: {user['name'] or 'не указано'}",
            f"▪ Пол: {user['gender'] or 'не указан'}",
            f"▪ Возраст: {user['age'] or 'не указан'}",
            f"▪ Рост: {user['height'] or 'не указан'} см",
            f"▪ Вес: {user['weight'] or 'не указан'} кг",
            f"▪ Цель: {user['goal'] or 'не указана'}"
        ])

    await message.reply("\n".join(response), parse_mode=ParseMode.HTML)


@router.callback_query(lambda c: c.data == "contact")
async def process_contact_callback(callback_query: CallbackQuery, bot: Bot):
    user_id = callback_query.from_user.id

    async with get_db() as conn:
        client_data = await conn.fetchrow("""
            SELECT c.contact_message, c.contact_photo_id, c.contact_link
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE u.user_id = $1
        """, user_id)

    keyboard = None

    if client_data:
        contact_message = client_data.get("contact_message") or "📞 Свяжитесь с нами по указанным ниже контактам"
        contact_photo = client_data.get("contact_photo_id")
        contact_link = client_data.get("contact_link")

        if contact_link:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📎 Свяжитесь с нами", url=contact_link)]
            ])

        try:
            if contact_photo and contact_message:
                await bot.send_photo(user_id, contact_photo, caption=contact_message, parse_mode=ParseMode.HTML, reply_markup=keyboard)
            elif contact_photo:
                await bot.send_photo(user_id, contact_photo, parse_mode=ParseMode.HTML, reply_markup=keyboard)
            elif contact_message:
                await callback_query.message.answer(contact_message, parse_mode=ParseMode.HTML, reply_markup=keyboard)
            else:
                await callback_query.message.answer("Удачных тренировок!", parse_mode=ParseMode.HTML, reply_markup=keyboard)
        except Exception as e:
            logging.error(f"Ошибка отправки фото: {e}")
            await callback_query.message.answer("📞 Вы можете связаться с нами по почте: mr.alex.rain@gmail.com", parse_mode=ParseMode.HTML)
    else:
        # Пользователь не привязан к клиенту — показываем кнопку с твоей ссылкой
        fallback_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📎 Перейти в Telegram-канал", url=DEFAULT_CONTACT_URL)]
        ])
        await callback_query.message.answer("📣 Присоединяйтесь к нашему Telegram-каналу!", reply_markup=fallback_keyboard)

    await callback_query.answer()

@router.callback_query(lambda c: c.data == "change_user_data")
async def process_change_user_data(callback_query: CallbackQuery, bot: Bot, state: FSMContext):
    await state.clear()
    await state.set_state(UserRegistration.name)
    await state.update_data(
        training_details={},
        training_types=[],
        training_duration=None,
        name=None
    )
    await bot.send_message(callback_query.from_user.id, "🔄 Начнем регистрацию заново. Как тебя зовут?", parse_mode=ParseMode.HTML)
    await callback_query.answer()


@router.callback_query(lambda c: c.data == "change_training_types")
async def process_change_training_types(callback_query: CallbackQuery, state: FSMContext):
    await state.update_data(
        training_types=[],
        training_details={},
        training_duration=None,
        current_training_index=0
    )
    await state.set_state(TrainingFlow.training_type)
    await callback_query.message.answer(
        "🔄 Выбери новые типы тренировок:",
        reply_markup=get_training_type_keyboard(),
        parse_mode=ParseMode.HTML
    )
    await callback_query.answer()


# @router.callback_query(lambda c: c.data == "post_change_data")
# async def process_post_change_data(callback_query: CallbackQuery, bot: Bot):
#     await bot.send_message(
#         callback_query.from_user.id,
#         "Что вы хотите изменить?",
#         reply_markup=get_change_data_keyboard(),
#         parse_mode=ParseMode.HTML
#     )
#     await callback_query.answer()


@router.callback_query(lambda c: c.data == "post_new_plan")
async def process_post_new_plan(callback_query: CallbackQuery):
    # При выборе "Новый план тренировки" генерируем новый план
    await generate_plan(callback_query.from_user.id)
    await callback_query.answer()

@router.callback_query(lambda c: c.data and c.data.startswith("location_"))
async def process_location(callback_query: CallbackQuery, state: FSMContext):
    location = callback_query.data.split("_", 1)[1]
    await state.update_data(location=location)
    await callback_query.message.edit_reply_markup(reply_markup=get_training_location_keyboard(location))
    await callback_query.message.answer(
        "Выберите один или несколько типов тренировок:",
        reply_markup=get_training_type_keyboard()
    )
    await state.set_state(TrainingFlow.training_type)
    await callback_query.answer()


@router.callback_query(lambda c: c.data and c.data.startswith("training_") and c.data != "training_ready")
async def process_training_type(callback_query: CallbackQuery, state: FSMContext):
    training = callback_query.data.split("_", 1)[1]
    data = await state.get_data()
    types = data.get("training_types", [])

    if training in types:
        types.remove(training)
    else:
        types.append(training)

    await state.update_data(training_types=types)
    await callback_query.message.edit_reply_markup(reply_markup=get_training_type_keyboard(types))
    await callback_query.answer()


@router.callback_query(lambda c: c.data == "training_ready")
async def process_training_ready(callback_query: CallbackQuery, bot: Bot, state: FSMContext):
    data = await state.get_data()
    trainings = data.get("training_types", [])

    if not trainings:
        await callback_query.answer("❌ Выберите хотя бы один тип тренировки!", show_alert=True)
        return

    await state.update_data(current_training_index=0)
    await state.set_state(TrainingFlow.training_detail)
    await ask_next_detail(callback_query.message, bot, state)
    await callback_query.answer()


async def ask_next_detail(message: types.Message, bot: Bot, state: FSMContext):
    """Функция для запроса следующих деталей тренировки (FSM-версия)"""
    data = await state.get_data()
    user_id = message.chat.id

    index = data.get("current_training_index", 0)
    training_types = data.get("training_types", [])

    if index >= len(training_types):
        await state.set_state(TrainingFlow.duration)
        await state.update_data(
            training_duration_minutes=60,
            training_duration=format_duration(60)
        )
        await bot.send_message(
            user_id,
            f"Выберите длительность тренировки: {format_duration(60)}",
            reply_markup=get_training_duration_keyboard(60)
        )
        return

    current_training = training_types[index]
    training_details = data.get("training_details", {})
    training_details[current_training] = {}

    await state.update_data(
        current_training=current_training,
        training_details=training_details
    )

    if current_training == "Кардио":
        await bot.send_message(
            user_id,
            "Кардио 🚴 Уровень интенсивности:",
            reply_markup=get_intensity_keyboard()
        )
    elif current_training == "Силовая":
        await bot.send_message(
            user_id,
            "Силовая 💪 Целевые мышцы:",
            reply_markup=get_muscle_groups_keyboard()
        )
    elif current_training == "Full-body":
        await bot.send_message(
            user_id,
            "Full-body 🤸‍♀️ Уровень нагрузки:",
            reply_markup=get_functional_level_keyboard(),
            parse_mode = None

        )
    elif current_training == "Растяжка":
        await bot.send_message(
            user_id,
            "Растяжка 🧘‍♀️ Группы мышц:",
            reply_markup=get_stretching_groups_keyboard()
        )


def register_handlers(dp: Dispatcher):
    dp.include_router(router)
