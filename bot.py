# bot.py - ПОЛНАЯ ВЕРСИЯ С ОФОРМЛЕНИЕМ И АДМИН-ПАНЕЛЬЮ
import asyncio
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
import re
from typing import Optional
import re
from database import Database
from parser_async import OzonParserAsync
import config

# === КОНСТАНТЫ ===
ADMIN_IDS = [config.ADMIN_ID]  # Ваш ID из .env

# === ЛОГИРОВАНИЕ ===
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# === ИНИЦИАЛИЗАЦИЯ ===
bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()
db = Database(config.DATABASE_PATH)
scheduler = AsyncIOScheduler()

# Глобальный парсер
parser = None

# === СОСТОЯНИЯ FSM ===
class AddProduct(StatesGroup):
    waiting_for_url = State()
    waiting_for_threshold = State()
    waiting_for_custom_threshold = State()

class AdminStates(StatesGroup):
    waiting_custom_interval = State()

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===

def get_main_keyboard():
    """Главная клавиатура"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="➕ Добавить товар"),
                KeyboardButton(text="📋 Мои товары")
            ],
            [
                KeyboardButton(text="📊 Статистика"),
                KeyboardButton(text="❓ Помощь")
            ]
        ],
        resize_keyboard=True
    )
    return keyboard

def format_price(price: float) -> str:
    """Форматирование цены с разделителями"""
    return f"{int(price):,}".replace(",", " ")

def create_progress_bar(current_discount: float, target_discount: float, length: int = 10) -> str:
    """Создание прогресс-бара"""
    if target_discount == 0:
        return "▱" * length
    
    percent = min(100, (current_discount / target_discount) * 100)
    filled = int((percent / 100) * length)
    bar = "▰" * filled + "▱" * (length - filled)
    return f"{bar} {percent:.0f}%"

def calculate_discount_info(initial_price: float, current_price: float, target_discount: float) -> dict:
    """Расчет информации о скидке"""
    if initial_price <= 0:
        return {
            'current_discount': 0,
            'target_price': current_price,
            'price_diff': 0,
            'progress': 0,
            'achieved': False
        }
    
    current_discount = ((initial_price - current_price) / initial_price) * 100
    target_price = initial_price * (100 - target_discount) / 100
    price_diff = current_price - target_price
    progress = min(100, (current_discount / target_discount) * 100) if target_discount > 0 else 0
    
    return {
        'current_discount': round(current_discount, 1),
        'target_price': target_price,
        'price_diff': price_diff,
        'progress': progress,
        'achieved': current_discount >= target_discount
    }

async def is_user_admin(user_id: int) -> bool:
    """Проверка администратора"""
    return user_id in ADMIN_IDS

# === КОМАНДЫ ===

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    """Команда /start"""
    await state.clear()
    
    user_id = message.from_user.id
    username = message.from_user.username
    
    db.add_user(user_id, username)
    
    welcome_text = (
        "╔══════════════════════════╗\n"
        "║   🛍️  <b>OZON PRICE TRACKER</b>  ║\n"
        "╚══════════════════════════╝\n\n"
        f"👋 Привет, <b>{message.from_user.first_name}</b>!\n\n"
        "🎯 <b>Я помогу отслеживать цены на Ozon</b>\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>Мои возможности:</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
        "🔍 Мониторинг цен 24/7\n"
        "🔔 Моментальные уведомления\n"
        "📊 История изменений\n"
        "💰 Отслеживание скидок\n"
        "⚡ Автоматическая проверка\n\n"
        "┏━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>Быстрый старт:</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━┛\n\n"
        "1️⃣ Нажмите <b>➕ Добавить товар</b>\n"
        "2️⃣ Отправьте ссылку с Ozon\n"
        "3️⃣ Выберите желаемую скидку\n"
        "4️⃣ Получайте уведомления!\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱️ Проверка: каждые {config.CHECK_INTERVAL} мин\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    
    keyboard = get_main_keyboard()
    await message.answer(welcome_text, reply_markup=keyboard, parse_mode="HTML")

@router.message(Command("myid"))
async def cmd_myid(message: Message):
    """Узнать свой ID"""
    user_id = message.from_user.id
    is_admin = await is_user_admin(user_id)
    
    text = (
        "╔════════════════════════╗\n"
        "║   🆔  <b>МОЙ АККАУНТ</b>  ║\n"
        "╚════════════════════════╝\n\n"
        f"👤 <b>Telegram ID:</b> <code>{user_id}</code>\n"
        f"📝 <b>Username:</b> @{message.from_user.username or 'не указан'}\n"
        f"🏷️ <b>Имя:</b> {message.from_user.first_name}\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>👑 ПРАВА</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"👑 Статус: {'✅ <b>АДМИНИСТРАТОР</b>' if is_admin else '❌ Пользователь'}\n\n"
    )
    
    if not is_admin:
        text += (
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💡 <b>Как стать администратором:</b>\n\n"
            f"1. Скопируйте ID: <code>{user_id}</code>\n"
            f"2. Добавьте в .env:\n"
            f"   <code>ADMIN_ID={user_id}</code>\n"
            f"3. Перезапустите бота\n"
        )
    else:
        text += "━━━━━━━━━━━━━━━━━━━━\n⚙️ Доступна команда: /admin"
    
    await message.answer(text, parse_mode="HTML")

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    """Панель администратора"""
    await state.clear()
    
    user_id = message.from_user.id
    
    if not await is_user_admin(user_id):
        await message.answer("❌ <b>ДОСТУП ЗАПРЕЩЕН</b>", parse_mode="HTML")
        return
    
    try:
        # Получаем статистику
        conn = db.get_connection()
        cursor = conn.cursor()
        
        # Пользователи
        cursor.execute('SELECT COUNT(*) FROM users')
        total_users = cursor.fetchone()[0]
        
        # Товары
        cursor.execute('SELECT COUNT(*) FROM products WHERE is_active = 1')
        total_products = cursor.fetchone()[0]
        
        # Активные пользователи
        cursor.execute('''
            SELECT COUNT(DISTINCT user_id) FROM products WHERE is_active = 1
        ''')
        active_users = cursor.fetchone()[0]
        
        conn.close()
        
        next_check = "скоро"
        next_job = scheduler.get_job('check_prices')
        if next_job and next_job.next_run_time:
            next_time = next_job.next_run_time.replace(tzinfo=None)
            now = datetime.now()
            if next_time > now:
                delta = next_time - now
                minutes = int(delta.total_seconds() // 60)
                next_check = f"через {minutes} мин"
        
        text = (
            "╔══════════════════════╗\n"
            "║   👑  <b>АДМИН ПАНЕЛЬ</b>  ║\n"
            "╚══════════════════════╝\n\n"
            "┏━━━━━━━━━━━━━━━━━━━━┓\n"
            "┃  <b>📊 СТАТИСТИКА</b>  ┃\n"
            "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
            f"👥 Пользователей: <b>{total_users}</b>\n"
            f"📈 Активных: <b>{active_users}</b>\n"
            f"📦 Товаров: <b>{total_products}</b>\n\n"
            "┏━━━━━━━━━━━━━━━━━━━━┓\n"
            "┃  <b>⚙️  НАСТРОЙКИ</b>  ┃\n"
            "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
            f"⏱️ Интервал: <b>{config.CHECK_INTERVAL} мин</b>\n"
            f"🔄 След. проверка: <b>{next_check}</b>\n"
            f"🤖 Режим парсера: <b>{'Headless' if config.HEADLESS else 'С окном'}</b>\n"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="⏱️ Интервал", callback_data="admin_interval"),
                InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")
            ],
            [
                InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_refresh")
            ],
            [
                InlineKeyboardButton(text="❌ Закрыть", callback_data="admin_close")
            ]
        ])
        
        await message.answer(text, reply_markup=keyboard, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Ошибка в cmd_admin: {e}", exc_info=True)
        await message.answer(f"❌ Ошибка: {str(e)}", parse_mode="HTML")

@router.message(Command("help"))
async def cmd_help(message: Message):
    """Помощь"""
    help_text = (
        "╔═══════════════════╗\n"
        "║   📖  <b>ИНСТРУКЦИЯ</b>  ║\n"
        "╚═══════════════════╝\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>Как добавить товар:</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━━┛\n\n"
        "1️⃣ Откройте Ozon\n"
        "2️⃣ Найдите товар\n"
        "3️⃣ Скопируйте ссылку\n"
        "4️⃣ Нажмите <b>➕ Добавить товар</b>\n"
        "5️⃣ Отправьте ссылку\n"
        "6️⃣ Выберите процент скидки\n\n"
        f"⏱️ Проверка: каждые {config.CHECK_INTERVAL} мин\n"
        "🔔 Уведомления при снижении цены\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 <b>Примеры ссылок:</b>\n"
        "✅ https://ozon.ru/product/...\n"
        "✅ https://ozon.ru/t/abc123\n"
    )
    
    await message.answer(help_text, parse_mode="HTML")

# === КНОПКИ ГЛАВНОГО МЕНЮ ===

@router.message(F.text == "➕ Добавить товар")
async def cmd_add(message: Message, state: FSMContext):
    """Добавить товар"""
    await state.clear()
    await state.set_state(AddProduct.waiting_for_url)
    
    text = (
        "╔════════════════════════╗\n"
        "║   ➕  <b>ДОБАВИТЬ ТОВАР</b>  ║\n"
        "╚════════════════════════╝\n\n"
        "🔗 <b>Отправьте ссылку на товар с Ozon</b>\n\n"
        "📱 Пример:\n"
        "<code>https://www.ozon.ru/product/...</code>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 Скопируйте ссылку в приложении Ozon"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
    ])
    
    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")

@router.message(F.text == "📋 Мои товары")
async def cmd_list(message: Message):
    """Список товаров"""
    await show_user_products(message, message.from_user.id)

@router.message(F.text == "📊 Статистика")
async def cmd_stats(message: Message):
    """Статистика"""
    await show_stats(message, message.from_user.id)

@router.message(F.text == "❓ Помощь")
async def cmd_help_button(message: Message):
    """Помощь через кнопку"""
    await cmd_help(message)

# === ФУНКЦИИ ОТОБРАЖЕНИЯ ===

async def show_user_products(message: Message, user_id: int):
    """Показать товары пользователя"""
    products = db.get_user_products(user_id)
    
    if not products:
        # ... код без изменений ...
        return
    
    header_text = f"📋 <b>ВАШИ ТОВАРЫ ({len(products)})</b>\n━━━━━━━━━━━━━━━━━━━━"
    await message.answer(header_text, parse_mode="HTML")
    
    for i, p in enumerate(products, 1):
        # Распаковка кортежа: (id, url, title, current_price, initial_price, threshold_percent, is_active, user_id)
        prod_id = p[0]
        url = p[1]
        title = p[2]
        current_price = p[3] or 0
        initial_price = p[4] or current_price
        threshold = p[5]
        
        info = calculate_discount_info(initial_price, current_price, threshold)
        
        if info['achieved']:
            status = "🎉 ЦЕЛЬ ДОСТИГНУТА"
        elif current_price < initial_price:
            status = "📉 Снижается"
        elif current_price > initial_price:
            status = "📈 Растет"
        else:
            status = "⏸️ Без изменений"
        
        progress_bar = create_progress_bar(info['current_discount'], threshold)
        
        text = f"\n<b>📦 Товар #{i}</b>\n"
        text += f"<a href='{p[1]}'>{p[2][:50]}...</a>\n\n"
        text += f"💳 <b>Цена:</b> {format_price(current_price)} ₽\n"
        text += f"🎯 <b>Цель:</b> {format_price(info['target_price'])} ₽\n"
        text += f"📊 <b>Скидка:</b> {info['current_discount']:.1f}% / {threshold}%\n\n"
        text += f"{progress_bar}\n"
        text += f"🔸 {status}\n"
        
        if info['price_diff'] > 0:
            text += f"🔸 Осталось: {format_price(info['price_diff'])} ₽"
        elif info['price_diff'] < 0:
            text += f"🎁 Выгода: {format_price(abs(info['price_diff']))} ₽"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Открыть", url=p[1])],
            [InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"confirm_del_{p[0]}")]
        ])
        
        await message.answer(text, reply_markup=keyboard, parse_mode="HTML", disable_web_page_preview=True)
        await asyncio.sleep(0.3)
    
    summary_text = (
        f"\n━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>ИТОГО: {len(products)} товар(ов)</b>\n"
        f"⏱️ Проверка: каждые {config.CHECK_INTERVAL} мин\n"
        f"🔔 Уведомления: включены ✅"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_more")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="show_stats")]
    ])
    
    await message.answer(summary_text, reply_markup=keyboard, parse_mode="HTML")

async def show_stats(message: Message, user_id: int):
    """Показать статистику"""
    products = db.get_user_products(user_id)
    
    if not products:
        await message.answer(
            "📊 <b>Статистика недоступна</b>\n\n"
            "Добавьте товары для отслеживания",
            parse_mode="HTML"
        )
        return
    
    total = len(products)
    achieved = sum(1 for p in products if calculate_discount_info(
        p[4], p[3], p[5]
    )['achieved'])
    
    price_down = sum(1 for p in products if p[3] < p[4])
    price_up = sum(1 for p in products if p[3] > p[4])
    price_same = total - price_down - price_up
    
    total_savings = sum(
        p[4] - p[3] for p in products if p[3] < p[4]
    )
    
    text = (
        "╔══════════════════════╗\n"
        "║   📊  <b>СТАТИСТИКА</b>  ║\n"
        "╚══════════════════════╝\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>🎯 ОТСЛЕЖИВАНИЕ</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"📦 Всего товаров: <b>{total}</b>\n"
        f"✅ Цели достигнуты: <b>{achieved}</b>\n"
        f"⏳ В ожидании: <b>{total - achieved}</b>\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>📈 ИЗМЕНЕНИЯ ЦЕН</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"📉 Снизились: <b>{price_down}</b>\n"
        f"📈 Выросли: <b>{price_up}</b>\n"
        f"➡️ Без изменений: <b>{price_same}</b>\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>💰 ЭКОНОМИЯ</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"🎁 Текущая: <b>{format_price(total_savings)} ₽</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱️ Проверка: каждые {config.CHECK_INTERVAL} мин\n"
        f"🤖 Бот работает: <b>24/7</b>"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Мои товары", callback_data="show_my_products")],
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_more")]
    ])
    
    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")

# === ОБРАБОТКА ДОБАВЛЕНИЯ ТОВАРА ===

@router.message(AddProduct.waiting_for_url)
async def process_url(message: Message, state: FSMContext):
    """Обработка URL товара"""
    text = message.text.strip()
    
    logger.info(f"📥 Получен текст: {text[:200]}")
    
    # Извлекаем URL из текста
    url = extract_url_from_text(text)
    
    if not url:
        logger.warning(f"❌ URL не найден в: {text[:100]}")
        await message.answer(
            "❌ <b>Ссылка не найдена!</b>\n\n"
            "Отправьте ссылку на товар Ozon\n\n"
            "✅ Примеры:\n"
            "<code>https://www.ozon.ru/product/...</code>\n"
            "<code>https://ozon.ru/t/abc123</code>\n\n"
            "Попробуйте еще раз 👇",
            parse_mode="HTML"
        )
        return
    
    logger.info(f"✅ Извлечен URL: {url}")
    
    # Валидация URL
    if not validate_url(url):
        logger.warning(f"❌ Невалидный URL: {url}")
        await message.answer(
            "❌ <b>Неверная ссылка!</b>\n\n"
            "Отправьте корректную ссылку на товар Ozon",
            parse_mode="HTML"
        )
        return
    
    # Очищаем URL от параметров
    if '?' in url:
        url = url.split('?')[0]
    
    logger.info(f"🔗 Финальный URL: {url}")
    
    # Проверяем лимиты
    user_id = message.from_user.id
    is_admin_user = await is_user_admin(user_id)
    
    current_count = db.get_product_count(user_id)
    max_limit = 100 if is_admin_user else config.MAX_PRODUCTS_PER_USER
    
    if current_count >= max_limit:
        logger.warning(f"❌ Превышен лимит для user {user_id}")
        await message.answer(
            f"❌ <b>Достигнут лимит товаров!</b>\n\n"
            f"У вас: <b>{current_count}</b>\n"
            f"Лимит: <b>{max_limit}</b>\n\n"
            "💡 Удалите ненужные товары",
            parse_mode="HTML"
        )
        await state.clear()
        return
    
    # Показываем загрузку
    status_msg = await message.answer(
        "╔════════════════════╗\n"
        "║   ⏳  <b>ЗАГРУЗКА...</b>  ║\n"
        "╚════════════════════╝\n\n"
        "🔗 Обрабатываю ссылку\n"
        "🔍 Получаю данные о товаре\n"
        "⏱️ Подождите 10-20 секунд\n\n"
        "▰▱▱▱▱▱▱▱▱▱ 10%",
        parse_mode="HTML"
    )
    
    logger.info(f"⏳ Начинаю парсинг: {url}")
    
    # Парсим товар
    global parser
    try:
        if not parser:
            parser = OzonParserAsync(headless=config.HEADLESS)
        
        await status_msg.edit_text(
            "╔════════════════════╗\n"
            "║   ⏳  <b>ЗАГРУЗКА...</b>  ║\n"
            "╚════════════════════╝\n\n"
            "✅ Ссылка обработана\n"
            "🤖 Запускаю парсер\n"
            "⏱️ Получаю данные с Ozon\n\n"
            "▰▰▰▰▰▱▱▱▱▱ 50%",
            parse_mode="HTML"
        )
        
        # Парсим с timeout
        try:
            price, title = await asyncio.wait_for(
                parser.get_product_info(url),
                timeout=45.0
            )
        except asyncio.TimeoutError:
            logger.error(f"⏱️ TIMEOUT: парсинг превысил 45 секунд")
            await status_msg.edit_text(
                "╔════════════════╗\n"
                "║   ⏱️  <b>TIMEOUT</b>  ║\n"
                "╚════════════════╝\n\n"
                "😔 Превышено время ожидания\n\n"
                "Попробуйте еще раз через минуту",
                parse_mode="HTML"
            )
            await state.clear()
            return
        
        logger.info(f"✅ Парсинг завершен: price={price}, title={title is not None}")
        
        if not price or not title:
            await status_msg.edit_text(
                "❌ <b>НЕ УДАЛОСЬ ПОЛУЧИТЬ ДАННЫЕ</b>\n\n"
                "Возможные причины:\n"
                "• Товар недоступен\n"
                "• Блокировка Ozon\n"
                "• Неверная ссылка\n\n"
                "Попробуйте другой товар",
                parse_mode="HTML"
            )
            await state.clear()
            return
        
    except Exception as e:
        logger.error(f"❌ Ошибка парсинга: {e}", exc_info=True)
        await status_msg.edit_text(
            "❌ <b>ОШИБКА ПАРСИНГА</b>\n\n"
            f"Не удалось получить данные о товаре\n\n"
            f"<code>{str(e)[:100]}</code>",
            parse_mode="HTML"
        )
        await state.clear()
        return
    
    # Сохраняем данные
    await state.update_data(
        url=url,
        title=title,
        price=price
    )
    
    # Клавиатура выбора порога
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔥 5%", callback_data="threshold_5"),
            InlineKeyboardButton(text="🔥 10%", callback_data="threshold_10"),
            InlineKeyboardButton(text="🔥 15%", callback_data="threshold_15")
        ],
        [
            InlineKeyboardButton(text="💎 20%", callback_data="threshold_20"),
            InlineKeyboardButton(text="💎 25%", callback_data="threshold_25"),
            InlineKeyboardButton(text="💎 30%", callback_data="threshold_30")
        ],
        [
            InlineKeyboardButton(text="✏️ Свой процент", callback_data="threshold_custom")
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")
        ]
    ])
    
    text = (
        "╔══════════════════════╗\n"
        "║   ✅  <b>ТОВАР НАЙДЕН!</b>  ║\n"
        "╚══════════════════════╝\n\n"
        f"📦 <b>{title[:80]}</b>\n"
    )
    
    if len(title) > 80:
        text += f"    <i>{title[80:150]}...</i>\n"
    
    text += "\n┏━━━━━━━━━━━━━━━━┓\n"
    text += "┃  <b>💰 ТЕКУЩАЯ ЦЕНА</b>  ┃\n"
    text += "┗━━━━━━━━━━━━━━━━┛\n\n"
    text += f"💳 С картой Ozon: <b>{format_price(price)} ₽</b>\n\n"
    text += "┏━━━━━━━━━━━━━━━━━━━━━━━┓\n"
    text += "┃  <b>🎯 ВЫБЕРИТЕ СКИДКУ</b>  ┃\n"
    text += "┗━━━━━━━━━━━━━━━━━━━━━━━┛\n\n"
    text += "При каком снижении уведомить?\n\n"
    text += "<i>Примеры целевых цен:</i>\n"
    
    for discount in [5, 10, 15]:
        target = price * (100 - discount) / 100
        text += f"🔥 -{discount}% = {format_price(target)} ₽\n"
    
    text += "\n━━━━━━━━━━━━━━━━━━━━\n"
    text += "💡 <i>Рекомендуем 10-20% для реальных скидок</i>"
    
    await status_msg.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await state.set_state(AddProduct.waiting_for_threshold)
# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ===

def extract_url_from_text(text: str) -> Optional[str]:
    """Извлечь URL из текста"""
    try:
        import re
        
        # Разбиваем текст на строки
        lines = text.split('\n')
        
        # Ищем строку с ozon.ru
        for line in lines:
            line = line.strip()
            
            # Паттерны URL Ozon
            ozon_patterns = [
                r'https?://(?:www\.)?ozon\.ru/product/[^\s]+',
                r'https?://(?:www\.)?ozon\.ru/t/[^\s]+',
                r'https?://ozon\.ru/product/[^\s]+',
                r'https?://ozon\.ru/t/[^\s]+',
                r'ozon\.ru/product/[^\s]+',
                r'ozon\.ru/t/[^\s]+',
            ]
            
            # Проверяем каждый паттерн
            for pattern in ozon_patterns:
                match = re.search(pattern, line)
                if match:
                    url = match.group(0)
                    
                    # Добавляем https:// если нет
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    
                    # Убираем пробелы и спецсимволы в конце
                    url = url.rstrip('.,!?;: \n\r\t')
                    
                    logger.info(f"✅ Извлечен URL: {url}")
                    return url
        
        # Если не нашли в отдельных строках, ищем во всём тексте
        all_patterns = [
            r'https?://(?:www\.)?ozon\.ru/product/[^\s]+',
            r'https?://(?:www\.)?ozon\.ru/t/[^\s]+',
            r'https?://ozon\.ru/[^\s]+',
        ]
        
        for pattern in all_patterns:
            match = re.search(pattern, text)
            if match:
                url = match.group(0)
                url = url.rstrip('.,!?;: \n\r\t')
                logger.info(f"✅ Извлечен URL (общий поиск): {url}")
                return url
        
        logger.warning(f"❌ URL не найден в тексте: {text[:100]}")
        return None
        
    except Exception as e:
        logger.error(f"Ошибка извлечения URL: {e}")
        return None

def validate_url(url: str) -> bool:
    """Проверить валидность URL"""
    if not url:
        return False
    
    # Должен начинаться с http/https
    if not url.startswith(('http://', 'https://')):
        return False
    
    # Должен содержать ozon.ru
    if 'ozon.ru' not in url.lower():
        return False
    
    # Должен содержать /product/ или /t/
    if not ('/product/' in url or '/t/' in url):
        return False
    
    # Не должен содержать переносов строк
    if '\n' in url or '\r' in url:
        return False
    
    return True

@router.callback_query(AddProduct.waiting_for_threshold, F.data.startswith("threshold_"))
async def process_threshold_callback(callback: CallbackQuery, state: FSMContext):
    """Выбор порога скидки"""
    await callback.answer()
    
    if callback.data == "threshold_custom":
        await callback.message.edit_text(
            "✏️ <b>Введите процент скидки</b>\n\n"
            "Пример: <code>15</code>\n"
            "Диапазон: 1-90%\n\n"
            "Или /cancel для отмены",
            parse_mode="HTML"
        )
        await state.set_state(AddProduct.waiting_for_custom_threshold)
        return
    
    threshold = int(callback.data.split("_")[1])
    await save_product(callback, state, threshold)

@router.message(AddProduct.waiting_for_custom_threshold)
async def process_custom_threshold(message: Message, state: FSMContext):
    """Свой процент скидки"""
    try:
        threshold = int(message.text.strip())
        
        if threshold < 1 or threshold > 90:
            await message.answer("❌ Введите число от 1 до 90")
            return
        
        class FakeCallback:
            def __init__(self, msg, user):
                self.message = msg
                self.from_user = user
        
        fake_callback = FakeCallback(message, message.from_user)
        await save_product(fake_callback, state, threshold)
        
    except ValueError:
        await message.answer("❌ Введите число (например: 15)")

async def save_product(callback_or_message, state: FSMContext, threshold: int):
    """Сохранение товара в БД"""
    data = await state.get_data()
    
    if hasattr(callback_or_message, 'message'):
        user_id = callback_or_message.from_user.id
        message_obj = callback_or_message.message
        is_callback = True
    else:
        user_id = callback_or_message.from_user.id
        message_obj = callback_or_message
        is_callback = False
    
    # Добавляем в БД
    product_id = db.add_product(
        user_id=user_id,
        url=data['url'],
        threshold=threshold
    )
    
    # Обновляем цену
    db.update_product_price(product_id, data['price'], data['title'])
    
    price = data['price']
    target_price = price * (100 - threshold) / 100
    saving = price - target_price
    
    success_text = (
        "╔═══════════════════════╗\n"
        "║   ✅  <b>ТОВАР ДОБАВЛЕН!</b>  ║\n"
        "╚═══════════════════════╝\n\n"
        f"📦 <b>{data['title'][:70]}...</b>\n\n"
        "┏━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>📊 ИНФОРМАЦИЯ</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"💳 Текущая цена: <b>{format_price(price)} ₽</b>\n"
        f"🎯 Целевая цена: <b>{format_price(target_price)} ₽</b>\n"
        f"📉 Желаемая скидка: <b>{threshold}%</b>\n"
        f"💰 Экономия: <b>{format_price(saving)} ₽</b>\n\n"
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "┃  <b>⚙️ МОНИТОРИНГ</b>  ┃\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n\n"
        f"⏱️ Проверка: каждые {config.CHECK_INTERVAL} мин\n"
        f"🔔 Уведомление: при -{threshold}% и больше\n"
        f"📱 Статус: <b>Активен ✅</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 Вы получите уведомление при\n"
        "   снижении цены до целевого уровня!"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Открыть товар", url=data['url'])],
        [InlineKeyboardButton(text="📋 Мои товары", callback_data="show_my_products")],
        [InlineKeyboardButton(text="➕ Добавить еще", callback_data="add_more")]
    ])
    
    if is_callback:
        await message_obj.edit_text(success_text, reply_markup=keyboard, parse_mode="HTML")
    else:
        await message_obj.answer(success_text, reply_markup=keyboard, parse_mode="HTML")
    
    await state.clear()

# === CALLBACK HANDLERS ===

@router.callback_query(F.data == "cancel")
async def process_cancel_callback(callback: CallbackQuery, state: FSMContext):
    """Отмена"""
    await callback.answer()
    await state.clear()
    await callback.message.edit_text("❌ <b>Отменено</b>", parse_mode="HTML")

@router.callback_query(F.data == "add_more")
async def add_more_callback(callback: CallbackQuery, state: FSMContext):
    """Добавить еще"""
    await callback.answer()
    await state.clear()
    await state.set_state(AddProduct.waiting_for_url)
    
    text = (
        "╔════════════════════════╗\n"
        "║   ➕  <b>ДОБАВИТЬ ТОВАР</b>  ║\n"
        "╚════════════════════════╝\n\n"
        "🔗 Отправьте ссылку на товар с Ozon"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
    ])
    
    await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")

@router.callback_query(F.data == "show_my_products")
async def show_products_callback(callback: CallbackQuery):
    """Показать товары"""
    await callback.answer()
    await show_user_products(callback.message, callback.from_user.id)

@router.callback_query(F.data == "show_stats")
async def show_stats_callback(callback: CallbackQuery):
    """Показать статистику"""
    await callback.answer()
    await show_stats(callback.message, callback.from_user.id)

@router.callback_query(F.data.startswith("confirm_del_"))
async def confirm_delete(callback: CallbackQuery):
    """Подтверждение удаления"""
    try:
        product_id = int(callback.data.split("_")[2])
        user_id = callback.from_user.id
        
        product = db.get_product_by_id(product_id)
        
        if not product or product[7] != user_id:
            await callback.answer("❌ Нет прав", show_alert=True)
            return
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"delete_{product_id}"),
                InlineKeyboardButton(text="❌ Нет", callback_data="cancel_delete")
            ]
        ])
        
        await callback.message.edit_text(
            f"⚠️ <b>Удалить товар?</b>\n\n📦 {product[2][:60]}...",
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        
    except Exception as e:
        logger.error(f"Ошибка confirm_delete: {e}")
        await callback.answer("❌ Ошибка", show_alert=True)

@router.callback_query(F.data.startswith("delete_"))
async def process_delete(callback: CallbackQuery):
    """Удаление товара"""
    try:
        product_id = int(callback.data.split("_")[1])
        user_id = callback.from_user.id
        
        product = db.get_product_by_id(product_id)
        
        if not product or product[7] != user_id:
            await callback.answer("❌ Нет прав", show_alert=True)
            return
        
        db.delete_product(product_id, user_id)
        
        await callback.message.edit_text(
            f"✅ <b>ТОВАР УДАЛЕН</b>\n\n📦 {product[2][:60]}...",
            parse_mode="HTML"
        )
        
    except Exception as e:
        logger.error(f"Ошибка process_delete: {e}")
        await callback.answer("❌ Ошибка", show_alert=True)

@router.callback_query(F.data == "cancel_delete")
async def cancel_delete(callback: CallbackQuery):
    """Отмена удаления"""
    await callback.answer("Отменено")
    await show_user_products(callback.message, callback.from_user.id)

# === АДМИН CALLBACKS ===

@router.callback_query(F.data.startswith("admin_"))
async def admin_callback_handler(callback: CallbackQuery):
    """Админ callbacks"""
    user_id = callback.from_user.id
    
    if not await is_user_admin(user_id):
        await callback.answer("❌ Доступ запрещен", show_alert=True)
        return
    
    action = callback.data
    
    if action == "admin_close":
        await callback.message.delete()
        await callback.answer()
    
    # Другие админ-действия можно добавить позже

# === ФОНОВАЯ ПРОВЕРКА ===

async def check_prices():
    """Периодическая проверка всех товаров"""
    logger.info("🔄 Начинаем проверку цен...")
    
    global parser
    if not parser:
        parser = OzonParserAsync(headless=config.HEADLESS)
    
    products = db.get_all_active_products()
    logger.info(f"📊 Товаров для проверки: {len(products)}")
    
    for product in products:
        prod_id, user_id, url, old_price, threshold, title = product
        
        try:
            logger.info(f"🔍 Проверяем товар ID {prod_id}")
            new_price, new_title = await parser.get_product_info(url)
            
            if new_price is None:
                logger.warning(f"⚠️ Не удалось получить цену для товара {prod_id}")
                continue
            
            # Обновляем в БД
            db.update_product_price(prod_id, new_price, new_title or title)
            logger.info(f"💾 Цена обновлена: {new_price} ₽")
            
            # Проверяем изменение
            if old_price and old_price > 0:
                change_percent = abs((new_price - old_price) / old_price) * 100
                
                if change_percent >= threshold and new_price < old_price:
                    # Отправляем уведомление
                    price_diff = old_price - new_price
                    
                    notification = (
                        "╔═════════════════════════╗\n"
                        "║   🔥  <b>ЦЕНА СНИЗИЛАСЬ!</b>  ║\n"
                        "╚═════════════════════════╝\n\n"
                        f"<a href='{url}'><b>{title or new_title}</b></a>\n\n"
                        f"📉 Было: <s>{format_price(old_price)} ₽</s>\n"
                        f"💳 Стало: <b>{format_price(new_price)} ₽</b>\n"
                        f"🎁 Снижение: <b>-{format_price(price_diff)} ₽</b>\n"
                        f"📊 Скидка: <b>{change_percent:.1f}%</b>\n\n"
                        "🎉 <b>ЦЕЛЬ ДОСТИГНУТА!</b>"
                    )
                    
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🛒 КУПИТЬ", url=url)]
                    ])
                    
                    try:
                        await bot.send_message(
                            user_id,
                            notification,
                            reply_markup=keyboard,
                            parse_mode="HTML",
                            disable_web_page_preview=True
                        )
                        logger.info(f"✅ Уведомление отправлено пользователю {user_id}")
                    except Exception as e:
                        logger.error(f"❌ Ошибка отправки уведомления: {e}")
            
            await asyncio.sleep(5)
            
        except Exception as e:
            logger.error(f"❌ Ошибка проверки товара {prod_id}: {e}")
            continue
    
    logger.info("✅ Проверка цен завершена")

# === ЗАПУСК ===

async def on_startup():
    """При запуске"""
    logger.info("🚀 Бот запущен")
    
    scheduler.add_job(
        check_prices,
        trigger=IntervalTrigger(minutes=config.CHECK_INTERVAL),
        id='check_prices',
        replace_existing=True
    )
    scheduler.start()
    logger.info(f"⏰ Планировщик запущен (интервал: {config.CHECK_INTERVAL} мин)")

async def on_shutdown():
    """При остановке"""
    global parser
    if parser:
        await parser.close()
    
    scheduler.shutdown()
    logger.info("🔚 Бот остановлен")

async def main():
    """Главная функция"""
    dp.include_router(router)
    await on_startup()
    
    try:
        await dp.start_polling(bot)
    finally:
        await on_shutdown()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("👋 Бот остановлен пользователем")