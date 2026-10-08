"""Download the embedding model once and cache it under data/models (for offline demos).

Usage (from backend/):  .venv\\Scripts\\python scripts\\download_model.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402

settings = get_settings()
service = EmbeddingService(settings.embedding_model, settings.models_dir)
service.load()
vector = service.encode_one("ResearchPilot AI warm-up sentence.")
print(f"Model ready: {settings.embedding_model} -> {service.local_path} ({vector.shape[0]} dimensions)")
