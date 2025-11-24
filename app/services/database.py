
import asyncpg
import os
from dotenv import load_dotenv
from datetime import datetime
import hashlib
import secrets
import logging
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_CONFIG = {
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
    "database": os.getenv("POSTGRES_DB"),
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", 5432)),
}

async def get_conn():
    return await asyncpg.connect(**DB_CONFIG)


async def init_db():
    conn = await get_conn()
    try:
        logger.info("Инициализация базы данных в PostgreSQL")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                encoded_id TEXT UNIQUE NOT NULL,
                registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                telegram_id BIGINT,
                start_message TEXT,
                contact_message TEXT,
                logo_file_id TEXT,
                contact_photo_id TEXT
            );
        """)
        await conn.execute("""
            ALTER TABLE clients
            ADD COLUMN IF NOT EXISTS contact_link TEXT;
        """)
        await conn.execute("""
            ALTER TABLE clients
            ADD COLUMN IF NOT EXISTS total_requests INTEGER DEFAULT 0,
            ADD COLUMN IF NOT EXISTS today_requests INTEGER DEFAULT 0,
            ADD COLUMN IF NOT EXISTS last_request_at TIMESTAMP;
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                name TEXT,
                gender TEXT,
                age INTEGER,
                height INTEGER,
                weight REAL,
                goal TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_registered BOOLEAN DEFAULT FALSE,
                client_id INTEGER REFERENCES clients(id)
            );
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id SERIAL PRIMARY KEY,
                file_id TEXT NOT NULL,
                file_type TEXT NOT NULL,
                caption TEXT,
                uploaded_by BIGINT REFERENCES users(user_id),
                upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS rate_limits (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                is_active BOOLEAN DEFAULT TRUE,
                max_requests_per_day INTEGER DEFAULT 3,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS user_requests (
                user_id BIGINT,
                date DATE DEFAULT CURRENT_DATE,
                request_count INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, date),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            );
        """)
        await conn.execute("""
            INSERT INTO rate_limits (id, is_active, max_requests_per_day)
            VALUES (1, TRUE, 3)
            ON CONFLICT (id) DO NOTHING;
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS token_usage (
                id SERIAL PRIMARY KEY,
                user_id BIGINT REFERENCES users(user_id),
                client_id INTEGER REFERENCES clients(id),
                model TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL,
                completion_tokens INTEGER NOT NULL,
                total_tokens INTEGER NOT NULL,
                cost_rub REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        logger.info("База успешно инициализирована")
    finally:
        await conn.close()


async def update_user_activity(user_id: int):
    conn = await get_conn()
    try:
        await conn.execute(
            "UPDATE users SET last_activity = CURRENT_TIMESTAMP WHERE user_id = $1",
            user_id
        )
    finally:
        await conn.close()


async def cleanup_inactive_users(days=30):
    conn = await get_conn()
    try:
        # Сначала удаляем записи из token_usage для неактивных пользователей
        await conn.execute(f"""
            DELETE FROM token_usage 
            WHERE user_id IN (
                SELECT user_id FROM users 
                WHERE last_activity < NOW() - INTERVAL '{int(days)} days'
            )
        """)

        # Теперь можем безопасно удалить неактивных пользователей
        result = await conn.execute(f"""
            DELETE FROM users 
            WHERE last_activity < NOW() - INTERVAL '{int(days)} days'
        """)

        logger.info(f"Cleanup completed: removed inactive users older than {days} days")

    except Exception as e:
        logger.error(f"Error during cleanup_inactive_users: {e}")
    finally:
        await conn.close()


def generate_encoded_id(client_id: int) -> str:
    secret_salt = "your_secret_salt_here"
    hash_input = f"{client_id}{secret_salt}{secrets.token_hex(4)}"
    return hashlib.sha256(hash_input.encode()).hexdigest()[:8]


async def get_client_by_encoded_id(encoded_id: str):
    conn = await get_conn()
    try:
        return await conn.fetchrow("SELECT * FROM clients WHERE encoded_id = $1", encoded_id)
    finally:
        await conn.close()


async def update_client_encoded_id(client_id: int) -> str:
    encoded_id = generate_encoded_id(client_id)
    conn = await get_conn()
    try:
        await conn.execute("UPDATE clients SET encoded_id = $1 WHERE id = $2", encoded_id, client_id)
        return encoded_id
    finally:
        await conn.close()


async def ensure_user_exists(user_id: int, client_id: Optional[int] = None):
    conn = await get_conn()
    try:
        await conn.execute("""
            INSERT INTO users (user_id, client_id, last_activity)
            VALUES ($1, $2, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id) DO UPDATE
            SET client_id = COALESCE($2, users.client_id),
                last_activity = CURRENT_TIMESTAMP
        """, user_id, client_id)
    finally:
        await conn.close()


async def get_client_by_id(client_id: int):
    conn = await get_conn()
    try:
        return await conn.fetchrow("SELECT * FROM clients WHERE id = $1", client_id)
    finally:
        await conn.close()


async def get_user_with_client(user_id: int) -> Optional[Dict[str, Any]]:
    conn = await get_conn()
    try:
        row = await conn.fetchrow("""
            SELECT u.*, c.name AS client_name
            FROM users u
            LEFT JOIN clients c ON u.client_id = c.id
            WHERE u.user_id = $1
        """, user_id)
        return dict(row) if row else None
    finally:
        await conn.close()


async def is_user_registered(user_id: int) -> bool:
    conn = await get_conn()
    try:
        row = await conn.fetchrow("SELECT is_registered FROM users WHERE user_id = $1", user_id)
        return bool(row and row['is_registered']) if row else False
    finally:
        await conn.close()


async def update_client_logo(client_id: int, logo_file_id: str):
    conn = await get_conn()
    try:
        await conn.execute(
            "UPDATE clients SET logo_file_id = $1 WHERE id = $2",
            logo_file_id, client_id
        )
    finally:
        await conn.close()


async def get_rate_limit_settings():
    conn = await get_conn()
    try:
        return await conn.fetchrow("SELECT * FROM rate_limits WHERE id = 1")
    finally:
        await conn.close()


async def toggle_rate_limit(is_active: bool):
    conn = await get_conn()
    try:
        await conn.execute(
            "UPDATE rate_limits SET is_active = $1, updated_at = CURRENT_TIMESTAMP WHERE id = 1",
            is_active
        )
    finally:
        await conn.close()


async def check_user_request_limit(user_id: int) -> bool:
    conn = await get_conn()

    await ensure_user_exists(user_id)

    try:
        settings = await conn.fetchrow("SELECT * FROM rate_limits WHERE id = 1")
        if not settings or not settings["is_active"]:
            return True

        today = datetime.now().date()
        record = await conn.fetchrow(
            "SELECT request_count FROM user_requests WHERE user_id = $1 AND date = $2",
            user_id, today
        )

        if not record:
            await conn.execute(
                "INSERT INTO user_requests (user_id, date, request_count) VALUES ($1, $2, 1)",
                user_id, today
            )
            return True
        elif record["request_count"] < settings["max_requests_per_day"]:
            await conn.execute(
                "UPDATE user_requests SET request_count = request_count + 1 WHERE user_id = $1 AND date = $2",
                user_id, today
            )
            return True
        else:
            return False
    finally:
        await conn.close()


async def get_user_request_count(user_id: int) -> int:
    conn = await get_conn()
    try:
        today = datetime.now().date()
        record = await conn.fetchrow(
            "SELECT request_count FROM user_requests WHERE user_id = $1 AND date = $2",
            user_id, today
        )
        return record["request_count"] if record else 0
    finally:
        await conn.close()

async def log_token_usage(user_id: int, model: str, prompt_tokens: int, completion_tokens: int):
    total_tokens = prompt_tokens + completion_tokens
    rate = 0.0002 if model == "yandexgpt-lite" else 0.0007
    cost_rub = round(total_tokens * rate, 6)

    conn = await get_conn()
    try:
        # Получаем client_id из таблицы users
        user = await conn.fetchrow("SELECT client_id FROM users WHERE user_id = $1", user_id)
        if not user:
            logger.warning(f"User {user_id} not found, cannot log token usage.")
            return

        client_id = user["client_id"]
        await conn.execute("""
            INSERT INTO token_usage (
                user_id, client_id, model, prompt_tokens, completion_tokens, total_tokens, cost_rub
            ) VALUES ($1, $2, $3, $4, $5, $6, $7)
        """, user_id, client_id, model, prompt_tokens, completion_tokens, total_tokens, cost_rub)
    finally:
        await conn.close()


async def increment_client_request_counters(user_id: int):
    from app.services.database import get_user_with_client

    user = await get_user_with_client(user_id)
    if not user or not user.get("client_id"):
        return

    client_id = user["client_id"]
    now = datetime.now()
    today = now.date()

    async with get_db() as conn:
        await conn.execute("""
            UPDATE clients
            SET
                total_requests = total_requests + 1,
                today_requests = CASE
                    WHEN DATE(last_request_at) = $1 THEN today_requests + 1
                    ELSE 1
                END,
                last_request_at = $2
            WHERE id = $3
        """, today, now, client_id)


@asynccontextmanager
async def get_db():
    conn = await get_conn()
    try:
        yield conn
    finally:
        await conn.close()