// Partikel-Kugel. Reagiert auf den Zustand (body-Klasse) und auf window.jarvisPulse (Sprechen).
const canvas = document.getElementById('orb');
window.jarvisPulse = 0;

const STATE = {
  idle:      { speed: 0.15, spread: 1.00, glow: 0.55 },
  listening: { speed: 0.30, spread: 1.06, glow: 0.95 },
  thinking:  { speed: 0.90, spread: 0.94, glow: 0.80 },
  working:   { speed: 1.30, spread: 0.97, glow: 0.85 },
  speaking:  { speed: 0.35, spread: 1.04, glow: 1.00 },
};
const current = () => STATE[document.body.dataset.state || 'idle'] || STATE.idle;

// Mausposition (-1..1), für Cursor-Reaktion der Kugel
window.jarvisMouse = { x: 0, y: 0 };
let glowEl = null;
addEventListener('pointermove', e => {
  window.jarvisMouse.x = (e.clientX / innerWidth) * 2 - 1;
  window.jarvisMouse.y = (e.clientY / innerHeight) * 2 - 1;
  glowEl = glowEl || document.getElementById('cursorGlow');
  if (glowEl) { glowEl.style.left = e.clientX + 'px'; glowEl.style.top = e.clientY + 'px'; glowEl.style.opacity = '1'; }
}, { passive: true });
addEventListener('pointerdown', () => { const g = document.getElementById('cursorGlow'); if (g) g.classList.add('tap'); });
addEventListener('pointerup', () => { const g = document.getElementById('cursorGlow'); if (g) g.classList.remove('tap'); });

try {
  const THREE = await import('https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.z = 6.2;

  const N = 6000;
  const base = new Float32Array(N * 3);
  const pos = new Float32Array(N * 3);
  const seed = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    // Kugel mit dichterem Kern
    const u = Math.random(), v = Math.random();
    const th = 2 * Math.PI * u, ph = Math.acos(2 * v - 1);
    const r = 1.6 * Math.cbrt(Math.random()) * (0.7 + 0.3 * Math.random());
    base[i * 3] = r * Math.sin(ph) * Math.cos(th);
    base[i * 3 + 1] = r * Math.sin(ph) * Math.sin(th);
    base[i * 3 + 2] = r * Math.cos(ph);
    seed[i] = Math.random() * 100;
  }
  pos.set(base);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));

  const sprite = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 64;
    const g = c.getContext('2d');
    const grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, 'rgba(255,255,255,1)');
    grad.addColorStop(0.3, 'rgba(255,255,255,.85)');
    grad.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grad; g.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  })();
  const mat = new THREE.PointsMaterial({
    size: 0.045, map: sprite, color: 0xb57bff, transparent: true,
    depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.8,
  });
  const points = new THREE.Points(geo, mat);
  scene.add(points);

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  addEventListener('resize', resize);
  resize();

  let spread = 1, glow = 0.6, t = 0, last = performance.now();
  const warm = new THREE.Color(0xff6bd6), cool = new THREE.Color(0xb57bff);
  function readAccents(){
    try{
      const cs = getComputedStyle(document.documentElement);
      const a = cs.getPropertyValue('--accent').trim(), b = cs.getPropertyValue('--accent2').trim();
      if(a) cool.set(a); if(b) warm.set(b);
    }catch(e){}
  }
  readAccents();
  addEventListener('jarvis-accent', readAccents);
  setInterval(readAccents, 1500);  // Farbwechsel aus den Einstellungen übernehmen
  function frame(now) {
    const dt = Math.min((now - last) / 1000, 0.05); last = now; t += dt;
    const s = current();
    window.jarvisPulse *= 0.9;
    const pulse = window.jarvisPulse;
    spread += (s.spread + pulse * 0.12 - spread) * 0.08;
    glow += (s.glow - glow) * 0.05;
    // Kugel neigt sich sanft zum Mauszeiger
    const mx = window.jarvisMouse.x, my = window.jarvisMouse.y;
    points.rotation.y += dt * s.speed;
    points.rotation.y += (mx * 0.6 - (points.__ty || 0)) * 0.04; points.__ty = mx * 0.6;
    points.rotation.x += (my * 0.5 + Math.sin(t * 0.2) * 0.25 - points.rotation.x) * 0.06;
    camera.position.x += (mx * 0.5 - camera.position.x) * 0.05;
    camera.position.y += (-my * 0.4 - camera.position.y) * 0.05;
    camera.lookAt(0, 0, 0);
    for (let i = 0; i < N; i++) {
      const k = spread * (1 + 0.03 * Math.sin(t * 2 + seed[i]));
      pos[i * 3] = base[i * 3] * k;
      pos[i * 3 + 1] = base[i * 3 + 1] * k;
      pos[i * 3 + 2] = base[i * 3 + 2] * k;
    }
    geo.attributes.position.needsUpdate = true;
    mat.opacity = 0.45 + glow * 0.45;
    mat.color.lerp(document.body.dataset.state === 'working' ? warm : cool, 0.05);
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
} catch (e) {
  // Ohne Internet/WebGL: einfache 2D-Variante
  console.warn('Three.js nicht verfügbar, nutze 2D-Orb', e);
  const g = canvas.getContext('2d');
  const pts = Array.from({ length: 900 }, () => ({ a: Math.random() * 6.28, r: Math.sqrt(Math.random()), s: Math.random() }));
  let t = 0;
  const acc = () => (getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#b57bff');
  (function draw() {
    const w = canvas.width = canvas.clientWidth, h = canvas.height = canvas.clientHeight;
    const R = Math.min(w, h) * 0.22, st = current();
    window.jarvisPulse *= 0.9;
    t += 0.016 * st.speed * 3;
    g.clearRect(0, 0, w, h);
    g.globalAlpha = 0.4 + st.glow * 0.5;
    g.fillStyle = acc();
    for (const p of pts) {
      const rr = R * p.r * (st.spread + window.jarvisPulse * 0.1);
      const x = w / 2 + Math.cos(p.a + t * (0.5 + p.s)) * rr;
      const y = h / 2 + Math.sin(p.a + t * (0.5 + p.s)) * rr * 0.9;
      g.fillRect(x, y, 1.6, 1.6);
    }
    requestAnimationFrame(draw);
  })();
}
