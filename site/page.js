/* The small script of every concept page: the copy buttons, the tabs over the files, the groups with a Show all button,
   the search field and the button that opens a 3D model. Without scripts the page shows every concept of a group and
   every file, one under the other. */
(() => {
  'use strict';
  const copied = (b, value) => navigator.clipboard.writeText(value).then(() => {
    const t = b.dataset.words || (b.dataset.words = b.textContent);
    b.textContent = 'Copied';
    setTimeout(() => { b.textContent = t; }, 1400);
  }, () => { b.textContent = value; });
  document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', () => copied(b, b.dataset.copy)));

  document.querySelectorAll('.datasec').forEach(box => {
    const tabs = [...box.querySelectorAll('[role=tab]')], views = [...box.querySelectorAll('.view')];
    const show = tab => {
      tabs.forEach(t => { const on = t === tab; t.setAttribute('aria-selected', String(on)); t.tabIndex = on ? 0 : -1; });
      views.forEach(v => v.classList.toggle('on', v.dataset.k === tab.dataset.k));
      tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    };
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => show(t));
      t.addEventListener('keydown', e => {
        const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
        if (to === undefined) return;
        const next = tabs[(to + tabs.length) % tabs.length];
        e.preventDefault(); show(next); next.focus();
      });
    });
    box.querySelector('[data-copy-pre]').addEventListener('click', e => copied(e.currentTarget, box.querySelector('.view.on pre').textContent));
  });

  document.querySelectorAll('.showall').forEach(b => b.addEventListener('click', () => {
    const list = b.previousElementSibling.querySelector('.long') || b.previousElementSibling, next = list.children[12];
    list.classList.remove('long');
    b.remove();
    next.querySelector('a').focus();
  }));

  /* The search field finds the same as the explorer's. Its script and what it reads load when someone first goes to it.
     Without them the field sends its words to the explorer. */
  const form = document.querySelector('form.search[data-search]');
  if (form) {
    const field = form.querySelector('input');
    let asked = false;
    const load = () => {
      if (asked) return;
      asked = true;
      const s = document.createElement('script'); s.src = form.dataset.search;
      s.onerror = () => { asked = false; s.remove(); };
      s.onload = () => {
        const box = document.createElement('div'); box.className = 'results'; box.hidden = true; form.append(box);
        searchList(field, box, { root: '../', load: () => fetch(form.dataset.index).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }) });
      };
      document.head.append(s);
    };
    field.addEventListener('focus', load);
    if (document.activeElement === field) load();
  }

  /* The 3D viewer. three.js loads from jsDelivr, pinned and with an integrity hash, only when someone presses Open in 3D.
     model-parts.js then draws the model. */
  const THREE_URL = 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js';
  const THREE_HASH = 'sha384-IDC7sAMAIMB/TZ6dgKKPPAKZ2bXXXP8+FBMBC8cU319eBhKITx+PaalhfDkDNH28';
  let three;
  /* The script tag checks three.js against the hash. model-parts.js then imports the same address and gets that copy. */
  const loadThree = () => three || (three = new Promise((ok, fail) => {
    const s = document.createElement('script');
    s.type = 'module'; s.src = THREE_URL; s.integrity = THREE_HASH; s.crossOrigin = 'anonymous';
    s.addEventListener('load', ok);
    s.addEventListener('error', () => { three = null; s.remove(); fail(); });
    document.head.appendChild(s);
  }));
  const fig = document.getElementById('model');
  if (fig) {
    const b = fig.querySelector('.open3d'), back = fig.querySelector('.close3d');
    let viewer = null;
    b.addEventListener('click', () => {
      b.disabled = true; b.textContent = 'Loading the viewer…';
      loadThree().then(() => import(fig.dataset.viewer)).then(m => m.open(fig)).then(v => { viewer = v; }, () => { b.disabled = false; b.textContent = 'The viewer did not load. Try again'; });
    });
    back.addEventListener('click', () => { if (viewer) viewer.close(); viewer = null; b.disabled = false; b.textContent = 'Open in 3D'; });
  }
})();
