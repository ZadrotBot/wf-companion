r"""Диагностика мирового состояния: python tools\check_world_api.py
Печатает, какие данные отдаёт сервер по Варзии, Дарво, тревогам и Тешину, и пишет полный
ответ в файл world_dump.json рядом со скриптом. Пришлите вывод (и при желании файл)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wfc import api  # noqa: E402


def cut(x, n=3):
    if isinstance(x, list):
        return [cut(i, n) for i in x[:n]] + ([f"... ещё {len(x) - n}"] if len(x) > n else [])
    if isinstance(x, dict):
        return {k: cut(v, n) for k, v in x.items()}
    return x


def main():
    import time
    print("== возраст данных у разных версий (в минутах) ==")
    for name, params in (("ru", {"language": "ru"}), ("en", {"language": "en"}), ("без языка", {})):
        try:
            d = api.get_json("/pc", dict(params, _=int(time.time() // 60)))
            age = api.data_age(d)
            print(f"{name}: timestamp {d.get('timestamp')}, возраст {None if age is None else round(age / 60)} мин, "
                  f"разломов {len(d.get('fissures') or [])}")
        except Exception as e:
            print(f"{name}: ошибка {e}")
    from wfc import official
    try:
        raw = official.fetch_raw("pc")
        print("официальный источник игры: ответ получен")
        for name, fn in (("разломы", official.fissures_from_raw), ("вторжения", official.invasions_from_raw),
                         ("тревоги", official.alerts_from_raw), ("предложение Дарво", official.daily_deals_from_raw)):
            res = fn(raw)
            print(f"  {name}: {None if res is None else len(res)}", (res or [])[:1])
    except Exception as e:
        print("официальный источник игры недоступен:", e)
    ws = api.fetch_worldstate("pc")
    print("\nИтого: timestamp сервера:", ws.get("timestamp"), "версия:", ws.get("_wfc_lang", "ru"))
    print("ключи:", ", ".join(sorted(ws)))
    for key in ("vaultTrader", "dailyDeals", "alerts", "steelPath", "voidTrader"):
        print(f"\n== {key} ==")
        print(json.dumps(cut(ws.get(key)), ensure_ascii=False, indent=1)[:2500])
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_dump.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ws, f, ensure_ascii=False)
    print("\nПолный ответ записан в", path)


if __name__ == "__main__":
    main()
