import sqlite3
import json
import hashlib
from datetime import datetime, timedelta
from contextlib import contextmanager

class Database:
    def __init__(self, db_path='bot_data.db'):
        self.db_path = db_path
        self.init_db()
    
    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()
    
    def init_db(self):
        with self.get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS product_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    imt_id TEXT NOT NULL,
                    user_id INTEGER,
                    check_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    total_photos INTEGER,
                    nsfw_photos INTEGER,
                    brand TEXT
                )
            ''')
            
            conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_product_checks_imt_date 
                ON product_checks(imt_id, check_date)
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS photo_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    photo_hash TEXT UNIQUE NOT NULL,
                    nsfw_label TEXT,
                    nsfw_score REAL,
                    cached_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    min_confidence REAL DEFAULT 50,
                    export_format TEXT DEFAULT 'txt',
                    language TEXT DEFAULT 'ru'
                )
            ''')
    
    def get_cached_check(self, imt_id):
        with self.get_connection() as conn:
            yesterday = datetime.now() - timedelta(days=1)
            row = conn.execute(
                'SELECT * FROM product_checks WHERE imt_id = ? AND check_date > ? ORDER BY check_date DESC LIMIT 1',
                (imt_id, yesterday)
            ).fetchone()
            return dict(row) if row else None
    
    def save_check(self, imt_id, user_id, total_photos, nsfw_photos, brand=None):
        with self.get_connection() as conn:
            conn.execute(
                '''INSERT OR REPLACE INTO product_checks 
                   (imt_id, user_id, total_photos, nsfw_photos, brand, check_date) 
                   VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)''',
                (imt_id, user_id, total_photos, nsfw_photos, brand)
            )
    
    def get_cached_photo(self, image_bytes):
        photo_hash = hashlib.md5(image_bytes).hexdigest()
        with self.get_connection() as conn:
            row = conn.execute(
                'SELECT * FROM photo_cache WHERE photo_hash = ?',
                (photo_hash,)
            ).fetchone()
            return dict(row) if row else None
    
    def save_photo_cache(self, image_bytes, nsfw_label, nsfw_score):
        photo_hash = hashlib.md5(image_bytes).hexdigest()
        with self.get_connection() as conn:
            conn.execute(
                '''INSERT OR REPLACE INTO photo_cache 
                   (photo_hash, nsfw_label, nsfw_score, cached_date) 
                   VALUES (?, ?, ?, CURRENT_TIMESTAMP)''',
                (photo_hash, nsfw_label, nsfw_score)
            )
    
    def get_brand_stats(self, brand):
        with self.get_connection() as conn:
            row = conn.execute('''
                SELECT 
                    COUNT(*) as total_checks,
                    AVG(CAST(nsfw_photos AS FLOAT) / NULLIF(total_photos, 0) * 100) as avg_nsfw_percent,
                    SUM(nsfw_photos) as total_nsfw,
                    SUM(total_photos) as total_photos
                FROM product_checks 
                WHERE brand = ?
            ''', (brand,)).fetchone()
            return dict(row) if row else None
    
    def get_user_stats(self, user_id):
        with self.get_connection() as conn:
            row = conn.execute('''
                SELECT 
                    COUNT(*) as total_checks,
                    SUM(total_photos) as total_photos,
                    SUM(nsfw_photos) as total_nsfw
                FROM product_checks 
                WHERE user_id = ?
            ''', (user_id,)).fetchone()
            return dict(row) if row else None
    
    def get_user_settings(self, user_id):
        with self.get_connection() as conn:
            row = conn.execute(
                'SELECT * FROM user_settings WHERE user_id = ?',
                (user_id,)
            ).fetchone()
            if row:
                return dict(row)
            
            conn.execute(
                'INSERT INTO user_settings (user_id) VALUES (?)',
                (user_id,)
            )
            return {'user_id': user_id, 'min_confidence': 50, 'export_format': 'txt', 'language': 'ru'}
    
    def update_user_settings(self, user_id, **kwargs):
        with self.get_connection() as conn:
            for key, value in kwargs.items():
                conn.execute(
                    f'UPDATE user_settings SET {key} = ? WHERE user_id = ?',
                    (value, user_id)
                )
    
    def clean_old_cache(self, days=7):
        with self.get_connection() as conn:
            old_date = datetime.now() - timedelta(days=days)
            conn.execute(
                'DELETE FROM photo_cache WHERE cached_date < ?',
                (old_date,)
            )