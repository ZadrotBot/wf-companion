"""Проверка связи с warframe.market и формата ответов. Запуск из папки проекта:

    py -3 tools\\check_market_api.py

Ничего не меняет, делает 3 запроса. Результат пришлите разработчику, если вкладка «Рынок» пустая.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from wfc import market_api  # noqa: E402
from wfc.api import ApiError  # noqa: E402


def main():
    client = market_api.MarketClient()
    print("1) Список предметов (v2/items)…")
    try:
        items = client.fetch_items()
    except ApiError as e:
        print("   ОШИБКА:", e)
        return
    with_ducats = sum(1 for v in items.values() if v["d"] > 0)
    print(f"   OK: предметов {len(items)}, из них с дукатами {with_ducats}")
    sample = next((s for s, v in items.items() if v["d"] > 0), next(iter(items)))
    print("   пример:", sample, items[sample])

    for slug in (sample, "ash_prime_set"):
        print(f"2) Статистика {slug} (v1/items/…/statistics)…")
        try:
            raw = client._get(f"{market_api.V1}/items/{slug}/statistics")
        except ApiError as e:
            print("   ОШИБКА:", e)
            continue
        payload = raw.get("payload", {}) if isinstance(raw, dict) else {}
        print("   ключи payload:", list(payload))
        for kind in ("statistics_closed", "statistics_live"):
            block = payload.get(kind, {})
            print(f"   {kind}:", {k: len(v) for k, v in block.items()} if isinstance(block, dict) else block)
        live = (payload.get("statistics_live") or {}).get("48hours") or []
        closed = (payload.get("statistics_closed") or {}).get("90days") or []
        if closed:
            print("   пример закрытой записи:", json.dumps(closed[-1], ensure_ascii=False))
        if live:
            print("   пример живой записи:", json.dumps(live[-1], ensure_ascii=False))
        parsed = market_api.parse_stats(raw)
        print(f"   разобрано дней: {len(parsed['d'])}, цена продажи сейчас: {parsed['s']}, цена покупки сейчас: {parsed['b']}")
        break


if __name__ == "__main__":
    main()
