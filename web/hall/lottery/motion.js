// A curled strip of silk at the reveal boundary, then five independently hinged petals.
// Project the bowl, rolled lips and stamens directly. No screenshot of the player is taken.
(() => {
  "use strict";
  const G = window.Guangda;
  const { sin, cos, PI, pow, max, min } = Math;
  const clamp = t => max(0, min(1, t));
  const ease = t => (t = clamp(t), t * t * (3 - 2 * t));
  const phase = (t, a, b) => ease((t - a) / (b - a));
  const noise = i => Math.abs(sin(i * 12.9898 + 1.27) * 43758.5453 % 1);
  const tau = 2 * PI;

  function gradient(g, stops) {
    for (const [at, color] of stops) g.addColorStop(at, color);
    return g;
  }
  function vein(ctx, points, color, width) {
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (let i = 1; i < points.length; i++) ctx.lineTo(...points[i]);
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
  function light(ctx, x, y, r, color) {
    if (!(r > 0)) return;
    ctx.fillStyle = gradient(ctx.createRadialGradient(x, y, 0, x, y, r),
      [[0, color], [.32, "#ffaf4c53"], [1, "#fc5a0000"]]);
    ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  function fleck(ctx, x, y, size, angle, shine) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle);
    if (shine) light(ctx, 0, 0, size * 5, "#fff7cddd");
    ctx.fillStyle = shine ? "#ffffe5" : "#ffca74";
    ctx.beginPath();
    ctx.ellipse(0, 0, size, size * .57, 0, 0, tau);
    ctx.fill();
    ctx.restore();
  }

  // Parametric boundaries share a spine with the clip on the paper underneath.
  // Speed peaks near the centre. Reversing the anchor mirrors the fold only.
  function ribbon(ctx, w, h, t, page, origin) {
    const mirror = origin.x < .5, anchor = mirror ? 1 - origin.x : origin.x;
    const anchorY = origin.y;
    if (mirror) {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }
    const growth = phase(t, 0, .31);
    const x = anchor + .045 * sin(phase(t, 0, .16) * PI) - (anchor + .62) * phase(t, .1, 1.02);
    const wave = sin(t * PI);
    function strip(s) {
      return Array.from({length: 45}, (_, i) => {
        const v = i / 44 * 1.3 - .15;
        const u = v - anchorY;
        const fold = sin(v * 7.3 + 2.8 * t);
        const spine = x + wave * (.36 * u - .082 * sin(v * 5.5 + 1.8 * t));
        const width = .16 * wave * (1.19 + .69 * fold + .14 * cos(t * 10));
        const twist = .043 * sin(v * 8.6 + t * 3.2) * (1 - s * s);
        return [(anchor + (spine + s * width + twist - anchor) * growth) * w,
          (anchorY + u * growth) * h];
      });
    }
    const spine = strip(0);
    const clip = spine.map(([px, py]) => (mirror ? 100 - px / w * 100 : px / w * 100) + "% " + (py / h * 100) + "%");
    const side = mirror ? 0 : 100;
    if (growth > .99) page.style.clipPath = `polygon(${clip.join(",")}, ${side}% 120%, ${side}% -20%)`;
    const outer = strip(-1), inner = strip(1);
    ctx.beginPath();
    for (const p of outer) ctx.lineTo(...p);
    for (const p of inner.toReversed ? inner.toReversed() : inner.slice().reverse()) ctx.lineTo(...p);
    ctx.closePath();
    ctx.fillStyle = "#9d110d";
    ctx.shadowColor = "#480c00aa";
    ctx.shadowBlur = .04 * h;
    ctx.shadowOffsetX = .02 * h;
    ctx.fill();
    ctx.shadowColor = "transparent";
    ctx.save();
    ctx.clip();
    for (let i = 0; i <= 96; i++) {
      const s = i / 48 - 1;
      const a = strip(s);
      const g = ctx.createLinearGradient(0, 0, 0, h);
      for (let j = 0; j <= 12; j++) {
        const f = .5 + .5 * cos(j / 12 * 9 - s * 1.9 + t * 5.3);
        const l = 21 + f * 28 + 10 * sin(s * 4.5 + j * .28) + 3 * noise(i);
        g.addColorStop(j / 12, `hsl(${3 + f * 6} 88% ${l}%)`);
      }
      vein(ctx, a, g, max(1.5, .012 * w * wave * growth));
    }
    for (let i = 1; i < 36; i++)
      vein(ctx, strip(noise(i) * 2 - 1), i % 6 ? "#ffc3972e" : "#ffd478aa", h * (i % 6 ? .0009 : .0018));
    ctx.restore();
    for (const edge of [outer, inner]) {
      vein(ctx, edge, "#8b330c", h * .007);
      vein(ctx, edge, gradient(ctx.createLinearGradient(0, 0, 0, h),
        [[0, "#ffe499"], [.26, "#ffb750"], [.5, "#ffffd5"], [.81, "#ff951d"], [1, "#ffeab3"]]), h * .004);
    }
    const glint = outer[Math.floor(37 - t * 32)];
    light(ctx, ...glint, .105 * h, "#fff6cf");
    for (let i = 0; i < 24; i++) {
      const [px, py] = inner[Math.floor(noise(i) * 43)];
      fleck(ctx, px + (noise(i + 60) - .05) * h * .26 * wave, py,
        wave * (.0008 + .0034 * noise(i + 30)) * h, i + 3 * t, i % 4 === 0);
    }
  }

  // The edge is shorter than the central midrib, rolls back, and unfurls after
  // the base. Perspective and occlusion change as the camera approaches.
  function petal(ctx, index, open, turn, focal, detail, tint) {
    const angle = (index - 2) * tau / 5 + turn;
    const ca = cos(angle), sa = sin(angle);
    const arch = .66 + .08 * sin(1.8 * index);
    const spread = .12 + .91 * open;
    const extent = .94 + .08 * noise(index + 41);
    function vertex(v, s) {
      const bowl = sin(PI * v);
      const curl = v ** 4 * (.24 + .05 * sin(index)) + bowl * v * .11 * s;
      const radius = v * extent * spread * (1 - bowl * .065 * s * s) + bowl * .1 -
        (.17 * (1 - open) + .05) * curl;
      const side = s * pow(max(bowl, 0), .49) * (.26 + .45 * v) * (.25 + .75 * open);
      const height = v * (1.06 - open * .67) + arch * bowl * .29 -
        curl * open + s * s * bowl * .22 + .052 * sin(s * 4.5 + index + open) * bowl;
      const x = radius * sa + side * ca, y = radius * ca - side * sa;
      const scale = focal / (focal - .75 * height + .66 * y);
      return [x * scale, -(y * .75 + height * .66) * scale];
    }
    const segments = detail ? 26 : 18;
    function fibre(s) {
      const points = [];
      for (let j = 0; j <= segments; j++) points.push(vertex(.5 - .5 * cos(j * PI / segments), s));
      return points;
    }
    const edge = fibre(-1).concat(fibre(1).reverse());
    ctx.beginPath();
    edge.forEach(p => ctx.lineTo(...p));
    ctx.closePath();
    ctx.fillStyle = "#7b0803";
    ctx.fill();
    const count = detail ? 48 : 24;
    let prev = fibre(-1);
    for (let i = 1; i <= count; i++) {
      const s = 2 * i / count - 1;
      const current = fibre(s);
      const tip = current[segments - 2];
      const g = ctx.createLinearGradient(0, 0, tip[0], tip[1]);
      const sun = .5 + .5 * cos(s * 4.5 - index * 2.2 - turn * 2);
      const shine = sin(s * 8 + index * 2.4 + open) * 6 + 16 * sun + noise(i) * 5;
      const col = l => `hsl(${tint + 4 * sun} 85% ${l}%)`;
      gradient(g, [[0, "#ffbb39"], [.18, col(30 + shine / 2)], [.42, col(19 + shine * .6)],
        [.74, col(30 + shine)], [.92, col(39 + shine)], [1, col(28 + .75 * shine)]]);
      ctx.beginPath();
      current.forEach(p => ctx.lineTo(...p));
      for (let j = prev.length - 1; j >= 0; j--) ctx.lineTo(...prev[j]);
      ctx.fillStyle = ctx.strokeStyle = g;
      ctx.lineWidth = .0038;
      ctx.fill();
      ctx.stroke();
      if (i % 2) vein(ctx, current, i % 5 ? "#ffca9b38" : "#7d12055e", .0016);
      prev = current;
    }
    vein(ctx, edge, "#8d320c", .009);
    vein(ctx, edge, gradient(ctx.createLinearGradient(0, -.6, .1, .4),
      [[0, "#ffb762"], [.4, "#fff3a3"], [.78, "#ffc262"], [1, "#fffadb"]]), .0047);
  }

  function stamens(ctx, t, turn) {
    light(ctx, 0, 0, .37, "#fff4a6");
    for (let i = 0; i < 34; i++) {
      const a = i * 2.4 + turn;
      const radius = .075 + noise(i) * .28;
      const lift = phase(t, .77 + noise(i + 5) * .24, 1.49);
      const x = sin(a) * radius * lift, y = -(cos(a) * radius * .52 + .34 + noise(i + 8) * .17) * lift;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.quadraticCurveTo(x * .16, y * .63, x, y);
      ctx.lineWidth = .0033;
      ctx.strokeStyle = i % 3 ? "#ffbb35" : "#ffef99";
      ctx.stroke();
      fleck(ctx, x, y, .017 * lift, a, i % 6 === 1);
    }
  }
  function bloom(ctx, w, h, t, style, detail, landing) {
    const short = min(w, h), turn = -.14 + .066 * sin(t * 5.7) - (1 - phase(t, .45, 1.77)) * .58;
    const progress = phase(t, .48, 1.43), out = phase(t, 1.65, 2.23);
    const x = w * (.5 + .5 * landing[0] * out);
    const y = h * ((.46 + progress * .145)*(1-out) + (.5-.5*landing[1])*out - .05*sin(PI*out));
    const r = short * ((.035+.465*progress)*(1-out) + landing[2]*out);
    const scatter = phase(t, .53, 2.23);
    ctx.canvas.style.opacity = phase(t, .02, .33) * (1 - phase(t,1.88,2.28));
    for (let i = 0; i < 75; i++) {
      const a = noise(i) * tau + t * .34;
      const d = (.02 + noise(i + 17) * .56) * (.87 - .7 * phase(t, 0, .57) + scatter * 1.75);
      fleck(ctx, x + w * sin(a) * d, y + h * cos(a) * d - .24 * h * scatter * scatter,
        short * (.0008 + noise(i + 38) ** 4 * .005), a + t * 4, i % 6 === 1);
    }
    light(ctx, x, y, short * (.11 + .1 * sin(PI * progress) + .52 * progress), "#fff5c9");
    if (t < .46 || t > 2.27) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(r, r);
    ctx.lineJoin = ctx.lineCap = "round";
    const tint = {kapok: 1, silk: 8, window: 0, moon: 349}[style];
    for (const i of [2, 1, 3, 0, 4]) {
      const start = .5 + [3, 2, 0, 1, 4][i] * .053;
      const q = phase(t, start, start + .76);
      if (i === 0) stamens(ctx, t, turn);
      petal(ctx, i, q + .095 * sin(q * PI) - .05 * sin(phase(t, 1.34, 1.77) * PI), turn,
        4.25 - out * 1.48, detail, tint);
    }
    ctx.restore();
    light(ctx, x, y - r * .16, r * (.2 + out * 1.7), "#fff7c4");
  }

  function silk(gl, page, origin, t) {
    const rise = phase(t, 0, .245);
    const wave = sin(t*PI);
    const spine = 1.17 - 1.74 * phase(t,.066,1) - .275*wave*(1-phase(t,.21,.49));
    const mirror = origin.x < .5;
    const clip = [];
    for (let i=0; i<=32; i++) {
      const v = i / 32;
      const bend = .43*(v-.5)+.093*sin(v*5.7-3.25+.64*t);
      const x = max(origin.x,1-origin.x)*(1-rise) + (spine + wave*bend)*rise;
      clip.push((mirror ? 100-x*100 : x*100)+"% "+(100*v)+"%");
    }
    const side = mirror ? 0 : 100;
    if (rise>=.77) page.style.clipPath = "polygon("+clip.join(",")+","+side+"% 100%, "+side+"% 0%)";
    gl.sweep(t,origin,spine,wave,rise);
  }
  G.packetMotion = function (canvas, reduced) {
    let frame, ctx;
    const gpu = !reduced && G.packetLight?.();
    if (gpu) {
      canvas.replaceWith(gpu.canvas);
      canvas = gpu.canvas;
      canvas.hidden = true;
    }
    function clear() {
      cancelAnimationFrame(frame);
      canvas.hidden = true;
      canvas.style.opacity = "";
      canvas.width = canvas.height = 1;
    }
    function run(duration, paint, draw, finish) {
      clear();
      canvas.hidden = false;
      if (!gpu) {
        ctx ||= canvas.getContext("2d");
        if (!ctx) return finish();
      }
      const start = performance.now();
      let last = start, slow = 0;
      const update = now => {
        if (now - start >= duration || gpu?.lost()) return finish();
        if (now - last > 42) slow++;
        last = now;
        const area = gpu ? (slow >= 3 ? 1024000 : 2160000) : (slow >= 2 ? 510000 : 900000);
        const scale = min(devicePixelRatio, Math.sqrt(area / (innerWidth * innerHeight)));
        const w = Math.ceil(innerWidth * scale), h = Math.ceil(innerHeight * scale);
        const t = max(0, now - start) / 1000;
        if (gpu) {
          gpu.size(w,h);
          draw(gpu,t);
          frame = requestAnimationFrame(update);
          return;
        }
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
        }
        ctx.clearRect(0, 0, w, h);
        ctx.save();
        try {
          paint(ctx, w, h, t, slow < 2);
        } finally {
          ctx.restore();
        }
        frame = requestAnimationFrame(update);
      };
      frame = requestAnimationFrame(update);
    }
    return {
      clear,
      enter: (page, origin, finish) => run(1200, (c, w, h, sec) => ribbon(c, w, h, sec / 1.2, page, origin),
        (gl,t) => silk(gl,page,origin,t/1.2), finish),
      bloom: (style, finish, pull, landing) => run(2400, (c, w, h, t, detail) => bloom(c, w, h, t, style, detail, landing),
        (gl,t) => {
          canvas.style.opacity = phase(t,.03,.25) * (1-phase(t,1.91,2.27));
          gl.flower(t,style,pull,landing);
        }, finish),
    };
  };
})();
