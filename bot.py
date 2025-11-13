from twitchio.ext import commands
import re
import asyncio
import aiohttp
import os
import logging
import json
from flask import Flask
from threading import Thread

app = Flask('')
@app.route('/')
def home():
    return "✅ Бот работает"
def run():
    app.run(host='0.0.0.0', port=8080)
def keep_alive():
    t = Thread(target=run)
    t.daemon = True
    t.start()
keep_alive()

logging.disable(logging.CRITICAL)
os.environ['PYTHONUNBUFFERED'] = '1'

TOKEN = "oauth:51mo3ahpuuticp5p0yct4n0mevgfgx"
NICK = "etoneebot"
CHANNEL = "neeyanaa"
CLIENT_ID = "9eeeescoriqwwq4z6di0fv3okrvvha"

currency_symbols = {
    "$": "USD", 
    "€": "EUR", 
    "£": "GBP", 
    "¥": "JPY", 
    "₽": "RUB"
}

class TwitchTranslationBot(commands.Bot):
    def __init__(self):
        super().__init__(
            token=TOKEN,
            client_id=CLIENT_ID,
            nick=NICK,
            prefix="!", 
            initial_channels=[CHANNEL]
        )
        self.session = None
        self.translation_cache = {}
    
    def is_twitch_emote(self, text):
        clean_text = text.strip()
        if ' ' in clean_text:
            return False
        uppercase_count = sum(1 for char in clean_text if char.isupper())
        return uppercase_count >= 2

    def is_normal_text(self, text):
        """ЖЁСТКАЯ проверка на нормальный текст"""
        if len(text) < 2 or len(text) > 100:
            return False
            
        # ТОЛЬКО буквы, цифры, пробелы и основные знаки препинания
        if not re.match(r'^[a-zA-Z0-9\s\.,!?]+$', text):
            return False
            
        # Не должно быть много повторяющихся символов
        if re.search(r'(.)\1{3,}', text):  # 4+ одинаковых символа подряд
            return False
            
        # Должны быть нормальные слова с гласными
        words = text.split()
        if not words:
            return False
            
        normal_words = 0
        common_words = {'why', 'hello', 'hi', 'ok', 'yes', 'no', 'lol', 'wtf', 'what', 'how', 'when', 'where', 'who'}
        
        for word in words:
            if len(word) >= 2:
                # Игнорируем эмодзи твича
                if self.is_twitch_emote(word):
                    continue
                # Проверяем обычные слова
                if word.lower() in common_words or re.search(r'[aeiouAEIOU]', word):
                    normal_words += 1
                    
        return normal_words > 0

    async def get_currency_rate(self, from_currency):
        if from_currency == "RUB": 
            return 1.0
        try:
            async with self.session.get(f'https://api.exchangerate-api.com/v4/latest/{from_currency}') as response:
                if response.status == 200:
                    data = await response.json()
                    return data['rates'].get('RUB')
            return None
        except: 
            return None

    async def convert_currency(self, amount, from_currency):
        if from_currency == "RUB": 
            return f"{int(amount)} ₽" if amount == int(amount) else f"{amount:.2f} ₽"
        rate = await self.get_currency_rate(from_currency)
        if rate:
            converted = amount * rate
            return f"{int(converted)} ₽" if converted == int(converted) else f"{converted:.2f} ₽"
        return f"{amount} {from_currency}"

    async def translate_text(self, text, target_lang='ru'):
        try:
            # Проверяем кэш
            cache_key = f"{text}_{target_lang}"
            if cache_key in self.translation_cache:
                return self.translation_cache[cache_key]
                
            url = "https://translate.googleapis.com/translate_a/single"
            params = {
                'client': 'gtx',
                'sl': 'auto',
                'tl': target_lang,
                'dt': 't',
                'q': text
            }
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    translated = ''.join([item[0] for item in data[0] if item[0]])
                    self.translation_cache[cache_key] = translated
                    return translated
            return None
        except:
            return None

    async def detect_language(self, text):
        """Определяет язык текста"""
        try:
            url = "https://translate.googleapis.com/translate_a/single"
            params = {
                'client': 'gtx',
                'sl': 'auto',
                'tl': 'en',
                'dt': 't',
                'q': text[:100]
            }
            async with self.session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    return data[2]
            return 'en'
        except:
            return 'en'

    def contains_cyrillic(self, text):
        return bool(re.search(r'[А-Яа-яЁё]', text))

    def is_link(self, text):
        return bool(re.search(r'https?://|www\.|\.(com|ru|net|org|gg|tv)|discord\.gg/|twitch\.tv/', text.lower()))

    async def event_ready(self):
        print("✅ Бот запущен и подключен к Twitch")
        self.session = aiohttp.ClientSession()

    async def event_message(self, message):
        if message.echo or not message.content.strip(): 
            return
        
        text = message.content.strip()
        
        # Игнорируем русский текст и ссылки
        if self.contains_cyrillic(text) or self.is_link(text) or text.startswith('!'):
            return

        try:
            # 1. Проверяем валюту
            currency_matches = []
            currency_patterns = [
                r'(\d+(?:[\.,]\d+)?)\s*([$€₽¥£])',
                r'([$€₽¥£])\s*(\d+(?:[\.,]\d+)?)',
            ]
            
            for pattern in currency_patterns:
                matches = list(re.finditer(pattern, text))
                if matches:
                    currency_matches.extend(matches)

            if currency_matches:
                for match in currency_matches:
                    if match.lastindex == 2:
                        amount = float(match.group(1).replace(',', '.'))
                        symbol = match.group(2)
                    else:
                        symbol = match.group(1)
                        amount = float(match.group(2).replace(',', '.'))
                    
                    from_currency = currency_symbols.get(symbol)
                    
                    if from_currency:
                        converted_amount = await self.convert_currency(amount, from_currency)
                        if amount == int(amount):
                            await message.channel.send(f"{int(amount)} {from_currency} → {converted_amount}")
                        else:
                            await message.channel.send(f"{amount} {from_currency} → {converted_amount}")

            # 2. Переводим ТОЛЬКО нормальный текст
            if not currency_matches and self.is_normal_text(text):
                detected_lang = await self.detect_language(text)
                if detected_lang != 'ru':
                    translated = await self.translate_text(text, 'ru')
                    if translated and translated != text:
                        await message.channel.send(f"[{detected_lang.upper()} → RU] {translated}")

        except Exception:
            pass

    async def close(self):
        if self.session:
            await self.session.close()
        await super().close()

if __name__ == "__main__":
    bot = TwitchTranslationBot()
    bot.run()