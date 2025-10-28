# database.py - СИНХРОННАЯ ВЕРСИЯ
import sqlite3
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_name: str):
        self.db_name = db_name
        self.init_db()
    
    def get_connection(self):
        """Получить подключение к БД"""
        return sqlite3.connect(self.db_name)
    
    def init_db(self):
        """Инициализация базы данных"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Включаем foreign keys
        cursor.execute("PRAGMA foreign_keys = ON")
        
        # Таблица пользователей
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Таблица товаров
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                url TEXT NOT NULL,
                title TEXT,
                current_price REAL,
                initial_price REAL,
                threshold_percent REAL DEFAULT 5.0,
                last_check TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE,
                UNIQUE(user_id, url)
            )
        ''')
        
        # Таблица истории цен
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                price REAL,
                checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
            )
        ''')
        
        # Индексы
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_products_user_id ON products(user_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_price_history_product_id ON price_history(product_id)')
        
        conn.commit()
        conn.close()
        logger.info("✅ База данных инициализирована")
    
    def add_user(self, user_id: int, username: str = None, first_name: str = None):
        """Добавить или обновить пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO users (user_id, username, first_name, last_active) 
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_active = CURRENT_TIMESTAMP
        ''', (user_id, username, first_name))
        
        conn.commit()
        conn.close()
    
    def add_product(self, user_id: int, url: str, threshold: float = 5.0) -> int:
        """Добавить товар для отслеживания"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Проверяем, не отслеживается ли уже
            cursor.execute(
                'SELECT id FROM products WHERE user_id = ? AND url = ? AND is_active = 1',
                (user_id, url)
            )
            existing = cursor.fetchone()
            
            if existing:
                conn.close()
                raise ValueError("Этот товар уже отслеживается")
            
            # Добавляем товар
            cursor.execute('''
                INSERT INTO products (user_id, url, threshold_percent)
                VALUES (?, ?, ?)
            ''', (user_id, url, threshold))
            
            product_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            logger.info(f"✅ Добавлен товар ID {product_id} для пользователя {user_id}")
            return product_id
            
        except sqlite3.IntegrityError as e:
            conn.close()
            logger.error(f"Ошибка целостности: {e}")
            raise ValueError("Ошибка при добавлении товара")
    
    def update_product_price(self, product_id: int, price: float, title: str = None):
        """Обновить цену товара"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # Получаем текущие данные
            cursor.execute(
                'SELECT current_price, initial_price FROM products WHERE id = ?',
                (product_id,)
            )
            result = cursor.fetchone()
            
            if not result:
                conn.close()
                logger.warning(f"Товар ID {product_id} не найден")
                return
            
            current_price, initial_price = result
            
            # Если это первое обновление, устанавливаем initial_price
            if initial_price is None:
                cursor.execute('''
                    UPDATE products 
                    SET current_price = ?, 
                        initial_price = ?,
                        last_check = CURRENT_TIMESTAMP,
                        title = COALESCE(?, title)
                    WHERE id = ?
                ''', (price, price, title, product_id))
            else:
                cursor.execute('''
                    UPDATE products 
                    SET current_price = ?,
                        last_check = CURRENT_TIMESTAMP,
                        title = COALESCE(?, title)
                    WHERE id = ?
                ''', (price, title, product_id))
            
            # Добавляем в историю
            cursor.execute(
                'INSERT INTO price_history (product_id, price) VALUES (?, ?)',
                (product_id, price)
            )
            
            conn.commit()
            conn.close()
            logger.info(f"✅ Обновлена цена товара ID {product_id}: {price}")
            
        except Exception as e:
            conn.close()
            logger.error(f"Ошибка обновления цены: {e}")
            raise
    
    def get_user_products(self, user_id: int) -> List[Tuple]:
        """Получить все активные товары пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, url, title, current_price, initial_price, 
                   threshold_percent, is_active, user_id
            FROM products 
            WHERE user_id = ? AND is_active = 1
            ORDER BY created_at DESC
        ''', (user_id,))
        
        products = cursor.fetchall()
        conn.close()
        
        return products
    
    def get_all_active_products(self) -> List[Tuple]:
        """Получить все активные товары для проверки"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, user_id, url, current_price, threshold_percent, title
            FROM products 
            WHERE is_active = 1
            ORDER BY last_check ASC NULLS FIRST
        ''')
        
        products = cursor.fetchall()
        conn.close()
        
        return products
    
    def delete_product(self, product_id: int, user_id: int) -> bool:
        """Удалить товар из отслеживания"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            'UPDATE products SET is_active = 0 WHERE id = ? AND user_id = ?',
            (product_id, user_id)
        )
        
        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()
        
        if deleted:
            logger.info(f"✅ Товар ID {product_id} удален пользователем {user_id}")
        
        return deleted
    
    def get_product_by_id(self, product_id: int) -> Optional[Tuple]:
        """Получить товар по ID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            'SELECT id, url, title, current_price, initial_price, threshold_percent, is_active, user_id FROM products WHERE id = ? AND is_active = 1',
            (product_id,)
        )
        
        product = cursor.fetchone()
        conn.close()
        
        return product
    
    def get_product_count(self, user_id: int) -> int:
        """Количество товаров пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            'SELECT COUNT(*) FROM products WHERE user_id = ? AND is_active = 1',
            (user_id,)
        )
        
        count = cursor.fetchone()[0]
        conn.close()
        
        return count