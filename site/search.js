/* The search of the explorer and of the concept pages: one engine and one list of results, so that a word finds the
   same page everywhere. It looks in the names of the concepts, in their definitions, in the titles and descriptions of
   the figures, and in a list of site words that is not part of the taxonomy (scripts/search-words.tsv).
   scripts/build_site.py writes what it reads, search.json; the file loads when someone first goes to the field.
     searchEngine(concepts)       concepts: rows of [code, label, parent, other names, plain words that several share, site words, definition]
       .add(kinds, figures)       kinds: [title, usual anchor]. A place is the number of a concept, or [number, anchor] when
                                  the figure is not at the usual anchor of its kind on that page
                                 figures: rows of [kind, name, words of the description, places, site words]
       .find(text, most)          { rows, named, near, instead, shared }, see find()
     searchList(input, box, ...)  the field and the list under it: keys, pointer and screen readers */
const searchEngine = (() => {
  'use strict';
  // Words that say nothing about what is looked for. scripts/build_site.py leaves the same ones out of search.json.
  const EMPTY = new Set('a an and are as at be by do does for from get how i in into is it its my no of on one or our per so than that the their them then there these they this to up us was we what when where which who whose why will with you your'.split(' '));
  // Words that say what sort of answer is wanted. A page without them still fits, one with them fits better.
  const SOFT = new Set('type kind sort size list example sample template blank form pdf excel download free detail count number dimension length height width thickness depth minimum maximum min max calculator guide picture photo meaning definition 3d'.split(' '));
  const plain = s => String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/['\u2018\u2019`]/g, '').replace(/&/g, ' and ').replace(/(\d)[.,](?=\d)/g, '$1').replace(/[^a-z0-9]+/g, ' ').trim();
  // One form for the singular and the plural.
  function one(w) {
    if (w.length < 4 || !w.endsWith('s') || /(ss|us|is)$/.test(w)) return w;
    if (w.endsWith('ies') && w.length > 4) return w.slice(0, -3) + 'y';
    return /(ch|sh|x|ss|z)es$/.test(w) ? w.slice(0, -2) : w.slice(0, -1);
  }
  const words = s => { const all = plain(s).split(' ').filter(Boolean), said = all.filter(w => !EMPTY.has(w)); return (said.length ? said : all).map(one); };

  // How many letters are wrong, missing, too many or swapped, or most + 1 when it is more than most.
  function apart(a, b, most) {
    if (Math.abs(a.length - b.length) > most) return most + 1;
    let before = [], last = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const row = [i];
      let least = i;
      for (let j = 1; j <= b.length; j++) {
        let v = Math.min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, before[j - 2] + 1);
        row[j] = v; if (v < least) least = v;
      }
      if (least > most) return most + 1;
      before = last; last = row;
    }
    return last[b.length];
  }

  // A state in the text stands for the lists that say what holds in each state.
  const STATES = /\b(alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new (?:hampshire|jersey|mexico|york)|(?:north|south) (?:carolina|dakota)|ohio|oklahoma|oregon|pennsylvania|rhode island|tennessee|texas|utah|vermont|(?:west )?virginia|washington|wisconsin|wyoming)\b/g;

  // What a word is worth by where it stands.
  const NAME = 10, OTHER = 9, SITE = 8.9, MEANING = 2.5, TITLE = 7, ABOUT = 3;
  const WEAK = 6;

  return function (concepts) {
    const cs = [], byCode = new Map(), figs = [], kinds = [];
    // For each word, where it stands: [number of the concept or figure, worth], the concepts and the figures apart.
    const terms = new Map(), shared = new Map();
    const at = w => { let t = terms.get(w); if (!t) terms.set(w, t = { c: new Map(), f: new Map() }); return t; };
    const note = (map, i, worth) => { if ((map.get(i) || 0) < worth) map.set(i, worth); };
    // The single words of a longer site word say little: "emergency lighting" is not a page about light.
    const phrase = (list, kind, i, text, worth, also) => { const ws = words(text); if (!ws.length) return; list.push({ ws, worth, also: also ? text : '' }); for (const w of ws) note(at(w)[kind], i, ws.length > 1 && worth === SITE && !also ? MEANING : worth); };

    concepts.forEach(([code, label, parent, names, plainWords, site, meaning], i) => {
      const c = { code, label, parent, names: [] };
      cs.push(c); byCode.set(code, i);
      phrase(c.names, 'c', i, label, NAME);
      for (const n of names ? names.split('|') : []) phrase(c.names, 'c', i, n, OTHER, true);
      for (const n of plainWords ? plainWords.split('|') : []) {
        phrase(c.names, 'c', i, n, OTHER);
        const k = plain(n); (shared.get(k) || shared.set(k, []).get(k)).push(i);
      }
      for (const n of site ? site.split('|') : []) phrase(c.names, 'c', i, n, SITE);
      for (const w of meaning ? words(meaning) : []) note(at(w).c, i, MEANING);
    });
    const pathOf = c => { const out = []; for (let p = cs[byCode.get(c.parent)]; p; p = cs[byCode.get(p.parent)]) out.unshift(p.label); return out; };

    function add(kindNames, figures) {
      kinds.push(...kindNames);
      for (const [kind, name, about, places, site] of figures) {
        const f = { kind, name, names: [], places: places.map(p => Array.isArray(p) ? p : [p, kinds[kind][1]]).filter(p => cs[p[0]]) }, i = figs.length;
        if (!f.places.length) continue;
        figs.push(f);
        phrase(f.names, 'f', i, name, TITLE);
        for (const n of site ? site.split('|') : []) phrase(f.names, 'f', i, n, SITE);
        for (const w of about ? words(about) : []) note(at(w).f, i, ABOUT);
      }
      seen.clear();
    }

    /* The words of the taxonomy that a typed word stands for, each with how sure that is, from 0 to 1: the word itself, a
       longer word that starts with it, a shorter one with another ending (roofing, roof), and, when none of these is
       there, words that differ by a small typing mistake. loose allows a larger one. */
    const seen = new Map();
    function meant(w, loose) {
      const key = w + (loose ? '~' : '');
      let out = seen.get(key);
      if (out) return out;
      out = []; seen.set(key, out);
      const n = w.length;
      if (terms.has(w)) out.push([w, 1]);
      for (const t of terms.keys()) {
        if (t.length > n && n > 1 && t.startsWith(w)) out.push([t, 0.45 + 0.4 * n / t.length]);
      }
      if (out.length || n < 4 || /\d/.test(w)) return out;
      for (const t of terms.keys()) if (t.length > 3 && t.length < n && w.startsWith(t) && /^(ing|ed|er|e?ment|al|ation)$/.test(w.slice(t.length))) out.push([t, 0.6]);
      const most = loose ? (n > 8 ? 3 : n > 4 ? 2 : 1) : n > 7 ? 2 : 1;
      for (const t of terms.keys()) {
        if (t.length < 3 || /\d/.test(t)) continue;
        const d = apart(w, t, most);
        if (d <= most && d < Math.min(n, t.length) / 2) out.push([t, (t[0] === w[0] ? 0.75 : 0.55) - 0.2 * (d - 1), true]);
      }
      return out;
    }
    const rare = t => 1 / (1 + Math.log2(1 + t.c.size + t.f.size) / 5);   // a word that stands in few places says more

    // How well the names of a thing fit the typed words as a whole: the same words in the same order, or how much of the name they fill.
    function fit(names, ws, same) {
      const best = { score: 0, name: null };
      for (const p of names) {
        if (!ws.every(w => p.ws.some(t => same.get(w).has(t)))) continue;
        const full = p.ws.filter(t => ws.some(w => same.get(w).has(t))).length / p.ws.length;
        const inOrder = p.ws.length >= ws.length && ws.every((w, i) => same.get(w).has(p.ws[i]));
        const exact = p.ws.length === ws.length && inOrder && ws.every((w, i) => w === p.ws[i]);
        const score = p.worth * (0.8 * full + (inOrder ? 0.4 : 0) + (full === 1 ? 0.8 : 0) + (exact ? 1 : 0));
        if (score > best.score) { best.score = score; best.name = p; }
      }
      return best;
    }

    // How much of one of a concept's names the typed words fill: of the concepts that share a figure, the closest leads to it.
    const filled = (ci, ws) => Math.max(...cs[ci].names.map(p => p.ws.filter(w => ws.includes(w)).length / p.ws.length));

    /* Every concept and figure that has the words ws. all: only those that have every one of them, the soft ones aside.
       Otherwise a page with some of the words counts too, the more the better, and most of all one whose name they fill. */
    function look(ws, all, loose) {
      ws = [...new Set(ws)];
      const c = new Map(), f = new Map(), same = new Map(), n = ws.length;
      const firm = ws.some(w => !SOFT.has(w)) ? ws.map(w => !SOFT.has(w)) : ws.map(() => true), needed = firm.filter(Boolean).length, main = ws.filter((_, k) => firm[k]);
      ws.forEach((w, k) => {
        const found = meant(w, loose);
        same.set(w, new Set(found.filter(x => x[1] > 0.5).map(x => x[0])));
        for (const [t, sure] of found) {
          const term = terms.get(t), worth = sure * rare(term);
          for (const [map, list] of [[c, term.c], [f, term.f]]) for (const [i, v] of list) {
            let got = map.get(i); if (!got) map.set(i, got = new Array(n).fill(0));
            if (got[k] < v * worth) got[k] = v * worth;
          }
        }
      });
      const rows = [], sum = got => got.reduce((s, v) => s + v, 0), has = got => got.reduce((s, v, k) => s + (v && firm[k] ? 1 : 0), 0);
      const fits = names => { const a = fit(names, ws, same); if (needed === n) return a; const b = fit(names, main, same); b.score *= 0.6; return b.score > a.score ? b : a; };
      for (const [i, got] of c) {
        const m = has(got);
        if (!m || all && m < needed) continue;
        const whole = m === needed ? fits(cs[i].names) : null;
        rows.push({ c: i, f: -1, score: whole ? sum(got) + whole.score : sum(got) * (m / needed) ** 2 + 6 * filled(i, main), also: whole && whole.name && whole.name.also,
          named: cs[i].names.some(p => ws.every(w => p.ws.some(t => same.get(w).has(t)))) });
      }
      for (const [i, own] of f) {
        if (!has(own)) continue;
        const { places, names } = figs[i], whole = has(own) === needed ? fits(names).score : 0;
        let best = null;
        for (const [ci, anchor] of places) {
          const from = c.get(ci), got = from ? own.map((v, k) => Math.max(v, from[k] * 0.5)) : own, m = has(got);
          if (all && m < needed) continue;
          const score = (sum(got) + whole) * (m / needed) ** 2 + 0.3 * filled(ci, ws);
          if (!best || score > best.score) best = { c: ci, f: i, anchor, score, named: false };
        }
        if (best) rows.push(best);
      }
      return rows;
    }

    // The typed words, and the same with two of them written as one (sheet rock) or one as two (handrail height).
    function readings(ws) {
      const out = [ws];
      ws.forEach((w, i) => {
        if (i + 1 < ws.length && terms.has(w + ws[i + 1])) out.push([...ws.slice(0, i), w + ws[i + 1], ...ws.slice(i + 2)]);
        if (w.length > 5 && !terms.has(w)) for (let k = 3; k <= w.length - 3; k++) if (terms.has(w.slice(0, k)) && terms.has(w.slice(k))) out.push([...ws.slice(0, i), w.slice(0, k), w.slice(k), ...ws.slice(i + 1)]);
      });
      return out.slice(0, 5);
    }

    /* rows: the pages that fit, best first, each once: { code, label, path, href, also, kind, name }: also is the other name
       of the concept that fits, kind and name are for a figure on the page. named: the codes of all concepts whose names fit. near: nothing fits, and the rows are only close to it.
       instead: the words read in place of ones with a typing mistake. shared: how many concepts share this plain word. */
    function find(text, most = 9) {
      const ws = words(text).slice(0, 8), out = { rows: [], named: [], near: false, instead: '', shared: 0 };
      if (!ws.length) return out;
      const code = /^(?:aeco ?)?(\d{3,5})$/.exec(plain(text));
      let rows = [], read = ws;
      const best = list => list.reduce((s, r) => Math.max(s, r.score), 0);
      const place = plain(text).replace(STATES, 'state');
      for (const r of [...readings(ws), ...(place !== plain(text) ? [words(place)] : [])]) { const found = look(r, true); if (best(found) > best(rows)) { rows = found; read = r; } }
      if (code) cs.forEach((c, i) => { if (c.code.endsWith(code[1])) rows.push({ c: i, f: -1, score: code[0] === code[1] && code[1].length < 5 ? 14 : 99, named: true }); });
      const several = shared.get(plain(text));
      if (several && several.length > 1) { out.shared = several.length; for (const i of several) rows.push({ c: i, f: -1, score: 60, named: true }); }
      if (!rows.length) {
        rows = look(ws, true, true);
        if (!rows.length) rows = look(ws, false, true);
        const top = best(rows) * 0.45;
        rows = rows.filter(r => r.score >= top); out.near = rows.length > 0; most = Math.min(most, 6);
      } else {
        const fixed = read.map(w => { const m = meant(w); return m.length && !m.some(x => x[1] > 0.6 && !x[2]) ? m.reduce((a, b) => b[1] * rare(terms.get(b[0])) > a[1] * rare(terms.get(a[0])) ? b : a)[0] : w; });
        if (fixed.some((w, i) => w !== read[i])) out.instead = fixed.join(' ');
        if (best(rows) < WEAK && ws.length > 1) rows.push(...look(read, false));   // only words of descriptions fit: a page with a fitting name may be meant
      }
      rows.sort((a, b) => b.score - a.score || a.f - b.f || cs[a.c].label.length - cs[b.c].label.length || a.c - b.c);
      const pages = new Set();
      for (const r of rows) {
        const c = cs[r.c];
        if (r.named && !out.near && r.f < 0 && !out.named.includes(c.code)) out.named.push(c.code);
        if (pages.has(r.c) || out.rows.length >= most) continue;
        pages.add(r.c);
        const row = { code: c.code, label: c.label, path: pathOf(c), href: `c/${c.code}.html`, also: r.also || '' };
        if (r.f >= 0) Object.assign(row, { href: `${row.href}#${r.anchor}`, kind: kinds[figs[r.f].kind][0], name: figs[r.f].name });
        out.rows.push(row);
      }
      return out;
    }
    return { add, find };
  };
})();

/* The field and the list under it. input is the search field, box an empty element that floats under it. Options:
     load()       gives a promise of search.json; asked for when someone first goes to the field
     engine       an engine to use until search.json is here, if the page can make one
     root         what stands before the address of a page: '' in the explorer, '../' on a page
     first        whether the first row is picked at once, so that Enter opens it. If not, Enter sends the form
     open(row)    does what a click on a row does, and says true when it did
     found(out)   hears what find() gave, or null when the field is empty */
function searchList(input, box, options) {
  'use strict';
  const { load, root = '', first = false, open = () => false, found = () => {} } = options;
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const say = el('p', 'flag'), list = el('div');
  say.setAttribute('role', 'status'); list.setAttribute('role', 'listbox'); list.id = input.id + '-list'; list.setAttribute('aria-label', 'Search results');
  box.append(say, list);
  input.setAttribute('aria-controls', list.id); input.setAttribute('aria-autocomplete', 'list');
  let rows = [], active = -1, wanted = null, engine = options.engine || null, whole = false, failed = false;

  const need = () => wanted || (wanted = Promise.resolve(load()).then(d => { engine = searchEngine(d.concepts); engine.add(d.kinds, d.figures); whole = true; failed = false; again(); }, () => { wanted = null; failed = true; again(); }));
  const again = () => { if (input.value.trim() && !box.hidden) run(); };
  const show = on => { box.hidden = !on; input.setAttribute('aria-expanded', String(on)); if (!on) input.removeAttribute('aria-activedescendant'); };
  function run() {
    const text = input.value.trim();
    if (!text) { rows = []; show(false); found(null); return; }
    const out = engine ? engine.find(text, 8) : { rows: [], named: [], near: false, instead: '', shared: 0 };
    rows = out.rows; found(out);
    say.textContent = !engine ? (failed ? 'The search did not load. Press Enter to try in the explorer.' : 'Loading…')
      : out.shared ? `“${text}” fits ${out.shared} concepts. Pick the one you mean.`
      : out.near ? 'Nothing here has all of these words. These come close:'
      : out.instead ? `Showing what fits “${out.instead}”.`
      : rows.length ? '' : whole ? 'Nothing found. Try another word, or a code like aeco-01008.' : failed ? 'No concept fits.' : 'Loading…';
    say.hidden = !say.textContent;
    list.textContent = '';
    rows.forEach((r, i) => {
      const a = el('a'); a.href = root + r.href; a.id = `${list.id}-${i}`; a.setAttribute('role', 'option'); a.tabIndex = -1;
      a.append(el('span', 'lab', r.kind ? r.name : r.label), el('span', 'code', r.code), el('span', 'path', r.kind ? `${r.kind} on the page ${r.label}` : (r.also ? `Also called ${r.also}. ` : '') + (r.path.join(' › ') || 'Branch')));
      a.addEventListener('click', e => { if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return; if (pick(i)) e.preventDefault(); });
      list.append(a);
    });
    paint(first && rows.length ? 0 : -1); show(true);
  }
  function paint(i) {
    active = i;
    [...list.children].forEach((a, k) => a.setAttribute('aria-selected', String(k === active)));
    if (active < 0) input.removeAttribute('aria-activedescendant');
    else { input.setAttribute('aria-activedescendant', list.children[active].id); list.children[active].scrollIntoView({ block: 'nearest' }); }
  }
  function pick(i) { const r = rows[i]; show(false); return open(r); }

  input.addEventListener('focus', () => { need(); if (input.value.trim()) run(); });
  input.addEventListener('input', () => { need(); run(); });
  input.addEventListener('blur', () => show(false));
  box.addEventListener('mousedown', e => e.preventDefault());   // the field keeps the focus, so the list stays until the click is done
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (rows.length) paint(Math.max(0, Math.min(rows.length - 1, active + (e.key === 'ArrowDown' ? 1 : -1)))); }
    else if (e.key === 'Enter' && rows[active] && !box.hidden) { e.preventDefault(); const href = root + rows[active].href; if (!pick(active)) location.href = href; }
    else if (e.key === 'Escape') { input.value = ''; run(); input.blur(); }
  });
  if (document.activeElement === input) { need(); if (input.value.trim()) run(); }
  return { run() { need(); run(); }, close() { show(false); } };
}
if (typeof module !== 'undefined') module.exports = { searchEngine };
