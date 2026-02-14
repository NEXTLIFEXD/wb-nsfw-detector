# 🔞 Wildberries NSFW Detector Bot

> AI-powered Telegram bot для автоматического обнаружения NSFW контента в отзывах товаров Wildberries

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/downloads/) [![PyTorch](https://img.shields.io/badge/PyTorch-2.0+-ee4c2c.svg)](https://pytorch.org/) [![Telegram Bot](https://img.shields.io/badge/Telegram%20Bot-PTB%20v20-2CA5E0.svg)](https://github.com/python-telegram-bot/python-telegram-bot) [![SQLite](https://img.shields.io/badge/SQLite-Database-003B57.svg)](https://www.sqlite.org/) [![CUDA](https://img.shields.io/badge/CUDA-Supported-76B900.svg)](https://developer.nvidia.com/cuda-toolkit) [![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## 🎯 Возможности

- 🤖 **AI детектор**: Freepik/nsfw_image_detector (точность 97.02%)
- ⚡ **Асинхронная обработка**: в 10 раз быстрее последовательной проверки
- 💾 **Кэширование**: мгновенные повторные проверки
- 📊 **Аналитика**: статистика по брендам и пользователям
- 📦 **Выгрузка**: Автоматическая сборка ZIP архива
- 🎨 **Inline кнопки**: удобный интерфейс
- 🔍 **Сравнение**: проверка нескольких товаров одновременно
- 🚀 **GPU ускорение**: поддержка CUDA

## 📸 Демо

### Проверка товара

```
User: https://www.wildberries.ru/catalog/123456/detail.aspx

Bot: 🔍 Проверяю товар 123456...
     📸 Найдено фото: 45
     🤖 Запускаю детектор...
   
     🔞 Отчет по товару 123456
     ━━━━━━━━━━━━━━━━━━━━━
     ⭐ Отзывов: 230
   
     📸 Статистика:
     • Всего: 45
     • ✅ Нормальных: 42
     • 🔞 NSFW: 3 (6.7%)
```

### Сравнение товаров

```
/compare 123456 789012 345678

📊 Сравнение товаров

📦 123456 - Nike
   ⭐ 450 отзывов | 📸 67 фото
   🔞 5 NSFW (7.5%)

📦 789012 - Adidas  
   ⭐ 320 отзывов | 📸 52 фото
   🔞 2 NSFW (3.8%)
```

## 🚀 Быстрый старт

### 1. Установка

```bash
git clone https://github.com/NEXTLIFEXD/wb-nsfw-detector.git
cd wb-nsfw-detector
pip install -r requirements.txt
```

### 2. Настройка

Создайте файл `.env` из примера:

```bash
cp .env.example .env
```

Заполните обязательные параметры в `.env`:

```env
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
```

Получить токен: [@BotFather](https://t.me/botfather) → `/newbot`

### 3. Запуск

```bash
python wb_nsfw_bot_pro.py
```

🎉 Бот запущен! Найдите его в Telegram и нажмите `/start`

## 📋 Требования

- Python 3.8+
- 2 GB RAM (4 GB рекомендуется)
- NVIDIA GPU с CUDA (опционально, для ускорения)

## 💡 Использование

### Основные команды

```bash
/start                      # Главное меню
/brand Nike                 # Статистика бренда
/compare 123 456 789       # Сравнить товары
/cookies token uid did     # Обновить cookies
```

### Проверка товара

**Один товар:**

```
https://www.wildberries.ru/catalog/123456/detail.aspx
```

или просто

```
123456
```

**Несколько товаров:**

```
123456 789012 345678
```

**С параметрами:**

```
123456 min_score:70
```

## 📊 Возможности

### 🎨 Inline интерфейс

После `/start` доступны кнопки:

- 📊 **Статистика** - ваши проверки
- ⚙️ **Настройки** - параметры детектора
- 🏢 **Бренды** - статистика брендов
- ❓ **Помощь** - справка

### 📈 Аналитика

**Статистика бренда:**

```
/brand Nike

🏢 Статистика: Nike
🔍 Проверено товаров: 15
📸 Всего фото: 892
🔞 NSFW фото: 47
📊 Средний % NSFW: 5.3%
```

**Персональная статистика:**
Кнопка "Статистика" в меню

### ⚡ Производительность


| Метрика                      | До                           | После             |
| ----------------------------------- | ------------------------------ | ---------------------- |
| 50 фото                         | ~100 сек                    | ~10 сек             |
| Повторная проверка | ~100 сек                    | <1 сек              |
| Несколько товаров   | Последовательно | Параллельно |

## 🛠️ Конфигурация

### .env параметры

```env
# Обязательные
TELEGRAM_BOT_TOKEN=your_token

# NSFW детектор
MIN_CONFIDENCE=50          # Минимальная уверенность (0-100)
BATCH_SIZE=20             # Размер батча для обработки
MAX_PHOTOS_IN_CHAT=15    # Макс. фото в чате

# Wildberries cookies (опционально)
WB_X_WBAAS_TOKEN=...
WB_WBAUID=...
WB_DEVICEID=...

# База данных
DATABASE_URL=sqlite:///bot_data.db

# Логирование
LOG_LEVEL=INFO           # DEBUG, INFO, WARNING, ERROR
LOG_FILE=bot.log
```

### Получение cookies

**Способ 1: Через браузер**

1. Откройте https://www.wildberries.ru
2. F12 → Application → Cookies
3. Скопируйте `x_wbaas_token`, `_wbauid`, `Deviceid`

**Способ 2: Через бота**

```
/cookies new_token new_wbauid new_deviceid
```

## 📁 Структура проекта

```
wb-nsfw-detector/
├── wb_nsfw_bot_pro.py    # Основной файл
├── config.py             # Конфигурация
├── database.py           # База данных
├── .env.example          # Пример настроек
├── requirements.txt      # Зависимости
├── README.md            # Документация
└── bot_data.db          # БД (создаётся автоматически)
```

## 🔧 Продвинутое использование

### Обновление cookies

Cookies могут устареть через несколько дней:

```bash
/cookies new_x_wbaas_token new_wbauid new_deviceid
```

### Настройка уровня детектора

Изменить минимальную уверенность:

```
123456 min_score:80
```

Или в настройках бота (кнопка ⚙️)

## 🐛 Troubleshooting

### Ошибка: "TELEGRAM_BOT_TOKEN not found"

Создайте `.env` файл:

```bash
echo "TELEGRAM_BOT_TOKEN=your_token" > .env
```

### Ошибка: "401 от WB API"

Обновите cookies:

```
/cookies new_token new_wbauid new_deviceid
```

### Медленная работа

1. Используйте GPU (в 5 раз быстрее)
2. Уменьшите `BATCH_SIZE` в `.env`
3. Проверяйте меньше товаров за раз

### Проверка логов

```bash
tail -f bot.log
```

## 🤝 Contributing

Pull requests приветствуются!

1. Fork проекта
2. Создайте feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit изменения (`git commit -m 'Add AmazingFeature'`)
4. Push в branch (`git push origin feature/AmazingFeature`)
5. Откройте Pull Request

## 📄 Лицензия

[MIT License](LICENSE)

## ⚠️ Disclaimer

Этот бот создан в образовательных целях. Использование должно соответствовать правилам Wildberries.

## 💬 Контакты

- 📧 Issues: [GitHub Issues](https://github.com/NEXTLIFEXD/wb-nsfw-detector/issues)
- 📚 Документация: см. файлы выше
- 🐛 Баги: см. раздел Issues
