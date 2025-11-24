# states.py
from aiogram.fsm.state import State, StatesGroup

# состояния регистрации
class UserRegistration(StatesGroup):
    name = State()
    gender = State()
    age = State()
    height = State()
    weight = State()
    goal = State()

# состояния тренировки
class TrainingFlow(StatesGroup):
    location = State()
    training_type = State()
    training_detail = State()
    duration = State()
    generating = State()


# Состояния пользователя
class UserState:
    REGISTRATION = 1
    TRAINING_TYPE = 2
    TRAINING_DETAILS = 3
    TRAINING_DURATION = 4
    GENERATE_PLAN = 5
    GET_TRAINING = 6


# Добавляем класс состояний для регистрации клиента
class ClientRegistration(StatesGroup):
    name = State()
    phone = State()
    email = State()


# админские команды

class AdminStates(StatesGroup):
    waiting_logo = State()
    waiting_client_id_for_logo = State()
    waiting_logo_upload = State()

    waiting_start_message = State()
    waiting_contact_message = State()

    waiting_contact_photo = State()
    waiting_client_id_for_contact_photo = State()
    waiting_contact_photo_upload = State()

    waiting_client_name = State()
    waiting_client_phone = State()
    waiting_client_email = State()

    waiting_client_id_for_info = State()
    waiting_rate_limit_toggle = State()

    waiting_admin_password = State()

    waiting_token_stats_client_id = State()