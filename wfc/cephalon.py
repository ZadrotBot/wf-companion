"""Цефалон Эхо: помощник-подсказчик. Это не нейросеть, а набор правил: он смотрит на текущие данные игры
(циклы, торговцы, вторжения, тревоги, ваши закрепления) и говорит, на что стоит обратить внимание."""
import random
from pathlib import Path

from . import cache, dash, lang, phrases, world
from .timeutil import fmt_left

NAME = "Цефалон Эхо"
VALUABLE = ("Катализатор", "Реактор", "Форма", "Эксилус", "Экзилус", "Адаптер")

FACTS = (
    "Улучшение реликвии повышает шанс редкой награды. Да-да, я тоже хочу, чтобы повезло именно тебе.",
    "Ночью на Равнинах Эйдолона появляются Эйдолоны. Зови, если что: подержу тебя за виртуальную руку.",
    "Форма и другие ценные чертежи иногда лежат в наградах вторжений. Загляни в «Мир», я там уже подсматривал.",
    "Тешин, Варзия и Дарво никуда не уходят: у них просто меняются награды. Я проверял. Дважды.",
    "Закрепи нужную награду во вторжениях, и я сразу крикну, когда она появится. Громко. Ну, насколько умеет Цефалон.",
    "Клик по заголовку колонки в таблице сортирует её. Маленькая мелочь, а приятно.",
    "На «Сводке» любая карточка открывает нужный раздел. Я бы тоже так хотел: одно нажатие, и ты у цели.",
    "Вкладка «Рынок» ищет, что выгодно менять на дукаты и что перепродать. Считать за тебя мне не в тягость.",
)

# Большая база реплик живёт в phrases.py; здесь только имена для совместимости.
FUN = tuple(phrases.JOKES + phrases.LORE + phrases.EASTER)
CARE = tuple(phrases.CARE + phrases.DEVOTION + phrases.BANTER + phrases.MOTIV)

LEADS = ("Тэнно, слушай: ", "Эй, есть новость: ", "Секунду внимания: ", "Тс-с, по секрету: ",
         "Кстати, пока не забыл: ", "Хорошие новости: ", "Небольшая подсказка: ", "Заметил кое-что: ")
TAILS = (
    " Я присмотрю, а ты занимайся своим.",
    " Ты, главное, не торопись, я рядом.",
    " Если что, я всегда на связи.",
    " Только не говори, что я не предупреждал.",
    " Для тебя стараюсь.",
    " Считай, что это мой маленький подарок.",
    " Не благодари, мне было приятно.",
    " А ещё я немного горжусь, что заметил первым.",
    " Если что, я рядом.",
    " Дальше решать тебе, а я поддержу любой выбор.",
    " Вот так и живём: ты герой, я подсказчик.",
    " Могу напомнить ещё раз, мне не трудно.",
)
GREET_TAIL = (
    "Я Цефалон Эхо. Рад тебя видеть, правда. Буду подсказывать, на что стоит обратить внимание.",
    "Я Цефалон Эхо, твой навигатор по делам Солнечной системы. Скучал, если честно.",
    "Это снова я, Цефалон Эхо. Пока тебя не было, я караулил события. Скучновато, но ради тебя пойдёт.",
)


def extra_lines():
    """Свои реплики: по одной в строке в файле cephalon.txt в папке данных (~/.wfcompanion)."""
    try:
        path = cache.data_dir() / "cephalon.txt"
        if path.is_file():
            return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()][:200]
    except Exception:
        pass
    return []


def _market_lines(market):
    """Подсказки по ценам из разделов вкладки «Рынок» (там уже посчитаны выгодные варианты)."""
    out = []
    if not market:
        return out
    by = {getattr(s, "key", None): s for s in market}
    for key in ("ducats", "flip", "down", "up"):
        sec = by.get(key)
        for row in (sec.rows[:3] if sec is not None and getattr(sec, "rows", None) else []):
            try:
                c = [str(x) for x in row.cells]
                if key == "ducats":
                    line = f"Сейчас выгодно купить за дукаты: {c[0]}. {c[5]}."
                elif key == "flip":
                    line = f"Для перепродажи сейчас интересно: {c[0]}, цена {c[1]} пл. {c[5]}."
                elif key == "down":
                    line = f"Подешевело: {c[0]}, изменение за период {c[2]}. Цена сейчас {c[1]} пл."
                else:
                    line = f"Подорожало: {c[0]}, изменение за период {c[2]}. Цена сейчас {c[1]} пл."
                out.append((5, line + " Это подсказка, не гарантия."))
            except Exception:
                pass
    return out


def _left(sec_or_row_expiry, now):
    return (sec_or_row_expiry - now).total_seconds() if sec_or_row_expiry is not None else None


def _section(fn, *args):
    try:
        return fn(*args)
    except Exception:
        return None


def greeting(hour, rng=None):
    part = ("Доброй ночи" if hour < 5 else "Доброе утро" if hour < 12 else "Добрый день" if hour < 18
            else "Добрый вечер")
    extra = ("Не спится? Составлю компанию." if hour < 5 else "Кофе уже налит? У меня тоже, мысленно." if hour < 12
             else "Самое время для забега." if hour < 18 else "Вечер — моё любимое время для фарма.")
    tail = (rng or random).choice(GREET_TAIL)
    return f"{part}, Тэнно! {extra} {tail}"


def flavor(text, rng):
    """Иногда добавляет к деловой реплике живую обёртку: приветствие или заботливый хвост. Суть текста не меняется."""
    r = rng.random()
    if r < 0.25:
        return rng.choice(LEADS) + text
    if r < 0.6:
        return text + rng.choice(TAILS)
    return text


def compose(ws, now, cfg=None, market=None, tasks=None):
    """Список (важность, текст): чем меньше число, тем важнее. Пустой, если данных нет."""
    ws = world.as_dict(ws)
    cfg = cfg or {}
    out = []

    cyc = _section(world.build_cycles, ws, now)
    for row in (cyc.rows if cyc else []):
        left = _left(row.expiry, now)
        if left is None:
            continue
        zone, state = row.cells[0], str(row.cells[1]).replace(" (расчёт)", "")
        mins = max(1, int(left // 60))
        if zone == "Равнины Эйдолона" and state == "День" and left <= 900:
            out.append((1, f"Через {mins} мин на Равнинах Эйдолона наступит ночь. Пора готовиться к охоте."))
        elif zone == "Равнины Эйдолона" and state == "Ночь" and left <= 1200:
            out.append((2, f"Ночь на Равнинах скоро закончится: осталось {mins} мин."))
        elif left <= 300:
            out.append((4, f"{zone}: смена через {fmt_left(row.expiry, now)}."))

    trader = _section(world.build_trader, ws, now)
    if trader is not None and trader.expiry is not None:
        left = _left(trader.expiry, now)
        label = (trader.timer_label or "").lower()
        if left is not None and "прибыт" in label and left <= 86400:
            out.append((1, f"Баро Ки'Тир прибудет меньше чем через сутки ({fmt_left(trader.expiry, now)}). Копи дукаты."))
        elif left is not None and "прибыт" in label and left <= 3 * 86400:
            out.append((3, f"Баро Ки'Тир скоро прилетит: через {fmt_left(trader.expiry, now)}."))
        elif left is not None and "отлёта" in label and left <= 6 * 3600:
            out.append((1, f"Баро Ки'Тир скоро улетит: осталось {fmt_left(trader.expiry, now)}."))
        elif left is not None and "отлёта" in label:
            out.append((3, "Баро Ки'Тир сейчас на реле. Загляни в «Мир → Реле»."))

    teshin = _section(world.build_teshin, ws, now)
    if teshin is not None and teshin.expiry is not None and _left(teshin.expiry, now) <= 3 * 3600:
        out.append((4, f"Награда Тешина сменится через {fmt_left(teshin.expiry, now)}."))
    varzia = _section(world.build_varzia, ws, now)
    if varzia is not None and varzia.expiry is not None and 0 < _left(varzia.expiry, now) <= 86400:
        out.append((3, f"Варзия сменит ассортимент через {fmt_left(varzia.expiry, now)}: загляните в Реле."))
    daily = _section(world.build_daily_deals, ws, now)
    if daily is not None and daily.rows:
        r = daily.rows[0]
        out.append((5, f"Дарво предлагает: {r.cells[0]}, {r.cells[1]}."))

    inv = _section(world.build_invasions, ws, now, tuple(cfg.get("watch", ())))
    for row in (inv.rows if inv else []):
        if row.highlight:
            out.append((0, f"Закреплённая награда есть во вторжении: {row.cells[1]} ({row.cells[0]})."))
        elif any(v.lower() in str(row.cells[1]).lower() for v in VALUABLE):
            out.append((3, f"Во вторжении ({row.cells[0]}) ценная награда: {row.cells[1]}."))
    alerts = _section(world.build_alerts, ws, now)
    for row in (alerts.rows if alerts else []):
        reward = str(row.cells[4]) if len(row.cells) > 4 else ""
        if any(v.lower() in reward.lower() for v in VALUABLE):
            out.append((2, f"В сигнале тревоги ({row.cells[1]}) награда: {reward}."))
    fiss = _section(world.build_fissures, ws, now, "Все", tuple(tuple(r) for r in cfg.get("fissure_watch", ())))
    if fiss is not None and fiss.alerts:
        out.append((0, f"Появился закреплённый разлом: {fiss.alerts[0][1]}"))
    out.extend(_market_lines(market))
    out.extend(tasks or [])
    out.sort(key=lambda t: t[0])
    return out


# Темы деловых реплик: сколько секунд молчать о теме после того, как о ней сказано.
# Сигналы тревоги сменяются редко, поэтому о них напоминаю реже всего.
TOPIC_COOLDOWN = {"alert": 3600, "baro": 1800, "teshin": 3600, "varzia": 3600, "daily": 5400,
                  "invasion": 1800, "fissure": 1200, "cycle": 600, "market": 1800, "task": 1200, "other": 900}
TOPIC_RULES = (("alert", ("сигнале тревоги",)), ("baro", ("Баро",)), ("teshin", ("Тешин",)),
               ("varzia", ("Варзи",)), ("daily", ("Дарво",)), ("fissure", ("разлом",)),
               ("invasion", ("вторжени",)), ("cycle", ("Равнин", "смена через", "Ночь", "ночь")),
               ("market", ("Это подсказка", "выгодно", "Подешевело", "Подорожало")))


def topic_of(text):
    """Тема деловой реплики по её тексту: по ней считаются паузы между повторами."""
    for key, marks in TOPIC_RULES:
        if any(m in text for m in marks):
            return key
    return "task" if ("Чек" in text or "задани" in text or "напомин" in text.lower()) else "other"


class Speaker:
    """Выбирает, что сказать сейчас. Правила против спама:
    у каждой темы своя пауза (TOPIC_COOLDOWN), одна и та же строка не повторяется чаще чем раз в 3 часа,
    после реплики по делу всегда идёт «живая» (кроме самых срочных), темы чередуются,
    а живые реплики идут «мешком»: пока все не прозвучали по разу, ничего не повторяется."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.last = None
        self.i = 0
        self.greeted = False
        self._bag = []
        self._bag_hour = None
        self.topic_at = {}      # тема -> когда последний раз говорили
        self.text_at = {}       # текст без числа минут -> когда
        self.last_was_ctx = False

    def _draw(self, hour):
        """Следующая реплика из перемешанного мешка (перемешивается заново, когда он опустел)."""
        if not self._bag or self._bag_hour != hour:
            pool = list(dict.fromkeys(phrases.all_lines(hour) + list(FACTS) + list(dash.TIPS) + extra_lines() * 2))
            if lang.LANG == "en":  # только то, что переведено целиком
                pool = [t for t in pool if not lang.leftover(t)]
            self.rng.shuffle(pool)
            if pool and pool[-1] == self.last:  # не начинать новый круг с той же реплики
                pool.insert(0, pool.pop())
            self._bag, self._bag_hour = pool, hour
        return self._bag.pop() if self._bag else FACTS[0]

    @staticmethod
    def _norm(text):
        return "".join(ch for ch in text if not ch.isdigit())

    def _eligible(self, comp, t):
        """Деловые реплики, о которых уже пора сказать: (важность, текст, тема)."""
        out = []
        for p, text in comp:
            topic = topic_of(text)
            gap = TOPIC_COOLDOWN.get(topic, 900)
            if p == 0:
                gap = min(gap, 900)         # закреплённое важно, напоминаю чаще
            if t - self.topic_at.get(topic, -1e12) < gap:
                continue
            if t - self.text_at.get(self._norm(text), -1e12) < 10800 and p > 0:
                continue
            out.append((p, text, topic))
        return out

    def next(self, ws, now, cfg=None, hour=12, market=None, tasks=None):
        if not self.greeted:
            self.greeted = True
            self.last = greeting(hour, self.rng)
            return self.last
        t = now.timestamp() if hasattr(now, "timestamp") else 0.0
        self.i += 1
        muted = set((cfg or {}).get("ceph_mute") or ())
        el = [e for e in self._eligible(compose(ws, now, cfg, market, tasks), t) if e[2] not in muted]
        # после реплики по делу нужна живая, если только нет чего-то по-настоящему срочного
        if self.last_was_ctx:
            el = [e for e in el if e[0] <= 1]
        pick = None
        if el:
            best = min(e[0] for e in el)
            # из самых важных берём ту тему, о которой молчали дольше всего
            cand = [e for e in el if e[0] == best]
            cand.sort(key=lambda e: self.topic_at.get(e[2], -1e12))
            pick = cand[0] if best < 5 else (self.rng.choice(cand) if self.i % 2 == 0 else None)
        if pick is not None:
            p, text, topic = pick
            self.topic_at[topic] = t
            self.text_at[self._norm(text)] = t
            self.last_was_ctx = True
            self.last = flavor(text, self.rng)
            return self.last
        self.last_was_ctx = False
        text = self._draw(hour)
        for _ in range(3):
            if text != self.last:
                break
            text = self._draw(hour)
        self.last = text
        return self.last
