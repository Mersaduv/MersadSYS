import sys
from pathlib import Path

import duckdb


def get_project_root() -> Path:
    """ریشه پروژه را در حالت توسعه و EXE پیدا می‌کند."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parents[2]

    return Path(__file__).resolve().parent.parent


PROJECT_ROOT = get_project_root()
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_DIR = DATA_DIR / "database"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = DATA_DIR / "logs"
DATABASE_FILE = DATABASE_DIR / "company.duckdb"


def ensure_data_directories() -> None:
    """پوشه‌های لازم را در شروع پروژه می‌سازد."""
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def get_connection():
    """اتصال به DuckDB محلی را برمی‌گرداند."""
    ensure_data_directories()
    return duckdb.connect(str(DATABASE_FILE))


ensure_data_directories()
