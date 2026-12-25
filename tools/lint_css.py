#!/usr/bin/env python3

import html, os, re, sys
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir))

GENERATED = {"palette.css", "suisou.data.js"}
TARGET_DIRS = ["pages"]
TARGET_EXT = (".css", ".html", ".js")

TRAY_EDGES = {"right", "left", "top", "bottom"}
TRAY_DOCKS = {"s:dock", "m:dock", "l:dock"}
ITEM_KINDS = {"media", "circle", "square", "frame", "field", "tag", "notice"}
COLOR_WORDS = {"note", "accent", "success", "warning", "error"}
SHELL_SLOTS = {"header", "main", "footer", "nav"}
SHELL_QUIET = {"script", "template", "style", "noscript", "dialog", "link", "meta"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CLOSES_P = {"address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figcaption", "figure",
            "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "menu", "nav", "ol", "p",
            "pre", "section", "table", "ul"}
SELF_CLOSING = {"li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "option": {"option"}, "tr": {"tr"}, "td": {"td", "th"}, "th": {"td", "th"}}
OPTIONAL_VARS = {"--suisou-grid-cols", "--suisou-grid-rows", "--suisou-grow", "--suisou-loading-delay", "--suisou-size-dialog", "--suisou-size-drawer"}

sys.path.insert(0, HERE)
import solve
import contract
THEME_NAMES = {t["name"] for t in solve.THEMES}
ACCENT_NAMES = {a[0] for a in solve.ACCENTS}

COLOR_FN = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:oklch|oklab|lab|lch|rgba?|hsla?|hwb|color)\s*\(", re.I)
COLOR_PROP = re.compile(r"(?<![\w-])(-webkit-text-fill-color|-webkit-tap-highlight-color|[a-z-]*color|fill|stroke|background|border(?:-(?:top|right|bottom|left|block|inline)(?:-(?:start|end))?)?|outline|box-shadow|text-shadow)\s*:\s*([^;{}]*)", re.I)
COLOR_KEEP = {
    "transparent", "currentcolor", "inherit", "initial", "unset", "revert", "revert-layer", "none", "auto", "important",
    "in", "srgb", "srgb-linear", "oklch", "oklab", "lab", "lch", "hsl", "hwb", "xyz", "xyz-d50", "xyz-d65", "display-p3",
    "shorter", "longer", "increasing", "decreasing", "hue", "from",
    "canvas", "canvastext", "linktext", "visitedtext", "activetext", "buttonface", "buttontext", "buttonborder", "field",
    "fieldtext", "highlight", "highlighttext", "selecteditem", "selecteditemtext", "mark", "marktext", "graytext",
    "accentcolor", "accentcolortext",
    "solid", "dashed", "dotted", "double", "groove", "ridge", "inset", "outset", "hidden", "thin", "medium", "thick",
    "no-repeat", "repeat", "repeat-x", "repeat-y", "space", "round", "center", "top", "bottom", "left", "right",
    "cover", "contain", "fixed", "scroll", "local", "padding-box", "border-box", "content-box", "text",
    "deg", "turn", "to", "circle", "ellipse", "at", "closest-side", "farthest-side", "closest-corner", "farthest-corner",
}
SVG_COLOR_ATTRS = {"fill", "stroke", "color", "stop-color", "flood-color", "lighting-color"}
VAR_REF = re.compile(r"var\(\s*(--[\w-]*)\s*(,)?", re.I)
SUISOU_VAR = re.compile(r"--suisou-[a-z0-9-]+")

def layout_modes():
    path = os.path.join(ROOT, "pages", "ui", "layout.css")
    css = blank_comments(open(path, encoding="utf-8").read())[0]
    modes = set()
    for val, body in re.findall(r'\[data-suisou-layout~="([^"]+)"\][^{]*\{([^}]*)\}', css):
        if re.search(r"(?:^|[;{\s])(?:display|flex-direction)\s*:", body):
            modes.add(re.split(r"[:>]", val)[-1])
    return modes

def blank_comments(css):
    out, i, unclosed = [], 0, None
    while True:
        j = css.find("/*", i)
        if j < 0:
            out.append(css[i:])
            break
        k = css.find("*/", j + 2)
        out.append(css[i:j])
        if k < 0:
            unclosed = css.count("\n", 0, j) + 1
            out.append(re.sub(r"[^\n]", " ", css[j:]))
            break
        out.append(re.sub(r"[^\n]", " ", css[j:k + 2]))
        i = k + 2
    return "".join(out), unclosed

def vocab():
    attrs, staged, _, _, _ = contract.collect()
    known = {f"data-suisou-{n}" if n else "data-suisou": n for n in attrs}
    def words(name):
        out = set(attrs.get(name, []))
        for sep, ws in staged.get(name, {}).items():
            out |= {f"{p}{sep}{w}" for p in "sml" for w in ws}
        return out
    return {a: words(n) for a, n in known.items()}

WORDS = vocab()
KNOWN_ATTRS = set(WORDS)
UTIL_WORDS, LAYOUT_WORDS = WORDS["data-suisou"], WORDS["data-suisou-layout"]
LAYOUT_MODES = layout_modes()

def line_at(text, i, base=1):
    return base + text.count("\n", 0, i)

def css_problems(css, rel, base, defined, whole=True):
    out = []
    css, unclosed = blank_comments(css)
    if unclosed:
        out.append(f"{rel}:{base + unclosed - 1}: 閉じないコメント")
    if whole:
        stack, quote = [], None
        pairs = {"}": "{", ")": "(", "]": "["}
        for i, ch in enumerate(css):
            if quote:
                if ch == quote and css[i - 1] != "\\":
                    quote = None
                elif ch == "\n":
                    out.append(f"{rel}:{line_at(css, i, base)}: 閉じない文字列")
                    quote = None
            elif ch in "\"'":
                quote = ch
            elif ch in "{([":
                stack.append((ch, i))
            elif ch in pairs:
                if stack and stack[-1][0] == pairs[ch]:
                    stack.pop()
                else:
                    out.append(f"{rel}:{line_at(css, i, base)}: 対の無い {ch}")
                    break
        for ch, i in stack[:1]:
            out.append(f"{rel}:{line_at(css, i, base)}: 閉じない {ch}")
        for m in re.finditer(r"@import\b", css):
            if "{" in css[:m.start()]:
                out.append(f"{rel}:{line_at(css, m.start(), base)}: 規則のあとの @import(読み込まれない)")
    for m in COLOR_FN.finditer(css):
        out.append(f"{rel}:{line_at(css, m.start(), base)}: 色の直書き … {' '.join(m.group(0).split())}")
    for m in COLOR_PROP.finditer(css):
        value = m.group(2)
        while True:
            stripped = re.sub(r"var\([^()]*\)", " ", value)
            if stripped == value:
                break
            value = stripped
        value = re.sub(r"url\([^)]*\)", " ", value)
        bad = []
        for w in re.finditer(r"(?<![\w#.-])([a-zA-Z][\w-]*)(?![\w-])(?!\s*\()", value):
            if w.group(1).lower() not in COLOR_KEEP and w.group(1) not in bad:
                bad.append(w.group(1))
        if bad:
            out.append(f"{rel}:{line_at(css, m.start(), base)}: 色の名前か知らない語 … {m.group(1)}: {' '.join(bad)}")
    for m in VAR_REF.finditer(css):
        name, has_default = m.group(1), m.group(2)
        at = line_at(css, m.start(), base)
        if not SUISOU_VAR.fullmatch(name):
            out.append(f"{rel}:{at}: 変数名の書き方 … {name}(--suisou- と小文字・数字・ハイフン)")
        elif name.endswith("-") or name in defined:
            continue
        elif not has_default:
            out.append(f"{rel}:{at}: 未定義の変数 … {name}")
        elif name not in OPTIONAL_VARS:
            out.append(f"{rel}:{at}: 既定値つきの未定義変数 … {name}(使う側が決める変数なら OPTIONAL_VARS に足す)")
    return out

class Page(HTMLParser):
    def __init__(self, base=1, live=True):
        super().__init__()
        self.base, self.live = base, live
        self.tags, self.codes, self.styles = [], [], []
        self.stack, self.shell, self.kids = [], None, []
        self.in_code = self.in_style = 0
        self.top, self.open = [], []

    def feed(self, data):
        self.text = data
        self.starts = [0] + [m.end() for m in re.finditer("\n", data)]
        super().feed(data)

    def source_at(self):
        line, col = self.getpos()
        return self.starts[line - 1] + col

    def close_node(self, end):
        self.open.pop()["end"] = end

    def at(self):
        return self.base + self.getpos()[0] - 1

    def handle_starttag(self, tag, attrs):
        if self.stack and self.stack[-1] == "p" and tag in CLOSES_P:
            self.stack.pop()
            self.close_node(self.source_at())
        if self.stack and self.stack[-1] in SELF_CLOSING.get(tag, ()):
            self.stack.pop()
            self.close_node(self.source_at())
        node = self.record(tag, attrs)
        if tag in VOID_TAGS:
            node["end"] = self.source_at() + len(self.get_starttag_text())
        else:
            self.open.append(node)
            self.stack.append(tag)
            self.in_code += tag == "code"
            self.in_style += tag == "style"

    def handle_startendtag(self, tag, attrs):
        self.record(tag, attrs)["end"] = self.source_at() + len(self.get_starttag_text())

    def record(self, tag, attrs):
        line = self.at()
        self.tags.append((line, tag, attrs))
        if self.shell is not None and len(self.stack) == self.shell:
            self.kids.append((line, tag, dict(attrs)))
        if self.shell is None and "shell" in (dict(attrs).get("data-suisou-body") or "").split():
            self.shell = len(self.stack) + 1
        node = {"tag": tag, "line": line, "start": self.source_at(), "end": None, "kids": []}
        (self.open[-1]["kids"] if self.open else self.top).append(node)
        return node

    def handle_endtag(self, tag):
        if tag in self.stack:
            here = self.source_at()
            close = re.match(r"</[^>]*>", self.text[here:])
            while self.stack:
                top = self.stack.pop()
                self.close_node(here + len(close.group(0)) if top == tag and close else here)
                self.in_code -= top == "code"
                self.in_style -= top == "style"
                if top == tag:
                    break

    def handle_data(self, data):
        if self.in_code:
            self.codes.append((self.at(), data))
        elif self.in_style:
            self.styles.append((self.at(), data))

def shell_problems(page, rel):
    seen, out = {}, []
    for line, tag, attrs in page.kids:
        if tag in SHELL_QUIET or "hidden" in attrs:
            continue
        if "popover" in attrs and tag != "nav":
            continue
        if tag not in SHELL_SLOTS:
            out.append(f"{rel}:{line}: shell の body の直下に <{tag}> … header / main / footer / nav の中に入れる")
            continue
        if tag in seen:
            out.append(f"{rel}:{line}: shell の body の直下に <{tag}> が2つ（{seen[tag]} 行目と重なる）")
        else:
            seen[tag] = line
    return out

SAMPLE_BREAKS = {"pre", "p", "hr", "h1", "h2", "h3", "h4", "h5", "h6"}

def sample_text(x):
    x = re.sub(r"<img\b[^>]*>", lambda m: re.sub(r"\s(src|width|height)=(\"[^\"]*\"|'[^']*')", "", m.group(0)), x)
    return re.sub(r">\s+<", "><", " ".join(x.split()))

def sample_problems(page, rel):
    out, todo = [], [("", page.top)]
    while todo:
        parent, kids = todo.pop()
        for i, node in enumerate(kids):
            todo.append((node["tag"], node["kids"]))
            if node["tag"] != "pre" or parent == "figure" or node["end"] is None:
                continue
            j = i
            while j and kids[j - 1]["tag"] not in SAMPLE_BREAKS:
                j -= 1
            if j == i or kids[i - 1]["end"] is None:
                continue
            shown = sample_text(page.text[kids[j]["start"]:kids[i - 1]["end"]])
            code = re.sub(r"^<pre[^>]*>\s*<code[^>]*>|</code>\s*</pre>$", "", page.text[node["start"]:node["end"]])
            if shown not in sample_text(html.unescape(code)):
                out.append(f"{rel}:{kids[j]['line']}: 見本の表示と直後のコードが違う … 表示の HTML がコードに無い")
    return sorted(out, key=lambda x: int(x.split(":")[1]))

def number_groups(vals):
    groups = {}
    for v in vals:
        m = re.fullmatch(r"((?:[sml][:>])?[a-z-]+)-\d+", v)
        if m:
            groups.setdefault(m.group(1), []).append(v)
    return [g for g in groups.values() if len(g) > 1]

def tag_problems(line, tag, attrs, rel, defined):
    out = []
    names = [n for n, _ in attrs]
    d = dict(attrs)
    for n in sorted({n for n in names if names.count(n) > 1}):
        out.append(f"{rel}:{line}: 同じ属性が2回 … {n}")
    if "style" in d and d["style"]:
        out += css_problems(d["style"], rel, line, defined, whole=False)
    for n in SVG_COLOR_ATTRS & set(d):
        v = (d[n] or "").strip()
        if v and not re.fullmatch(r"(?i)none|currentcolor|transparent|inherit|url\([^)]*\)|var\(\s*--[\w-]+\s*(,[^)]*)?\)", v):
            out.append(f"{rel}:{line}: 色の直書き … {n}=\"{v}\"")
    tray = d.get("data-suisou-tray")
    if tray:
        vals = tray.split()
        if "stretch" in vals and tag not in ("a", "button"):
            out.append(f"{rel}:{line}: <a> / <button> でない stretch … stretch は tray=\"link\" の中のリンクかボタンに付ける")
        if "popover" not in d:
            if "drawer" in vals:
                out.append(f"{rel}:{line}: popover の無い drawer … drawer は popover と一緒に使う（出しっぱなしにするなら s:dock / m:dock / l:dock を添える）")
            if "popup" in vals:
                out.append(f"{rel}:{line}: popover の無い popup … popup は popover と一緒に使う")
    for name, raw in attrs:
        if not name.startswith("data-suisou"):
            continue
        if name not in KNOWN_ATTRS:
            out.append(f"{rel}:{line}: Suisou に無い属性 … {name}")
            continue
        vals = None if raw is None else raw.split()
        if vals:
            unknown = [v for v in vals if v not in WORDS[name]]
            if unknown and name != "data-suisou-theme":
                out.append(f"{rel}:{line}: {name} に無い語 … {' '.join(unknown)}")
            dup = sorted({v for v in vals if vals.count(v) > 1})
            if dup:
                out.append(f"{rel}:{line}: 同じ語が2回 … {name}=\"{raw}\"（{' '.join(dup)}）")
            for g in number_groups(vals):
                out.append(f"{rel}:{line}: 同時に書けない語 … {name}=\"{raw}\"（{' と '.join(g)}）")

        if name == "data-suisou-tray":
            if not vals:
                continue
            edges = TRAY_EDGES & set(vals)
            docks = TRAY_DOCKS & set(vals)
            kinds = set(vals) - TRAY_EDGES - TRAY_DOCKS
            if not ((kinds == {"drawer"} and len(edges) == 1 and len(docks) <= 1) or (kinds == {"popup"} and edges <= {"bottom"} and not docks) or set(vals) in ({"link"}, {"stretch"}, {"bleed"})):
                out.append(
                    f"{rel}:{line}: tray の値 … \"{raw}\" "
                    f"（値なしで panel。drawer は {' / '.join(sorted(TRAY_EDGES))} を1つ添え、s:dock / m:dock / l:dock を1つまで添えられる。popup は単体か popup bottom。link・stretch・bleed は単体）")

        elif name == "data-suisou-item" and vals:
            kinds = ITEM_KINDS & set(vals)
            if len(kinds) > 1:
                out.append(
                    f"{rel}:{line}: item の種類が {len(kinds)} 個 … \"{raw}\" "
                    f"（{' / '.join(sorted(kinds))} は同時に書けない。media-figure などの部品の語は組める）")
            if {"small", "large"} <= set(vals):
                out.append(f"{rel}:{line}: item の値 … \"{raw}\"（small と large は同時に書けない）")

        elif name == "data-suisou" and vals:
            cw = COLOR_WORDS & set(vals)
            if len(cw) > 1:
                out.append(
                    f"{rel}:{line}: 色の語が {len(cw)} 個 … \"{raw}\" "
                    f"（{' / '.join(sorted(COLOR_WORDS))} は1つまで）")

        elif name == "data-suisou-loading" and vals:
            v = set(vals)
            for pair in (("square", "diamond"), ("small", "large"), ("window", "simple")):
                if set(pair) <= v:
                    out.append(f"{rel}:{line}: loading の値 … \"{raw}\"（{' と '.join(pair)} は同時に書けない）")
            if "fill" in v and "window" not in v:
                out.append(f"{rel}:{line}: loading の値 … \"{raw}\"（fill は window と一緒に書く）")

        elif name == "data-suisou-theme":
            vals = vals or []
            ts = [v for v in vals if v in THEME_NAMES]
            as_ = [v for v in vals if v in ACCENT_NAMES]
            if len(ts) != 1 or len(as_) > 1 or len(vals) != len(ts) + len(as_):
                got = raw if raw is not None else "（値なし）"
                out.append(
                    f"{rel}:{line}: theme の組み合わせが揃っていない … \"{got}\" "
                    f"（水域1つと、生き物を1つまで空白区切りで書く）")

        elif name == "data-suisou-layout":
            vals = vals or []
            for pre in ("", "s:", "m:", "l:"):
                modes = {v[len(pre):] for v in vals
                         if v.startswith(pre)
                         and (pre or not re.search(r"[:>]", v))
                         and v[len(pre):] in LAYOUT_MODES}
                if len(modes) > 1:
                    label = f"{pre} の" if pre else ""
                    out.append(
                        f"{rel}:{line}: layout の{label}モードが {len(modes)} 個 … "
                        f"\"{raw}\" "
                        f"（{' / '.join(sorted(pre + x for x in modes))} は同時に書けない）")
            moved = [v for v in vals if v in UTIL_WORDS and v not in LAYOUT_WORDS]
            if moved:
                out.append(
                    f"{rel}:{line}: layout に data-suisou の語 … {' '.join(moved)} "
                    f"（data-suisou=\"{' '.join(moved)}\" に書く）")
    return out

def html_problems(text, rel, defined):
    page = Page()
    page.feed(text)
    page.close()
    out = shell_problems(page, rel) + sample_problems(page, rel)
    for line, tag, attrs in page.tags:
        out += tag_problems(line, tag, attrs, rel, defined)
    for line, css in page.styles:
        out += css_problems(css, rel, line, defined)
    for line, code in page.codes:
        if "<" not in code:
            continue
        sample = Page(line, live=False)
        sample.feed(code)
        sample.close()
        for l, tag, attrs in sample.tags:
            out += tag_problems(l, tag, attrs, rel, defined)
    return out

def walk(d):
    base = os.path.join(ROOT, d)
    for dirpath, dirs, names in os.walk(base):
        dirs[:] = [x for x in dirs if x not in ("dist", "v3")]
        for name in sorted(names):
            if name.endswith(TARGET_EXT):
                yield os.path.join(dirpath, name)

def targets():
    for d in TARGET_DIRS:
        for p in walk(d):
            if os.path.basename(p) not in GENERATED:
                yield p

def main():
    palette = os.path.join(ROOT, "pages", "palette.css")
    if not os.path.exists(palette):
        print("palette.css が無い。先に python3 tools/solve.py を実行すること。")
        return 1

    defined = set()
    for p in walk("pages"):
        if p.endswith(".css"):
            with open(p, encoding="utf-8") as f:
                defined |= set(re.findall(r"--suisou-[a-z0-9-]+(?=\s*:)", blank_comments(f.read())[0]))

    problems = []
    checked = 0
    for path in targets():
        checked += 1
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        rel = os.path.relpath(path, ROOT)
        if path.endswith(".css"):
            problems += css_problems(raw, rel, 1, defined)
        elif path.endswith(".html"):
            problems += html_problems(raw, rel, defined)
        else:
            for m in COLOR_FN.finditer(raw):
                problems.append(f"{rel}:{line_at(raw, m.start())}: 色の直書き … {' '.join(m.group(0).split())}")

    print(f"検査 {checked} ファイル / --suisou-* の定義 {len(defined)} 種")
    if problems:
        print(f"*** {len(problems)} 件の違反 ***")
        for p in problems:
            print("  " + p)
        return 1
    print("違反なし")
    return 0

if __name__ == "__main__":
    sys.exit(main())
