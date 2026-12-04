"""Create .env from .env.example with freshly generated random secrets (standard library only)."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
env, example = root / ".env", root / ".env.example"
if env.exists():
    print(".env already exists - not touching it.")
else:
    text = example.read_text(encoding="utf-8")
    text = text.replace("SECRET_KEY=change-me", f"SECRET_KEY={secrets.token_urlsafe(48)}")
    text = text.replace("DATA_ENCRYPTION_KEY=change-me", f"DATA_ENCRYPTION_KEY={secrets.token_urlsafe(32)}")
    env.write_text(text, encoding="utf-8")
    print("Created .env with new random SECRET_KEY and DATA_ENCRYPTION_KEY.")
