# bot/vk_bot.py
import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
import os
import random
import requests
import urllib3
import json
from dotenv import load_dotenv

from bot.vk_handlers import handle_vk_message
from bot.speech import speech_to_text, text_to_speech

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
load_dotenv()

VK_TOKEN = os.getenv("VK_GROUP_TOKEN")


def run_vk_bot():
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    longpoll = VkLongPoll(vk_session)

    print("VK бот слушает сообщения (включая голосовые)")

    for event in longpoll.listen():
        if event.type == VkEventType.MESSAGE_NEW and event.to_me:
            user_id = event.user_id
            text = event.text or ""

                        # 1. Обработка голосового сообщения (получаем URL через messages.getById)
            if not text and event.attachments:
                try:
                    # event.message_id — идентификатор сообщения
                    msg_data = vk.messages.getById(message_ids=event.message_id)
                    if msg_data and msg_data.get('items'):
                        message = msg_data['items'][0]
                        for att in message.get('attachments', []):
                            if att['type'] == 'audio_message':
                                audio_url = att['audio_message'].get('link_mp3')
                                if audio_url:
                                    resp = requests.get(audio_url, verify=False)
                                    if resp.status_code == 200:
                                        recognized = speech_to_text(resp.content)
                                        if recognized:
                                            print(f"🎤 Распознано: {recognized}")
                                            text = recognized
                                        else:
                                            vk.messages.send(
                                                user_id=user_id,
                                                message="Не удалось распознать речь 😔",
                                                random_id=random.randint(1, 2_147_483_647)
                                            )
                                    else:
                                        print(f"Ошибка скачивания аудио: {resp.status_code}")
                                else:
                                    print("❌ URL голосового сообщения не найден")
                                break  # обрабатываем только первое аудио
                    else:
                        print("❌ messages.getById не вернул данные")
                except Exception as e:
                    print(f"Ошибка получения сообщения через API: {e}")

            if not text:
                continue

            # 2. Обработка текстового сообщения
            response = handle_vk_message(user_id, text)
            if not response:
                continue

            if "messages" in response:
                voice_text = response["messages"][0]
                extra_messages = response["messages"][1:]
            else:
                voice_text = response.get("message", "")
                extra_messages = []

            keyboard = response.get("keyboard")

            # Отправляем текстовый ответ
            try:
                vk.messages.send(
                    user_id=user_id,
                    message=voice_text if voice_text else "…",
                    keyboard=keyboard,
                    random_id=random.randint(1, 2_147_483_647)
                )
            except Exception as e:
                print(f"Ошибка отправки сообщения: {e}")

            # 3. Голосовой ответ
            if voice_text:
                try:
                    audio_bytes = text_to_speech(voice_text)
                    if audio_bytes:
                        attachment = upload_voice_message(vk, user_id, audio_bytes)
                        if attachment:
                            vk.messages.send(
                                user_id=user_id,
                                message="🎤",
                                attachment=attachment,
                                random_id=random.randint(1, 2_147_483_647)
                            )
                except Exception as e:
                    print(f"Ошибка синтеза/отправки голоса: {e}")

            # 4. Дополнительные сообщения (если отчёт разделён на части)
            for msg in extra_messages:
                try:
                    vk.messages.send(
                        user_id=user_id,
                        message=msg,
                        random_id=random.randint(1, 2_147_483_647)
                    )
                except Exception as e:
                    print(f"Ошибка отправки дополнительного сообщения: {e}")


def upload_voice_message(vk, user_id: int, audio_bytes: bytes) -> str | None:
    try:
        upload_data = vk.docs.getMessagesUploadServer(
            type="audio_message",
            peer_id=user_id
        )
        upload_url = upload_data["upload_url"]

        response = requests.post(
            upload_url,
            files={"file": ("voice.ogg", audio_bytes, "audio/ogg")}
        )
        if response.status_code != 200:
            print(f"Upload error: {response.status_code}")
            return None

        saved = vk.docs.save(file=response.json()["file"])
        if saved and "audio_message" in saved:
            owner_id = saved["audio_message"]["owner_id"]
            msg_id = saved["audio_message"]["id"]
            return f"audio_message{owner_id}_{msg_id}"
        return None
    except Exception as e:
        print(f"Ошибка загрузки голосового: {e}")
        return None