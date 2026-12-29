// El soroban de la portada: se tocan las cuentas (o se usan las flechas) para formar el número pedido. No guarda ni envía nada.
(() => {
  const RETOS = [3, 7, 12, 56, 140, 908, 2026], COL = ['#e5344a', '#f57c00', '#f2a63b', '#76bc21', '#20998a', '#1f93c0', '#6d47a8', '#f0569f', '#3aa9f0'];
  const LUGAR = ['Unidades', 'Decenas', 'Centenas', 'Unidades de mil', 'Decenas de mil', 'Centenas de mil', 'Unidades de millón', 'Decenas de millón', 'Centenas de millón'];
  const box = document.querySelector('.soroban'), pide = document.querySelector('.pide b'), dice = document.querySelector('.dice'), [ver, sigue] = document.querySelectorAll('.reto button');
  const NS = 'http://www.w3.org/2000/svg', W = 116, H = 34, ALTO = 366, BARRA = 116, small = matchMedia('(max-width: 620px)');
  let rods = [], reto = 0, done = false;
  const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent?.append(e); return e; };
  const value = () => rods.reduce((s, r) => s * 10 + r.n, 0);
  const place = (r) => {
    const up = r.n >= 5, low = r.n % 5;
    r.beads[0].style.transform = `translateY(${up ? BARRA - 10 - H : 8}px)`;
    for (let i = 0; i < 4; i++) r.beads[i + 1].style.transform = `translateY(${i < low ? BARRA + 10 + i * (H + 1) : ALTO - 42 - (4 - i) * (H + 1)}px)`;
    r.text.textContent = r.n; r.text.classList.toggle('cero', !r.n); r.g.setAttribute('aria-valuenow', r.n);
  };
  function set(r, n) { r.n = n; place(r); check(); }
  function check() {
    const v = value(), goal = RETOS[reto];
    done = v === goal;
    dice.classList.toggle('bien', done); sigue.hidden = !done; ver.hidden = done;
    if (done) dice.textContent = reto === RETOS.length - 1 ? '¡Bien! Terminaste los siete números.' : `¡Bien! ${explica(goal)}`;
    else dice.textContent = v ? `Tienes ${v.toLocaleString('es-CO')}.` : 'Cada cuenta de abajo vale 1 y la de arriba vale 5. Acércalas a la barra.';
  }
  const explica = (n) => { const d = n % 10; return n < 10 ? (d > 5 ? `El ${d} es 5 y ${d - 5}.` : `Son ${d} cuentas de abajo.`) : 'Cada varilla es una cifra.'; };
  function draw() {
    const cols = small.matches ? 4 : 9, keep = rods.length ? value() : 0;
    box.replaceChildren(); rods = [];
    const svg = el('svg', { viewBox: `0 0 ${cols * W + 24} ${ALTO}`, role: 'group', 'aria-label': 'Soroban' }, box);
    const defs = el('defs', {}, svg), g = el('linearGradient', { id: 'luz', x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    for (const [o, c, a] of [[0, '#fff', .5], [.42, '#fff', .08], [.55, '#000', 0], [1, '#000', .3]]) el('stop', { offset: o, 'stop-color': c, 'stop-opacity': a }, g);
    for (let c = 0; c < cols; c++) el('rect', { class: 'varilla', x: 12 + c * W + W / 2 - 3.5, y: 0, width: 7, height: ALTO - 36 }, svg);
    el('rect', { class: 'barra', x: 0, y: BARRA - 7, width: cols * W + 24, height: 14 }, svg);
    for (let c = 0; c < cols; c++) {
      const x = 12 + c * W, pos = cols - 1 - c, color = COL[(c + 9 - cols) % 9];
      if (pos % 3 === 0) el('circle', { class: 'punto', cx: x + W / 2, cy: BARRA, r: 4 }, svg);
      const rod = { n: Math.floor(keep / 10 ** pos) % 10, beads: [] };
      rod.g = el('g', { class: 'rod', tabindex: 0, role: 'spinbutton', 'aria-label': LUGAR[pos], 'aria-valuemin': 0, 'aria-valuemax': 9 }, svg);
      el('rect', { class: 'foco', x: x + 3, y: 3, width: W - 6, height: ALTO - 6, rx: 8 }, rod.g);
      for (let i = 0; i < 5; i++) {
        const b = el('g', { class: 'cuenta' }, rod.g), a = x + 7, z = x + W - 7, m = x + W / 2;
        const d = `M${a + 3} ${H / 2 - 2}L${m - 12} 1.500Q${m} -1 ${m + 12} 1.500L${z - 3} ${H / 2 - 2}Q${z} ${H / 2} ${z - 3} ${H / 2 + 2}L${m + 12} ${H - 1.5}Q${m} ${H + 1} ${m - 12} ${H - 1.5}L${a + 3} ${H / 2 + 2}Q${a} ${H / 2} ${a + 3} ${H / 2 - 2}Z`;
        el('path', { d, fill: i ? color : '#ffc21a' }, b); el('path', { d, fill: 'url(#luz)' }, b);
        b.addEventListener('click', () => { const up = rod.n >= 5 ? 5 : 0, low = rod.n % 5; set(rod, i ? up + (i <= low ? i - 1 : i) : up ? low : low + 5); });
        rod.beads.push(b);
      }
      rod.text = el('text', { x: x + W / 2, y: ALTO - 8 }, svg);
      rod.g.addEventListener('keydown', (e) => { const s = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key]; if (s) { e.preventDefault(); set(rod, Math.max(0, Math.min(9, rod.n + s))); } else if (/^\d$/.test(e.key)) set(rod, +e.key); });
      rods.push(rod); place(rod);
    }
  }
  const put = (n) => { rods.forEach((r, i) => { r.n = Math.floor(n / 10 ** (rods.length - 1 - i)) % 10; place(r); }); check(); };
  const ask = () => { pide.textContent = RETOS[reto].toLocaleString('es-CO', { useGrouping: RETOS[reto] > 9999 }); sigue.textContent = reto === RETOS.length - 1 ? 'Empezar otra vez' : 'Otro número'; put(0); };
  ver.addEventListener('click', () => put(RETOS[reto]));
  sigue.addEventListener('click', () => { reto = (reto + 1) % RETOS.length; ask(); });
  small.addEventListener('change', draw);
  draw(); ask();
})();
