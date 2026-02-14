import requests
import io
import re
import time
import zipfile
import os
import asyncio
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

import config
from database import Database

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

import torch
logger.info(f"PyTorch версия: {torch.__version__}")
logger.info(f"CUDA доступна: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    logger.info(f"GPU: {torch.cuda.get_device_name(0)}")
    logger.info(f"Память: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB")


class NSFWDetector:
    def __init__(self):
        logger.info("Загружаю Freepik/nsfw_image_detector...")
        try:
            from nsfw_image_detector import NSFWDetector as FreepikDetector
            
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info(f"Использую устройство: {self.device}")
            
            dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
            self.detector = FreepikDetector(dtype=dtype, device=self.device)
            logger.info("Freepik NSFW Detector загружен!")
            
        except ImportError:
            logger.error("Ошибка: установите nsfw-image-detector")
            raise
    
    def check_image(self, img_bytes):
        try:
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            probs = self.detector.predict_proba(img)[0]
            is_nsfw = self.detector.is_nsfw(img, "medium")
            nsfw_score = max(probs.get('medium', 0), probs.get('high', 0)) * 100
            
            logger.debug(f"NSFW проверка: neutral={probs.get('neutral',0):.2%}, "
                        f"low={probs.get('low',0):.2%}, medium={probs.get('medium',0):.2%}, "
                        f"high={probs.get('high',0):.2%}")
            
            return ('nsfw' if is_nsfw else 'normal'), round(nsfw_score, 2)
            
        except Exception as e:
            logger.error(f"Ошибка проверки изображения: {e}")
            return 'error', 0.0


class WbParser:
    def __init__(self, db):
        self.db = db
        self.session = requests.Session()
        self.setup_session()
        self.nsfw_detector = NSFWDetector()
        logger.info("WB Parser инициализирован")
    
    def setup_session(self):
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': '*/*',
            'Accept-Language': 'ru-RU,ru;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Origin': 'https://www.wildberries.ru',
            'Referer': 'https://www.wildberries.ru/',
            'Sec-Fetch-Mode': 'cors',
            'X-Requested-With': 'XMLHttpRequest',
        })
        
        if config.WB_X_WBAAS_TOKEN:
            self.session.cookies.set('x_wbaas_token', config.WB_X_WBAAS_TOKEN, domain='.wildberries.ru')
        if config.WB_WBAUID:
            self.session.cookies.set('_wbauid', config.WB_WBAUID, domain='.wildberries.ru')
        if config.WB_DEVICEID:
            self.session.cookies.set('Deviceid', config.WB_DEVICEID, domain='.wildberries.ru')
    
    def update_cookies(self, x_wbaas_token, wbauid, deviceid):
        self.session.cookies.set('x_wbaas_token', x_wbaas_token, domain='.wildberries.ru')
        self.session.cookies.set('_wbauid', wbauid, domain='.wildberries.ru')
        self.session.cookies.set('Deviceid', deviceid, domain='.wildberries.ru')
        logger.info("Cookies обновлены")
    
    def nm_to_imt(self, nm_id):
        try:
            url = "https://www.wildberries.ru/__internal/u-card/cards/v4/detail"
            params = {
                'appType': '1', 'curr': 'rub', 'dest': '-2228364',
                'spp': '30', 'ab_testing': 'false', 'lang': 'ru', 'nm': nm_id
            }
            
            resp = self.session.get(url, params=params, timeout=10)
            if resp.status_code != 200:
                logger.warning(f"Ошибка получения деталей для {nm_id}: {resp.status_code}")
                return str(nm_id)
            
            data = resp.json()
            products = data.get('products', [])
            if products and len(products) > 0:
                root = products[0].get('root')
                if root:
                    logger.info(f"NM {nm_id} -> IMT {root}")
                    return str(root)
            
            return str(nm_id)
        except Exception as e:
            logger.error(f"Ошибка преобразования {nm_id}: {e}")
            return str(nm_id)
    
    def extract_imt_id(self, text):
        imt_match = re.search(r'[?&]imtId=(\d+)', text)
        if imt_match:
            return imt_match.group(1)
        
        catalog_match = re.search(r'/catalog/(\d+)/', text)
        if catalog_match:
            nm_id = catalog_match.group(1)
            logger.info(f"Найден NM ID: {nm_id}")
            return self.nm_to_imt(nm_id)
        
        if text.strip().isdigit():
            return self.nm_to_imt(text.strip())
        
        return None
    
    def get_feedback_photos(self, imt_id):
        url = f"https://feedbacks1.wb.ru/feedbacks/v2/{imt_id}"
        
        try:
            resp = self.session.get(url, timeout=15)
            if resp.status_code != 200:
                logger.warning(f"Ошибка {resp.status_code} для {imt_id}")
                return [], 0, None
            
            data = resp.json()
            photos_list = []
            total_reviews = data.get('feedbackCount', 0)
            
            logger.info(f"Товар {imt_id}: отзывов {total_reviews}, с фото {data.get('feedbackCountWithPhoto', 0)}")
            
            feedbacks = data.get('feedbacks')
            if not feedbacks:
                return [], total_reviews, None
            
            brand = None
            for feedback in feedbacks:
                if not feedback:
                    continue
                
                if not brand:
                    brand = feedback.get('brandName')
                    
                fb_id = feedback.get('id', 'unknown')
                fb_text = feedback.get('text', '') or feedback.get('pros', '') or feedback.get('cons', '')
                fb_rating = feedback.get('productValuation', 0)
                
                photos = feedback.get('photos')
                if not photos:
                    continue
                
                for photo in photos:
                    if not photo:
                        continue
                        
                    key = photo.get('key')
                    if key:
                        try:
                            prefix, uuid = key.split('/')
                            photo_url = f"https://feedback-{int(prefix):02d}.wbbasket.ru/{uuid}/fs.webp"
                            
                            photos_list.append({
                                'imt_id': imt_id,
                                'uuid': uuid,
                                'url': photo_url,
                                'feedback_id': fb_id,
                                'feedback_text': fb_text[:150],
                                'rating': fb_rating
                            })
                        except:
                            continue
            
            return photos_list, total_reviews, brand
        
        except Exception as e:
            logger.error(f"Ошибка парсинга {imt_id}: {e}")
            return [], 0, None
    
    async def download_and_check_async(self, photo_info):
        try:
            cached = self.db.get_cached_photo(photo_info['url'].encode())
            if cached:
                logger.debug(f"Использую кэш для {photo_info['uuid']}")
                return {
                    **photo_info,
                    'nsfw_label': cached['nsfw_label'],
                    'nsfw_score': cached['nsfw_score'],
                    'image_bytes': None
                }
            
            resp = self.session.get(photo_info['url'], timeout=10)
            
            if resp.status_code == 200:
                label, score = self.nsfw_detector.check_image(resp.content)
                
                self.db.save_photo_cache(resp.content, label, score)
                
                return {
                    **photo_info,
                    'nsfw_label': label,
                    'nsfw_score': score,
                    'image_bytes': resp.content if label == 'nsfw' else None
                }
            return {**photo_info, 'nsfw_label': 'download_error', 'nsfw_score': 0}
        
        except Exception as e:
            logger.error(f"Ошибка проверки фото: {e}")
            return {**photo_info, 'nsfw_label': 'error', 'nsfw_score': 0}
    
    async def check_photos_batch(self, photos, batch_size=10):
        results = []
        for i in range(0, len(photos), batch_size):
            batch = photos[i:i + batch_size]
            batch_results = await asyncio.gather(
                *[self.download_and_check_async(photo) for photo in batch]
            )
            results.extend(batch_results)
            logger.info(f"Обработано {min(i + batch_size, len(photos))}/{len(photos)} фото")
        return results


class WbNsfwBot:
    def __init__(self):
        logger.info("Запуск бота...")
        self.db = Database()
        self.parser = WbParser(self.db)
        
        self.preview_count = config.PREVIEW_COUNT
        self.max_photos_in_chat = config.MAX_PHOTOS_IN_CHAT
        self.batch_size = config.BATCH_SIZE
    
    def get_main_keyboard(self):
        keyboard = [
            [
                InlineKeyboardButton("📊 Статистика", callback_data='stats'),
                InlineKeyboardButton("⚙️ Настройки", callback_data='settings')
            ],
            [
                InlineKeyboardButton("🏢 Бренды", callback_data='brands'),
                InlineKeyboardButton("❓ Помощь", callback_data='help')
            ]
        ]
        return InlineKeyboardMarkup(keyboard)
    
    def get_settings_keyboard(self, user_id):
        settings = self.db.get_user_settings(user_id)
        keyboard = [
            [InlineKeyboardButton(f"🎯 Мин. уверенность: {settings['min_confidence']}%", callback_data='set_confidence')],
            [InlineKeyboardButton("◀️ Назад", callback_data='back_main')]
        ]
        return InlineKeyboardMarkup(keyboard)
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        welcome = """
🔞 **Wildberries NSFW Detector PRO**

✅ **Модель:** Freepik/nsfw_image_detector
📊 **Точность:** 97.02%

**Использование:**

📱 Один товар:
• `https://www.wildberries.ru/catalog/123456/detail.aspx`
• `123456`

📦 Несколько товаров:
• `123456 789012 345678`

🏢 Статистика бренда:
• `/brand Nike`

Выберите действие:
        """
        await update.message.reply_text(
            welcome,
            parse_mode='Markdown',
            reply_markup=self.get_main_keyboard()
        )
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        
        user_id = query.from_user.id
        data = query.data
        
        try:
            if data == 'stats':
                stats = self.db.get_user_stats(user_id)
                if stats and stats['total_checks'] > 0:
                    nsfw_percent = (stats['total_nsfw'] / stats['total_photos'] * 100) if stats['total_photos'] > 0 else 0
                    text = (
                        f"📊 **Ваша статистика**\n\n"
                        f"🔍 Проверок: {stats['total_checks']}\n"
                        f"📸 Фото: {stats['total_photos']}\n"
                        f"🔞 NSFW: {stats['total_nsfw']} ({nsfw_percent:.1f}%)"
                    )
                else:
                    text = "📊 У вас пока нет проверок"
                
                await query.edit_message_text(text, parse_mode='Markdown', reply_markup=self.get_main_keyboard())
            
            elif data == 'settings':
                await query.edit_message_text(
                    "⚙️ **Настройки**",
                    parse_mode='Markdown',
                    reply_markup=self.get_settings_keyboard(user_id)
                )
            
            elif data == 'brands':
                await query.edit_message_text(
                    "🏢 **Статистика по брендам**\n\n"
                    "Используйте команду:\n"
                    "`/brand Nike`",
                    parse_mode='Markdown',
                    reply_markup=self.get_main_keyboard()
                )
            
            elif data == 'help':
                help_text = """
❓ **Справка**

**Команды:**
• `/start` - главное меню
• `/brand Nike` - статистика бренда
• `/cookies` - обновить cookies
• `/compare 123 456` - сравнить товары

**Параметры:**
• `min_score:70` - мин. уверенность

**NSFW фото:**
После проверки автоматически создаётся ZIP архив
                """
                await query.edit_message_text(help_text, parse_mode='Markdown', reply_markup=self.get_main_keyboard())
            
            elif data == 'back_main':
                await query.edit_message_text(
                    "🔞 **Главное меню**\n\nОтправьте ссылку или ID товара",
                    parse_mode='Markdown',
                    reply_markup=self.get_main_keyboard()
                )
        
        except Exception as e:
            logger.error(f"Ошибка в button_handler: {e}")
            try:
                await query.answer("Произошла ошибка", show_alert=True)
            except:
                pass
    
    async def brand_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not context.args:
            await update.message.reply_text("Использование: `/brand Nike`", parse_mode='Markdown')
            return
        
        brand = ' '.join(context.args)
        stats = self.db.get_brand_stats(brand)
        
        if not stats or stats['total_checks'] == 0:
            await update.message.reply_text(f"📊 Нет данных по бренду `{brand}`", parse_mode='Markdown')
            return
        
        text = (
            f"🏢 **Статистика: {brand}**\n\n"
            f"🔍 Проверено товаров: {stats['total_checks']}\n"
            f"📸 Всего фото: {stats['total_photos']}\n"
            f"🔞 NSFW фото: {stats['total_nsfw']}\n"
            f"📊 Средний % NSFW: {stats['avg_nsfw_percent']:.1f}%"
        )
        
        await update.message.reply_text(text, parse_mode='Markdown')
    
    async def compare_products(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not context.args or len(context.args) < 2:
            await update.message.reply_text(
                "Использование: `/compare 123456 789012 345678`",
                parse_mode='Markdown'
            )
            return
        
        imt_ids = context.args[:5]
        
        status = await update.message.reply_text(f"🔍 Сравниваю {len(imt_ids)} товаров...")
        
        comparison = []
        for imt_id in imt_ids:
            photos, total_reviews, brand = self.parser.get_feedback_photos(imt_id)
            
            if photos:
                results = await self.parser.check_photos_batch(photos[:50])
                nsfw_count = len([r for r in results if r.get('nsfw_label') == 'nsfw'])
                nsfw_percent = (nsfw_count / len(results) * 100) if results else 0
                
                comparison.append({
                    'imt_id': imt_id,
                    'brand': brand or 'Неизвестно',
                    'reviews': total_reviews,
                    'photos': len(results),
                    'nsfw': nsfw_count,
                    'percent': nsfw_percent
                })
        
        if not comparison:
            await status.edit_text("❌ Не удалось получить данные")
            return
        
        text = "📊 **Сравнение товаров**\n\n"
        for item in sorted(comparison, key=lambda x: x['percent'], reverse=True):
            text += (
                f"📦 `{item['imt_id']}` - {item['brand']}\n"
                f"   ⭐ {item['reviews']} отзывов | 📸 {item['photos']} фото\n"
                f"   🔞 {item['nsfw']} NSFW ({item['percent']:.1f}%)\n\n"
            )
        
        await status.edit_text(text, parse_mode='Markdown')
    
    async def update_cookies_cmd(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if len(context.args) != 3:
            await update.message.reply_text(
                "Использование:\n"
                "`/cookies x_wbaas_token wbauid deviceid`",
                parse_mode='Markdown'
            )
            return
        
        self.parser.update_cookies(context.args[0], context.args[1], context.args[2])
        await update.message.reply_text("✅ Cookies обновлены!")
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        text = update.message.text.strip()
        user_id = update.message.from_user.id
        settings = self.db.get_user_settings(user_id)
        
        min_score_match = re.search(r'min_score[:\s](\d+)', text, re.IGNORECASE)
        min_confidence = float(min_score_match.group(1)) if min_score_match else settings['min_confidence']
        
        if min_score_match:
            text = text.replace(min_score_match.group(0), '').strip()
        
        imt_ids = []
        for part in text.split():
            imt_id = self.parser.extract_imt_id(part)
            if imt_id:
                imt_ids.append(imt_id)
        
        if not imt_ids:
            await update.message.reply_text(
                "❌ Не удалось определить ID товаров\n"
                "Отправьте ссылку или ID",
                parse_mode='Markdown'
            )
            return
        
        if len(imt_ids) == 1:
            await self.process_single(update, context, imt_ids[0], min_confidence, user_id)
        else:
            await self.process_multiple(update, context, imt_ids[:5], min_confidence, user_id)
    
    async def process_single(self, update, context, imt_id, min_confidence, user_id):
        status = await update.message.reply_text(f"🔍 Проверяю товар `{imt_id}`...", parse_mode='Markdown')
        
        photos, total_reviews, brand = self.parser.get_feedback_photos(imt_id)
        
        if not photos:
            await status.edit_text(
                f"❌ У товара `{imt_id}` нет фото в отзывах\n"
                f"📊 Всего отзывов: {total_reviews}",
                parse_mode='Markdown'
            )
            return
        
        await status.edit_text(
            f"📸 Найдено фото: {len(photos)}\n"
            f"⭐ Всего отзывов: {total_reviews}\n"
            f"🤖 Запускаю детектор...",
            parse_mode='Markdown'
        )
        
        results = await self.parser.check_photos_batch(photos)
        nsfw_found = [r for r in results if r.get('nsfw_label') == 'nsfw']
        
        self.db.save_check(imt_id, user_id, len(results), len(nsfw_found), brand)
        
        await self.send_report(update, imt_id, total_reviews, results, nsfw_found, min_confidence)
    
    async def process_multiple(self, update, context, imt_ids, min_confidence, user_id):
        status = await update.message.reply_text(f"🔍 Проверяю {len(imt_ids)} товаров...")
        
        all_results = {}
        for i, imt_id in enumerate(imt_ids, 1):
            await status.edit_text(f"📦 Товар {i}/{len(imt_ids)}: `{imt_id}`", parse_mode='Markdown')
            
            photos, total_reviews, brand = self.parser.get_feedback_photos(imt_id)
            if photos:
                results = await self.parser.check_photos_batch(photos[:50])
                nsfw_found = [r for r in results if r.get('nsfw_label') == 'nsfw']
                
                all_results[imt_id] = {
                    'reviews': total_reviews,
                    'brand': brand,
                    'results': results,
                    'nsfw': nsfw_found
                }
                
                self.db.save_check(imt_id, user_id, len(results), len(nsfw_found), brand)
        
        text = "📊 **Результаты проверки**\n\n"
        for imt_id, data in all_results.items():
            filtered = [p for p in data['nsfw'] if p.get('nsfw_score', 0) >= min_confidence]
            percent = (len(filtered) / len(data['results']) * 100) if data['results'] else 0
            
            text += (
                f"📦 `{imt_id}` - {data['brand'] or 'Неизвестно'}\n"
                f"   ⭐ {data['reviews']} отзывов | 📸 {len(data['results'])} фото\n"
                f"   🔞 {len(filtered)} NSFW ({percent:.1f}%)\n\n"
            )
        
        await status.edit_text(text, parse_mode='Markdown')
    
    async def send_report(self, update, imt_id, total_reviews, results, nsfw_photos, min_confidence):
        total = len(results)
        normal = len([r for r in results if r.get('nsfw_label') == 'normal'])
        errors = len([r for r in results if r.get('nsfw_label') in ['error', 'download_error']])
        
        filtered = [p for p in nsfw_photos if p.get('nsfw_score', 0) >= min_confidence]
        skipped = len(nsfw_photos) - len(filtered)
        
        report = f"🔞 **Отчет: {imt_id}**\n"
        report += f"━━━━━━━━━━━━━━━━━━━━━\n"
        report += f"⭐ Отзывов: {total_reviews}\n"
        report += f"🎯 Мин. уверенность: {min_confidence}%\n\n"
        report += f"📸 **Статистика:**\n"
        report += f"• Всего: {total}\n"
        report += f"• ✅ Нормальных: {normal}\n"
        report += f"• 🔞 NSFW всего: {len(nsfw_photos)}\n"
        report += f"• 🔞 NSFW (≥{min_confidence}%): **{len(filtered)}**\n"
        
        if skipped > 0:
            report += f"• ⏭️ Пропущено: {skipped}\n"
        report += f"• ❌ Ошибок: {errors}\n\n"
        
        if filtered:
            sorted_nsfw = sorted(filtered, key=lambda x: x['nsfw_score'], reverse=True)
            report += f"⚠️ **Топ-5 NSFW:**\n\n"
            for i, item in enumerate(sorted_nsfw[:5], 1):
                text = item['feedback_text'][:50]
                report += f"{i}. 🔞 **{item['nsfw_score']}%** | ⭐ {item['rating']}/5\n"
            report += f"\n📦 Создаю ZIP архив с NSFW фото..."
        else:
            report += "✅ **NSFW не обнаружен!**"
        
        await update.message.reply_text(report, parse_mode='Markdown')
        
        if not filtered:
            return
        
        sorted_nsfw = sorted(filtered, key=lambda x: x['nsfw_score'], reverse=True)
        
        try:
            temp_dir = f"temp_{imt_id}_{datetime.now().strftime('%H%M%S')}"
            os.makedirs(temp_dir, exist_ok=True)
            
            saved_files = []
            for i, nsfw in enumerate(sorted_nsfw, 1):
                if nsfw.get('image_bytes'):
                    filename = f"{temp_dir}/nsfw_{i:03d}_{nsfw['nsfw_score']:.1f}pct.jpg"
                    with open(filename, 'wb') as f:
                        f.write(nsfw['image_bytes'])
                    saved_files.append(filename)
            
            if saved_files:
                zip_filename = f"nsfw_{imt_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
                
                with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_STORED) as zipf:
                    for file in saved_files:
                        zipf.write(file, os.path.basename(file))
                
                with open(zip_filename, 'rb') as f:
                    await update.message.reply_document(
                        document=f,
                        filename=zip_filename,
                        caption=(
                            f"📦 **NSFW фото из товара {imt_id}**\n"
                            f"🔞 Найдено: {len(filtered)} фото\n"
                            f"📊 Мин. уверенность: {min_confidence}%"
                        ),
                        parse_mode='Markdown'
                    )
                
                for file in saved_files:
                    os.remove(file)
                os.rmdir(temp_dir)
                os.remove(zip_filename)
                
                logger.info(f"Отправлен ZIP архив с {len(saved_files)} NSFW фото для товара {imt_id}")
            
            preview_count = min(3, len(sorted_nsfw))
            if preview_count > 0:
                await update.message.reply_text(
                    f"📸 **Превью (первые {preview_count} фото):**",
                    parse_mode='Markdown'
                )
                
                for i, photo in enumerate(sorted_nsfw[:preview_count], 1):
                    if photo.get('image_bytes'):
                        try:
                            caption = (
                                f"🔞 **NSFW #{i}**\n"
                                f"📊 **Уверенность:** {photo['nsfw_score']}%\n"
                                f"⭐ **Рейтинг:** {photo['rating']}/5"
                            )
                            await update.message.reply_photo(
                                photo=io.BytesIO(photo['image_bytes']),
                                caption=caption,
                                parse_mode='Markdown'
                            )
                            await asyncio.sleep(0.3)
                        except Exception as e:
                            logger.error(f"Ошибка отправки превью: {e}")
        
        except Exception as e:
            logger.error(f"Ошибка создания ZIP архива: {e}")
            await update.message.reply_text(
                "❌ **Ошибка при создании архива**\n"
                "Попробуйте снизить min_score",
                parse_mode='Markdown'
            )
    
    def run(self):
        app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).read_timeout(60).write_timeout(60).build()
        
        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("brand", self.brand_stats))
        app.add_handler(CommandHandler("compare", self.compare_products))
        app.add_handler(CommandHandler("cookies", self.update_cookies_cmd))
        app.add_handler(CallbackQueryHandler(self.button_handler))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        
        logger.info("Бот запущен!")
        logger.info(f"Мин. уверенность: {config.MIN_CONFIDENCE}%")
        app.run_polling()


if __name__ == "__main__":
    bot = WbNsfwBot()
    bot.run()