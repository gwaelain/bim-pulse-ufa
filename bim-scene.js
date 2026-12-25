/* Сцена «чертёж → дом → инженерия → коллизии». Canvas 2D и своя проекция, без библиотек.
   Весь кадр вычисляется из времени T, поэтому главы и перемотка работают без состояния.
   Разметка: <div data-bim-scene="full|mini"> с <canvas>; подписи ищутся по data-атрибутам. */
(function () {
  'use strict';

  // Границы глав в секундах. Числа пересечений из статьи navisworks-proverka-kolliziy.
  var CH = [0, 3.4, 7.2, 10.8, 15.4, 20], END = 24;
  var TOTAL = 4812, GROUPED = 340, WORK = 57;
  var FLOORS = 8, FH = 1.75;
  var SHAPE = [[0, 0], [18, 0], [18, 7], [8, 7], [8, 13], [0, 13]];
  var CX = 8, CY = 5.6;
  var WALLS = [
    [0, 3, 18, 3], [0, 4.6, 18, 4.6], [3, 4.6, 3, 13], [4.8, 7, 4.8, 13], [0, 7, 3, 7], [0, 10, 3, 10],
    [4.8, 10, 8, 10], [4.8, 7, 8, 7], [4, 0, 4, 3], [8, 0, 8, 3], [11, 0, 11, 3], [14.5, 0, 14.5, 3],
    [6, 4.6, 6, 7], [10.5, 4.6, 10.5, 7], [14, 4.6, 14, 7]
  ];
  var GRID_X = [0, 4, 8, 11, 14.5, 18], GRID_Y = [0, 4.6, 7, 13];
  // Инженерия этажа: цвет, толщина, высота под плитой, ломаная.
  var MEP = [
    { c: '118,183,255', w: 0.42, z: 1.36, p: [[1.4, 3.5], [16.8, 3.5]] },
    { c: '118,183,255', w: 0.42, z: 1.36, p: [[3.6, 3.5], [3.6, 12]] },
    { c: '118,183,255', w: 0.22, z: 1.36, p: [[6, 3.5], [6, 0.9]] },
    { c: '118,183,255', w: 0.22, z: 1.36, p: [[9.6, 3.5], [9.6, 0.9]] },
    { c: '118,183,255', w: 0.22, z: 1.36, p: [[13, 3.5], [13, 6.2]] },
    { c: '118,183,255', w: 0.22, z: 1.36, p: [[16.2, 3.5], [16.2, 0.9]] },
    { c: '118,183,255', w: 0.22, z: 1.36, p: [[3.6, 8.6], [7.2, 8.6]] },
    { c: '96,226,178', w: 0.12, z: 1.16, p: [[1, 4.1], [17.2, 4.1]] },
    { c: '96,226,178', w: 0.12, z: 1.16, p: [[4.3, 4.1], [4.3, 12.4], [7, 12.4]] },
    { c: '96,226,178', w: 0.12, z: 1.16, p: [[8.8, 4.1], [8.8, 1.2], [12.4, 1.2]] },
    { c: '96,226,178', w: 0.12, z: 1.16, p: [[1.6, 4.1], [1.6, 11.6]] },
    { c: '255,200,112', w: 0.17, z: 1.5, p: [[0.8, 3.8], [17.4, 3.8], [17.4, 6.2]] },
    { c: '255,200,112', w: 0.17, z: 1.5, p: [[4, 3.8], [4, 11], [1, 11]] },
    { c: '255,200,112', w: 0.17, z: 1.5, p: [[11.6, 3.8], [11.6, 0.8]] }
  ];
  var RISERS = [
    { c: '118,183,255', w: 0.42, x: 3.6, y: 3.5 }, { c: '96,226,178', w: 0.14, x: 4.3, y: 4.1 },
    { c: '255,200,112', w: 0.18, x: 11.6, y: 3.8 }, { c: '118,183,255', w: 0.34, x: 13, y: 3.5 }
  ];
  var TEXT = [
    ['Чертёж', 'Линии на листе. О том, что они обозначают, знает только проектировщик.'],
    ['Модель', 'Из плана вырастают этажи, стены и колонны.'],
    ['Инженерия', 'Вентиляция, трубы и лотки делят место под одним потолком.'],
    ['Первый прогон', 'Столько пересечений нашёл Navisworks в жилом доме на восемь этажей.'],
    ['Чистка', 'Наборы поиска, допуски и правила убрали шум. Повторы собрались в группы.'],
    ['В работу', 'Столько пунктов дошло до обсуждения. Остальное в списке, но времени встречи не ест.']
  ];

  function clamp(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
  function span(t, a, b) { return clamp((t - a) / (b - a)); }
  function ease(v) { return v < 0.5 ? 4 * v * v * v : 1 - Math.pow(-2 * v + 2, 3) / 2; }
  function out(v) { return 1 - Math.pow(1 - v, 3); }
  function rng(s) {   // один и тот же дом при каждом открытии
    return function () {
      s = (s + 0x6D2B79F5) | 0;
      var t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function fmt(n) { return String(n).replace(/(\d)(?=(\d{3})+$)/g, '$1\u202f'); }

  function sparks() {
    var r = rng(57340), a = [], segs = [], sum = 0;
    MEP.forEach(function (m) {
      for (var i = 1; i < m.p.length; i++) {
        var p = m.p[i - 1], q = m.p[i], len = Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]);
        segs.push([p, q, m.z, sum += len]);
      }
    });
    for (var i = 0; i < TOTAL; i++) {
      var f = (r() * FLOORS) | 0, o;
      if (r() < 0.16) {
        var s = RISERS[(r() * RISERS.length) | 0];
        o = [s.x + (r() - 0.5) * 0.4, s.y + (r() - 0.5) * 0.4, (f + r()) * FH];
      } else {
        var k = r() * sum, g = segs.find(function (x) { return x[3] >= k; }), u = r();
        o = [g[0][0] + (g[1][0] - g[0][0]) * u + (r() - 0.5) * 0.4,
             g[0][1] + (g[1][1] - g[0][1]) * u + (r() - 0.5) * 0.4, f * FH + g[2] + (r() - 0.5) * 0.3];
      }
      // on: когда вспыхнула, off: когда погасла. Первые 57 остаются, до 340 живут до последней главы.
      a.push({ x: o[0], y: o[1], z: o[2],
        on: CH[3] + 0.2 + r() * 2.6,
        off: i < WORK ? Infinity : i < GROUPED ? CH[5] + 0.2 + r() * 1.8 : CH[4] + 0.2 + r() * 2.8,
        keep: i < WORK, ph: r() * 6.28 });
    }
    return a;
  }

  function mount(root) {
    var cv = root.querySelector('canvas'), ctx = cv && cv.getContext && cv.getContext('2d');
    if (!ctx) return;
    var mini = root.getAttribute('data-bim-scene') === 'mini';
    function el(n) { return root.querySelector('[data-scene-' + n + ']'); }
    var numEl = el('num'), unitEl = el('unit'), nameEl = el('name'), noteEl = el('note'),
        navEl = el('nav'), playEl = el('play');
    var still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var pts = sparks(), W = 0, H = 0, T = still ? END : 0, spin = 0, drag = null;
    var playing = !still, visible = true, raf = 0, prev = 0, chapter = -1, lastNum = '', done = false;
    var onT = pts.map(function (o) { return o.on; }), cam = {};

    function size() {
      var b = cv.getBoundingClientRect(), d = Math.min(window.devicePixelRatio || 1, 2);
      if (!b.width) return;
      W = b.width; H = b.height;
      cv.width = Math.round(W * d); cv.height = Math.round(H * d);
      ctx.setTransform(d, 0, 0, d, 0, 0);
      draw();
    }
    function P(x, y, z) {
      x -= CX; y -= CY;
      var X = x * cam.ca - y * cam.sa, Y = x * cam.sa + y * cam.ca;
      var k = 62 / (62 - (Y * cam.cp + z * cam.sp));
      return [cam.x + X * cam.s * k, cam.y + (Y * cam.sp - z * cam.cp) * cam.s * k, k];
    }
    function line(a, b, part) {
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part);
    }
    function poly(z) {
      ctx.beginPath();
      SHAPE.forEach(function (v, i) { var q = P(v[0], v[1], z); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); });
      ctx.closePath();
    }
    function run(pathPts, part, w, c, a) {   // короб или труба: тёмный кант, цвет и блик
      var n = pathPts.length - 1, L = part * n, i, q, head = null;
      ctx.beginPath(); ctx.moveTo(pathPts[0][0], pathPts[0][1]);
      for (i = 1; i <= n; i++) {
        if (L <= i - 1) break;
        var u = Math.min(1, L - i + 1), p = pathPts[i - 1]; q = pathPts[i];
        head = [p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u];
        ctx.lineTo(head[0], head[1]);
      }
      if (!head) return;
      ctx.lineWidth = Math.max(1, w); ctx.strokeStyle = 'rgba(' + c + ',' + a + ')'; ctx.stroke();
      if (w > 3) { ctx.lineWidth = Math.max(0.7, w * 0.22); ctx.strokeStyle = 'rgba(255,255,255,' + a * 0.4 + ')'; ctx.stroke(); }
      if (part < 1) {
        ctx.fillStyle = 'rgba(255,255,255,0.95)';
        ctx.beginPath(); ctx.arc(head[0], head[1], Math.max(1.4, w * 0.34), 0, 6.29); ctx.fill();
      }
    }

    function draw() {
      if (!W) return;
      var tilt = ease(span(T, CH[1] - 0.3, CH[1] + 2.6)), i, f, a, b;
      var pitch = 1.5707 - tilt * 1.13, yaw = tilt * -0.62 + spin + (T > CH[1] ? Math.sin((T - CH[1]) * 0.11) * 0.3 * tilt : 0);
      var wide = !mini && W > 900;
      cam.ca = Math.cos(yaw); cam.sa = Math.sin(yaw); cam.cp = Math.cos(pitch); cam.sp = Math.sin(pitch);
      cam.s = Math.min((wide ? W * 0.56 : W * 0.9) / 21, H * (mini ? 0.72 : 0.74) / 20.5);
      cam.x = wide ? W * 0.69 : W / 2;
      cam.y = H * 0.5 + tilt * cam.s * FLOORS * FH * 0.42 + (mini ? H * 0.045 : -H * 0.035);

      ctx.clearRect(0, 0, W, H);
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';

      // Земля: сетка осей чертежа, в объёме остаётся бледным следом
      var ax = out(span(T, 0, 1.3)), axA = 0.42 * (1 - tilt * 0.72);
      ctx.strokeStyle = 'rgba(118,183,255,' + axA * 0.75 + ')'; ctx.lineWidth = 1; ctx.setLineDash([9, 4, 2, 4]);
      ctx.beginPath();
      GRID_X.forEach(function (x) { line(P(x, -2.2, 0), P(x, 14.4, 0), ax); });
      GRID_Y.forEach(function (y) { line(P(-2.2, y, 0), P(19.4, y, 0), ax); });
      ctx.stroke(); ctx.setLineDash([]);
      if (tilt < 1) {
        ctx.globalAlpha = ax * (1 - tilt); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.font = '600 ' + Math.max(9, cam.s * 0.62) + 'px Inter, Arial, sans-serif';
        ctx.strokeStyle = 'rgba(118,183,255,0.6)'; ctx.fillStyle = 'rgba(200,226,255,0.9)';
        var mark = function (x, y, s) {
          var q = P(x, y, 0); ctx.beginPath(); ctx.arc(q[0], q[1], cam.s * 0.62, 0, 6.29); ctx.stroke(); ctx.fillText(s, q[0], q[1] + 0.5);
        };
        GRID_X.forEach(function (x, n) { mark(x, -2.9, n + 1); });
        GRID_Y.forEach(function (y, n) { mark(-2.9, y, 'АБВГ'[n]); });
        ctx.globalAlpha = 1;
      }

      // Этажи снизу вверх. Когда вспыхивают пересечения, стены уходят на второй план.
      var dim = 1 - 0.45 * span(T, CH[3] - 0.4, CH[3] + 1);
      var wallsDrawn = span(T, 0.7, 3);
      for (f = 0; f <= FLOORS; f++) {
        var up = f ? out(span(T, CH[1] + 0.35 * (f - 1) * 0.8, CH[1] + 0.35 * (f - 1) * 0.8 + 1)) : 1;
        if (up <= 0) break;
        var z = (f - 1 + up) * FH; if (!f) z = 0;
        if (f) {                             // колонны и стойки фасада
          ctx.beginPath();
          for (i = 0; i < SHAPE.length; i++) {
            a = SHAPE[i]; b = SHAPE[(i + 1) % SHAPE.length];
            var n = Math.round((Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1])) / 1.25);
            for (var j = 0; j < n; j++) {
              var x = a[0] + (b[0] - a[0]) * j / n, y = a[1] + (b[1] - a[1]) * j / n;
              line(P(x, y, (f - 1) * FH), P(x, y, z), 1);
            }
          }
          ctx.lineWidth = 0.8; ctx.strokeStyle = 'rgba(170,208,255,' + 0.2 * up * dim + ')'; ctx.stroke();
        }
        poly(z);
        if (f) { ctx.fillStyle = 'rgba(78,132,205,' + 0.075 * up * dim + ')'; ctx.fill(); }
        ctx.lineWidth = f === FLOORS || !f ? 1.7 : 1.1;
        ctx.strokeStyle = 'rgba(205,228,255,' + (f ? 0.62 * up : 0.95 * span(T, 0.4, 1.4)) * dim + ')'; ctx.stroke();
        if (f < FLOORS) {
          ctx.beginPath();
          WALLS.forEach(function (w, n) {
            var pr = f ? up : out(span(wallsDrawn * 1.5, n / WALLS.length, n / WALLS.length + 0.5));
            if (pr > 0) line(P(w[0], w[1], z), P(w[2], w[3], z), pr);
          });
          ctx.lineWidth = f ? 0.8 : 1.3;
          ctx.strokeStyle = 'rgba(190,220,255,' + (f ? 0.17 : 0.8 - 0.55 * tilt) * dim + ')'; ctx.stroke();
        }
        if (f < FLOORS && T > CH[2]) {       // инженерия этажа бежит от шахт
          var fz = f * FH, md = 1 - 0.62 * span(T, CH[3] - 0.3, CH[3] + 1);
          MEP.forEach(function (m, n) {
            var st = CH[2] + 0.25 + f * 0.13 + n * 0.07, pr = ease(span(T, st, st + 1.3));
            if (pr > 0) run(m.p.map(function (v) { return P(v[0], v[1], fz + m.z); }), pr, m.w * cam.s, m.c, 0.72 * md);
          });
          if (f === 0) RISERS.forEach(function (s) {
            run([P(s.x, s.y, 0.2), P(s.x, s.y, FLOORS * FH)], ease(span(T, CH[2], CH[2] + 1.5)), s.w * cam.s, s.c, 0.62 * md);
          });
        }
      }

      // Пересечения
      if (T > CH[3]) {
        var fin = span(T, CH[5] + 1.6, CH[5] + 2.6), dot = Math.max(1.4, cam.s * 0.085);
        for (i = 0; i < pts.length; i++) {
          var o = pts[i];
          if (T < o.on || T > o.off + 0.5) continue;
          var born = span(T, o.on, o.on + 0.45), die = T > o.off ? 1 - (T - o.off) / 0.5 : 1;
          var q = P(o.x, o.y, o.z), r = dot * (1 + (1 - born) * 2.6) * (o.keep ? 1 + fin * 1.1 : 1);
          ctx.fillStyle = 'rgba(255,' + (born < 1 ? 206 : 92) + ',' + (born < 1 ? 160 : 62) + ',' + (o.keep ? 1 : 0.82) * die + ')';
          ctx.fillRect(q[0] - r / 2, q[1] - r / 2, r, r);
          if (o.keep && fin > 0) {
            var pu = still ? 0.5 : (T * 0.55 + o.ph) % 1;
            ctx.strokeStyle = 'rgba(255,122,96,' + fin * (1 - pu) * 0.8 + ')'; ctx.lineWidth = 1.2;
            ctx.beginPath(); ctx.arc(q[0], q[1], dot * (2 + pu * 5), 0, 6.29); ctx.stroke();
            ctx.fillStyle = 'rgba(255,110,80,' + fin * 0.2 + ')';
            ctx.beginPath(); ctx.arc(q[0], q[1], dot * 3, 0, 6.29); ctx.fill();
          }
        }
      }
      hud();
    }

    function count() {
      var n = 0, i;
      if (T < CH[3]) return '';
      for (i = 0; i < pts.length; i++) if (T >= onT[i] && T < pts[i].off) n++;
      return fmt(n);
    }
    function hud() {
      var c = 0, n = count();
      while (c < 5 && T >= CH[c + 1]) c++;
      // До первого прогона считать нечего: на месте числа стоит название главы.
      if (!n) n = TEXT[c][0];
      if (numEl && n !== lastNum) { numEl.textContent = lastNum = n; numEl.classList.toggle('is-word', c < 3); }
      if (navEl) navEl.style.setProperty('--p', clamp(T / END));
      if (c === chapter) return;
      chapter = c;
      if (nameEl) nameEl.textContent = mini || c > 2 ? TEXT[c][0] : '';
      if (noteEl) noteEl.textContent = TEXT[c][1];
      if (unitEl) unitEl.textContent = ['', '', '', 'пересечений', 'пунктов в списке', 'пунктов к обсуждению'][c];
      if (navEl) [].forEach.call(navEl.children, function (b, k) {
        if (k === c) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
      });
    }
    function goal(n) { try { if (!mini && window.ymGoal) window.ymGoal(n); } catch (e) { /* блокировщик */ } }
    function label() { if (playEl) playEl.textContent = playing ? (T >= END ? 'Сначала' : 'Пауза') : (T >= END ? 'Сначала' : 'Продолжить'); }

    function tick(now) {
      raf = 0;
      var dt = Math.min(now - prev, 60) / 1000; prev = now;
      if (playing) {
        T += dt;
        if (T >= END && !done) { done = true; label(); goal('scene_finish'); }
        if (mini && T > END + 7) T = 0;
      }
      draw(); wake();
    }
    // Крутим кадры, только когда сцену видно и она играет: батарею телефона не жжём.
    function wake() { if (!raf && visible && playing && !document.hidden) raf = requestAnimationFrame(tick); }
    function kick() { prev = performance.now(); wake(); }
    function seek(t) { T = t; done = false; if (still) T = Math.min(END, t + 3.3); label(); draw(); kick(); }

    if (navEl) TEXT.forEach(function (x, n) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = x[0];
      b.addEventListener('click', function () { if (!still) playing = true; seek(CH[n]); goal('scene_chapter'); });
      navEl.appendChild(b);
    });
    if (playEl) playEl.addEventListener('click', function () {
      if (T >= END) { playing = true; seek(0); return; }
      playing = !playing; label(); kick();
    });
    cv.addEventListener('pointerdown', function (e) { drag = [e.clientX, spin]; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener('pointermove', function (e) { if (drag) { spin = drag[1] + (e.clientX - drag[0]) * 0.006; if (!raf) draw(); } });
    ['pointerup', 'pointercancel'].forEach(function (n) { cv.addEventListener(n, function () { drag = null; }); });
    document.addEventListener('visibilitychange', kick);
    if (window.IntersectionObserver) new IntersectionObserver(function (e) { visible = e[e.length - 1].isIntersecting; kick(); }).observe(cv);
    if (window.ResizeObserver) new ResizeObserver(size).observe(cv); else window.addEventListener('resize', size);
    root.bimScene = { seek: function (t) { playing = false; T = t; label(); draw(); } };   // для проверки кадров
    size(); label(); kick();
  }

  [].forEach.call(document.querySelectorAll('[data-bim-scene]'), mount);
})();
