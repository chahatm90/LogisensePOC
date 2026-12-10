"""Database setup.

Local: SQLite file (backend/data/logisense.db).
Cloud: Azure SQL, when AZURE_SQL_SERVER is set. Login uses an Entra token from
DefaultAzureCredential (Managed Identity on App Service, `az login` on a laptop),
so there is no database password in code or settings.
"""
import struct
import time
import urllib.parse

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

settings.data_dir.mkdir(parents=True, exist_ok=True)

SQL_COPT_SS_ACCESS_TOKEN = 1256  # pyodbc attribute for passing an Entra access token


def _azure_sql_engine():
    from azure.identity import DefaultAzureCredential

    odbc = (
        f"Driver={{{settings.sql_odbc_driver}}};"
        f"Server=tcp:{settings.azure_sql_server},1433;Database={settings.azure_sql_database};"
        "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=90;"  # 90s: serverless DB may be resuming
    )
    engine = create_engine("mssql+pyodbc:///?odbc_connect=" + urllib.parse.quote_plus(odbc),
                           pool_pre_ping=True, pool_recycle=1800, deprecate_large_types=True)
    credential = DefaultAzureCredential()

    @event.listens_for(engine, "do_connect")
    def _inject_token(dialect, conn_rec, cargs, cparams):
        token = credential.get_token("https://database.windows.net/.default").token.encode("utf-16-le")
        cparams["attrs_before"] = {SQL_COPT_SS_ACCESS_TOKEN: struct.pack(f"<I{len(token)}s", len(token), token)}

    return engine


if settings.azure_sql_server:
    engine = _azure_sql_engine()
else:
    connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
    engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(attempts: int = 4):
    """Create tables. Retries because a paused serverless Azure SQL DB takes ~1 min to wake up."""
    from . import models  # noqa: F401  (registers tables)

    for i in range(1, attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except Exception as exc:  # noqa: BLE001
            if i == attempts:
                raise
            print(f"[db] database not ready ({exc.__class__.__name__}), retry {i}/{attempts - 1} in 20s")
            time.sleep(20)
