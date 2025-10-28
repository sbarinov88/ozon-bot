# parser.py - УПРОЩЕННАЯ СОВМЕСТИМАЯ ВЕРСИЯ
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
import time
import re
import pickle
import os
import random
from typing import Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OzonParser:
    def __init__(self, headless=True, cookies_file='ozon_cookies.pkl'):
        self.headless = headless
        self.cookies_file = cookies_file
        self.driver = None
    
    def init_driver(self):
        """Инициализация драйвера - упрощённая версия"""
        if self.driver:
            return
        
        options = uc.ChromeOptions()
        
        # Минимальные настройки
        if self.headless:
            options.add_argument('--headless=new')
        
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--window-size=1920,1080')
        
        try:
            # Простая инициализация без сложных опций
            self.driver = uc.Chrome(
                options=options,
                use_subprocess=False,  # Изменено на False
                version_main=None
            )
            
            logger.info("✅ Драйвер инициализирован")
            
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации драйвера: {e}")
            raise
    
    def load_cookies(self):
        """Загрузить cookies"""
        if os.path.exists(self.cookies_file):
            try:
                with open(self.cookies_file, 'rb') as f:
                    cookies = pickle.load(f)
                for cookie in cookies:
                    try:
                        self.driver.add_cookie(cookie)
                    except:
                        pass
                logger.info("📂 Cookies загружены")
                return True
            except Exception as e:
                logger.warning(f"⚠️ Не удалось загрузить cookies: {e}")
        return False
    
    def save_cookies(self):
        """Сохранить cookies"""
        try:
            with open(self.cookies_file, 'wb') as f:
                pickle.dump(self.driver.get_cookies(), f)
            logger.info("💾 Cookies сохранены")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось сохранить cookies: {e}")
    
    def parse_price(self, price_text: str) -> Optional[float]:
        """Извлечь число из текста цены"""
        price_cleaned = re.sub(r'[^\d]', '', price_text)
        if price_cleaned:
            return float(price_cleaned)
        return None
    
    def get_product_info(self, url: str, max_retries=2) -> Tuple[Optional[float], Optional[str]]:
        """
        Получить цену и название товара
        Возвращает: (цена, название)
        """
        for attempt in range(max_retries):
            try:
                if not self.driver:
                    self.init_driver()
                
                logger.info(f"🔍 Попытка {attempt + 1}/{max_retries}: {url}")
                
                # Заходим на главную
                self.driver.get('https://www.ozon.ru')
                time.sleep(random.uniform(3, 5))
                
                # Загружаем cookies
                self.load_cookies()
                
                # Прокрутка
                self.driver.execute_script("window.scrollTo(0, 200);")
                time.sleep(1)
                
                # Переходим на товар
                self.driver.get(url)
                time.sleep(random.uniform(5, 7))
                
                # Сохраняем cookies
                self.save_cookies()
                
                # Проверка на блокировку
                page_source = self.driver.page_source
                
                if "доступ ограничен" in page_source.lower() or "access denied" in page_source.lower():
                    logger.warning(f"⚠️ Попытка {attempt + 1}: Обнаружена блокировка")
                    
                    with open('debug_blocked.html', 'w', encoding='utf-8') as f:
                        f.write(page_source)
                    
                    if attempt < max_retries - 1:
                        self.close()
                        time.sleep(random.uniform(10, 15))
                        continue
                    else:
                        return None, None
                
                # Ищем цену
                price = None
                title = None
                
                # Способ 1: Ищем все span элементы с ценой
                try:
                    all_elements = self.driver.find_elements(By.TAG_NAME, "span")
                    
                    for elem in all_elements:
                        try:
                            text = elem.text.strip()
                            
                            # Паттерн цены: цифры и символ рубля
                            if '₽' in text and len(text) < 30:
                                # Проверяем что это похоже на цену
                                if re.search(r'\d+\s*₽', text):
                                    potential_price = self.parse_price(text)
                                    
                                    # Фильтруем слишком маленькие числа
                                    if potential_price and potential_price >= 10:
                                        # Берём первую найденную цену (обычно это цена с картой)
                                        if not price or potential_price > price:
                                            price = potential_price
                        except:
                            continue
                    
                    if price:
                        logger.info(f"💰 Цена найдена: {price}")
                    
                except Exception as e:
                    logger.error(f"Ошибка поиска цены: {e}")
                
                # Получаем название
                try:
                    title_element = self.driver.find_element(By.TAG_NAME, "h1")
                    title = title_element.text.strip()[:200]
                    logger.info(f"📦 Название: {title[:50]}...")
                except Exception as e:
                    logger.warning(f"⚠️ Не удалось получить название: {e}")
                
                if price:
                    return price, title
                
                # Сохраняем для отладки
                logger.warning(f"⚠️ Попытка {attempt + 1}: Цена не найдена")
                with open(f'debug_no_price_{attempt + 1}.html', 'w', encoding='utf-8') as f:
                    f.write(page_source)
                
                if attempt < max_retries - 1:
                    time.sleep(random.uniform(5, 8))
                
            except Exception as e:
                logger.error(f"❌ Ошибка при попытке {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    self.close()
                    time.sleep(random.uniform(5, 10))
        
        logger.error("❌ Не удалось получить цену после всех попыток")
        return None, None
    
    def close(self):
        """Закрыть драйвер"""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("🔚 Драйвер закрыт")
            except:
                pass
            self.driver = None
    
    def __del__(self):
        self.close()


# Тестирование
if __name__ == "__main__":
    print("="*60)
    print("🧪 ТЕСТ ПАРСЕРА OZON")
    print("="*60)
    
    parser = OzonParser(headless=False)
    
    # Тестовая ссылка
    test_url = input("\n📎 Введите ссылку на товар Ozon: ").strip()
    
    if test_url:
        print("\n🔄 Начинаем парсинг...\n")
        price, title = parser.get_product_info(test_url)
        
        print(f"\n{'='*60}")
        print(f"📊 РЕЗУЛЬТАТ:")
        print(f"{'='*60}")
        print(f"📦 Название: {title}")
        
        if price:
            print(f"💰 Цена: {price:,.0f} ₽")
            print(f"✅ УСПЕХ!")
        else:
            print(f"❌ Цена не найдена")
            print(f"📄 Проверьте файлы debug_*.html")
        
        print(f"{'='*60}\n")
    
    parser.close()