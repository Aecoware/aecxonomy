/* The viewer for a 3D model made of parts, on a concept page. It loads only when someone presses Open in 3D: the page
   first loads three.js from jsDelivr, pinned and with an integrity hash, and then imports this file, which gets the
   same copy. The panel with the part list is already in the page, hidden; this file shows it beside the model and joins the two:
   point at a part or its row to highlight it, tick a row to show or hide the part, pull the parts apart, cut the
   model in half. The look is the house style: paper faces, ink lines, one accent. See docs/adr/0004-model-parts.md. */
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js';

const CREASE = 35; // degrees: an ink line is drawn where faces meet at more than this

/* The meshes in a GLB that scripts/make_models.py wrote: one node for each part, named by the part id. */
function readGlb(buffer) {
  const view = new DataView(buffer);
  if (view.getUint32(0, true) !== 0x46546C67) throw new Error('not a GLB file');
  const jsonLength = view.getUint32(12, true);
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, jsonLength)));
  const bin = 28 + jsonLength;
  const read = i => {
    const a = doc.accessors[i], v = doc.bufferViews[a.bufferView], n = a.count * (a.type === 'VEC3' ? 3 : 1);
    const start = bin + (v.byteOffset || 0) + (a.byteOffset || 0);
    return a.componentType === 5126 ? new Float32Array(buffer.slice(start, start + n * 4))
      : a.componentType === 5125 ? new Uint32Array(buffer.slice(start, start + n * 4)) : new Uint16Array(buffer.slice(start, start + n * 2));
  };
  return doc.nodes.filter(n => n.mesh !== undefined).map(n => ({
    id: n.name,
    pieces: doc.meshes[n.mesh].primitives.map(p => {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(read(p.attributes.POSITION), 3));
      g.setAttribute('normal', new THREE.BufferAttribute(read(p.attributes.NORMAL), 3));
      g.setIndex(new THREE.BufferAttribute(read(p.indices), 1));
      const [r, gr, b, a] = doc.materials[p.material].pbrMetallicRoughness.baseColorFactor;
      return { geometry: g, tone: 0.2126 * r + 0.7152 * gr + 0.0722 * b, alpha: a };
    }),
  }));
}

export async function open(fig) {
  const stage = fig.querySelector('.stage3d'), panel = fig.querySelector('.panel3d'), tools = fig.querySelector('.tools3d'), list = fig.querySelector('.partlist');
  const desc = JSON.parse(fig.querySelector('script.partdata').textContent);
  const nodes = readGlb(await (await fetch(fig.dataset.src)).arrayBuffer());
  const still = [...stage.children];
  const pull = tools.querySelector('.pull'), cutBox = tools.querySelector('.cut'), darkBox = tools.querySelector('.dark');
  const off = new AbortController(), on = (el, type, fn, opts) => el.addEventListener(type, fn, { signal: off.signal, ...opts });

  // The drawing is kept after each frame, so the picture can be copied or saved, and so a test can read it.
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  renderer.localClippingEnabled = true;
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', fig.dataset.alt + ' Drag or use the arrow keys to turn it.');
  const label = document.createElement('div');
  label.className = 'pointed';
  label.hidden = true;
  stage.replaceChildren(canvas, label);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
  const sun = new THREE.DirectionalLight(0xffffff, 1.1), sky = new THREE.HemisphereLight(0xffffff, 0xffffff, 2.2);
  scene.add(sky, sun);

  /* ---- The parts ---- */
  const plane = desc.cut ? new THREE.Plane(new THREE.Vector3(desc.cut[0], desc.cut[1], desc.cut[2]), desc.cut[3]) : null;
  const parts = new Map(), pickable = [];
  for (const node of nodes) {
    const d = desc.parts.find(p => p.id === node.id);
    if (!d) continue;
    const group = new THREE.Group(), faces = [], lines = [], inside = [];
    for (const piece of node.pieces) {
      const front = new THREE.Mesh(piece.geometry, new THREE.MeshLambertMaterial({ transparent: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
      front.userData = { part: node.id, tone: piece.tone, alpha: piece.alpha };
      // What a cut opens: the back of each face, drawn flat in one tone, so a cut solid reads as a filled section.
      // It is set back by as much as the fronts are, or the back of a thin sheet would show through its own front.
      const back = new THREE.Mesh(piece.geometry, new THREE.MeshBasicMaterial({ side: THREE.BackSide, transparent: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
      const edge = new THREE.LineSegments(new THREE.EdgesGeometry(piece.geometry, CREASE), new THREE.LineBasicMaterial({ transparent: true }));
      group.add(back, front, edge);
      faces.push(front); inside.push(back); lines.push(edge); pickable.push(front);
    }
    scene.add(group);
    parts.set(node.id, { group, faces, lines, inside, move: new THREE.Vector3(...d.move), shown: true, row: list.querySelector(`[data-part="${node.id}"]`) });
  }
  const box = new THREE.Box3().setFromObject(scene), centre = box.getCenter(new THREE.Vector3());
  const corners = [];
  for (const p of parts.values()) {
    const b = new THREE.Box3().setFromObject(p.group);
    for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) corners.push([new THREE.Vector3(x, y, z), p.move]);
  }

  /* ---- The camera: it turns about the middle of the model. It starts where the drawing was made from. ---- */
  const view = { turn: THREE.MathUtils.degToRad(38), tilt: THREE.MathUtils.degToRad(24), zoom: 1 };
  let dirty = true, pointed = null, chosen = null;
  const place = () => {
    // The camera steps back just far enough to hold every corner of every part, wherever the parts have been pulled to.
    const f = pull.value / 100, at = new THREE.Vector3(), t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const out = new THREE.Vector3(Math.sin(view.turn) * Math.cos(view.tilt), Math.sin(view.tilt), Math.cos(view.turn) * Math.cos(view.tilt));
    const right = new THREE.Vector3(Math.cos(view.turn), 0, -Math.sin(view.turn)), up = new THREE.Vector3().crossVectors(out, right);
    let dist = 0, reach = 0;
    for (const [corner, move] of corners) {
      at.copy(move).multiplyScalar(f).add(corner).sub(centre);
      dist = Math.max(dist, at.dot(out) + Math.max(Math.abs(at.dot(up)) / t, Math.abs(at.dot(right)) / (t * camera.aspect)));
      reach = Math.max(reach, at.length());
    }
    dist *= 1.12 * view.zoom;
    camera.position.copy(out).multiplyScalar(dist).add(centre);
    camera.near = Math.max(dist - reach * 1.5, dist / 500);
    camera.far = dist + reach * 1.5;
    camera.lookAt(centre);
    camera.updateProjectionMatrix();
    sun.position.copy(camera.position).add(new THREE.Vector3(-reach, reach * 2, 0));
  };

  /* ---- The look: every colour comes from the figure's style sheet, so light and dark are two sets of variables. ---- */
  const paint = () => {
    const css = getComputedStyle(fig), colour = name => new THREE.Color(css.getPropertyValue(name).trim());
    const paper = colour('--m-paper'), shade = colour('--m-shade'), ink = colour('--m-ink'), accent = colour('--m-accent'), section = colour('--m-section');
    const focus = pointed || chosen, cutting = plane && cutBox.checked ? [plane] : [];
    for (const [id, p] of parts) {
      const dim = focus && focus !== id;
      p.group.visible = p.shown;
      p.group.position.copy(p.move).multiplyScalar(pull.value / 100);
      p.faces.forEach((m, i) => {
        const glass = m.userData.alpha < 1;
        m.material.color.copy(focus === id ? accent : shade.clone().lerp(paper, m.userData.tone));
        m.material.opacity = (glass ? 0.3 : 1) * (dim ? 0.1 : 1);
        m.material.depthWrite = !dim && !glass;
        m.material.side = glass ? THREE.DoubleSide : THREE.FrontSide;
        m.material.clippingPlanes = cutting;
        p.inside[i].visible = cutting.length > 0 && !glass;
        p.inside[i].material.color.copy(focus === id ? accent : section);
        p.inside[i].material.opacity = dim ? 0.1 : 1;
        p.inside[i].material.depthWrite = !dim;
        p.inside[i].material.clippingPlanes = cutting;
        p.lines[i].material.color.copy(ink);
        p.lines[i].material.opacity = dim ? 0.12 : 1;
        p.lines[i].material.clippingPlanes = cutting;
      });
      if (p.row) { p.row.classList.toggle('on', focus === id); p.row.classList.toggle('open', chosen === id); p.row.classList.toggle('off', !p.shown); }
      if (p.row && pointed === id && fromStage) p.row.scrollIntoView({ block: 'nearest' });
    }
    const d = focus && desc.parts.find(p => p.id === focus);
    label.hidden = !d;
    label.textContent = d ? d.label : '';
    dirty = true;
  };

  let frame = requestAnimationFrame(function draw() {
    if (dirty) { dirty = false; place(); renderer.render(scene, camera); }
    frame = requestAnimationFrame(draw);
  });
  const size = () => {
    const w = stage.clientWidth || 1, h = stage.clientHeight || 1;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    dirty = true;
  };
  const watch = new ResizeObserver(size);
  watch.observe(stage);

  /* ---- Pointing, turning and zooming ---- */
  const ray = new THREE.Raycaster(), fingers = new Map();
  let moved = 0, spread = 0;
  const partAt = e => {
    const r = canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), camera);
    const cutting = plane && cutBox.checked;
    const hit = ray.intersectObjects(pickable.filter(m => parts.get(m.userData.part).shown), false).find(h => !cutting || plane.distanceToPoint(h.point) >= 0);
    return hit ? hit.object.userData.part : null;
  };
  let fromStage = false;
  const point = (id, stage3d = false) => { if (id !== pointed) { pointed = id; fromStage = stage3d; paint(); } };
  on(canvas, 'pointerdown', e => { fingers.set(e.pointerId, [e.clientX, e.clientY]); moved = 0; spread = 0; canvas.setPointerCapture(e.pointerId); });
  on(canvas, 'pointermove', e => {
    const was = fingers.get(e.pointerId);
    if (!was) { if (e.pointerType === 'mouse') point(partAt(e), true); return; }
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (fingers.size === 2) {
      const [a, b] = [...fingers.values()], now = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (spread) view.zoom = Math.min(3, Math.max(0.25, view.zoom * spread / now));
      spread = now;
    } else {
      moved += Math.abs(e.clientX - was[0]) + Math.abs(e.clientY - was[1]);
      view.turn -= (e.clientX - was[0]) * 0.008;
      view.tilt = Math.min(1.5, Math.max(-1.5, view.tilt + (e.clientY - was[1]) * 0.008));
    }
    dirty = true;
  });
  const lift = e => {
    if (fingers.delete(e.pointerId) && e.type === 'pointerup' && moved < 6 && !fingers.size) { const id = partAt(e); chosen = id === chosen ? null : id; paint(); const row = chosen && parts.get(chosen).row; if (row) row.scrollIntoView({ block: 'nearest' }); }
  };
  on(canvas, 'pointerup', lift);
  on(canvas, 'pointercancel', lift);
  on(canvas, 'pointerleave', () => point(null));
  on(canvas, 'wheel', e => { e.preventDefault(); view.zoom = Math.min(3, Math.max(0.25, view.zoom * Math.exp(e.deltaY * 0.0015))); dirty = true; }, { passive: false });
  on(canvas, 'keydown', e => {
    const step = { ArrowLeft: [-0.15, 0, 1], ArrowRight: [0.15, 0, 1], ArrowUp: [0, 0.1, 1], ArrowDown: [0, -0.1, 1], '+': [0, 0, 0.85], '=': [0, 0, 0.85], '-': [0, 0, 1.18] }[e.key];
    if (!step) return;
    e.preventDefault();
    view.turn += step[0];
    view.tilt = Math.min(1.5, Math.max(-1.5, view.tilt + step[1]));
    view.zoom = Math.min(3, Math.max(0.25, view.zoom * step[2]));
    dirty = true;
  });

  /* ---- The list and the tools ---- */
  for (const [id, p] of parts) {
    if (!p.row) continue;
    const tick = p.row.querySelector('input');
    tick.checked = true;
    on(tick, 'change', () => { p.shown = tick.checked; paint(); });
    on(p.row, 'pointerenter', e => { if (e.pointerType === 'mouse') point(id); });
    on(p.row, 'pointerleave', () => point(null));
    on(p.row, 'focusin', () => point(id));
    on(p.row, 'focusout', () => point(null));
    on(p.row, 'click', e => { if (!e.target.closest('a, input')) { chosen = id === chosen ? null : id; paint(); } });
  }
  on(pull, 'input', paint);
  on(cutBox, 'change', paint);
  on(darkBox, 'change', () => { fig.classList.toggle('dark', darkBox.checked); paint(); });
  cutBox.closest('label').hidden = !plane;
  panel.hidden = false;
  fig.classList.add('open');
  size();
  paint();

  return {
    close() {
      off.abort();
      cancelAnimationFrame(frame);
      watch.disconnect();
      scene.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
      renderer.dispose();
      renderer.forceContextLoss();
      for (const p of parts.values()) if (p.row) p.row.classList.remove('on', 'open', 'off');
      pull.value = 0; cutBox.checked = false; darkBox.checked = false;
      fig.classList.remove('open', 'dark');
      panel.hidden = true;
      stage.replaceChildren(...still);
    },
  };
}
