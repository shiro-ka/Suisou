#!/usr/bin/env python3

import hashlib, html, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, os.pardir))
PAGES = os.path.join(ROOT, "pages")

CURRENT = "v3"
FROZEN = {"v2": ("e61ce2d", "e1a11b94fb5c21c7e95ee9cce472eb19607a9c8c3f578033c99bfc17187496f6")}

def git(*args, **kw):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, **kw)

class Failed(Exception):
    pass

def run(cmd, cwd, env=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        raise Failed(f"{' '.join(cmd[1:] if cmd[0] == sys.executable else cmd)} が終了コード {r.returncode}\n{r.stdout}{r.stderr}".rstrip())
    return r

def build(src, version):
    env = dict(os.environ, SUISOU_VERSION=version)
    run([sys.executable, "tools/solve.py"], src)
    run([sys.executable, "tools/bundle.py"], src, env)
    for d in (os.path.join(src, "pages", CURRENT), os.path.join(src, "pages", "dist"), os.path.join(src, "dist")):
        if os.path.isdir(d):
            return d
    raise Failed("bundle.py の出力が見つからない")

def tree_hash(path):
    h = hashlib.sha256()
    for base, dirs, files in sorted(os.walk(path)):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(base, f)
            h.update(os.path.relpath(full, path).encode() + b"\0")
            h.update(open(full, "rb").read())
    return h.hexdigest()

def build_at(sha, version, dest):
    tmp = tempfile.mkdtemp()
    try:
        tar = git("archive", sha).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
        shutil.copytree(build(tmp, version), dest)
    except subprocess.CalledProcessError as e:
        raise Failed(f"{sha} を取り出せない\n{(e.stderr or b'').decode(errors='replace')}".rstrip())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def copy_tracked(dest):
    for rel in git("ls-files", "-z", "pages", text=True).stdout.split("\0"):
        src = os.path.join(ROOT, rel)
        if not rel or not os.path.isfile(src):
            continue
        out = os.path.join(dest, os.path.relpath(src, PAGES))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(src, out)

CSS_BLOCK = re.compile(r'<pre><code data-css="([^"]+)"(?: data-css-only="([^"]+)")?></code></pre>')
NESTED = ("@media", "@supports", "@container", "@starting-style", "@layer")

def statements(css):
    out, depth, start = [], 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(css[start:i + 1])
                start = i + 1
        elif ch == ";" and depth == 0:
            out.append(css[start:i + 1])
            start = i + 1
    return out

def matches(prelude, words):
    values = set(re.findall(r'="([^"]+)"', prelude))
    for w in words:
        if w.startswith("="):
            if values == set(w[1:].split(",")):
                return True
        elif w.startswith("["):
            if w in prelude:
                return True
        elif re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", prelude):
            return True
    return False

def pick(css, words):
    kept = []
    for st in statements(css):
        prelude, _, body = st.partition("{")
        if prelude.strip().startswith(NESTED):
            inner = pick(body[:body.rfind("}")], words)
            if inner:
                kept.append(prelude + "{" + inner + "\n}")
        elif matches(prelude, words):
            kept.append(st)
    return "".join(kept)

USES_CELL = re.compile(r'<td data-css-uses="([^"]+)"></td>')

def uses(site, name):
    ui = os.path.join(site, "ui")
    files = [os.path.join(site, "palette.css")] + [os.path.join(ui, f) for f in sorted(os.listdir(ui)) if f.endswith(".css")]
    found = []
    for path in files:
        n = len(re.findall(r"var\(--suisou-" + re.escape(name) + r"[,)]", open(path, encoding="utf-8").read()))
        if n:
            found.append(f"{os.path.basename(path)} {n}")
    return ", ".join(found)

VALUE_CELL = re.compile(r'<td data-css-value="([^"]+)"></td>')

def fallback(css, name):
    key = f"var(--suisou-{name},"
    i = css.find(key)
    if i < 0:
        return None
    i += len(key)
    depth, j = 0, i
    while j < len(css):
        if css[j] == "(":
            depth += 1
        elif css[j] == ")":
            if depth == 0:
                return css[i:j].strip()
            depth -= 1
        j += 1
    return None

def value(site, name):
    ui = os.path.join(site, "ui")
    base = open(os.path.join(ui, "base.css"), encoding="utf-8").read()
    m = re.search(r"--suisou-" + re.escape(name) + r"\s*:\s*([^;]+);", base)
    if m:
        v = m.group(1).strip()
    else:
        v = None
        for f in sorted(os.listdir(ui)):
            if f.endswith(".css"):
                v = fallback(open(os.path.join(ui, f), encoding="utf-8").read(), name)
                if v:
                    break
    return "<code>" + html.escape(v, quote=False) + "</code>" if v else ""

def fill_css(site):
    content = os.path.join(site, "content")
    for name in os.listdir(content):
        if not name.endswith(".html"):
            continue
        path = os.path.join(content, name)
        with open(path, encoding="utf-8") as f:
            page = f.read()
        def must(text, m):
            if not text:
                raise Failed(f"content/{name}: {m.group(0)} に入れるものが無い")
            return text
        def fill(m):
            css = "\n\n".join(open(os.path.join(site, src), encoding="utf-8").read().strip("\n") for src in m.group(1).split())
            if m.group(2):
                css = pick(re.sub(r"/\*.*?\*/", "", css, flags=re.S), m.group(2).split()).strip("\n")
            return "<pre><code>" + html.escape(must(css, m), quote=False) + "</code></pre>"
        filled = CSS_BLOCK.sub(fill, page)
        filled = VALUE_CELL.sub(lambda m: "<td>" + must(value(site, m.group(1)), m) + "</td>", filled)
        filled = USES_CELL.sub(lambda m: "<td>" + must(uses(site, m.group(1)), m) + "</td>", filled)
        left = re.search(r'data-css[\w-]*="[^"]*"', filled)
        if left:
            raise Failed(f"content/{name}: 埋められなかった … {left.group(0)}(書き方が CSS_BLOCK・VALUE_CELL・USES_CELL と違う)")
        if filled != page:
            with open(path, "w", encoding="utf-8") as f:
                f.write(filled)

def assemble(site, head):
    run([sys.executable, "tools/lint_css.py"], ROOT)
    dist = build(ROOT, head)
    copy_tracked(site)
    shutil.copytree(dist, os.path.join(site, CURRENT))
    fill_css(site)
    for name, (sha, want) in FROZEN.items():
        build_at(sha, sha, os.path.join(site, name))
        got = tree_hash(os.path.join(site, name))
        if got != want:
            raise Failed(f"/{name}/ の中身が凍結したときと違う(sha256 {got})")

def main():
    site = os.path.join(ROOT, "_site")
    work = site + ".new"
    head = git("rev-parse", "--short=7", "HEAD", text=True).stdout.strip()
    if git("status", "--porcelain", "--untracked-files=no", text=True).stdout.strip():
        head += "-dirty"

    shutil.rmtree(work, ignore_errors=True)
    try:
        assemble(work, head)
    except Failed as e:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(site, ignore_errors=True)
        sys.exit(f"組めなかった。_site は消した。\n{e}")
    shutil.rmtree(site, ignore_errors=True)
    os.rename(work, site)

    print(f"{site}: {head} → /{CURRENT}/")
    print(f"凍結: {' '.join(f'/{n}/ ← {s}' for n, (s, _) in FROZEN.items())}")

if __name__ == "__main__":
    main()
