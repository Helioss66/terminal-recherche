"""Cache disque et client HTTP communs aux sources hors SEC."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx

from . import config


class SourceError(Exception):
    """Une source externe ne repond pas ou repond mal."""


class UnknownCountryError(Exception):
    """Le pays demande n'est pas dans la liste."""


class DiskCache:
    """Un fichier JSON par cle, avec date d'ecriture."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def _path(self, name: str) -> Path:
        safe = "".join(char if char.isalnum() or char in "-_." else "_" for char in name)
        return self.directory / f"{safe}.json"

    def load(self, name: str, ttl_seconds: int) -> tuple[Any, bool] | None:
        """Renvoie (contenu, frais), ou None si le cache est vide ou illisible."""
        path = self._path(name)
        if not path.exists():
            return None
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        saved_at = float(document.get("saved_at") or 0)
        return document.get("payload"), (time.time() - saved_at) < ttl_seconds

    def store(self, name: str, payload: Any) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        document = {"saved_at": time.time(), "payload": payload}
        self._path(name).write_text(json.dumps(document), encoding="utf-8")


def http_client(
    transport: httpx.BaseTransport | None = None,
    timeout: float = 25.0,
) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        transport=transport,
        headers={
            "User-Agent": config.USER_AGENT,
            "Accept": "application/json, text/csv;q=0.9, */*;q=0.8",
            "Accept-Encoding": "gzip, deflate",
        },
    )
