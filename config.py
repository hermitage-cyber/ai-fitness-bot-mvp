# config.py
import os



ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

# Режим работы бота (True - webhook, False - polling)
USE_WEBHOOK = os.getenv('USE_WEBHOOK', 'False').lower() == 'False'

# Настройки Webhook
WEBHOOK_HOST = os.getenv('WEBHOOK_HOST')  # Например, 'https://yourdomain.com'
WEBHOOK_PATH = os.getenv('WEBHOOK_PATH', '/webhook')
WEBHOOK_SECRET = os.getenv('WEBHOOK_SECRET', 'your_secret_key')
WEBHOOK_URL = f"{WEBHOOK_HOST}{WEBHOOK_PATH}"

# Настройки сервера для Webhook
WEBAPP_HOST = os.getenv('WEBAPP_HOST', '0.0.0.0')
WEBAPP_PORT = int(os.getenv('WEBAPP_PORT', 8000))



# Для Telegram-бота
API_TOKEN = os.getenv('API_TOKEN')

# Для Yandex Cloud (JWT и IAM-токен)
YANDEX_FOLDER_ID = os.getenv('YANDEX_FOLDER_ID')
SERVICE_ACCOUNT_ID = os.getenv('SERVICE_ACCOUNT_ID')
KEY_ID = os.getenv('KEY_ID')  # Старый KEY_ID для JWT
PRIVATE_KEY = os.getenv("PRIVATE_KEY", "").replace("\\n", "\n")  # Приватный ключ для JWT

# Для API-ключа
NEW_KEY_ID = os.getenv('NEW_KEY_ID')  # Новый KEY_ID
API_KEY = os.getenv('API_KEY')  # Новый API-ключ


DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "fitness_bot")
DB_USER = os.getenv("POSTGRES_USER", "fitness_user")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "your_secure_password")

DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
