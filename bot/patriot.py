from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
import random

router = Router()

PATRIOTIC_TEXTS = [
    "🇷🇺 Флаг России — триколор: белый, синий, красный. Белый — мир и чистота, синий — вера и верность, красный — сила и кровь, пролитая за Отечество.",
    "👨‍👩‍👧‍👦 Семья — это самое дорогое. Уважай родителей, помогай младшим, заботься о старших.",
    "📜 Пословица: «Нет в мире краше Родины нашей»."
]

@router.message(Command("patriot"))
async def patriotic_content(message: Message):
    await message.answer(random.choice(PATRIOTIC_TEXTS))