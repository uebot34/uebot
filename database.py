import sqlite3
from datetime import datetime, timedelta
from typing import Optional, Dict, List


class Database:
    def __init__(self, db_path: str = "taxi_bot.db"):
        self.db_path = db_path
        self.init_db()
    
    def get_connection(self):
        return sqlite3.connect(self.db_path)
    
    def init_db(self):
        """Инициализация базы данных"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Таблица смен
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                shift_type TEXT DEFAULT 'custom',
                cash_register REAL NOT NULL,
                tips REAL NOT NULL,
                extra_income REAL NOT NULL,
                driver_percentage REAL NOT NULL,
                comment TEXT,
                clean_earnings REAL NOT NULL,
                mileage_start INTEGER,
                mileage_end INTEGER,
                yandex_cash REAL,
                yandex_cashless REAL,
                bort REAL,
                wash REAL,
                fuel REAL,
                water REAL,
                extra_expenses REAL,
                extra_expenses_comment TEXT,
                start_cash REAL,
                tips_amount REAL
            )
        """)
        
        # Таблица настроек
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                user_id INTEGER PRIMARY KEY,
                driver_percentage REAL DEFAULT 25.0,
                bort_percentage REAL DEFAULT 40.0
            )
        """)
        # Миграция: добавить колонку bort_percentage, если её нет
        try:
            cursor.execute("ALTER TABLE settings ADD COLUMN bort_percentage REAL DEFAULT 40.0")
        except Exception:
            pass
        
        conn.commit()
        conn.close()
    
    def add_shift(self, user_id: int, cash_register: float, tips: float, 
                  extra_income: float, driver_percentage: float, comment: Optional[str] = None):
        """Добавление новой смены"""
        clean_earnings = (cash_register * driver_percentage / 100) + tips + extra_income
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO shifts (user_id, cash_register, tips, extra_income, driver_percentage, comment, clean_earnings)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, cash_register, tips, extra_income, driver_percentage, comment, clean_earnings))
        conn.commit()
        conn.close()
        
        return clean_earnings
    
    def get_driver_percentage(self, user_id: int) -> float:
        """Получение процента водителя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT driver_percentage FROM settings WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result and result[0] is not None:
            return result[0]
        return 25.0  # Значение по умолчанию
    
    def get_bort_percentage(self, user_id: int) -> float:
        """Получение процента от борта"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT bort_percentage FROM settings WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        conn.close()
        if result and result[0] is not None:
            return result[0]
        return 40.0
    
    def set_driver_percentage(self, user_id: int, percentage: float):
        """Установка процента водителя"""
        bort = self.get_bort_percentage(user_id)
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO settings (user_id, driver_percentage, bort_percentage)
            VALUES (?, ?, ?)
        """, (user_id, percentage, bort))
        conn.commit()
        conn.close()
    
    def set_bort_percentage(self, user_id: int, percentage: float):
        """Установка процента от борта"""
        driver = self.get_driver_percentage(user_id)
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO settings (user_id, driver_percentage, bort_percentage)
            VALUES (?, ?, ?)
        """, (user_id, driver, percentage))
        conn.commit()
        conn.close()
    
    def get_statistics(self, user_id: int, days: int) -> Dict[str, float]:
        """Получение статистики за период"""
        date_from = datetime.now() - timedelta(days=days)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                SUM(clean_earnings) as total_earnings,
                SUM(tips) as total_tips,
                SUM(extra_income) as total_extra,
                SUM(cash_register * driver_percentage / 100) as total_cash_profit,
                SUM(cash_register) as total_cash_register,
                COUNT(*) as shift_count
            FROM shifts
            WHERE user_id = ? AND date >= ?
        """, (user_id, date_from))
        
        result = cursor.fetchone()
        conn.close()
        
        return {
            'total_earnings': result[0] or 0,
            'total_tips': result[1] or 0,
            'total_extra': result[2] or 0,
            'total_cash_profit': result[3] or 0,
            'total_cash_register': result[4] or 0,
            'shift_count': result[5] or 0
        }
    
    def get_recent_shifts(self, user_id: int, limit: int = 5) -> List[Dict]:
        """Получение последних смен"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, cash_register, tips, extra_income, comment, clean_earnings
            FROM shifts
            WHERE user_id = ?
            ORDER BY date DESC
            LIMIT ?
        """, (user_id, limit))
        
        shifts = []
        for row in cursor.fetchall():
            shifts.append({
                'date': row[0],
                'cash_register': row[1],
                'tips': row[2],
                'extra_income': row[3],
                'comment': row[4],
                'clean_earnings': row[5]
            })
        
        conn.close()
        return shifts
    
    def get_top_shifts(self, user_id: int, days: int, limit: int = 10) -> List[Dict]:
        """Получение топ смен по заработку"""
        date_from = datetime.now() - timedelta(days=days)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT date, cash_register, tips, extra_income, comment, clean_earnings, driver_percentage
            FROM shifts
            WHERE user_id = ? AND date >= ?
            ORDER BY clean_earnings DESC
            LIMIT ?
        """, (user_id, date_from, limit))
        
        shifts = []
        for row in cursor.fetchall():
            shifts.append({
                'date': row[0],
                'cash_register': row[1],
                'tips': row[2],
                'extra_income': row[3],
                'comment': row[4],
                'clean_earnings': row[5],
                'driver_percentage': row[6]
            })
        
        conn.close()
        return shifts
    
    def add_day_shift(self, user_id: int, shift_type: str, mileage_start: int, mileage_end: int,
                      yandex_cash: float, yandex_cashless: float, tips_amount: float, bort: float,
                      wash: float, fuel: float, water: float, extra_expenses: float,
                      extra_expenses_comment: str, start_cash: float):
        """Добавление дневной/ночной/суточной смены"""
        yandex_revenue = yandex_cash + yandex_cashless
        total_revenue = yandex_revenue + bort
        total_cash = start_cash + yandex_cash + bort - wash - fuel - (water or 0) - (extra_expenses or 0)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO shifts (
                user_id, shift_type, cash_register, tips, extra_income, driver_percentage,
                clean_earnings, mileage_start, mileage_end, yandex_cash, yandex_cashless,
                bort, wash, fuel, water, extra_expenses, extra_expenses_comment,
                start_cash, tips_amount
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, shift_type, total_revenue, tips_amount, 0, 0,
            total_revenue, mileage_start, mileage_end, yandex_cash, yandex_cashless,
            bort, wash, fuel, water, extra_expenses, extra_expenses_comment,
            start_cash, tips_amount
        ))
        shift_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return {
            'shift_id': shift_id,
            'mileage': mileage_end - mileage_start,
            'yandex_revenue': yandex_revenue,
            'total_revenue': total_revenue,
            'total_cash': total_cash
        }
    
    def get_shift_for_user(self, user_id: int, shift_id: int) -> Optional[Dict]:
        """Получить смену по id для пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, date, shift_type, cash_register, tips, extra_income, driver_percentage,
                   comment, clean_earnings, mileage_start, mileage_end, yandex_cash, yandex_cashless,
                   bort, wash, fuel, water, extra_expenses, extra_expenses_comment, start_cash, tips_amount
            FROM shifts
            WHERE id = ? AND user_id = ?
        """, (shift_id, user_id))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        keys = [
            'id','user_id','date','shift_type','cash_register','tips','extra_income','driver_percentage',
            'comment','clean_earnings','mileage_start','mileage_end','yandex_cash','yandex_cashless',
            'bort','wash','fuel','water','extra_expenses','extra_expenses_comment','start_cash','tips_amount'
        ]
        return dict(zip(keys, row))
    
    def get_statistics_by_type(self, user_id: int, days: int, stat_type: str) -> Dict[str, float]:
        """Получение статистики по конкретному типу"""
        date_from = datetime.now() - timedelta(days=days)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if stat_type == 'cash':
            cursor.execute("""
                SELECT 
                    SUM(cash_register) as total,
                    SUM(cash_register * driver_percentage / 100) as total_profit,
                    AVG(cash_register) as avg,
                    MAX(cash_register) as max,
                    MIN(cash_register) as min,
                    COUNT(*) as count
                FROM shifts
                WHERE user_id = ? AND date >= ?
            """, (user_id, date_from))
        elif stat_type == 'tips':
            cursor.execute("""
                SELECT 
                    SUM(tips) as total,
                    SUM(tips) as total_profit,
                    AVG(tips) as avg,
                    MAX(tips) as max,
                    MIN(tips) as min,
                    COUNT(*) as count
                FROM shifts
                WHERE user_id = ? AND date >= ?
            """, (user_id, date_from))
        elif stat_type == 'extra':
            cursor.execute("""
                SELECT 
                    SUM(extra_income) as total,
                    SUM(extra_income) as total_profit,
                    AVG(extra_income) as avg,
                    MAX(extra_income) as max,
                    MIN(extra_income) as min,
                    COUNT(*) as count
                FROM shifts
                WHERE user_id = ? AND date >= ?
            """, (user_id, date_from))
        
        result = cursor.fetchone()
        conn.close()
        
        return {
            'total': result[0] or 0,
            'total_profit': result[1] or 0,
            'avg': result[2] or 0,
            'max': result[3] or 0,
            'min': result[4] or 0,
            'count': result[5] or 0
        }
