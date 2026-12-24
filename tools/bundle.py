#!/usr/bin/env python3

import os, re, sys, gzip, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir))
PAGES = os.path.join(ROOT, "pages")
DIST = os.path.join(PAGES, "v3")

ORDER = ["base.css", "reset.css", "typeset.css", "button.css", "tray.css",
         "input.css", "item.css", "loading.css", "layout.css", "text.css", "util.css"]

def ui_order():
    have = sorted(n for n in os.listdir(os.path.join(PAGES, "ui")) if n.endswith(".css"))
    if sorted(ORDER) != have:
        sys.exit(f"ORDER と pages/ui/*.css が合わない: {sorted(set(have) ^ set(ORDER))}")
    return [f"ui/{n}" for n in ORDER]

def strip(css):

    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\n{3,}", "\n\n", css)
    return "\n".join(l.rstrip() for l in css.splitlines() if l.strip())

def build(version="dev"):
    parts = [open(os.path.join(PAGES, "palette.css"), encoding="utf-8").read()]
    for f in ui_order():
        parts.append(open(os.path.join(PAGES, f), encoding="utf-8").read())
    body = strip("\n".join(parts))
    head = (f"/*! Suisou {version} — 全部入り（テーマ切替あり）\n"
            f" * https://github.com/shiro-ka/Suisou\n"
            f" * 生成物。編集しない。 */\n")
    return head + body + "\n"

def sizes(css):
    m = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    m = re.sub(r"\s+", " ", m)
    return len(css.encode()), len(gzip.compress(m.encode(), 9))

def main():
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    version = os.environ.get("SUISOU_VERSION", "dev")

    full = build(version=version)
    open(os.path.join(DIST, "suisou.css"), "w", encoding="utf-8").write(full)
    raw, gz = sizes(full)
    print(f"  suisou.css                      {raw:6d} → gzip {gz:5d}  全部入り")


if __name__ == "__main__":
    main()
