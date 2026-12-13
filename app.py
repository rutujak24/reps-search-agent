import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/reps.db")
os.environ.setdefault("QDRANT_PATH", "/tmp/qdrant_db")
os.environ.setdefault("DATA_DIR", "/tmp/reps_data")
os.environ.setdefault("SEED_ZIP_PATH", str(ROOT / "seed_data.zip"))
os.environ.setdefault("FRONTEND_DIR", str(ROOT / "frontend"))
os.environ.setdefault("LLM_PROVIDER", "gemini")
os.environ.setdefault("GEMINI_CHAT_MODEL", "gemini-2.5-flash")

import uvicorn

from app.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 7860)))
