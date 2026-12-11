"""Optional MongoDB persistence & mirror store (activated when MONGO_URI is set)."""
from __future__ import annotations

import logging
from typing import Any

from pymongo import MongoClient
from pymongo.database import Database

from .config import settings

log = logging.getLogger("crisissense.mongo")
_client: MongoClient[dict[str, Any]] | None = None


def get_mongo_db() -> Database[dict[str, Any]] | None:
    global _client
    if not settings.mongo_uri:
        return None
    try:
        active = _client
        if active is None:
            kwargs: dict[str, Any] = {"serverSelectionTimeoutMS": 3000}
            try:
                import certifi

                kwargs["tlsCAFile"] = certifi.where()
            except ImportError:
                pass
            client: MongoClient[dict[str, Any]] = MongoClient(settings.mongo_uri, **kwargs)
            client.admin.command("ping")
            _client = client
            active = client
        return active[settings.mongo_db]
    except Exception as exc:
        log.warning("MongoDB unavailable (%s); continuing with primary store", exc)
        return None


def mongo_status() -> dict[str, Any]:
    if not settings.mongo_uri:
        return {"configured": False, "status": "not_configured"}
    db = get_mongo_db()
    if db is None:
        return {"configured": True, "status": "unreachable", "db": settings.mongo_db}
    return {"configured": True, "status": "connected", "db": settings.mongo_db}


def mirror_document(collection: str, doc_id: str, doc: dict[str, Any]) -> None:
    db = get_mongo_db()
    if db is None:
        return
    try:
        db[collection].replace_one({"_id": doc_id}, {"_id": doc_id, **doc}, upsert=True)
    except Exception as exc:
        log.warning("Mongo mirror failed for %s/%s: %s", collection, doc_id, exc)
