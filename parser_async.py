# parser_async.py - ИСПРАВЛЕННАЯ АСИНХРОННАЯ ВЕРСИЯ
from playwright.async_api import async_playwright
import asyncio
import re
import random
from typing import Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OzonParserAsync:
    def __init__(self, headless=True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    async def apply_stealth(self, page):
        """Применить stealth скрипты"""
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['ru-RU', 'ru', 'en-US', 'en']
            });
            window.chrome = { runtime: {} };
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
            Object.defineProperty(navigator, 'platform', {
                get: () => 'Win32'
            });
            Object.defineProperty(navigator, 'hardwareConcurrency', {
                get: () => 8
            });
            Object.defineProperty(navigator, 'deviceMemory', {
                get: () => 8
            });
        """)
    
    async def init_browser(self):
        """Инициализация браузера"""
        if self.browser:
            return
        
        logger.info("🔄 Запуск браузера...")
        
        self.playwright = await async_playwright().start()
        
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
            ]
        )
        
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            locale='ru-RU',
            timezone_id='Europe/Moscow'
        )
        
        self.page = await self.context.new_page()
        
        # Применяем stealth (с await!)
        await self.apply_stealth(self.page)
        
        logger.info("✅ Браузер запущен")
    
    def parse_price(self, price_text: str) -> Optional[float]:
        """Извлечь число из текста цены"""
        if not price_text:
            return None
        
        # Убираем HTML entities и спецсимволы
        import html
        price_text = html.unescape(price_text)  # Преобразует &thinsp; и другие
        
        # Убираем все кроме цифр
        price_cleaned = re.sub(r'[^\d]', '', price_text)
        
        if price_cleaned:
            try:
                return float(price_cleaned)
            except:
                return None
        return None
    
    async def get_product_info(self, url: str, max_retries=2) -> Tuple[Optional[float], Optional[str]]:
        """Получить цену и название"""
        for attempt in range(max_retries):
            try:
                if not self.browser:
                    await self.init_browser()
                
                logger.info(f"🔍 Попытка {attempt + 1}/{max_retries}: {url}")
                
                # Переходим на главную
                await self.page.goto('https://www.ozon.ru', wait_until='domcontentloaded', timeout=30000)
                await asyncio.sleep(random.uniform(2, 4))
                
                # Эмуляция действий
                await self.page.mouse.move(
                    random.randint(100, 500),
                    random.randint(100, 500)
                )
                await asyncio.sleep(random.uniform(0.5, 1))
                
                # Переходим на товар
                await self.page.goto(url, wait_until='domcontentloaded', timeout=30000)
                await asyncio.sleep(random.uniform(4, 6))
                
                # Прокрутка
                await self.page.evaluate(f'window.scrollTo(0, {random.randint(200, 400)})')
                await asyncio.sleep(random.uniform(1, 2))
                
                # Проверка на блокировку
                content = await self.page.content()
                
                if "доступ ограничен" in content.lower():
                    logger.warning(f"⚠️ Попытка {attempt + 1}: Блокировка")
                    
                    if attempt < max_retries - 1:
                        await self.close()
                        await asyncio.sleep(random.uniform(10, 20))
                        continue
                    else:
                        with open('debug_blocked.html', 'w', encoding='utf-8') as f:
                            f.write(content)
                        return None, None
                
                # Ищем цену
                price = None
                title = None
                
                # ПРИОРИТЕТ 1: Ищем цену с Ozon картой по классу tsHeadline600Large
                try:
                    price_elements = await self.page.query_selector_all('span.tsHeadline600Large')
                    
                    for elem in price_elements:
                        try:
                            text = await elem.inner_text()
                            text = text.strip()
                            
                            # Проверяем что это цена (содержит ₽)
                            if '₽' in text:
                                potential_price = self.parse_price(text)
                                if potential_price and potential_price >= 10:
                                    price = potential_price
                                    logger.info(f"💰 Цена найдена (Ozon карта - tsHeadline600Large): {price}")
                                    break
                        except:
                            continue
                except Exception as e:
                    logger.debug(f"Метод 1 не сработал: {e}")
                
                # ПРИОРИТЕТ 2: Если не нашли, ищем по частичному совпадению класса
                if not price:
                    try:
                        price_elements = await self.page.query_selector_all('span[class*="Headline600Large"]')
                        
                        for elem in price_elements:
                            try:
                                text = await elem.inner_text()
                                text = text.strip()
                                
                                if '₽' in text:
                                    potential_price = self.parse_price(text)
                                    if potential_price and potential_price >= 10:
                                        price = potential_price
                                        logger.info(f"💰 Цена найдена (метод 2 - Headline): {price}")
                                        break
                            except:
                                continue
                    except Exception as e:
                        logger.debug(f"Метод 2 не сработал: {e}")
                
                # ПРИОРИТЕТ 3: Ищем в HTML коде напрямую
                if not price:
                    try:
                        # Ищем в HTML паттерн с tsHeadline600Large
                        import re as regex
                        pattern = r'tsHeadline600Large[^>]*>([^<]*₽)'
                        matches = regex.findall(pattern, content)
                        
                        for match in matches:
                            potential_price = self.parse_price(match)
                            if potential_price and potential_price >= 10:
                                price = potential_price
                                logger.info(f"💰 Цена найдена (метод 3 - regex): {price}")
                                break
                    except Exception as e:
                        logger.debug(f"Метод 3 не сработал: {e}")
                
                # ПРИОРИТЕТ 4: Общий поиск по всем span
                if not price:
                    try:
                        all_spans = await self.page.query_selector_all('span')
                        
                        # Собираем все цены
                        prices_found = []
                        
                        for span in all_spans:
                            try:
                                text = await span.inner_text()
                                text = text.strip()
                                
                                if '₽' in text and len(text) < 30:
                                    potential_price = self.parse_price(text)
                                    if potential_price and potential_price >= 10:
                                        prices_found.append(potential_price)
                            except:
                                continue
                        
                        if prices_found:
                            # Берём максимальную цену (обычно это цена с картой на первом месте)
                            price = max(prices_found)
                            logger.info(f"💰 Цена найдена (метод 4 - max из {len(prices_found)}): {price}")
                        
                    except Exception as e:
                        logger.debug(f"Метод 4 не сработал: {e}")
                
                # Получаем название
                try:
                    h1 = await self.page.query_selector('h1')
                    if h1:
                        title = (await h1.inner_text()).strip()[:200]
                        logger.info(f"📦 Название: {title[:50]}...")
                except:
                    pass
                
                if price:
                    return price, title
                
                # Если цена не найдена - сохраняем для отладки
                logger.warning(f"⚠️ Попытка {attempt + 1}: Цена не найдена")
                with open(f'debug_no_price_{attempt + 1}.html', 'w', encoding='utf-8') as f:
                    f.write(content)
                
                logger.info("💡 Для отладки проверьте файл debug_no_price_*.html")
                
                if attempt < max_retries - 1:
                    await asyncio.sleep(random.uniform(5, 10))
                
            except Exception as e:
                logger.error(f"❌ Ошибка при попытке {attempt + 1}: {e}")
                import traceback
                traceback.print_exc()
                if attempt < max_retries - 1:
                    await self.close()
                    await asyncio.sleep(random.uniform(5, 10))
        
        return None, None
    
    async def close(self):
        """Закрыть браузер"""
        try:
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
            logger.info("🔚 Браузер закрыт")
        except Exception as e:
            logger.debug(f"Ошибка при закрытии: {e}")
        finally:
            self.browser = None
            self.playwright = None
            self.page = None
            self.context = None


# Тест
async def test_parser():
    print("="*60)
    print("🧪 ТЕСТ ASYNC PLAYWRIGHT PARSER")
    print("="*60)
    
    parser = OzonParserAsync(headless=True)
    
    url = input("\n📎 Введите ссылку на товар: ").strip()
    
    if url:
        print("\n🔄 Начинаем парсинг...\n")
        price, title = await parser.get_product_info(url)
        
        print(f"\n{'='*60}")
        print(f"📊 РЕЗУЛЬТАТ:")
        print(f"{'='*60}")
        print(f"📦 Название: {title}")
        
        if price:
            print(f"💰 Цена: {price:,.0f} ₽")
            print(f"✅ УСПЕХ!")
        else:
            print(f"❌ Цена не найдена")
        
        print(f"{'='*60}\n")
    
    await parser.close()

if __name__ == "__main__":
    asyncio.run(test_parser())