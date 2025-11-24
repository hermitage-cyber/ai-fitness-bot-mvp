# keyboards.py
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from app.services.database import get_user_with_client
from app.services.database import get_db
import re

DEFAULT_CONTACT_URL = "https://t.me/+GqUnOTVmMFpjZGE6"

def escape_markdown(text: str) -> str:
    """
    Экранирует специальные символы для корректного использования MarkdownV2
    """
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return re.sub(f"([{re.escape(escape_chars)}])", r"\\\1", text)

def get_gender_keyboard(selected_gender=None):
    builder = InlineKeyboardBuilder()
    genders = ["Мужчина", "Женщина"]
    for gender in genders:
        text = f"✅ {gender}" if gender == selected_gender else gender
        builder.add(InlineKeyboardButton(text=text, callback_data=f"gender_{gender}"))
    builder.adjust(2)
    return builder.as_markup()

def get_goal_keyboard(selected_goal=None):
    builder = InlineKeyboardBuilder()
    goals = ["Похудение", "Набор массы", "Поддержание формы"]
    for goal in goals:
        text = f"✅ {goal}" if goal == selected_goal else goal
        builder.add(InlineKeyboardButton(text=text, callback_data=f"goal_{goal}"))
    builder.adjust(2)
    return builder.as_markup()


def get_training_location_keyboard(selected_location=None):
    builder = InlineKeyboardBuilder()
    locations = ["В спортзале", "Дома", "На улице"]
    for location in locations:
        text = f"✅ {location}" if location == selected_location else location
        builder.add(InlineKeyboardButton(text=text, callback_data=f"location_{location}"))
    builder.adjust(2)
    return builder.as_markup()


def get_training_type_keyboard(selected_types=None):
    if selected_types is None:
        selected_types = []
    builder = InlineKeyboardBuilder()
    trainings = ["Кардио", "Силовая", "Full-body", "Растяжка"]
    for training in trainings:
        text = f"✅ {training}" if training in selected_types else training
        builder.add(InlineKeyboardButton(text=text, callback_data=f"training_{training}"))
    if selected_types:
        builder.add(InlineKeyboardButton(text="🚀 Готово", callback_data="training_ready"))
    builder.adjust(2)
    return builder.as_markup()


def get_intensity_keyboard(selected_intensity=None):
    builder = InlineKeyboardBuilder()
    intensities = ["Легкая", "Средняя", "Высокая"]

    for intensity in intensities:
        is_selected = intensity == selected_intensity
        text = f"✅ {intensity}" if is_selected else intensity
        builder.add(InlineKeyboardButton(text=text, callback_data=f"intensity_{intensity}"))

    # Добавляем кнопку "Готово"
    if selected_intensity:
        builder.add(InlineKeyboardButton(text="⏩ Далее", callback_data="details_ready"))

    builder.adjust(2)
    return builder.as_markup()


def get_muscle_groups_keyboard(selected_muscles=None):
    if selected_muscles is None:
        selected_muscles = []

    builder = InlineKeyboardBuilder()
    muscles = ["Комплексная", "Верх тела", "Низ тела", "Кор"]

    for muscle in muscles:
        is_selected = muscle in selected_muscles
        text = f"✅ {muscle}" if is_selected else muscle
        builder.add(InlineKeyboardButton(text=text, callback_data=f"muscle_{muscle}"))

    if selected_muscles:
        builder.add(InlineKeyboardButton(text="⏩ Далее", callback_data="details_ready"))

    builder.adjust(2)
    return builder.as_markup()


def get_functional_level_keyboard(selected_level=None):
    builder = InlineKeyboardBuilder()
    levels = ["Легкая", "Средняя", "Высокая"]

    for level in levels:
        is_selected = level == selected_level
        text = f"✅ {level}" if is_selected else level
        builder.add(InlineKeyboardButton(text=text, callback_data=f"level_{level}"))

    if selected_level:
        builder.add(InlineKeyboardButton(text="⏩ Далее", callback_data="details_ready"))

    builder.adjust(2)
    return builder.as_markup()


def get_stretching_groups_keyboard(selected_groups=None):
    if selected_groups is None:
        selected_groups = []

    builder = InlineKeyboardBuilder()
    groups = ["Комплексная", "Спина", "Ноги", "Суставная"]

    for group in groups:
        is_selected = group in selected_groups
        text = f"✅ {group}" if is_selected else group
        builder.add(InlineKeyboardButton(text=text, callback_data=f"stretching_{group}"))

    if selected_groups:
        builder.add(InlineKeyboardButton(text="⏩ Далее", callback_data="details_ready"))

    builder.adjust(2)
    return builder.as_markup()


def get_training_duration_keyboard(current_duration_minutes=60, is_confirmed=False):
    """Создает клавиатуру для выбора длительности тренировки"""
    builder = InlineKeyboardBuilder()

    # Кнопки изменения времени
    builder.add(InlineKeyboardButton(text="🔽 -30 мин", callback_data="duration_change_-30"))
    builder.add(InlineKeyboardButton(text="🔽 -10 мин", callback_data="duration_change_-10"))
    builder.add(InlineKeyboardButton(text="🔼 +10 мин", callback_data="duration_change_+10"))
    builder.add(InlineKeyboardButton(text="🔼 +30 мин", callback_data="duration_change_+30"))

    # Кнопка подтверждения - показываем галочку только после подтверждения
    confirm_text = "✅ Подтверждено" if is_confirmed else "Подтвердить"
    builder.add(InlineKeyboardButton(text=confirm_text, callback_data="duration_confirm"))

    builder.adjust(4, 1)  # 4 кнопки в первом ряду, 1 во втором

    return builder.as_markup()


# def get_change_data_keyboard() -> object:
#     builder = InlineKeyboardBuilder()
#     builder.add(InlineKeyboardButton(text="Изменить данные о пользователе", callback_data="change_user_data"))
#     builder.add(InlineKeyboardButton(text="Изменить типы тренировок", callback_data="change_training_types"))
#     builder.adjust(1)
#     return builder.as_markup()



async def get_post_generation_keyboard(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    # Получаем данные клиента
    async with get_db() as conn:
        client_data = await conn.fetchrow("""
            SELECT c.contact_link
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE u.user_id = $1
        """, user_id)

    # Если клиент есть
    if client_data:
        contact_link = client_data.get("contact_link")

        # Если есть ссылка — кнопка "Свяжитесь с нами"
        if contact_link:
            builder.add(InlineKeyboardButton(
                text="📎 Свяжитесь с нами",
                url=contact_link
            ))

    else:
        # Пользователь не привязан — можно добавить кнопку со ссылкой на твой канал
        # Но в текущей логике — оставляем только "Новый план тренировки"
        pass

    # Кнопка "Новый план"
    builder.add(InlineKeyboardButton(
        text="Новый план тренировки",
        callback_data="get_training"
    ))

    builder.adjust(1)
    return builder.as_markup()


def get_admin_panel_keyboard(limit_status: str = "🟢 Вкл"):
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="Установить логотип", callback_data="admin_set_logo"))
    builder.add(InlineKeyboardButton(text="Установить стартовое сообщение", callback_data="admin_set_start_msg"))
    builder.add(InlineKeyboardButton(text="Установить контактное сообщение", callback_data="admin_set_contact_msg"))
    builder.add(InlineKeyboardButton(text="Установить рекламное фото", callback_data="admin_set_contact_photo"))
    builder.add(InlineKeyboardButton(text=f"Лимит запросов: {limit_status}", callback_data="admin_toggle_rate_limit"))
    builder.add(InlineKeyboardButton(text="Список всех клиентов", callback_data="admin_list_clients"))
    builder.add(InlineKeyboardButton(text="Информация о клиенте", callback_data="admin_get_client_info"))
    builder.add(InlineKeyboardButton(text="Зарегистрировать клиента", callback_data="admin_client_reg"))
    builder.add(InlineKeyboardButton(text="📊 Статистика токенов", callback_data="admin_stats"))  # 👈 новая кнопка
    builder.adjust(1)
    return builder.as_markup()

