# parser_stealth.py - ИСПРАВЛЕНО
from playwright.sync_api import sync_playwright
import time
import re
import random
from typing import Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OzonParserStealth:
    def __init__(self, headless=True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    def apply_stealth(self, page):
        """Применить stealth скрипты вручную"""
        page.add_init_script("""
            // Убираем webdriver
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            
            // Переопределяем plugins
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            
            // Переопределяем languages
            Object.defineProperty(navigator, 'languages', {
                get: () => ['ru-RU', 'ru', 'en-US', 'en']
            });
            
            // Chrome объект
            window.chrome = {
                runtime: {}
            };
            
            // Permissions
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
            
            // Переопределяем navigator.platform
            Object.defineProperty(navigator, 'platform', {
                get: () => 'Win32'
            });
            
            // Переопределяем hardwareConcurrency
            Object.defineProperty(navigator, 'hardwareConcurrency', {
                get: () => 8
            });
            
            // Переопределяем deviceMemory
            Object.defineProperty(navigator, 'deviceMemory', {
                get: () => 8
            });
        """)
    
    def init_browser(self):
        """Инициализация браузера"""
        if self.browser:
            return
        
        logger.info("🔄 Запуск браузера...")
        
        self.playwright = sync_playwright().start()
        
        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
                '--disable-infobars',
                '--window-position=0,0',
                '--ignore-certificate-errors',
                '--ignore-certificate-errors-spki-list',
            ]
        )
        
        self.context = self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            locale='ru-RU',
            timezone_id='Europe/Moscow',
            geolocation={'latitude': 55.7558, 'longitude': 37.6173},  # Москва
            permissions=['geolocation']
        )
        
        self.page = self.context.new_page()
        
        # Применяем stealth
        self.apply_stealth(self.page)
        
        logger.info("✅ Браузер запущен")
    
    def parse_price(self, price_text: str) -> Optional[float]:
        """Извлечь число из текста цены"""
        price_cleaned = re.sub(r'[^\d]', '', price_text)
        if price_cleaned:
            return float(price_cleaned)
        return None
    
    def get_product_info(self, url: str, max_retries=2) -> Tuple[Optional[float], Optional[str]]:
        """Получить цену и название"""
        for attempt in range(max_retries):
            try:
                if not self.browser:
                    self.init_browser()
                
                logger.info(f"🔍 Попытка {attempt + 1}/{max_retries}: {url}")
                
                # Переходим на главную
                self.page.goto('https://www.ozon.ru', wait_until='domcontentloaded', timeout=30000)
                time.sleep(random.uniform(2, 4))
                
                # Эмуляция действий
                self.page.mouse.move(
                    random.randint(100, 500),
                    random.randint(100, 500)
                )
                time.sleep(random.uniform(0.5, 1))
                
                # Переходим на товар
                self.page.goto(url, wait_until='domcontentloaded', timeout=30000)
                time.sleep(random.uniform(4, 6))
                
                # Прокрутка
                self.page.evaluate(f'window.scrollTo(0, {random.randint(200, 400)})')
                time.sleep(random.uniform(1, 2))
                
                # Проверка на блокировку
                content = self.page.content()
                
                if "доступ ограничен" in content.lower():
                    logger.warning(f"⚠️ Попытка {attempt + 1}: Блокировка")
                    
                    if attempt < max_retries - 1:
                        self.close()
                        time.sleep(random.uniform(10, 20))
                        continue
                    else:
                        with open('debug_blocked.html', 'w', encoding='utf-8') as f:
                            f.write(content)
                        return None, None
                
                # Ищем цену
                price = None
                title = None
                
                # Все span элементы
                spans = self.page.query_selector_all('span')
                
                for span in spans:
                    try:
                        text = span.inner_text().strip()
                        
                        if '₽' in text and len(text) < 30:
                            potential_price = self.parse_price(text)
                            if potential_price and potential_price >= 10:
                                if not price or potential_price > price:
                                    price = potential_price
                    except:
                        continue
                
                if price:
                    logger.info(f"💰 Цена найдена: {price}")
                
                # Название
                try:
                    h1 = self.page.query_selector('h1')
                    if h1:
                        title = h1.inner_text().strip()[:200]
                        logger.info(f"📦 Название: {title[:50]}...")
                except:
                    pass
                
                if price:
                    return price, title
                
                logger.warning(f"⚠️ Попытка {attempt + 1}: Цена не найдена")
                with open(f'debug_no_price_{attempt + 1}.html', 'w', encoding='utf-8') as f:
                    f.write(content)
                
                if attempt < max_retries - 1:
                    time.sleep(random.uniform(5, 10))
                
            except Exception as e:
                logger.error(f"❌ Ошибка при попытке {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    self.close()
                    time.sleep(random.uniform(5, 10))
        
        return None, None
    
    def close(self):
        """Закрыть браузер"""
        try:
            if self.page:
                self.page.close()
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
            logger.info("🔚 Браузер закрыт")
        except Exception as e:
            logger.debug(f"Ошибка при закрытии: {e}")
    
    def __del__(self):
        try:
            self.close()
        except:
            pass


# Тест
if __name__ == "__main__":
    print("="*60)
    print("🧪 ТЕСТ PLAYWRIGHT PARSER")
    print("="*60)
    
    # Тест с headless=True
    parser = OzonParserStealth(headless=True)
    
    url = input("\n📎 Введите ссылку на товар: ").strip()
    
    if url:
        print("\n🔄 Парсинг в HEADLESS режиме...\n")
        price, title = parser.get_product_info(url)
        
        print(f"\n{'='*60}")
        print(f"📊 РЕЗУЛЬТАТ:")
        print(f"{'='*60}")
        print(f"📦 Название: {title}")
        
        if price:
            print(f"💰 Цена: {price:,.0f} ₽")
            print(f"✅ УСПЕХ в headless!")
        else:
            print(f"❌ Не удалось получить цену")
            print(f"📄 Проверьте debug_*.html")
        
        print(f"{'='*60}\n")
    
    parser.close()