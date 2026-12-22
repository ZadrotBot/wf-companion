"""Перевод служебных английских названий из товаров Варзии (Prime Resurgence).

Сервер отдаёт их вперемешку с внутренними пометками: «M P V Sevagoth Prime Single Pack»,
«Prime Epitaph Sidearm Weapon», «T1 Void Projection Sevagoth Hydroid Vault A Bronze».
Здесь они приводятся к виду, как в русской игре: «Набор: Севагот Прайм» и т. п.
Слов, которых нет в словаре игры, здесь небольшой список; остальное можно дописать
в ru_overrides.json (раздел items) без ожидания обновления программы.
"""
import re

WORDS = {
    "sevagoth": "Севагот", "hydroid": "Гидроид", "epitaph": "Эпитаф", "nautilus": "Наутилус",
    "spritsail": "Шпринтов", "navic": "Навик",
}
RELIC_ERAS = {"1": "Лит", "2": "Мезо", "3": "Нео", "4": "Акси"}
RELIC_TIER = {"bronze": "Нетронутая", "silver": "Улучшенная", "gold": "Бесподобная"}

# (суффикс, подпись-приставка или None, одна ли это сущность)
SUFFIXES = (
    ("dual pack", "Двойной набор"),
    ("single pack", "Набор"),
    ("armor set", "Набор брони"),
    ("sent accessories", "Аксессуары стража"),
    ("bobble head", "Болванчик"),
    ("sidearm weapon", ""),
    ("sentinel power suit", ""),
    ("melee dangle", "Подвеска для оружия ближнего боя"),
    ("halo crown", "Корона-ореол"),
)

_RELIC = re.compile(r"^T([1-4]) Void Projection (.+?) Vault ([A-Z]) (Bronze|Silver|Gold)$", re.I)


def _name(tokens, lookup):
    """'Nami Skyla' -> 'Нами Скила'; одиночные слова из словаря WORDS; иначе как есть."""
    phrase = " ".join(tokens)
    hit = lookup(phrase)
    if hit:
        return hit
    return " ".join(WORDS.get(t.lower(), t) for t in tokens)


def translate(raw, lookup):
    """Русское название или None, если строка не похожа на товар Варзии.
    lookup(фраза) -> русское название из словаря или None."""
    if not isinstance(raw, str):
        return None
    s = " ".join(raw.split())
    m = _RELIC.match(s)
    if m:
        era, vault_names, letter, tier = m.groups()
        names = [WORDS.get(t.lower(), t) for t in vault_names.split()]
        return (f"Реликвия {RELIC_ERAS[era]} ({RELIC_TIER[tier.lower()]}): "
                f"хранилище {letter}, {' / '.join(names)}")
    if "prime" not in s.lower():
        return None
    if s.lower().startswith("m p v "):
        s = s[6:]
    label = None
    low = s.lower()
    for suffix, text in SUFFIXES:
        if low.endswith(suffix):
            s, label = s[: -len(suffix)].strip(), text
            break
    low = s.lower()
    if label is None and not (low.startswith("prime ") or low.endswith(" prime")):
        return None  # «Rhino Prime Blueprint» и подобное переводит обычный словарь, а не эти правила
    tokens = [t for t in s.split() if t.lower() != "prime"]
    if not tokens:
        return None
    if label == "Подвеска для оружия ближнего боя":
        tail = [t for t in tokens if t.lower() != "dangle"]
        return "Подвеска Прайм для оружия ближнего боя" + (f" ({' '.join(tail)})" if tail else "")
    dual = label == "Двойной набор"
    if dual and len(tokens) >= 2:
        names = " и ".join(f"{WORDS.get(t.lower(), t)} Прайм" for t in tokens)
    else:
        names = _name(tokens, lookup) + " Прайм"
    if label == "Болванчик" or label in ("Подвеска для оружия ближнего боя", "Корона-ореол"):
        return f"{label}: {names}"
    if label:
        return f"{label}: {names}" if not label.startswith("Набор брони") else f"{label} «{names}»"
    return names
