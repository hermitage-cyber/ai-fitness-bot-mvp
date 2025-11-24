import logging
import asyncio
import sqlite3

from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Message
from aiogram.enums import ParseMode
from aiogram.dispatcher.router import Router
from aiogram.fsm.context import FSMContext

from app.services.database import (
    get_db,
    get_rate_limit_settings,
    update_user_activity,
    get_user_request_count,
    is_user_registered,
    increment_client_request_counters
)
from app.services.yandex_gpt import get_training_plan_from_gpt
from app.utils.keyboards import (
    get_training_location_keyboard,
    get_intensity_keyboard,
    get_muscle_groups_keyboard,
    get_functional_level_keyboard,
    get_stretching_groups_keyboard,
    get_training_duration_keyboard,
    get_post_generation_keyboard,
)
from app.utils.states import TrainingFlow, UserRegistration

# Инициализация роутера
router = Router()


def format_duration(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} час{'а' if 2 <= hours <= 4 else '' if hours == 1 else 'ов'}")
    if mins:
        parts.append(f"{mins} минут{'а' if mins % 10 == 1 and mins != 11 else 'ы' if 2 <= mins % 10 <= 4 and not 12 <= mins <= 14 else ''}")
    return " ".join(parts)


async def safe_send(bot: Bot, user_id: int, method: str, **kwargs):
    try:
        return await getattr(bot, method)(user_id, **kwargs)
    except Exception as e:
        logging.error(f"[safe_send] Ошибка при {method}: {e}")
        return None


@router.callback_query(lambda c: c.data == "duration_confirm")
async def process_duration_confirm(callback_query: CallbackQuery, bot: Bot, state: FSMContext):
    data = await state.get_data()
    duration = data.get("training_duration_minutes", 60)

    try:
        await callback_query.message.edit_text(
            f"Выберите длительность тренировки: {format_duration(duration)}",
            reply_markup=get_training_duration_keyboard(duration, is_confirmed=True),
            parse_mode=None
        )
    except Exception as e:
        logging.error(f"Ошибка при редактировании сообщения: {e}")

    await state.set_state(TrainingFlow.generating)
    await generate_plan(callback_query.from_user.id, bot, state)
    await callback_query.answer()



@router.callback_query(lambda c: c.data.startswith("duration_change_"))
async def process_duration_change(callback_query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current_duration = data.get("training_duration_minutes", 60)
    change = int(callback_query.data.split("_")[2])
    new_duration = max(10, min(240, current_duration + change))

    await state.update_data(
        training_duration_minutes=new_duration,
        training_duration=format_duration(new_duration)
    )

    try:
        await callback_query.message.edit_text(
            f"Выберите длительность тренировки: {format_duration(new_duration)}",
            reply_markup=get_training_duration_keyboard(new_duration),
            parse_mode=None
        )
    except Exception as e:
        logging.error(f"Ошибка при редактировании сообщения: {e}")

    await callback_query.answer()



@router.callback_query(lambda c: c.data and c.data.startswith("duration_"))
async def process_duration(callback_query: CallbackQuery, state: FSMContext, bot: Bot):
    duration = callback_query.data.split("_", 1)[1]
    await state.update_data(training_duration=duration)
    await callback_query.message.edit_reply_markup(reply_markup=get_training_duration_keyboard(duration))
    await state.set_state(TrainingFlow.generating)
    await generate_plan(callback_query.from_user.id, bot, state)
    await callback_query.answer()



@router.callback_query(lambda c: c.data == "begin")
async def process_begin_callback(callback_query: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(UserRegistration.name)
    await state.update_data(
        training_details={},
        training_types=[],
        training_duration=None,
        name=None
    )
    await callback_query.message.answer("Как я могу к тебе обращаться?", parse_mode=None)
    await callback_query.answer()


@router.callback_query(lambda c: c.data == "get_training")
async def process_get_training_callback(callback_query: CallbackQuery, bot: Bot, state: FSMContext):
    user_id = callback_query.from_user.id

    if not await is_user_registered(user_id):
        await callback_query.message.answer(
            "🚨 Для получения плана тренировки нужно завершить регистрацию через /begin",
            parse_mode=None
        )
        await callback_query.answer()
        return

    async with get_db() as conn:
        user = await conn.fetchrow("""
            SELECT name, gender, age, height, weight, goal FROM users WHERE user_id = $1
        """, user_id)

    if not user:
        await callback_query.message.answer("🚨 Сначала зарегистрируйтесь через /begin", parse_mode=None)
        await callback_query.answer()
        return

    await state.clear()
    await state.set_state(TrainingFlow.location)
    await state.update_data(
        name=user["name"],
        gender=user["gender"],
        age=user["age"],
        height=user["height"],
        weight=user["weight"],
        goal=user["goal"],
        training_types=[],
        training_details={},
        training_duration=None,
        location=None
    )

    await callback_query.message.answer(
        f"🏋️ {user['name']}, где сегодня пройдет твоя тренировка?",
        reply_markup=get_training_location_keyboard(),
        parse_mode=None
    )
    await callback_query.answer()
    await update_user_activity(user_id)


async def ask_next_detail(message: Message, bot: Bot, state: FSMContext):
    data = await state.get_data()
    index = data.get("current_training_index", 0)
    training_types = data.get("training_types", [])

    if index >= len(training_types):
        await state.set_state(TrainingFlow.duration)
        await state.update_data(
            training_duration_minutes=60,
            training_duration=format_duration(60)
        )
        await bot.send_message(
            message.chat.id,
            f"Выберите длительность тренировки: {format_duration(60)}",
            reply_markup=get_training_duration_keyboard(60),
            parse_mode=None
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
        await bot.send_message(message.chat.id, "Кардио 🚴 Уровень интенсивности:", reply_markup=get_intensity_keyboard())
    elif current_training == "Силовая":
        await bot.send_message(message.chat.id, "Силовая 💪 Целевые мышцы:", reply_markup=get_muscle_groups_keyboard())
    elif current_training == "Full-body":
        await bot.send_message(message.chat.id, "Full-body 🤸‍♀️ Уровень нагрузки:", reply_markup=get_functional_level_keyboard(), parse_mode = None)
    elif current_training == "Растяжка":
        await bot.send_message(message.chat.id, "Растяжка 🧘‍♀️ Группы мышц:", reply_markup=get_stretching_groups_keyboard())


async def update_training_detail(callback_query: CallbackQuery, state: FSMContext, bot: Bot, key: str, value: str, keyboard_func):
    data = await state.get_data()
    current = data.get("current_training")
    training_details = data.get("training_details", {})
    training_details[current] = {key: value}

    await state.update_data(
        training_details=training_details,
        current_training_index=data.get("current_training_index", 0) + 1
    )

    await callback_query.message.edit_reply_markup(reply_markup=keyboard_func(value))
    await ask_next_detail(callback_query.message, bot, state)
    await callback_query.answer()


@router.callback_query(lambda c: c.data.startswith("intensity_"))
async def process_intensity(callback_query: CallbackQuery, state: FSMContext):
    selected = callback_query.data.split("_", 1)[1]
    await state.update_data(selected_detail_value=selected)

    await callback_query.message.edit_reply_markup(
        reply_markup=get_intensity_keyboard(selected)
    )
    await callback_query.answer()


@router.callback_query(lambda c: c.data.startswith("muscle_"))
async def process_muscle(callback_query: CallbackQuery, state: FSMContext, bot: Bot):
    muscle = callback_query.data.split("_", 1)[1]
    data = await state.get_data()
    selected_values = data.get("selected_detail_value") or []

    if muscle in selected_values:
        selected_values.remove(muscle)
    else:
        selected_values.append(muscle)

    await state.update_data(selected_detail_value=selected_values)
    await callback_query.message.edit_reply_markup(
        reply_markup=get_muscle_groups_keyboard(selected_values)
    )
    await callback_query.answer()


@router.callback_query(lambda c: c.data.startswith("level_"))
async def process_level(callback_query: CallbackQuery, state: FSMContext):
    selected = callback_query.data.split("_", 1)[1]
    await state.update_data(selected_detail_value=selected)

    await callback_query.message.edit_reply_markup(
        reply_markup=get_functional_level_keyboard(selected)
    )
    await callback_query.answer()


@router.callback_query(lambda c: c.data.startswith("stretching_"))
async def process_stretching(callback_query: CallbackQuery, state: FSMContext):
    selected = callback_query.data.split("_", 1)[1]
    data = await state.get_data()
    selected_values = data.get("selected_detail_value") or []

    if selected in selected_values:
        selected_values.remove(selected)
    else:
        selected_values.append(selected)

    await state.update_data(selected_detail_value=selected_values)
    await callback_query.message.edit_reply_markup(
        reply_markup=get_stretching_groups_keyboard(selected_values)
    )
    await callback_query.answer()


@router.callback_query(lambda c: c.data == "details_ready")
async def process_details_ready(callback_query: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    training = data.get("current_training")
    training_details = data.get("training_details", {})
    selected = data.get("selected_detail_value")

    if training == "Кардио":
        training_details[training] = {"intensity": selected}
    elif training == "Full-body":
        training_details[training] = {"level": selected}
    else:
        training_details[training] = {"muscle_groups": selected}

    await state.update_data(
        training_details=training_details,
        current_training_index=data.get("current_training_index", 0) + 1,
        selected_detail_value=None
    )

    await ask_next_detail(callback_query.message, bot, state)
    await callback_query.answer()



async def generate_plan(user_id: int, bot: Bot, state: FSMContext):

    # # 🔌 Заглушка для отключения генерации
    # await safe_send(bot, user_id, 'send_message',
    #                 text="⚠️ Генерация временно недоступна. Попробуйте позже.",
    #                 parse_mode=None)
    # return
    data = await state.get_data()

    settings = await get_rate_limit_settings()
    if settings and settings['is_active']:
        request_count = await get_user_request_count(user_id)
        if request_count >= settings['max_requests_per_day']:
            await safe_send(bot, user_id, 'send_message',
                            text=f"🚫 Вы достигли дневного лимита запросов ({settings['max_requests_per_day']} в день).\n"
                                 "Попробуйте завтра или обратитесь к администратору.",
                            parse_mode=None)
            return

    required_fields = ['name', 'gender', 'age', 'height', 'weight', 'goal']
    missing_fields = [field for field in required_fields if not data.get(field)]

    if missing_fields:
        from app.services.database import get_user_with_client
        db_user = await get_user_with_client(user_id)
        if db_user:
            for field in missing_fields:
                if db_user.get(field):
                    await state.update_data(**{field: db_user[field]})
            data = await state.get_data()
            missing_fields = [field for field in required_fields if not data.get(field)]

    if missing_fields:
        await safe_send(bot, user_id, 'send_message',
                        text=f"❌ Отсутствуют данные: {', '.join(missing_fields)}",
                        parse_mode=None)
        return

    generating_msg = None
    try:
        logging.warning(f"[generate_plan] user_id={user_id} session_data={data}")

        generating_msg = await safe_send(bot, user_id, 'send_message',
                                         text="🔄 Генерация вашего персонального плана тренировки...\nЭто займет несколько секунд.",
                                         parse_mode=None)

        await safe_send(bot, user_id, 'send_chat_action', action="typing")

        # Подготовка данных
        name = data.get("name")
        gender = data.get("gender")
        age = data.get("age")
        height = data.get("height")
        weight = data.get("weight")
        goal = data.get("goal")
        duration = data.get("training_duration", "60 мин")
        training_types = data.get("training_types", [])
        training_details = data.get("training_details", {})
        location = data.get("location", "спортзале")
        client_name = data.get("client_name", "тренера")

        details_description = []

        for ttype, details in training_details.items():
            desc = f"- {ttype}: "
            if ttype == "Кардио":
                desc += f"интенсивность {details.get('intensity', 'не указана')}"
            elif ttype == "Full-body":
                desc += f"уровень: {details.get('level', 'не указан')}"
            elif ttype in ["Силовая", "Растяжка"]:
                muscles = details.get("muscle_groups", [])
                if isinstance(muscles, list):
                    muscles_str = ", ".join(muscles)
                else:
                    muscles_str = str(muscles)
                desc += f"группы мышц: {muscles_str}"
            details_description.append(desc)
        training_details_str = '\n'.join(details_description)

        plan = await get_training_plan_from_gpt(
            user_id,
            name, gender, age, height, weight, goal,
            duration, training_types, training_details_str,
            location, client_name
        )

        if not plan or not isinstance(plan, str):
            logging.error("[generate_plan] GPT вернул None или не строку")
            await safe_send(bot, user_id, 'send_message',
                            text="❌ Не удалось сгенерировать план. Попробуйте позже.",
                            parse_mode=None)
            return

        try:
            if generating_msg:
                await bot.delete_message(chat_id=user_id, message_id=generating_msg.message_id)
        except Exception as e:
            logging.error(f"Ошибка удаления сообщения генерации: {e}")

        if not await safe_send(bot, user_id, 'send_message',
                               text=plan,
                               parse_mode=ParseMode.HTML):
            await safe_send(bot, user_id, 'send_message',
                            text=f"🏆 Ваш персональный план:\n\n{plan}",
                            parse_mode=None)

        # Загружаем клавиатуру один раз
        post_keyboard = await get_post_generation_keyboard(user_id)

        async with get_db() as conn:
            client_data = await conn.fetchrow("""
                SELECT c.contact_message, c.contact_photo_id
                FROM users u
                LEFT JOIN clients c ON u.client_id = c.id
                WHERE u.user_id = $1
            """, user_id)

        if client_data:
            contact_msg = client_data['contact_message'] or None
            contact_photo = client_data['contact_photo_id'] or None

            if contact_msg and contact_photo:
                await safe_send(bot, user_id, 'send_photo',
                                photo=contact_photo,
                                caption=contact_msg,
                                reply_markup=post_keyboard,
                                parse_mode=None)
            elif contact_msg:
                await safe_send(bot, user_id, 'send_message',
                                text=contact_msg,
                                reply_markup=post_keyboard,
                                parse_mode=None)
            elif contact_photo:
                await safe_send(bot, user_id, 'send_photo',
                                photo=contact_photo,
                                reply_markup=post_keyboard,
                                parse_mode=None)
            else:
                pass
        else:
            pass

        await increment_client_request_counters(user_id)
        await update_user_activity(user_id)

    except Exception as e:
        logging.error(f"Критическая ошибка в generate_plan: {e}")
        try:
            if generating_msg:
                await bot.delete_message(chat_id=user_id, message_id=generating_msg.message_id)
            await safe_send(bot, user_id, 'send_message',
                            text="❌ Произошла ошибка при генерации плана. Попробуйте еще раз.",
                            reply_markup=await get_post_generation_keyboard(user_id),
                            parse_mode=None)
        except Exception as e:
            logging.error(f"Ошибка отправки сообщения об ошибке: {e}")





def register_handlers(dp: Dispatcher) -> None:
    """Регистрация обработчиков"""
    dp.include_router(router)