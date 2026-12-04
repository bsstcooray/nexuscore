"""Application settings (read once from environment variables / the .env file)."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load_dotenv(env_file: Path | None = None) -> None:
    env_file = env_file or ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                value = re.split(r"\s+#", value, maxsplit=1)[0]          # ignore trailing "  # comment"
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    APP_NAME = "NexusCore API"
    APP_VERSION = "2.0.0"

    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")            # development | production | test
    IS_PROD = ENVIRONMENT == "production"

    # The API connects as the restricted role nexus_app (never as a superuser).
    DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://nexus_app:nexus_app_dev_password@localhost:5432/nexuscore")

    SECRET_KEY = os.getenv("SECRET_KEY", "")
    DATA_ENCRYPTION_KEY = os.getenv("DATA_ENCRYPTION_KEY", "")        # pgcrypto key for MFA secrets
    ALGORITHM = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    MAX_FAILED_LOGINS = int(os.getenv("MAX_FAILED_LOGINS", "5"))

    # Demo conveniences (login aliases like "admin", tamper-detection demo). Forced OFF in production.
    DEMO_TOOLS = _bool("DEMO_TOOLS", not IS_PROD) and not IS_PROD

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")      # check https://ai.google.dev/gemini-api/docs/models

    GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")    # HMAC secret configured on the GitHub webhook
    GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
    GITHUB_REPO = os.getenv("GITHUB_REPO", "HelaNexus/nexus-core-mono")

    BACKUP_DIR = os.getenv("BACKUP_DIR", str(ROOT / "ops" / "backups"))
    MV_REFRESH_SECONDS = int(os.getenv("MV_REFRESH_SECONDS", "300"))
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://127.0.0.1:8080,http://localhost:8080").split(",") if o.strip()]

    def validate(self) -> None:
        """Refuse to start with missing / placeholder secrets (outside the test suite)."""
        if self.ENVIRONMENT == "test":
            return
        problems = []
        if len(self.SECRET_KEY) < 32 or "change" in self.SECRET_KEY.lower():
            problems.append("SECRET_KEY must be a random string of at least 32 characters")
        if len(self.DATA_ENCRYPTION_KEY) < 16 or "change" in self.DATA_ENCRYPTION_KEY.lower():
            problems.append("DATA_ENCRYPTION_KEY must be a random string of at least 16 characters")
        if problems:
            raise RuntimeError(
                "Insecure configuration: " + "; ".join(problems) +
                ". Run  python database/setup_db.py  once (it creates .env with random keys) or set them yourself.")


settings = Settings()
