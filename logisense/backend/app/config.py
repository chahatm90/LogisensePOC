"""Central settings, read from environment variables / backend/.env."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    return value.strip() if value and value.strip() else default


class Settings:
    ai_mode = _env("AI_MODE", "mock").lower()          # Azure Language + Speech
    llm_mode = _env("LLM_MODE", ai_mode).lower()        # chat model: invoice text + agent (defaults to AI_MODE)
    vision_mode = _env("VISION_MODE", llm_mode).lower()  # photo analysis; needs an image-capable model (not gpt-oss)
    storage_mode = _env("STORAGE_MODE", "local").lower()

    data_dir = BASE_DIR / "data"
    database_url = _env("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'logisense.db').as_posix()}")
    # Azure SQL (cloud). When AZURE_SQL_SERVER is set it wins over DATABASE_URL and
    # logs in with Managed Identity / az login - no SQL password anywhere.
    azure_sql_server = _env("AZURE_SQL_SERVER")      # e.g. sql-logisense-1234.database.windows.net
    azure_sql_database = _env("AZURE_SQL_DATABASE", "logisense")
    sql_odbc_driver = _env("SQL_ODBC_DRIVER", "ODBC Driver 18 for SQL Server")
    local_storage_dir = Path(_env("LOCAL_STORAGE_DIR", str(BASE_DIR / "data" / "files")))
    sop_dir = BASE_DIR / "sops"

    temp_min = float(_env("TEMP_MIN", "2"))
    temp_max = float(_env("TEMP_MAX", "8"))
    excursion_high_minutes = int(_env("EXCURSION_HIGH_MINUTES", "30"))

    cors_origins = [o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

    azure_openai_endpoint = _env("AZURE_OPENAI_ENDPOINT")
    azure_openai_api_version = _env("AZURE_OPENAI_API_VERSION", "2025-04-01-preview")
    chat_deployment = _env("CHAT_DEPLOYMENT", "gpt-5-mini")
    language_endpoint = _env("LANGUAGE_ENDPOINT")
    speech_key = _env("SPEECH_KEY")
    speech_region = _env("SPEECH_REGION")

    blob_account_url = _env("BLOB_ACCOUNT_URL")
    blob_container = _env("BLOB_CONTAINER", "evidence")


settings = Settings()
