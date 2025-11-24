from aiogram import Router, types, Dispatcher
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove
from app.utils.keyboards import get_gender_keyboard, get_goal_keyboard
from app.services.database import get_db
from app.utils.states import UserRegistration

router = Router()

@router.message(UserRegistration.name)
async def reg_name(message: Message, state: FSMContext):
    text = message.text.strip()
    if len(text) < 2 or len(text) > 50 or text.startswith("/"):
        await message.answer("❌ Имя должно быть от 2 до 50 символов и не начинаться с /", parse_mode=None)
        return
    await state.update_data(name=text)
    await state.set_state(UserRegistration.gender)
    await message.answer("Укажи свой пол:", reply_markup=get_gender_keyboard(), parse_mode=None)

@router.callback_query(lambda c: c.data.startswith("gender_"))
async def reg_gender(callback: types.CallbackQuery, state: FSMContext):
    gender = callback.data.split("_")[1]
    await state.update_data(gender=gender)
    await callback.message.edit_reply_markup(reply_markup=get_gender_keyboard(gender))
    await state.set_state(UserRegistration.age)
    await callback.message.answer("Сколько тебе лет?", reply_markup=ReplyKeyboardRemove(), parse_mode=None)
    await callback.answer()

@router.message(UserRegistration.age)
async def reg_age(message: Message, state: FSMContext):
    try:
        age = int(message.text)
        if age < 10 or age > 100:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректный возраст:", parse_mode=None)
        return
    await state.update_data(age=age)
    await state.set_state(UserRegistration.height)
    await message.answer("Твой рост в см?", parse_mode=None)

@router.message(UserRegistration.height)
async def reg_height(message: Message, state: FSMContext):
    try:
        height = int(message.text)
        if height < 100 or height > 250:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректный рост:", parse_mode=None)
        return
    await state.update_data(height=height)
    await state.set_state(UserRegistration.weight)
    await message.answer("Твой вес в кг?", parse_mode=None)

@router.message(UserRegistration.weight)
async def reg_weight(message: Message, state: FSMContext):
    try:
        weight = float(message.text.replace(",", "."))
        if weight < 20 or weight > 250:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введи корректный вес:", parse_mode=None)
        return
    await state.update_data(weight=weight)
    await state.set_state(UserRegistration.goal)
    await message.answer("Твоя цель?", reply_markup=get_goal_keyboard(), parse_mode=None)

@router.callback_query(lambda c: c.data.startswith("goal_"))
async def reg_goal(callback: types.CallbackQuery, state: FSMContext):
    goal = callback.data.split("_", 1)[1]
    await state.update_data(goal=goal.capitalize())

    user_data = await state.get_data()
    async with get_db() as conn:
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
        """, (
            callback.from_user.id,
            user_data["name"],
            user_data["gender"],
            user_data["age"],
            user_data["height"],
            user_data["weight"],
            user_data["goal"]
        ))

    await state.clear()
    await callback.message.answer(
        f"✅ Регистрация завершена! Теперь ты можешь получить персональный план с помощью /get_training",
        parse_mode=None
    )
    await callback.answer()



def register_handlers(dp: Dispatcher) -> None:
    """Регистрация обработчиков в диспетчере"""
    dp.include_router(router)