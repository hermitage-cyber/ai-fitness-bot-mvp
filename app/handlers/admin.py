from aiogram import types
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from app.utils.states import AdminStates
from app.services.database import get_rate_limit_settings, toggle_rate_limit
from aiogram import Router

import logging
import re
from typing import Optional

from aiogram import F, types, Dispatcher, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.enums import ParseMode
from app.handlers.training import generate_plan

from config import ADMIN_PASSWORD
from app.utils.states import AdminStates, ClientRegistration, UserState, TrainingFlow
from app.services.database import (
    get_db,
    get_client_by_id,
    update_client_logo,
    generate_encoded_id,
    get_rate_limit_settings,
    toggle_rate_limit,
    is_user_registered,
    update_client_encoded_id
)
from app.utils.keyboards import (
    get_gender_keyboard,
    get_training_location_keyboard,
    get_training_duration_keyboard,
    get_admin_panel_keyboard
)


admin_router = Router()

@admin_router.callback_query(lambda c: c.data == "admin")
async def admin_panel(callback: CallbackQuery):
    user_id = callback.from_user.id
    if not is_admin(user_id):
        logging.warning(f"User {user_id} tried to access admin panel")
        await callback.answer("❌ Доступ запрещен", show_alert=True)
        return

    logging.info(f"Admin panel accessed by {user_id}")
    settings = await get_rate_limit_settings()
    limit_status = "🟢 Вкл" if settings['is_active'] else "🔴 Выкл"

    keyboard = get_admin_panel_keyboard(limit_status)

    await callback.message.edit_text("Панель администратора:", reply_markup=keyboard)
    await callback.answer()

@admin_router.message(Command("admin"))
async def admin_command(message: types.Message, state: FSMContext):
    data = await state.get_data()
    if data.get("is_verified_admin"):
        await show_admin_panel(message)
    else:
        await state.set_state(AdminStates.waiting_admin_password)
        await message.answer("🔐 Введите пароль администратора:", parse_mode=None)


@admin_router.message(AdminStates.waiting_admin_password)
async def process_admin_password(message: types.Message, state: FSMContext):
    if message.text.strip() == ADMIN_PASSWORD:
        await state.update_data(is_verified_admin=True)
        await state.set_state(None)  # <- вот это ключевое изменение
        await message.answer("✅ Пароль верный. Вы получили доступ к панели администратора.\nВведите команду /admin", parse_mode=None)
    else:
        await message.answer("❌ Неверный пароль. Попробуйте снова:", parse_mode=None)



async def show_admin_panel(message: types.Message):
    settings = await get_rate_limit_settings()
    limit_status = "🟢 Вкл" if settings['is_active'] else "🔴 Выкл"

    keyboard = get_admin_panel_keyboard(limit_status)

    await message.answer("Панель администратора:", reply_markup=keyboard, parse_mode=None)


@admin_router.message(AdminStates.waiting_client_id_for_info)
async def get_client_info(message: types.Message, state: FSMContext, bot: Bot):
    try:
        client_id = int(message.text)
        async with get_db() as conn:
            client = await conn.fetchrow("SELECT * FROM clients WHERE id = $1", client_id)

        if not client:
            await message.answer("❌ Клиент с таким ID не найден", parse_mode=None)
            await state.clear()
            return

        client_dict = dict(client)
        bot_username = (await bot.get_me()).username
        encoded_id = client_dict.get('encoded_id', '')

        if not encoded_id:
            encoded_id = generate_encoded_id(client_id)
            async with get_db() as conn:
                await conn.execute("UPDATE clients SET encoded_id = $1 WHERE id = $2", encoded_id, client_id)

        invite_link = f"https://t.me/{bot_username}?start={encoded_id}"
        qr_code_url = f"https://api.qrserver.com/v1/create-qr-code/?size=200x200&data={invite_link}"

        info_message = (
            f"📊 Информация о клиенте:\n\n"
            f"ID: {client_dict['id']}\n"
            f"Имя: {client_dict.get('name', 'не указано')}\n"
            f"Телефон: {client_dict.get('phone', 'не указан')}\n"
            f"Email: {client_dict.get('email', 'не указан')}\n"
            f"Персональная ссылка: {invite_link}\n\n"
            f"Стартовое сообщение: {client_dict.get('start_message', 'не установлено')}\n"
            f"Контактное сообщение: {client_dict.get('contact_message', 'не установлено')}\n"
            f"Всего запросов: {client_dict.get('total_requests', 0)}\n"
            f"Запросов за сегодня: {client_dict.get('today_requests', 0)}\n"
        )

        await message.answer(info_message, parse_mode=None)

        try:
            await message.answer_photo(
                photo=qr_code_url,
                caption="QR-код для приглашения",
                parse_mode=None
            )
        except Exception as e:
            logging.error(f"Ошибка отправки QR-кода: {e}")
            await message.answer(f"QR-код: {qr_code_url}", parse_mode=None)

        if client_dict.get('logo_file_id'):
            try:
                await message.answer_photo(
                    photo=client_dict['logo_file_id'],
                    caption="Логотип клиента",
                    parse_mode=None
                )
            except Exception as e:
                logging.error(f"Ошибка отправки логотипа: {e}")
                await message.answer("❌ Не удалось отправить логотип", parse_mode=None)

        if client_dict.get('contact_photo_id'):
            try:
                await message.answer_photo(
                    photo=client_dict['contact_photo_id'],
                    caption="Рекламное фото клиента",
                    parse_mode=None
                )
            except Exception as e:
                logging.error(f"Ошибка отправки рекламного фото: {e}")
                await message.answer("❌ Не удалось отправить рекламное фото", parse_mode=None)

    except ValueError:
        await message.answer("❌ Неверный формат ID. Введите число", parse_mode=None)
    except Exception as e:
        logging.error(f"Ошибка получения информации о клиенте: {str(e)}")
        await message.answer("❌ Произошла ошибка при получении информации", parse_mode=None)
    finally:
        await state.clear()

@admin_router.callback_query(lambda c: c.data.startswith("goal_"))
async def process_goal(callback_query: CallbackQuery, bot: Bot, state: FSMContext):
    user_id = callback_query.from_user.id
    goal = callback_query.data.split("_", 1)[1].capitalize()

    # Обновляем только цель
    await state.update_data(goal=goal)

    # Получаем всё, что ввёл пользователь
    data = await state.get_data()
    required_fields = ['name', 'gender', 'age', 'height', 'weight', 'goal']
    missing = [f for f in required_fields if not data.get(f)]

    if missing:
        await bot.send_message(user_id, f"❌ Не удалось завершить регистрацию. Не хватает: {', '.join(missing)}")
        return

    # Перезаписываем данные в БД (в том числе обновляем старую запись)
    async with get_db() as conn:
        try:
            await conn.execute("""
                INSERT INTO users (user_id, name, gender, age, height, weight, goal, is_registered)
                VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE)
                ON CONFLICT(user_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    gender = EXCLUDED.gender,
                    age = EXCLUDED.age,
                    height = EXCLUDED.height,
                    weight = EXCLUDED.weight,
                    goal = EXCLUDED.goal,
                    is_registered = TRUE
            """,
                               user_id,
                               data.get("name"),
                               data.get("gender"),
                               data.get("age"),
                               data.get("height"),
                               data.get("weight"),
                               data.get("goal")
                               )
        except Exception as e:
            logging.error(f"Ошибка сохранения данных пользователя: {e}")
            await bot.send_message(user_id, "❌ Ошибка при сохранении данных. Попробуйте ещё раз.", parse_mode = None)
            return

    # Отправляем подтверждение и переходим к следующему шагу
    await bot.send_message(
        user_id,
        f"✅ Регистрация завершена!\n"
        f"▪ Имя: {data['name']}\n"
        f"▪ Пол: {data['gender']}\n"
        f"▪ Возраст: {data['age']}\n"
        f"▪ Рост: {data['height']} см\n"
        f"▪ Вес: {data['weight']} кг\n"
        f"▪ Цель: {data['goal']}\n\n"
        f"🏋️ {data['name']}, где сегодня пройдет твоя тренировка?",
        reply_markup=get_training_location_keyboard(),
        parse_mode=None
    )

    await state.set_state(TrainingFlow.location)
    await callback_query.answer()



def is_admin(user_id: int) -> bool:
    """Проверка, является ли пользователь администратором"""
    return True  # Для тестирования разрешаем всем

@admin_router.callback_query(lambda c: c.data == "admin_set_logo")
async def ask_client_id_for_logo(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_client_id_for_logo)
    await callback.message.answer("Введите ID клиента для установки логотипа:", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_set_start_msg")
async def ask_client_id_for_start_msg(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_start_message)
    await callback.message.answer("Введите ID клиента и стартовое сообщение в формате:\nID|Сообщение", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_set_contact_msg")
async def ask_client_id_for_contact_msg(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_contact_message)
    await callback.message.answer("Введите ID клиента и контактное сообщение в формате:\nID|Сообщение", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_client_reg")
async def start_admin_client_reg(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ClientRegistration.name)
    await callback.message.answer("Введите имя нового клиента:", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_set_contact_photo")
async def ask_client_id_for_contact_photo(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_client_id_for_contact_photo)
    await callback.message.answer("Введите ID клиента для установки рекламного фото:", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_list_clients")
async def list_all_clients(callback: CallbackQuery):
    async with get_db() as conn:
        clients = await conn.fetch("SELECT id, name FROM clients ORDER BY id")
    if not clients:
        await callback.message.answer("❌ Клиенты не найдены.", parse_mode=None)
    else:
        response = "📋 Список клиентов:\n\n" + "\n".join(
            [f"{c['id']}. {c['name']}" for c in clients]
        )
        await callback.message.answer(response, parse_mode=None)

    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_get_client_info")
async def ask_client_id_for_info(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_client_id_for_info)
    await callback.message.answer("Введите ID клиента для получения информации:", parse_mode=None)
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "admin_toggle_rate_limit")
async def ask_toggle_rate_limit(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_rate_limit_toggle)
    settings = await get_rate_limit_settings()
    status = "включено" if settings['is_active'] else "выключено"
    await callback.message.answer(
        f"Текущий статус ограничений: {status}\n"
        f"Лимит запросов: {settings['max_requests_per_day']} в день\n\n"
        "Введите 'on' чтобы включить или 'off' чтобы выключить ограничения:"
    )
    await callback.answer()

@admin_router.callback_query(lambda c: c.data == "post_new_plan")
async def process_post_new_plan(callback_query: CallbackQuery):
    if not await is_user_registered(callback_query.from_user.id):
        await callback_query.message.answer(
            "🚨 Сначала завершите регистрацию через /begin",
            parse_mode=None
        )
        await callback_query.answer()
        return

    await generate_plan(callback_query.from_user.id)
    await callback_query.answer()


@admin_router.message(AdminStates.waiting_rate_limit_toggle)
async def set_rate_limit_mode(message: types.Message, state: FSMContext):
    text = message.text.strip().lower()

    if text not in ["on", "off"]:
        await message.answer("❌ Введите 'on' или 'off'")
        return

    new_status = True if text == "on" else False
    await toggle_rate_limit(new_status)

    status_label = "🟢 Вкл" if new_status else "🔴 Выкл"
    await message.answer(f"✅ Ограничение запросов теперь: {status_label}")

    await state.clear()


@admin_router.message(AdminStates.waiting_start_message)
async def set_start_message(message: types.Message, state: FSMContext):
    try:
        client_id, text = message.text.split("|", 1)
        async with get_db() as conn:
            await conn.execute(
                "UPDATE clients SET start_message = $1 WHERE id = $2",
                text.strip(), int(client_id.strip())
            )
        await message.answer("✅ Стартовое сообщение обновлено.", parse_mode=None)
    except Exception as e:
        logging.error(f"[set_start_message] Ошибка: {e}")
        await message.answer("❌ Неверный формат. Используйте: ID|Сообщение", parse_mode=None)
    await state.clear()


@admin_router.message(AdminStates.waiting_contact_message)
async def set_contact_message(message: types.Message, state: FSMContext):
    try:
        client_id, text = message.text.split("|", 1)
        async with get_db() as conn:
            await conn.execute(
                "UPDATE clients SET contact_message = $1 WHERE id = $2",
                text.strip(), int(client_id.strip())
            )
        await message.answer("✅ Контактное сообщение обновлено")
    except Exception as e:
        logging.error(f"[set_contact_message] Ошибка: {e}")
        await message.answer("❌ Неверный формат. Используйте: ID|Сообщение")
    await state.clear()


@admin_router.message(AdminStates.waiting_client_id_for_logo)
async def set_client_logo_step_1(message: types.Message, state: FSMContext):
    try:
        client_id = int(message.text.strip())
        await state.update_data(client_id=client_id)
        await message.answer("Теперь отправьте изображение логотипа (фото):", parse_mode=None)
        await state.set_state(AdminStates.waiting_logo_upload)
    except ValueError:
        await message.answer("❌ Введите корректный ID клиента (число).", parse_mode=None)


@admin_router.message(AdminStates.waiting_logo_upload, F.photo)
async def set_client_logo_step_2(message: types.Message, state: FSMContext):
    data = await state.get_data()
    client_id = data.get("client_id")

    if not client_id:
        await message.answer("❌ Не найден ID клиента. Начните заново.")
        await state.clear()
        return

    try:
        file_id = message.photo[-1].file_id
        async with get_db() as conn:
            await conn.execute(
                "UPDATE clients SET logo_file_id = $1 WHERE id = $2",
                file_id, client_id
            )
        await message.answer("✅ Логотип успешно обновлён.", parse_mode=None)
    except Exception as e:
        logging.error(f"[set_client_logo_step_2] Ошибка: {e}")
        await message.answer("❌ Ошибка при сохранении логотипа.")
    await state.clear()


@admin_router.message(AdminStates.waiting_client_id_for_contact_photo)
async def set_client_contact_photo_step_1(message: types.Message, state: FSMContext):
    try:
        client_id = int(message.text.strip())
        await state.update_data(client_id=client_id)
        await message.answer("Теперь отправьте изображение рекламного фото:", parse_mode=None)
        await state.set_state(AdminStates.waiting_contact_photo_upload)
    except ValueError:
        await message.answer("❌ Введите корректный ID клиента (число).", parse_mode=None)


@admin_router.message(AdminStates.waiting_contact_photo_upload, F.photo)
async def set_client_contact_photo_step_2(message: types.Message, state: FSMContext):
    data = await state.get_data()
    client_id = data.get("client_id")

    if not client_id:
        await message.answer("❌ Не найден ID клиента. Начните заново.", parse_mode=None)
        await state.clear()
        return

    try:
        file_id = message.photo[-1].file_id
        async with get_db() as conn:
            await conn.execute(
                "UPDATE clients SET contact_photo_id = $1 WHERE id = $2",
                file_id, client_id
            )
        await message.answer("✅ Рекламное фото успешно обновлено.", parse_mode=None)
    except Exception as e:
        logging.error(f"[set_client_contact_photo_step_2] Ошибка: {e}")
        await message.answer("❌ Ошибка при сохранении фото.", parse_mode=None)
    await state.clear()



@admin_router.message(ClientRegistration.name)
async def process_client_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(ClientRegistration.phone)
    await message.answer("Введите номер телефона клиента:", parse_mode=None)


@admin_router.message(ClientRegistration.phone)
async def process_client_phone(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.text.strip())
    await state.set_state(ClientRegistration.email)
    await message.answer("Введите email клиента (или - если не требуется):", parse_mode=None)


@admin_router.message(ClientRegistration.email)
async def process_client_email(message: types.Message, state: FSMContext):
    data = await state.get_data()
    name = data.get("name")
    phone = data.get("phone")
    email = message.text.strip()

    try:
        async with get_db() as conn:
            row = await conn.fetchrow("""
                INSERT INTO clients (name, phone, email, encoded_id)
                VALUES ($1, $2, $3, $4)
                RETURNING id
            """, name, phone, email if email != "-" else None, "TEMP")
            client_id = row["id"]

        encoded_id = await update_client_encoded_id(client_id)
        # Генерируем и обновляем encoded_id
        encoded_id = update_client_encoded_id(client_id)

        await message.answer(
            f"✅ Клиент зарегистрирован!\nID: {client_id}\nEncoded ID: {encoded_id}",
            parse_mode=None
        )

    except Exception as e:
        logging.error(f"[client_registration] Ошибка: {e}")
        await message.answer("❌ Ошибка при регистрации клиента.", parse_mode=None)

    await state.clear()


@admin_router.callback_query(lambda c: c.data == "admin_stats")
async def ask_client_id_for_stats(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_token_stats_client_id)
    await callback.message.answer("Введите ID клиента для получения статистики или 0 для всех клиентов:")
    await callback.answer()


@admin_router.message(AdminStates.waiting_token_stats_client_id)
async def show_token_stats(message: types.Message, state: FSMContext):
    try:
        client_id = int(message.text.strip())

        async with get_db() as conn:
            if client_id == 0:
                rows = await conn.fetch("""
                    SELECT 
                        SUM(prompt_tokens) AS prompt,
                        SUM(completion_tokens) AS completion,
                        SUM(total_tokens) AS total,
                        ROUND(SUM(cost_rub)::NUMERIC, 4) AS cost
                    FROM token_usage
                    WHERE created_at::date = CURRENT_DATE
                """)
            else:
                rows = await conn.fetch("""
                    SELECT 
                        SUM(prompt_tokens) AS prompt,
                        SUM(completion_tokens) AS completion,
                        SUM(total_tokens) AS total,
                        ROUND(SUM(cost_rub)::NUMERIC, 4) AS cost
                    FROM token_usage
                    WHERE client_id = $1 AND created_at::date = CURRENT_DATE
                """, client_id)
        row = rows[0]
        if row["total"] is None:
            await message.answer("📭 Сегодня ещё не было запросов.", parse_mode = None)
        else:
            await message.answer(
                f"📊 Статистика за сегодня:\n\n"
                f"🔹 Входящие токены: {row['prompt']}\n"
                f"🔹 Исходящие токены: {row['completion']}\n"
                f"🔹 Всего токенов: {row['total']}\n"
                f"💰 Стоимость: {row['cost']} ₽"
            , parse_mode = None)
    except Exception as e:
        logging.error(f"[show_token_stats] Ошибка: {e}")
        await message.answer("❌ Ошибка при получении статистики.", parse_mode = None)
    finally:
        await state.clear()
