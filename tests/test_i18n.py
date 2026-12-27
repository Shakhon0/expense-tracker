"""Every interface text is translated into every language, without losing {0} placeholders or HTML tags."""

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.i18n_extract import all_keys  # noqa: E402

I18N = ROOT / "app" / "static" / "i18n"
LANGS = ["en", "cs", "zh", "es", "hi", "fr", "ar", "pt"]
KEYS = all_keys()


def load(lang: str) -> dict[str, str]:
    text = (I18N / f"{lang}.js").read_text(encoding="utf-8")
    body = text[text.index("window.I18N_DICT = ") + len("window.I18N_DICT = ") :].rstrip().rstrip(";")
    return json.loads(body)


def placeholders(s: str) -> list[str]:
    return sorted(re.findall(r"\{\d+\}", s))


def tags(s: str) -> list[str]:
    return re.findall(r"</?[a-z]+>", s)


def test_there_is_something_to_translate():
    assert len(KEYS) > 400
    assert "Мои деньги" in KEYS


@pytest.mark.parametrize("lang", LANGS)
def test_every_text_is_translated(lang):
    d = load(lang)
    missing = [k for k in KEYS if not d.get(k)]
    assert not missing, f"{lang}: {len(missing)} texts without translation, e.g. {missing[:5]}"


@pytest.mark.parametrize("lang", LANGS)
def test_translations_keep_placeholders_and_tags(lang):
    d = load(lang)
    broken = [k for k in KEYS if k in d and (placeholders(d[k]) != placeholders(k) or tags(d[k]) != tags(k))]
    assert not broken, f"{lang}: {broken[:5]}"


@pytest.mark.parametrize("lang", LANGS)
def test_no_russian_left_in_translations(lang):
    d = load(lang)
    left = [v for v in d.values() if re.search(r"[А-Яа-яЁё]", v)]
    assert not left, f"{lang}: {left[:3]}"


def test_language_list_matches_files():
    js = (I18N / "i18n.js").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\s{4}(\w\w): \{ name:", js, re.M))
    assert listed == {"ru", *LANGS}


def test_currencies_in_step():
    """The page and the server know the same currencies."""
    import typing

    from app.schemas import Currency
    from app.services import rates

    page = (ROOT / "app" / "static" / "js" / "core.js").read_text(encoding="utf-8")
    cur_block = page[page.index("const CUR = {") : page.index("};", page.index("const CUR = {"))]
    page_codes = set(re.findall(r"\b([A-Z]{3}):", cur_block))
    assert page_codes == set(rates.CURRENCIES) == set(typing.get_args(Currency)) == set(rates.CURRENCY_SYMBOLS)
