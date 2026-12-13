"""One-off helper: wrap every Russian UI string in the main <script> of index.html into T(...) (then t→T).

  "Удалить"                      → t("Удалить")
  `Осталось ${money(x)} из ${y}` → `${t("Осталось {0} из {1}", money(x), y)}`
  `<p>Пусто.</p>`                → `<p>${t("Пусто.")}</p>`
  aria-label="Удалить ${n}"      → aria-label="${t("Удалить {0}", n)}"

Usage: python scripts/i18n_wrap.py app/static/index.html
"""

import json
import re
import sys

CYR = re.compile(r"[А-Яа-яЁё]")
ATTRS = ("aria-label", "title", "placeholder", "alt")


def js_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


class Tok:
    def __init__(self, src: str):
        self.s = src
        self.i = 0


def prev_significant(out: list[str]) -> str:
    text = "".join(out[-40:]).rstrip()
    return text[-1] if text else ""


def transform(src: str) -> str:
    """Walk JS source; transform string and template literals."""
    out: list[str] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j == -1 else j
            out.append(src[i:j]); i = j; continue
        if src.startswith("/*", i):
            j = src.find("*/", i) + 2
            out.append(src[i:j]); i = j; continue
        if c == "/":
            p = prev_significant(out)
            if p == "" or p in "(,=:[!&|?{};+-*%<>~^" or "".join(out).rstrip().endswith("return"):
                j = scan_regex(src, i)
                out.append(src[i:j]); i = j; continue
        if c in "\"'":
            j = scan_quoted(src, i)
            lit = src[i:j]
            body = lit[1:-1]
            if CYR.search(body) and not re.search(r"(^|[^\w.$])t\($", "".join(out[-20:]).rstrip()):
                out.append(f"t({lit})")
            else:
                out.append(lit)
            i = j; continue
        if c == "`":
            j, parts = scan_template(src, i)
            out.append(rewrite_template(parts))
            i = j; continue
        out.append(c); i += 1
    return "".join(out)


def scan_quoted(s, i):
    q = s[i]; j = i + 1
    while s[j] != q:
        j += 2 if s[j] == "\\" else 1
    return j + 1


def scan_regex(s, i):
    j = i + 1; in_class = False
    while True:
        ch = s[j]
        if ch == "\\": j += 2; continue
        if ch == "[": in_class = True
        elif ch == "]": in_class = False
        elif ch == "/" and not in_class: break
        j += 1
    j += 1
    while j < len(s) and s[j].isalpha(): j += 1
    return j


def scan_template(s, i):
    """Return (end, parts) where parts = [("text", str) | ("expr", transformed_src)]."""
    j = i + 1; parts = []; buf = []
    while True:
        ch = s[j]
        if ch == "\\":
            buf.append(s[j:j + 2]); j += 2; continue
        if ch == "`":
            parts.append(("text", "".join(buf))); return j + 1, parts
        if s.startswith("${", j):
            parts.append(("text", "".join(buf))); buf = []
            k = scan_expr(s, j + 2)
            parts.append(("expr", transform(s[j + 2:k])))
            j = k + 1; continue
        buf.append(ch); j += 1


def scan_expr(s, i):
    """Find the matching } for a ${ … } that starts at i (inside)."""
    depth = 0; j = i
    while True:
        ch = s[j]
        if ch in "\"'":
            j = scan_quoted(s, j); continue
        if ch == "`":
            j, _ = scan_template(s, j); continue
        if ch == "{": depth += 1
        elif ch == "}":
            if depth == 0: return j
            depth -= 1
        j += 1


SENT = "\x00{}\x00"
SENT_RE = re.compile("\x00(\\d+)\x00")


def make_call(text: str, exprs: list[str]) -> str:
    """text may contain sentinels → t("… {0} …", e0, …)."""
    args = []
    def sub(m):
        args.append(exprs[int(m.group(1))])
        return "{" + str(len(args) - 1) + "}"
    key = SENT_RE.sub(sub, text)
    return "${t(" + ", ".join([js_str(key)] + args) + ")}"


def rewrite_template(parts) -> str:
    exprs = [p[1] for p in parts if p[0] == "expr"]
    flat = []; k = 0
    for kind, val in parts:
        if kind == "text": flat.append(val)
        else: flat.append(SENT.format(k)); k += 1
    flat = "".join(flat)
    if not CYR.search(flat):
        return "`" + SENT_RE.sub(lambda m: "${" + exprs[int(m.group(1))] + "}", flat) + "`"
    # 1) attribute values inside tags
    def attr_fix(m):
        name, val = m.group(1), m.group(2)
        if CYR.search(val):
            return f'{name}="' + make_call(val, exprs) + '"'
        return m.group(0)
    def tag_fix(tag):
        return re.sub(r'(' + "|".join(ATTRS) + r')="([^"]*)"', attr_fix, tag)
    pieces = re.split(r"(<[^>]*>)", flat)
    res = []
    for piece in pieces:
        if piece.startswith("<") and piece.endswith(">"):
            res.append(tag_fix(piece)); continue
        if not CYR.search(piece):
            res.append(piece); continue
        lead = re.match(r"^\s*", piece).group(0)
        trail = re.search(r"\s*$", piece).group(0)
        core = piece[len(lead):len(piece) - len(trail)] if trail else piece[len(lead):]
        res.append(lead + make_call(core, exprs) + trail)
    joined = "".join(res)
    joined = SENT_RE.sub(lambda m: "${" + exprs[int(m.group(1))] + "}", joined)
    return "`" + joined + "`"


def main(path):
    html = open(path, encoding="utf-8").read()
    start = html.index("<script>", html.index("</head>")) + len("<script>")
    end = html.index("</script>", start)
    js = html[start:end]
    new = transform(js)
    open(path, "w", encoding="utf-8").write(html[:start] + new + html[end:])
    print("wrapped:", new.count('t("') - js.count('t("'))


if __name__ == "__main__":
    main(sys.argv[1])
