# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# Telegram
BOT_TOKEN = os.getenv('BOT_TOKEN', 'YOUR_BOT_TOKEN')
ADMIN_ID = int(os.getenv('ADMIN_ID', '0'))  # Ваш Telegram ID

# Парсинг
CHECK_INTERVAL = int(os.getenv('CHECK_INTERVAL', '60'))  # Минуты
HEADLESS = os.getenv('HEADLESS', 'True').lower() == 'true'

# База данных
DATABASE_PATH = 'ozon_tracker.db'

# Настройки
MAX_PRODUCTS_PER_USER = 10