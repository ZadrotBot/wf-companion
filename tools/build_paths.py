r"""Собирает wfc/data/paths.json: внутренний путь предмета -> [английское название, русское название].

Источник: WFCD/warframe-items (data/json/*.json и data/json/i18n/ru.json).
Запуск: py -3 tools\build_paths.py путь\к\warframe-items
Нужен, чтобы переводить награды из официального worldState, где предметы заданы только путями."""
import glob
import json
import os
import sys


def main(root):
    base = os.path.join(root, "data", "json")
    with open(os.path.join(base, "i18n", "ru.json"), encoding="utf-8") as f:
        ru = json.load(f)
    en = {}
    parts = []       # детали оружия и варфреймов: 'Приклад' -> 'Латрон Призрак: Приклад'
    blueprints = []  # (путь чертежа, название предмета, файл): у самих чертежей имени в данных нет
    for fn in glob.glob(os.path.join(base, "*.json")):
        try:
            with open(fn, encoding="utf-8") as f:
                data = json.load(f)
        except ValueError:
            continue
        for it in data if isinstance(data, list) else []:
            if isinstance(it, dict) and it.get("uniqueName") and it.get("name"):
                en.setdefault(it["uniqueName"], it["name"])
                for c in it.get("components") or []:
                    u = c.get("uniqueName") if isinstance(c, dict) else None
                    if u and "/Recipes/" in u and (u.endswith("Component") or "/WeaponParts/" in u):
                        parts.append((u, it["name"], it["uniqueName"]))
                    if u and not c.get("name") and u.endswith("Blueprint") and "/Recipes/" in u:
                        blueprints.append((u, it["name"], it["uniqueName"], os.path.basename(fn)))
    out = {}
    for path, r in ru.items():
        name_ru = (r or {}).get("name") if isinstance(r, dict) else None
        if name_ru:
            out[path] = [en.get(path, ""), name_ru]
    n_parts = 0
    for u, name_en, owner, in parts:
        r, o = ru.get(u), ru.get(owner)
        part_ru = r.get("name") if isinstance(r, dict) else None
        owner_ru = o.get("name") if isinstance(o, dict) else None
        part_en = (out.get(u) or ["", ""])[0]
        if part_ru and owner_ru:
            owner_ru = owner_ru.title() if owner_ru.isupper() else owner_ru
            out[u] = [f"{name_en} {part_en}".strip(), f"{owner_ru}: {part_ru}"]
            n_parts += 1
    print("деталей с названием предмета:", n_parts)
    # чертежи: «Чертёж: Латрон Призрак», у варфреймов «Нова: Чертёж» (как «Нова: Каркас»)
    added = 0
    for u, name_en, owner, fname in blueprints:
        if u in out:
            continue
        r = ru.get(owner)
        name_ru = r.get("name") if isinstance(r, dict) else None
        if not name_ru:
            continue
        name_ru = name_ru.title() if name_ru.isupper() else name_ru
        out[u] = [f"{name_en} Blueprint", f"{name_ru}: Чертёж" if fname == "Warframes.json" else f"Чертёж: {name_ru}"]
        added += 1
    print("добавлено чертежей:", added)
    # узлы (в том числе системы Тау) с русскими названиями из игры: ключ узла -> "Название (Система)"
    nodes = {}
    try:
        with open(os.path.join(base, "Node.json"), encoding="utf-8") as f:
            node_list = json.load(f)
    except (OSError, ValueError):
        node_list = []
    for n in node_list:
        key, r = n.get("uniqueName"), ru.get(n.get("uniqueName")) if isinstance(n, dict) else None
        if key and isinstance(r, dict) and r.get("name"):
            name = r["name"].title() if r["name"].isupper() else r["name"]
            system = r.get("systemName") or ""
            nodes[key.lower()] = f"{name} ({system})" if system else name
    ndst = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wfc", "data", "nodes_extra.json")
    with open(ndst, "w", encoding="utf-8") as f:
        json.dump(nodes, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print("узлов с русскими названиями:", len(nodes))
    dst = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wfc", "data", "paths.json")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("записей:", len(out), "с английским названием:", sum(1 for v in out.values() if v[0]), "->", dst)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
