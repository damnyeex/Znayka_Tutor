# bot/speech.py
import os
import base64
import uuid
import requests
import urllib3
from dotenv import load_dotenv
from datetime import datetime, timedelta

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_dotenv()

SPEECH_CLIENT_ID = os.getenv("SPEECH_CLIENT_ID")
SPEECH_CLIENT_SECRET = os.getenv("SPEECH_CLIENT_SECRET")

AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
SPEECH_API_URL = "https://smartspeech.sber.ru/rest/v1"

_token_cache = {
    "access_token": None,
    "expires_at": None
}


def _get_access_token() -> str | None:
    """Получает или обновляет OAuth2 токен для Speech API с кэшированием."""
    if not SPEECH_CLIENT_ID or not SPEECH_CLIENT_SECRET:
        print("❌ SPEECH_CLIENT_ID или SPEECH_CLIENT_SECRET не заданы в .env")
        return None

    # Кэш: если токен жив ещё хотя бы минуту, отдаём его
    if _token_cache["access_token"] and _token_cache["expires_at"]:
        if datetime.now() < _token_cache["expires_at"] - timedelta(minutes=1):
            return _token_cache["access_token"]

    # Формируем Basic-заголовок (сырые clientId:clientSecret -> base64)
    credentials = f"{SPEECH_CLIENT_ID}:{SPEECH_CLIENT_SECRET}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": str(uuid.uuid4()),          # уникальный ID запроса (обязательно)
    }

    # scope для Speech API
    data = {"scope": "SALUTE_SPEECH_PERS"}

    try:
        resp = requests.post(AUTH_URL, headers=headers, data=data, verify=False)
        if resp.status_code == 200:
            token_data = resp.json()
            access_token = token_data["access_token"]
            expires_in = token_data.get("expires_in", 1800)  # обычно 30 минут
            _token_cache["access_token"] = access_token
            _token_cache["expires_at"] = datetime.now() + timedelta(seconds=expires_in - 60)
            print("✅ Токен Speech API получен")
            return access_token
        else:
            print(f"Ошибка получения токена: {resp.status_code} - {resp.text}")
            return None
    except Exception as e:
        print(f"Исключение при получении токена: {e}")
        return None


def speech_to_text(audio_bytes: bytes) -> str:
    """Распознавание речи через SmartSpeech."""
    token = _get_access_token()
    if not token:
        return ""

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "audio/mpeg"
    }

    try:
        resp = requests.post(
            f"{SPEECH_API_URL}/speech:recognize",
            headers=headers,
            data=audio_bytes,
            verify=False
        )
        if resp.status_code == 200:
            result = resp.json()
            # GigaChat возвращает результат либо строкой, либо списком
            recognized = result.get("result", result.get("text", ""))
            if isinstance(recognized, list):
                recognized = recognized[0] if recognized else ""
            return recognized
        else:
            print(f"STT error: {resp.status_code} - {resp.text[:200]}")
            return ""
    except Exception as e:
        print(f"STT exception: {e}")
        return ""


def text_to_speech(text: str) -> bytes | None:
    """Синтез речи через SmartSpeech."""
    token = _get_access_token()
    if not token:
        return None

    if not text or len(text.strip()) == 0:
        return None

    if len(text) > 5000:
        text = text[:4997] + "..."

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/text",
        "Accept": "audio/ogg"
    }

    # Параметры голоса согласно допустимым значениям API
    params = {
        "voice": "May_24000",          # женский голос, 24 кГц
        "emotion": "neutral",
        "speed": "0.8",
        "format": "opus",
        "sampleRateHertz": "24000"     # должно совпадать с суффиксом голоса
    }

    try:
        resp = requests.post(
            f"{SPEECH_API_URL}/text:synthesize",
            headers=headers,
            params=params,
            data=text.encode('utf-8'),
            verify=False
        )

        if resp.status_code == 200:
            if "audio" in resp.headers.get("Content-Type", ""):
                return resp.content
            else:
                print(f"TTS: ответ не содержит аудио, Content-Type: {resp.headers.get('Content-Type')}")
                return None
        else:
            print(f"TTS error: {resp.status_code} - {resp.text[:200]}")
            return None
    except Exception as e:
        print(f"TTS exception: {e}")
        return None