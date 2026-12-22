"""Загрузка мирового состояния Warframe с api.warframestat.us (только стандартная библиотека)."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import lang as _lang
from .config import PLATFORMS

BASE_URL = "https://api.warframestat.us"
USER_AGENT = "WFCompanionRU/0.1 (personal project)"


class ApiError(Exception):
    """Понятная пользователю ошибка загрузки."""


def get_json(path, params=None, timeout=15):
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Language": "en" if _lang.LANG == "en" else "ru",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError(f"сервер ответил {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ApiError("нет соединения с сервером") from e
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ApiError("сервер вернул некорректные данные") from e


STALE_AFTER_S = 900  # данные старше 15 минут считаем устаревшими


def data_age(data, now=None):
    """Возраст ответа в секундах по его полю timestamp или None, если поля нет."""
    from .timeutil import now_utc, parse_iso
    stamp = parse_iso(data.get("timestamp")) if isinstance(data, dict) else None
    if stamp is None:
        return None
    return ((now or now_utc()) - stamp).total_seconds()


def _get_with_retry(path, params):
    """Один повтор: 502/503 у warframestat.us чаще всего проходят через пару секунд."""
    try:
        return get_json(path, params)
    except ApiError:
        time.sleep(1.5)
        return get_json(path, params)


def _fetch_worldstate(platform="pc", base=None):
    """Сначала русская версия. Если сервер отдаёт её устаревшей (бывает, что русский кэш у
    warframestat.us «застревает»), пробуем английскую и версию без языка и берём самую свежую.
    Названия мы всё равно переводим сами по своему словарю."""
    if platform not in PLATFORMS:
        raise ApiError(f"неизвестная платформа: {platform}")
    bust = int(time.time() // 60)  # раз в минуту: обходит промежуточные кэши
    try:
        data = _get_with_retry(f"/{platform}", {"language": "en" if _lang.LANG == "en" else "ru", "_": bust})
    except ApiError as first:
        data = None
        for params in ({"language": "en", "_": bust}, {"_": bust}):
            try:
                alt = get_json(f"/{platform}", params)
            except ApiError:
                continue
            if isinstance(alt, dict):
                data = alt
                break
        if data is None:
            # сервер-посредник недоступен: берём то, что есть, и свежие разделы напрямую у игры
            from . import official
            direct = official.fetch_direct(platform)
            if not direct:
                raise first
            data = dict(base) if isinstance(base, dict) else {}
            data.update(direct)
            data["_wfc_direct"] = sorted(direct)
            data["_wfc_proxy_error"] = str(first)
            return data
    if not isinstance(data, dict):
        raise ApiError("неожиданный формат данных")
    best, best_age = data, data_age(data)
    if best_age is not None and best_age > STALE_AFTER_S:
        for lang, params in (("en", {"language": "en", "_": bust}), ("", {"_": bust})):
            try:
                alt = get_json(f"/{platform}", params)
            except ApiError:
                continue
            age = data_age(alt)
            if isinstance(alt, dict) and age is not None and age < best_age:
                best, best_age = alt, age
                best["_wfc_lang"] = lang or "по умолчанию"
            if best_age <= STALE_AFTER_S:
                break
    if best_age is not None and best_age > STALE_AFTER_S:
        # все версии устарели: разломы, вторжения, тревоги и Дарво берём напрямую у игры
        from . import official
        direct = official.fetch_direct(platform)
        if direct:
            best.update(direct)
            best["_wfc_direct"] = sorted(direct)
    return best


def fetch_worldstate(platform="pc", base=None):
    """Данные мира + задания на Куву. Кува есть не во всех источниках, поэтому при пустом списке
    берём её отдельно (сторонний список; при ошибке просто остаётся пусто)."""
    data = _fetch_worldstate(platform, base)
    if isinstance(data, dict):
        have = [k for k in (data.get("kuva") or []) if isinstance(k, dict) and k.get("node")]
        if not have and not os.environ.get("WFC_NO_KUVA"):
            from . import official
            kv = official.fetch_kuva()
            if kv:
                data["kuva"] = kv
                data["_wfc_kuva"] = True
    return data
