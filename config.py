import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN not found in .env file")

MIN_CONFIDENCE = float(os.getenv("MIN_CONFIDENCE", "50"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "20"))
MAX_PHOTOS_IN_CHAT = int(os.getenv("MAX_PHOTOS_IN_CHAT", "15"))
PREVIEW_COUNT = int(os.getenv("PREVIEW_COUNT", "5"))

WB_X_WBAAS_TOKEN = os.getenv("WB_X_WBAAS_TOKEN", "")
WB_WBAUID = os.getenv("WB_WBAUID", "")
WB_DEVICEID = os.getenv("WB_DEVICEID", "")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///bot_data.db")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = os.getenv("LOG_FILE", "bot.log")