import os

from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]
MODELO_MIDIA = os.getenv("MODELO_MIDIA", "gpt-6-luna")
WAHA_URL = os.environ["WAHA_URL"].rstrip("/")
WAHA_API_KEY = os.environ["WAHA_API_KEY"]
BUFFER_SEGUNDOS = float(os.getenv("BUFFER_SEGUNDOS", "2"))
