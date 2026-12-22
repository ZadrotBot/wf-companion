"""Собирает компактный словарь англ. -> рус. из WFCD/warframe-worldstate-data.

Запуск (нужен клон https://github.com/WFCD/warframe-worldstate-data):
    python tools/build_ru_names.py <путь к клону>/data wfc/data/ru_names.json
"""
import json
import sys
from pathlib import Path


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def pair_map(en, ru, getter):
    """{английское значение (нижний регистр): русское}, только где перевод отличается."""
    out = {}
    for key, e_val in en.items():
        e = getter(e_val)
        r = getter(ru.get(key))
        if e and r and r.strip() != e.strip():
            out.setdefault(e.strip().lower(), r.strip())  # при дублях берём первый
    return out


def val(v):
    return v.get("value") if isinstance(v, dict) and isinstance(v.get("value"), str) else None


def key_map(en, ru, strip_prefix=""):
    """{ключ игры в нижнем регистре: название (русское, а если его нет — английское)}.

    Нужен для новых узлов и миссий, которые API отдаёт «сырым» ключом (TauNode156, Convoy_defense).
    """
    out = {}
    for key, e_val in en.items():
        name = val(ru.get(key)) or val(e_val)
        if not name:
            continue
        k = key.lower()
        if strip_prefix and k.startswith(strip_prefix):
            k = k[len(strip_prefix):]
        out[k] = name.strip()
    return out


def main(data_dir, out_path):
    d = Path(data_dir)
    items = pair_map(load(d / "languages.json"), load(d / "ru" / "languages.json"), val)
    nodes = pair_map(load(d / "solNodes.json"), load(d / "ru" / "solNodes.json"), val)
    missions = pair_map(load(d / "missionTypes.json"), load(d / "ru" / "missionTypes.json"), val)
    factions = pair_map(load(d / "factionsData.json"), load(d / "ru" / "factionsData.json"), val)
    en_s, ru_s = load(d / "sortieData.json"), load(d / "ru" / "sortieData.json")
    modifiers = pair_map(en_s.get("modifierTypes", {}), ru_s.get("modifierTypes", {}),
                         lambda v: v if isinstance(v, str) else None)
    node_keys = key_map(load(d / "solNodes.json"), load(d / "ru" / "solNodes.json"))
    mission_keys = key_map(load(d / "missionTypes.json"), load(d / "ru" / "missionTypes.json"), "mt_")
    out = {"items": items, "nodes": nodes, "missions": missions,
           "factions": factions, "modifiers": modifiers,
           "node_keys": node_keys, "mission_keys": mission_keys}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print({k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
