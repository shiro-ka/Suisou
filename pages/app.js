const menu = document.querySelector('nav[popover]');
const box = document.querySelector('main');

const PAGES = new Map([...menu.querySelectorAll('a[href^="#"]')].map((a) => [a.hash.slice(1), a]));
const BLEED = new Set(['chat', 'list']);
const FIRST = 'import';

const cache = new Map();
let current = 0;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function failed(name, e) {
  const p = el('p', 'note', `content/${name}.html を読めなかった（${e.message}）。`
    + (location.protocol === 'file:' ? ' file:// で開いていると fetch が弾かれる。簡易サーバ経由で開くこと。' : ''));
  const retry = el('button', null, 'もう一度読む');
  retry.addEventListener('click', () => load(name, true));
  p.append(' ', retry);
  box.replaceChildren(p);
  retry.focus();
}

async function load(name, moved) {
  if (!PAGES.has(name)) name = FIRST;
  const ticket = ++current;
  clearTimeout(saving);

  for (const [key, a] of PAGES) a.setAttribute('aria-current', key === name ? 'page' : 'false');
  document.title = `${PAGES.get(name).textContent} | Suisou`;
  const words = (box.dataset.suisou ?? '').split(' ').filter((w) => w && w !== 'p-0');
  if (BLEED.has(name)) words.push('p-0');
  box.dataset.suisou = words.join(' ');

  let page = cache.get(name);
  if (page === undefined) {
    try {
      const res = await fetch(`content/${name}.html`);
      if (!res.ok) throw new Error(res.status);
      page = await res.text();
      cache.set(name, page);
    } catch (e) {
      if (ticket === current) failed(name, e);
      return;
    }
  }
  if (ticket !== current) return;

  box.innerHTML = page;
  scroller().scrollTop = history.state?.scroll ?? 0;
  if (moved) box.focus({ preventScroll: true });
}

function scroller() {
  const inner = box.firstElementChild;
  return inner && /auto|scroll/.test(getComputedStyle(inner).overflowY) ? inner : box;
}

let saving;
box.addEventListener('scroll', (e) => {
  if (e.target !== scroller()) return;
  clearTimeout(saving);
  saving = setTimeout(() => history.replaceState({ ...history.state, scroll: e.target.scrollTop }, ''), 200);
}, { capture: true, passive: true });

const root = document.documentElement;
const pickPrimary = document.querySelector('.theme-primary');
const pickAccent = document.querySelector('.theme-accent');

function setTheme(primary, accent, save) {
  if (!SUISOU.themes.some((t) => t.name === primary)) primary = SUISOU.default.theme;
  accent = SUISOU.renamed[accent] ?? accent;
  if (!SUISOU.accents.some((a) => a.name === accent)) accent = SUISOU.default.accent;
  root.dataset.suisouTheme = `${primary} ${accent}`;
  pickPrimary.value = primary;
  pickAccent.value = accent;
  if (save) try { localStorage.setItem('suisou-theme', root.dataset.suisouTheme); } catch (e) {}
}

for (const t of SUISOU.themes) pickPrimary.append(new Option(t.name, t.name));
for (const a of SUISOU.accents) pickAccent.append(new Option(a.name, a.name));
setTheme(...root.dataset.suisouTheme.split(' '));
pickPrimary.addEventListener('change', () => setTheme(pickPrimary.value, pickAccent.value, true));
pickAccent.addEventListener('change', () => setTheme(pickPrimary.value, pickAccent.value, true));

box.tabIndex = -1;
addEventListener('hashchange', () => load(location.hash.slice(1), true));
menu.addEventListener('click', (e) => { if (e.target.closest('a')) menu.hidePopover(); });

load(location.hash.slice(1));
