"""Простой файловый кэш, чтобы после запуска сразу были данные, а при обрыве связи не было пустоты."""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def data_dir():
    base = os.environ.get("WFC_HOME")
    path = Path(base) if base else Path.home() / ".wfcompanion"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save(name, data):
    """Атомарно записать кэш. Ошибки записи не критичны и молча игнорируются."""
    try:
        payload = {"saved_at": datetime.now(timezone.utc).isoformat(), "data": data}
        target = data_dir() / f"{name}.json"
        fd, tmp = tempfile.mkstemp(dir=str(target.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, target)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return True
    except Exception:
        return False


def load(name):
    """Вернуть (data, saved_at_datetime) или (None, None), если кэша нет или он повреждён."""
    try:
        with open(data_dir() / f"{name}.json", "r", encoding="utf-8") as f:
            payload = json.load(f)
        saved = datetime.fromisoformat(payload["saved_at"])
        return payload["data"], saved
    except Exception:
        return None, None
