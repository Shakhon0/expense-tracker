"""List every Russian UI text of the web app that needs a translation.

Two sources:
  1. T("…") calls in the app scripts (app/static/js/*.js, in the order index.html loads them);
  2. static page text, found with the same rules as i18nStatic() in static/i18n/i18n.js.

Used by tests/test_i18n.py (every language must translate every key) and by hand:
  python scripts/i18n_extract.py > /tmp/keys.json
"""

import json
import re
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "app" / "static" / "index.html"
CYR = re.compile(r"[А-Яа-яЁё]")
SIMPLE = {"b", "strong", "i", "em", "code", "br", "small", "kbd"}
SKIP = {"script", "style", "svg", "template"}
VOID = {"br", "img", "input", "meta", "link", "hr", "source", "area", "base", "col", "embed", "param", "track", "wbr"}
ATTRS = ("aria-label", "title", "placeholder", "alt", "content")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def inner_html(node) -> str:
    out = []
    for c in node.children:
        if isinstance(c, str):
            out.append(escape(c, quote=False).replace("\xa0", "&nbsp;"))
        else:
            out.append(f"<{c.tag}>" if c.tag in VOID else f"<{c.tag}>{inner_html(c)}</{c.tag}>")
    return "".join(out)


def text(node) -> str:
    return "".join(c if isinstance(c, str) else text(c) for c in node.children)


def walk(node, keys):
    if node.tag in SKIP:
        return
    for a in ATTRS:
        v = node.attrs.get(a)
        if v and CYR.search(v):
            keys.append(norm(v))
    elems = [c for c in node.children if not isinstance(c, str)]
    own = any(isinstance(c, str) and CYR.search(c) for c in node.children)
    if elems and own and all(e.tag in SIMPLE and not e.attrs for e in elems):
        keys.append(norm(inner_html(node)))
        return
    if not elems and CYR.search(text(node)):
        keys.append(norm(inner_html(node)))
        return
    for c in node.children:
        if isinstance(c, str):
            if CYR.search(c):
                keys.append(norm(c))
        else:
            walk(c, keys)


def static_keys(html: str) -> list[str]:
    # only the markup: drop the inline scripts (the app script is handled separately)
    tree = Tree()
    tree.feed(html)
    keys: list[str] = []
    for c in tree.root.children:
        if not isinstance(c, str):
            walk(c, keys)
    return keys


def app_scripts(html: str) -> str:
    """The app's JavaScript: the files index.html loads after the page body, joined in order."""
    body = html[html.index("</head>") :]
    names = re.findall(r'<script src="/static/(js/[\w-]+\.js)"></script>', body)
    return "\n".join((PAGE.parent / n).read_text(encoding="utf-8") for n in names)


def script_keys(html: str) -> list[str]:
    js = app_scripts(html)
    return [json.loads(f'"{m}"') for m in re.findall(r'(?<![\w.$])T\("((?:[^"\\]|\\.)*)"', js)]


def all_keys(path: Path = PAGE) -> list[str]:
    html = path.read_text(encoding="utf-8")
    seen, out = set(), []
    for k in static_keys(html) + script_keys(html):
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


if __name__ == "__main__":
    json.dump(all_keys(), sys.stdout, ensure_ascii=False, indent=1)
