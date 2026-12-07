"""Retention rules from config/privacy.json, and a purge that applies them to saved call logs.

By default audio is not recorded at all (only text), transcripts are kept 90 days, and logs keep
personal data masked. A deployment would run `purge` daily; here it is tested on a temporary folder.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from . import CONFIG_DIR


def load(path: Path | None = None) -> dict:
    cfg = json.loads((path or CONFIG_DIR / "privacy.json").read_text("utf-8"))
    if cfg.get("emotion_detection"):
        raise ValueError("emotion detection is not supported by design")
    if not cfg.get("record_audio") and cfg.get("audio_retention_days", 0):
        raise ValueError("audio_retention_days must be 0 when record_audio is false")
    return cfg


def purge(log_dir: Path, now: datetime, cfg: dict | None = None, dry_run: bool = False) -> list[Path]:
    """Delete call files older than the retention period: *.wav/*.mp3 by audio_retention_days,
    *.json by transcript_retention_days. Returns what was (or would be) deleted."""
    cfg = cfg or load()
    limits = {".wav": cfg["audio_retention_days"], ".mp3": cfg["audio_retention_days"],
              ".json": cfg["transcript_retention_days"]}
    gone = []
    for p in sorted(log_dir.rglob("*")):
        days = limits.get(p.suffix)
        if days is None or not p.is_file():
            continue
        age = now - datetime.fromtimestamp(p.stat().st_mtime)
        if age > timedelta(days=days):
            gone.append(p)
            if not dry_run:
                p.unlink()
    return gone
