"""Settings, read from environment variables (prefix CS_). A .env file is loaded if present."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (ROOT / p).resolve()


class Settings:
    """Read once at import time. Tests set the environment before importing the app."""

    def __init__(self) -> None:
        self.secret_key = os.getenv("CS_SECRET_KEY", "dev-only-change-me")
        self.data_dir = _path(os.getenv("CS_DATA_DIR", "./data"))
        self.db_path = _path(os.getenv("CS_DB_PATH", "./cybersentinel.db"))
        self.admin_password = os.getenv("CS_ADMIN_PASSWORD", "admin123")
        self.analyst_password = os.getenv("CS_ANALYST_PASSWORD", "analyst123")
        self.high_threshold = float(os.getenv("CS_HIGH_THRESHOLD", "70"))
        self.medium_threshold = float(os.getenv("CS_MEDIUM_THRESHOLD", "30"))
        self.token_minutes = int(os.getenv("CS_TOKEN_MINUTES", "480"))
        self.max_upload_mb = int(os.getenv("CS_MAX_UPLOAD_MB", "200"))
        origins = os.getenv("CS_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
        self.cors_origins = [o.strip() for o in origins.split(",") if o.strip()]

    # file names produced by the Colab notebook (Cell 28)
    @property
    def scores_file(self) -> Path:
        return self.data_dir / "risk_scores_oof_v4.csv"

    @property
    def features_file(self) -> Path:
        return self.data_dir / "features_v4.csv"

    @property
    def model_file(self) -> Path:
        return self.data_dir / "xgb_final_v4.json"

    @property
    def feature_list_file(self) -> Path:
        return self.data_dir / "final_features_v4.json"


settings = Settings()
