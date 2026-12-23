# -*- coding: utf-8 -*-
"""Тесты логики без экрана, Tesseract и интернета: сопоставление названий,
вердикты и подсветка, раскладка карточек, настройки."""
import json

import cv2
import numpy as np
from wfc.scanner import core

CFG = core.load_config(core.BASE_DIR / "no_such_config.json")  # только значения по умолчанию

MARKET = [
    ("Заку Прайм (Чертёж)", 100), ("Заку Прайм: Система", 45), ("Заку Прайм: Каркас", 15),
    ("Лавос Прайм (Чертёж)", 45), ("Лавос Прайм: Каркас", 100), ("Лавос Прайм: Нейрооптика", 25),
    ("Гаусс Прайм (Чертёж)", 25), ("Гаусс Прайм: Каркас", 100),
    ("Бо Прайм (Чертёж)", 15), ("Бо Прайм: Рукоять", 45),
    ("Брэйтон Прайм: Приклад", 25), ("Ортос Прайм: Рукоять", 45),
]


def catalog():
    raw = [{"slug": f"s{k}", "i18n": {"ru": {"name": n}}, "ducats": d, "tags": ["prime"]}
           for k, (n, d) in enumerate(MARKET)]
    return core.Matcher(core.parse_items(raw, "ru"))


# ───────── сопоставление названий ─────────

def test_two_line_name_is_not_taken_for_blueprint():
    # на карточке «Чертёж: Заку Прайм: / Система»; первая строка сама похожа на чертёж
    item, score, _ = catalog().match("Чертёж: Заку Прайм:\nСистема")
    assert item["name"] == "Заку Прайм: Система"
    assert score >= CFG["min_confidence"]


def test_real_blueprint_is_found():
    item, score, _ = catalog().match("Чертёж: Гаусс Прайм")
    assert item["name"] == "Гаусс Прайм (Чертёж)"
    assert score >= CFG["min_confidence"]


def test_ocr_typos_still_match():
    item, score, _ = catalog().match("Чертеж: Лавос Прайм:\nКаркае")
    assert item["name"] == "Лавос Прайм: Каркас"
    assert score >= CFG["min_confidence"]


def test_noise_line_from_icon_is_ignored():
    item, score, _ = catalog().match("лл ли\nОртос Прайм: Рукоять\nх")
    assert item["name"] == "Ортос Прайм: Рукоять"
    assert score >= CFG["min_confidence"]


def test_forma_is_known_reward_without_price():
    item, score, _ = catalog().match("Чертёж: Форма")
    assert item["name"] == "Чертёж: Форма"
    assert item["slug"] == "" and item["ducats"] == 0
    assert score >= CFG["min_confidence"]


def test_unknown_text_is_never_confident():
    item, score, _ = catalog().match("Совсем Другой Предмет Неизвестный")
    assert score < CFG["min_confidence"]


def test_forma_is_not_added_twice():
    raw = [{"slug": "forma_blueprint", "i18n": {"ru": {"name": "Чертёж: Форма"}}, "ducats": 0, "tags": []}]
    items = core.parse_items(raw, "ru")
    assert [i["name"] for i in items].count("Чертёж: Форма") == 1


def test_sets_are_excluded_from_catalog():
    raw = [{"slug": "zaku_prime_set", "i18n": {"ru": {"name": "Заку Прайм Набор"}}, "ducats": 0, "tags": ["set"]},
           {"slug": "zaku_prime_systems", "i18n": {"ru": {"name": "Заку Прайм: Система"}}, "ducats": 45, "tags": []}]
    names = [i["name"] for i in core.parse_items(raw, "ru")]
    assert "Заку Прайм Набор" not in names and "Заку Прайм: Система" in names


# ───────── вердикты и подсветка ─────────

def rows(*data):
    out = []
    for i, (plat, ducats) in enumerate(data, start=1):
        out.append(core.Row(i, status="ok", plat=plat, ducats=ducats, priced=True))
    return out


def best(rs, **over):
    core.evaluate(rs, dict(CFG, **over))
    return [r.slot for r in rs if r.best]


def test_verdict_platinum_or_ducats():
    rs = rows((4, 45), (12, 45), (None, 100), (None, 0))
    core.evaluate(rs, dict(CFG, ducat_rate_plat_per_100=10))
    assert [r.verdict for r in rs] == ["дукаты", "платина", "дукаты", "нет цены"]


def test_ratio_is_platinum_per_100_ducats():
    rs = rows((13, 100), (5, 25))
    core.evaluate(rs, CFG)
    assert [r.ratio for r in rs] == [13.0, 20.0]


def test_highlight_modes_agree():
    rs = rows((5, 25), (13, 100), (2, 45), (1, 25))
    assert [best(rs, highlight=m) for m in ("value", "plat", "ducats")] == [[2], [2], [2]]


def test_highlight_modes_diverge():
    rs = rows((3, 15), (1, 100), (8, 15))
    assert best(rs, highlight="value") == [2]   # 100 дукатов при курсе 10 стоят 10 > 8
    assert best(rs, highlight="plat") == [3]
    assert best(rs, highlight="ducats") == [2]


def test_high_ducat_rate_prefers_ducats():
    rs = rows((12, 100), (8, 15))
    assert best(rs, highlight="value", ducat_rate_plat_per_100=20) == [1]
    assert best(rs, highlight="value", ducat_rate_plat_per_100=5) == [1]
    rs = rows((6, 100), (8, 15))
    assert best(rs, highlight="value", ducat_rate_plat_per_100=10) == [1]
    assert best(rs, highlight="value", ducat_rate_plat_per_100=5) == [2]


def test_unsure_and_empty_rows_are_never_best():
    rs = rows((50, 100), (9, 45))
    rs[0].status = "unsure"
    assert best(rs) == [2]
    rs[1].status = "empty"
    assert best(rs) == []


def test_no_star_until_all_prices_arrived():
    rs = rows((5, 25), (13, 100))
    rs[1].priced = False
    assert best(rs) == []


def test_slow_selling_item_is_marked():
    rs = rows((5, 25))
    rs[0].volume = 1
    core.evaluate(rs, dict(CFG, low_volume_24h=3))
    assert rs[0].slow


# ───────── раскладка карточек и настройки ─────────

def test_layout_offsets_are_centered():
    assert core.layout_offsets(1) == [0]
    assert core.layout_offsets(2) == [-0.5, 0.5]
    assert core.layout_offsets(4) == [-1.5, -0.5, 0.5, 1.5]


def test_card_boxes_are_symmetric_around_screen_center():
    w, h = 1920, 1080
    for n in (1, 2, 3, 4):
        boxes = [core.card_box(w, h, CFG, o) for o in core.layout_offsets(n)]
        left, right = boxes[0][0], boxes[-1][2]
        assert abs((left + right) / 2 - w / 2) <= 1


def test_save_config_key_changes_only_that_key(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"hotkey": "f9", "highlight": "value"}), encoding="utf-8")
    core.save_config_key("highlight", "plat", p)
    assert json.loads(p.read_text(encoding="utf-8")) == {"hotkey": "f9", "highlight": "plat"}
    assert core.load_config(p)["highlight"] == "plat"
    assert core.load_config(p)["hotkey"] == "f9"
    assert core.load_config(p)["ducat_rate_plat_per_100"] == 10  # остальное берётся по умолчанию


def test_default_config_has_debug_off():
    assert CFG["debug"] is False


def _synthetic_screen(w, h, texts, pitch, y):
    """Кадр с синими надписями на тёмном фоне в произвольных (не заданных в настройках) местах."""
    img = np.full((h, w, 3), 25, np.uint8)
    n = len(texts)
    for i, t in enumerate(texts):
        cx = w / 2 + (i - (n - 1) / 2) * pitch
        size = cv2.getTextSize(t, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)[0]
        cv2.putText(img, t, (int(cx - size[0] / 2), y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 120, 60), 2, cv2.LINE_AA)
    return img


def test_detect_boxes_finds_cards_anywhere():
    cfg = dict(core.DEFAULT_CONFIG)
    # шаг карточек и высота полосы отличаются от настроек по умолчанию: раскладка не должна быть нужна
    img = _synthetic_screen(1695, 969, ["Bronko Prime", "Volt Prime", "Jahira Prime", "Perigale"], 243, 415)
    boxes = core.detect_boxes(img, cfg)
    assert len(boxes) == 4
    assert all(boxes[i][2] <= boxes[i + 1][0] for i in range(3))  # слева направо, без перекрытий
    assert all(380 < b[1] < 415 and 415 < b[3] < 450 for b in boxes)
    one = core.detect_boxes(_synthetic_screen(1695, 969, ["Forma Blueprint"], 243, 330), cfg)
    assert len(one) == 1 and one[0][0] < 847 < one[0][2]
    assert core.detect_boxes(np.full((969, 1695, 3), 25, np.uint8), cfg) == []  # пустой экран
    noisy = np.full((969, 1695, 3), 25, np.uint8)
    noisy[400:402, 100:1600] = (255, 120, 60)  # длинная тонкая линия не карточка с текстом
    assert len(core.detect_boxes(noisy, cfg)) <= 1


def test_other_interface_themes_are_found():
    cfg = dict(core.DEFAULT_CONFIG)
    img = _synthetic_screen(1695, 969, ["Bronko Prime", "Volt Prime", "Jahira Prime", "Perigale"], 243, 415)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    for shift in (50, 100, 150):  # зелёная, красная, фиолетовая темы
        h2 = hsv.copy()
        h2[:, :, 0] = (h2[:, :, 0].astype(int) + shift) % 180
        themed = cv2.cvtColor(h2, cv2.COLOR_HSV2BGR)
        variants = core.detect_boxes_any_theme(themed, cfg)
        assert variants and any(len(b) == 4 for b, _c in variants), shift
    white = img.copy()
    white[core.text_mask(img, cfg)] = (245, 245, 245)
    assert any(len(b) == 4 for b, _c in core.detect_boxes_any_theme(white, cfg))


def test_count_prefix_and_junk_do_not_break_match():
    m = core.Matcher([{"name": n, "slug": n, "ducats": 0} for n in ["Форма (Чертёж)", "Пирана Прайм: Приёмник"]])
    item, score = m.match("о Х Чертёж: Форма\n", cap=69)[:2]
    assert item["name"] == "Форма (Чертёж)" and score >= 90
    item, score = m.match("Эпитаф Прайм:\nПриёмник\n", cap=69)[:2]
    assert score < 70  # неизвестный предмет не выдаётся за похожий
    assert core.tidy_text("—ыщ о @ 1 ' Чертёж: Перигаль .. №. ?") == "Чертёж: Перигаль"


def test_white_text_on_pink_theme_and_filters():
    cfg = dict(core.DEFAULT_CONFIG)
    img = np.full((1051, 1902, 3), (255, 120, 255), np.uint8)  # яркий розовый фон
    for i, t in enumerate(["Paris Prime: Lower", "Burston Prime", "Brayton Prime", "Death Cube"]):
        cx = 951 + (i - 1.5) * 243
        size = cv2.getTextSize(t, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)[0]
        cv2.putText(img, t, (int(cx - size[0] / 2), 425), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    variants = core.detect_boxes_any_theme(img, cfg)
    assert variants and any(len(b) == 4 and all(y1 - y0 < 90 for _x0, y0, _x1, y1 in b) for b, _c in variants)
    crop = img[395:450, 480:710]
    vs = core.ensemble_variants(crop)
    assert len(vs) >= 5 and all(v.dtype == np.uint8 and v.shape[0] > crop.shape[0] for _n, v in vs)


def test_cluster_name_words_groups_cards_and_skips_other_lines():
    # (текст, x, y, w, h, conf): две строки названий на y≈400 и y≈421, ники игроков ниже, заголовок выше
    words = [("Парис", 494, 400, 55, 20, 90), ("Прайм:", 555, 400, 60, 20, 90), ("Нижнее", 629, 400, 62, 20, 90),
             ("Плечо", 582, 421, 50, 20, 90),
             ("Берстон", 765, 400, 70, 20, 90), ("Приклад", 799, 421, 70, 20, 90),
             ("Чертёж:", 968, 421, 70, 20, 90), ("Брэйтон", 1049, 421, 70, 20, 90), ("Прайм", 1133, 421, 55, 20, 90),
             ("Shark_Bait", 477, 497, 120, 20, 90), ("ЗАГОЛОВОК", 300, 330, 200, 20, 90)]
    cl = core.cluster_name_words(words, 1902, 1051)
    texts = [t for _a, _b, t in cl]
    assert len(cl) == 3, texts
    assert texts[0].replace("\n", " ") == "Парис Прайм: Нижнее Плечо"
    assert "Приклад" in texts[1] and "Брэйтон" in texts[2]
    assert not any("Shark" in t or "ЗАГОЛОВОК" in t for t in texts)


def test_plausible_rejects_tall_wide_boxes():
    import numpy as np
    from wfc.scanner import core
    img = np.zeros((1000, 1900, 3), np.uint8)
    assert not core._plausible([(150, 220, 610, 620), (650, 220, 1200, 620)], img)
    assert core._plausible([(150, 500, 450, 560), (650, 500, 950, 560)], img)
    assert not core._plausible([], img)


def test_lift_bars_to_name_area():
    import numpy as np
    from wfc.scanner import core
    img = np.zeros((800, 1400, 3), np.uint8)
    bars = [(333, 277, 574, 289), (575, 277, 817, 289)]
    out = core._lift_bars(bars, img)
    assert out and all(y1 < 277 and y1 - y0 > 40 for _x0, y0, _x1, y1 in out)
    assert core._lift_bars([(10, 10, 100, 200), (200, 10, 300, 200)], img) is None


def test_card_info_kinds():
    from wfc.scanner import core
    from wfc.scanner.cards import card_info
    r = core.Row(slot=1, name="Брэйтон Прайм: Ствол", ducats=15, plat=9, volume=25, ratio=60.0, verdict="платина", best=True)
    i = card_info(r)
    assert i["kind"] == "best" and i["big"] == "9" and "★" in i["verdict"] and "15 дук." in i["sub"]
    assert card_info(core.Row(slot=2, status="empty"))["kind"] == "empty"
    u = card_info(core.Row(slot=3, status="unsure", name="Что-то"))
    assert u["kind"] == "unsure" and u["title"].endswith("?")
    e = card_info(core.Row(slot=4, name="X", error="429"))
    assert e["kind"] == "error" and e["big"] == "—"
    off = card_info(core.Row(slot=1, name="Y", plat_offline=12, plat_note="офлайн", verdict="платина"))
    assert off["big"] == "~12"


def test_cluster_splits_merged_neighbour_cards():
    from wfc.scanner import core
    def word(t, x, w, y=100):
        return (t, x, y, w, 20)
    words = [word("Чертёж:", 100, 80), word("Миса", 185, 50), word("Прайм", 240, 55),
             word("Чертёж:", 340, 80), word("Брэйтон", 425, 90),
             word("Чертёж:", 560, 80), word("Бёрстон", 645, 75), word("Прайм", 725, 35),
             word("Чертёж:", 770, 80), word("Клыки", 855, 55), word("Прайм", 915, 45)]
    merged = core.cluster_name_words(words, 1900, 1000, split=False)
    split = core.cluster_name_words(words, 1900, 1000, split=True)
    assert len(merged) == 3
    assert len(split) == 4
    assert "Бёрстон" in split[2][2] and "Клыки" in split[3][2] and "Клыки" not in split[2][2]
