"""Understands a short spoken or typed phrase about money, without AI.

"сегодня купил кофе в Старбаксе 150 крон" → expense, 150 CZK, today, «Кофе в Старбаксе», a cafe-like category.
"зарплата 30 тысяч" → income 30 000. "yesterday taxi 12 dollars" → expense 12 USD, yesterday.

The result is a draft: the app shows it for confirmation before anything is saved. Russian, English
and Czech phrases are understood best; in other languages amounts and dates still work.
"""

import datetime as dt
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

# word or sign → currency code; checked as whole words (or a sign glued to the number)
CURRENCY_WORDS = {
    "CZK": [
        "kč",
        "kc",
        "czk",
        "крон",
        "крона",
        "кроны",
        "кронах",
        "кч",
        "крон.",
        "кр",
        "korun",
        "koruna",
        "koruny",
        "crowns",
        "crown",
    ],
    "USD": [
        "$",
        "usd",
        "доллар",
        "доллара",
        "долларов",
        "долл",
        "бакс",
        "бакса",
        "баксов",
        "dollar",
        "dollars",
        "bucks",
    ],
    "EUR": ["€", "eur", "евро", "euro", "euros"],
    "GBP": ["£", "gbp", "фунт", "фунта", "фунтов", "pound", "pounds"],
    "KZT": ["₸", "kzt", "тенге", "tenge"],
    "PLN": ["zł", "pln", "злотых", "злотый", "злоты", "zloty"],
    "UAH": ["₴", "uah", "гривен", "гривна", "гривны", "hryvnia"],
}
_CURRENCY_BY_WORD = {w: code for code, words in CURRENCY_WORDS.items() for w in words}

THOUSANDS = {"тыс", "тыс.", "тысяч", "тысячи", "тысяча", "tisíc", "tisíce", "tis", "k", "к", "thousand", "thousands"}

DAY_WORDS = {
    "сегодня": 0,
    "today": 0,
    "вчера": 1,
    "yesterday": 1,
    "позавчера": 2,
    "dnes": 0,
    "včera": 1,
    "předevčírem": 2,
}

# words that mean money came in; everything else is spending
INCOME_STEMS = (
    "зарплат",
    "получил",
    "заработал",
    "доход",
    "пришл",
    "вернул",
    "кэшбэк",
    "кешбек",
    "подарил",
    "аванс",
    "премия",
    "премию",
    "salary",
    "income",
    "received",
    "earned",
    "paycheck",
    "refund",
    "cashback",
    "výplat",
    "mzda",
    "mzdu",
    "příjem",
    "dostal",
    "vydělal",
    "vrátil",
)

# filler words dropped from the description
FILLER = {
    "я",
    "купил",
    "купила",
    "купили",
    "потратил",
    "потратила",
    "потратили",
    "заплатил",
    "заплатила",
    "оплатил",
    "оплатила",
    "отдал",
    "отдала",
    "взял",
    "взяла",
    "получил",
    "получила",
    "на",
    "за",
    "это",
    "было",
    "карту",
    "карта",
    "картой",
    "наличными",
    "наличкой",
    "card",
    "cash",
    "i",
    "bought",
    "spent",
    "paid",
    "for",
    "on",
    "a",
    "an",
    "the",
    "got",
    "koupil",
    "koupila",
    "utratil",
    "utratila",
    "zaplatil",
    "zaplatila",
    "dostal",
    "dostala",
    "jsem",
    "za",
    "kartou",
    "hotově",
}

# topics: words in a phrase → words that a fitting category's name contains (several languages)
TOPICS = [
    (
        (
            "кофе",
            "кафе",
            "ресторан",
            "обед",
            "ужин",
            "завтрак",
            "пицц",
            "бургер",
            "суши",
            "старбакс",
            "starbucks",
            "costa",
            "mcdonald",
            "макдо",
            "kfc",
            "бар",
            "coffee",
            "cafe",
            "lunch",
            "dinner",
            "restaurant",
            "pizza",
            "káv",
            "kavárn",
            "oběd",
            "večeř",
            "restaurac",
        ),
        ("кафе", "ресторан", "jídlo", "cafe", "café", "restaurant", "еда", "food", "comida", "repas", "食"),
    ),
    (
        (
            "продукт",
            "lidl",
            "лидл",
            "albert",
            "альберт",
            "billa",
            "билла",
            "tesco",
            "kaufland",
            "penny",
            "магазин",
            "супермаркет",
            "groceries",
            "grocery",
            "supermarket",
            "food",
            "potravin",
            "nákup",
        ),
        ("продукт", "potravin", "jídlo", "еда", "groceries", "food", "comida", "courses", "alimenta", "食"),
    ),
    (
        (
            "такси",
            "uber",
            "убер",
            "bolt",
            "болт",
            "метро",
            "автобус",
            "трамвай",
            "проезд",
            "билет",
            "бензин",
            "заправк",
            "taxi",
            "bus",
            "metro",
            "train",
            "fuel",
            "petrol",
            "autobus",
            "vlak",
            "tramvaj",
            "jízdenk",
            "benzin",
            "benzín",
        ),
        ("транспорт", "doprav", "transport", "трансп", "交通"),
    ),
    (
        (
            "аренд",
            "квартир",
            "коммунал",
            "свет",
            "газ",
            "rent",
            "flat",
            "apartment",
            "utilities",
            "nájem",
            "energie",
            "elektřin",
        ),
        ("жиль", "bydlen", "nájem", "аренд", "housing", "rent", "vivienda", "logement", "moradia", "住"),
    ),
    (
        ("телефон", "интернет", "связь", "vodafone", "o2", "t-mobile", "phone", "internet", "mobile", "mobil"),
        ("связь", "telefon", "интернет", "phone", "internet", "teléfono", "internet", "通信"),
    ),
    (
        (
            "кино",
            "игр",
            "концерт",
            "клуб",
            "кальян",
            "netflix",
            "spotify",
            "steam",
            "cinema",
            "movie",
            "game",
            "kino",
            "koncert",
        ),
        ("развлеч", "zábav", "entertainment", "ocio", "loisirs", "lazer", "娱乐"),
    ),
    (
        ("одежд", "кроссовк", "обув", "куртк", "zara", "h&m", "clothes", "shoes", "obleč", "boty"),
        ("одежд", "obleč", "clothes", "ropa", "vêtements", "roupa", "衣"),
    ),
    (
        (
            "аптек",
            "врач",
            "лекарств",
            "стоматолог",
            "pharmacy",
            "doctor",
            "medicine",
            "dentist",
            "lékárn",
            "lékař",
            "zubař",
        ),
        ("здоров", "zdrav", "health", "salud", "santé", "saúde", "健康"),
    ),
    (
        ("курс", "книг", "учеб", "универ", "school", "course", "book", "university", "kurz", "knih", "škol"),
        ("учёб", "vzděl", "учеб", "education", "study", "educación", "études", "educação", "学"),
    ),
    (
        ("зарплат", "аванс", "премия", "премию", "salary", "paycheck", "výplat", "mzda", "mzdu"),
        ("зарплат", "výplat", "mzda", "salary", "salario", "salaire", "salário", "工资"),
    ),
    (
        ("подработ", "фриланс", "заказ", "freelance", "side", "brigád"),
        ("подработ", "přivýděl", "brigád", "side", "freelance", "extra"),
    ),
    (("подарил", "подарок", "gift", "dárek", "dárk"), ("подар", "dárk", "gift", "regalo", "cadeau", "presente", "礼")),
]


@dataclass
class Draft:
    """What the phrase says. Fields left as None were not understood."""

    type: str = "expense"
    amount: Decimal | None = None
    currency: str | None = None
    date: dt.date | None = None
    description: str | None = None
    words: list[str] = field(default_factory=list)  # meaningful words, for choosing a category


_NUMBER_TOKEN = re.compile(r"\d+(?:[.,]\d{1,2})?")


def _tokens(text: str) -> list[str]:
    text = text.replace("ё", "е").replace("Ё", "Е")
    # keep a currency sign apart from its number: "150kč", "$5", "5$" → "150 kč", "$ 5", "5 $"
    text = re.sub(r"([$€£₸₴])", r" \1 ", text)
    text = re.sub(r"(\d)(kč|kc|czk|кч|кр|k|к|тыс)\b", r"\1 \2", text, flags=re.I)
    text = re.sub(r"(?<!\d),|,(?!\d)", " ", text)  # a comma is punctuation unless it sits inside a number
    return [t for t in re.split(r"[\s;!?:()«»\"]+", text.strip()) if t]


def parse(text: str, today: date) -> Draft:
    """Reads one phrase into a draft operation."""
    draft = Draft()
    low = text.casefold()
    words = _tokens(low)
    used: set[int] = set()

    # a date like 20.12 when the phrase has another number for the amount
    date_like = re.compile(r"\d{1,2}\.\d{1,2}(\.\d{2,4})?")
    numbers = [i for i, w in enumerate(words) if re.fullmatch(r"\d+(?:[.,]\d+)*", w)]
    for i in numbers:
        if date_like.fullmatch(words[i]) and len(numbers) > 1:
            d, m, *y = (int(x) for x in words[i].split("."))
            year = (y[0] + 2000 if y[0] < 100 else y[0]) if y else today.year
            try:
                day = date(year, m, d)
            except ValueError:
                continue
            draft.date = day if day <= today or y else day.replace(year=year - 1)
            used.add(i)
            break

    # the amount: the first number. "1 250" (spaces between thousands) is one number;
    # "30 тысяч" and "1,5 тыс" are multiplied by a thousand
    for i, w in enumerate(words):
        if i in used or not _NUMBER_TOKEN.fullmatch(w):
            continue
        digits, j = w, i + 1
        while (
            "," not in digits
            and "." not in digits
            and len(digits) <= 3
            and j < len(words)
            and re.fullmatch(r"\d{3}(?:[.,]\d{1,2})?", words[j])
        ):
            digits += words[j]
            j += 1
        amount = Decimal(digits.replace(",", "."))
        used.update(range(i, j))
        if j < len(words) and words[j].strip(".") in THOUSANDS:
            amount *= 1000
            used.add(j)
        if amount > 0:
            draft.amount = amount.quantize(Decimal("0.01"))
        break

    for i, w in enumerate(words):
        clean = w.strip(".")
        if clean in _CURRENCY_BY_WORD or w in _CURRENCY_BY_WORD:
            draft.currency = draft.currency or _CURRENCY_BY_WORD.get(w) or _CURRENCY_BY_WORD[clean]
            used.add(i)
        elif clean in DAY_WORDS:
            draft.date = draft.date or today - timedelta(days=DAY_WORDS[clean])
            used.add(i)

    if any(w.startswith(INCOME_STEMS) for w in words):
        draft.type = "income"

    meaningful = [w for i, w in enumerate(words) if i not in used and w.strip(".") not in FILLER]
    draft.words = [w.strip(".") for w in meaningful if not w.isdigit()]
    if draft.words:
        # the user's own words, in the order said: "кофе в старбаксе" → «Кофе в старбаксе»
        original = _tokens(text)
        kept = [o for i, o in enumerate(original) if i not in used and o.casefold().strip(".") not in FILLER]
        desc = " ".join(kept).strip(" .-")
        draft.description = (desc[:1].upper() + desc[1:])[:255] if desc else None
    return draft


def topic_category_words(words: list[str]) -> list[str]:
    """Words that a fitting category's name contains, for the topics the phrase mentions."""
    hits = []
    for triggers, names in TOPICS:
        if any(w.startswith(triggers) for w in words):
            hits.extend(names)
    return hits


def choose_category(categories: list, history: list[tuple[str, int]], draft: Draft) -> object | None:
    """The category for a draft, from the user's own ones (same type as the draft):
    1) named in the phrase («такси на транспорт»), 2) used before for the same words («Starbucks» → last time's),
    3) fitting the topic («кофе» → a category called «Кафе» or «Еда»)."""
    own = [c for c in categories if c.type == draft.type or getattr(c.type, "value", None) == draft.type]
    if not own:
        return None
    words = [w.casefold() for w in draft.words]
    for c in own:
        name = c.name.casefold().replace("ё", "е")
        stem = name[: max(4, len(name) - 2)]
        if any(w.startswith(stem) or (len(w) >= 4 and name.startswith(w)) for w in words):
            return c
    by_id = {c.id: c for c in own}
    if draft.description:
        said = draft.description.casefold()
        for desc, cat_id in history:  # newest first
            d = desc.casefold()
            if cat_id in by_id and (d == said or any(len(w) >= 4 and w in d for w in words)):
                return by_id[cat_id]
    for hint in topic_category_words(words):
        for c in own:
            if hint in c.name.casefold().replace("ё", "е"):
                return c
    return None
