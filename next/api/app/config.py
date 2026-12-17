import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / "next" / ".env")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://mindvault:local-dev-only-change-me@127.0.0.1:55432/mindvault",
)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2")
_upload_dir = Path(os.getenv("UPLOAD_DIR", ".mindvault-next/originals"))
UPLOAD_DIR = _upload_dir if _upload_dir.is_absolute() else PROJECT_ROOT / _upload_dir
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
EMBEDDING_DIMENSIONS = 768
ALLOWED_HOSTS = [host.strip().lower() for host in os.getenv("MINVAULT_ALLOWED_HOSTS", "127.0.0.1,localhost,mindvault.local").split(",") if host.strip()]
TRUSTED_ORIGINS = [origin.strip().rstrip("/") for origin in os.getenv("MINVAULT_TRUSTED_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",") if origin.strip()]
WEB_DIST_DIR = PROJECT_ROOT / "next" / "web" / "dist"
