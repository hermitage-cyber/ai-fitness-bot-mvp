import time
import jwt,re
import aiohttp
from config import (SERVICE_ACCOUNT_ID, KEY_ID, PRIVATE_KEY, YANDEX_FOLDER_ID)
import logging
from app.services.database import log_token_usage
from app.utils.keyboards import escape_markdown

#############################################
# Генерация плана тренировки (GPT)
#############################################

async def get_iam_token():
    now = int(time.time())
    payload = {
        "aud": "https://iam.api.cloud.yandex.net/iam/v1/tokens",
        "iss": SERVICE_ACCOUNT_ID,
        "iat": now,
        "exp": now + 3600
    }
    try:
        encoded_token = jwt.encode(
            payload,
            PRIVATE_KEY,
            algorithm="PS256",
            headers={"kid": KEY_ID}
        )
        async with aiohttp.ClientSession() as session:
            async with session.post(
                    "https://iam.api.cloud.yandex.net/iam/v1/tokens",
                    json={"jwt": encoded_token}
            ) as response:
                response.raise_for_status()
                data = await response.json()
                return data.get("iamToken")
    except Exception as e:
        logging.error(f"Ошибка получения IAM-токена: {e}")
        return None


def format_response(text):
    """Форматирование текста под HTML"""
    import html

    # Удаляем лишние отступы
    text = "\n\n".join(line.strip() for line in text.split("\n") if line.strip())

    # Преобразуем *...* в <b>...</b>
    text = re.sub(r"\*{2}([^\*]+)\*{2}", r"<b>\1</b>", text)  # **жирный**
    text = re.sub(r"\*([^\*]+)\*", r"<b>\1</b>", text)        # *тоже жирный*

    # HTML-экранирование
    text = html.escape(text)

    # Восстановим нужные теги
    text = text.replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>")

    return text.strip()



async def get_training_plan_from_gpt(
    user_id: int,
    name: str,
    gender: str,
    age: int,
    height: int,
    weight: float,
    goal: str,
    duration: str,
    training_types: list[str],
    training_details_str: str,
    location: str,
    client_name: str
) -> str:
    try:
        logging.warning(f"[GPT] Старт генерации для {name}, возраст {age}, цель {goal}")

        iam_token = await get_iam_token()
        logging.warning(f"[GPT] iam_token получен: {bool(iam_token)}")
        if not iam_token:
            return "❌ Ошибка авторизации"

        headers = {
            "Authorization": f"Bearer {iam_token}",
            "Content-Type": "application/json"
        }

        prompt = f"""
        Составь персонализированный план тренировки для *{name}* ({age} лет, {gender}, рост {height} см, вес {weight} кг).
        Цель: {goal}.
        Общая продолжительность тренировки: {duration}.
        Типы тренировок: {', '.join(training_types)}.
        Детали тренировок: {training_details_str}.

        Учитывай место тренировки ({location}) при подборе упражнений:
        - Для спортзала: используй тренажеры и оборудование
        - Для дома: подбирай упражнения с собственным весом или минимальным инвентарем
        - Для улицы: учитывай возможность использования уличных тренажеров, бега и т.д.

        Исключи устаревшие упражнения, такие как бег и ходьбу на месте. Включи только те, которые можно выполнить в тренажерном зале.

        Подбери упражнения, соответствующие указанным уровням интенсивности/сложности.

        Постарайся сделать план тренировки гибким и разнообразным. Используй свой опыт и предложи интересные упражнения для достижения цели. Упражнения могут быть различными по интенсивности, чередуй нагрузки.

        Каждый блок тренировки должен быть выделен *жирным шрифтом* , а упражнения внутри блоков должны быть пронумерованы.

        В конце добавь совет от тренера для улучшения тренировки. Слова *совет от тренера* выдели жирным шрифтом. 

        В начале добавь именное приветствие от имени *{client_name}*, выдели жирным шрифтом.

        Не используй маркеры списка, но текст должен быть удобным для восприятия и четко структурированным.
        """

        payload = {
            "modelUri": f"gpt://{YANDEX_FOLDER_ID}/yandexgpt/rc",
            "completionOptions": {
                "temperature": 0.7,
                "maxTokens": 1500
            },
            "messages": [
                {
                    "role": "system",
                    "text": "Ты профессиональный тренер, помоги составить креативные и эффективные планы тренировок. Используй разнообразные упражнения, исключи устаревшие. Учитывай уровень подготовки и указанные параметры пользователя."
                },
                {
                    "role": "user",
                    "text": prompt
                }
            ]
        }

        async with aiohttp.ClientSession() as session:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                        "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
                        headers=headers,
                        json=payload
                ) as response:
                    if response.status != 200:
                        return "❌ Ошибка генерации плана"
                    data = await response.json()
                    response_text = data["result"]["alternatives"][0]["message"]["text"]

            # Вне блока with — продолжаем выполнение!
            prompt_text = prompt
            completion_text = response_text

            # Оценка токенов
            prompt_tokens = int(len(prompt_text.split()) * 1.3)
            completion_tokens = int(len(completion_text.split()) * 1.3)

            # Проверка: выводим user_id в лог
            logging.info(
                f"[GPT] Логируем токены. user_id={user_id}, prompt={prompt_tokens}, completion={completion_tokens}")

            await log_token_usage(
                user_id=user_id,
                model="yandexgpt",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens
            )

            return format_response(response_text)


    except Exception as e:
        logging.error(f"Ошибка GPT: {e}")
        return "❌ Произошла ошибка при генерации плана"
