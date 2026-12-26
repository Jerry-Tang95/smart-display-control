// One continuous dial shared by the standalone preview and the paired player.
// The illustrations use the built-in sample art only. No camera or guest images.
(() => {
  "use strict";
  const G = window.Guangda;
  const series = (n, render) => Array.from({ length: n }, (_, i) => render(i)).join("");
  const tau = Math.PI * 2;
  const wrap = (i) => ((i % 4) + 4) % 4;

  // Etched marks on the rotating rim, with a separate fixed pointer at twelve.
  function bezel() {
    return `<svg class="gm-graduations" viewBox="-250 -250 500 500" fill="none">
      <circle r="229" stroke="currentColor" opacity=".35"/>
      <circle r="210" stroke="currentColor" opacity=".45" stroke-dasharray="1 6"/>
      ${series(120, (i) =>
        i % 30
          ? `<path d="M0 -229v${i % 5 ? 5 : 12}" stroke="currentColor" opacity="${i % 5 ? 0.42 : 0.83}" transform="rotate(${i * 3})"/>`
          : `<path d="M0 -239l6 10 -6 10 -6 -10Z" fill="currentColor" transform="rotate(${i * 3})"/>`,
      )}
    </svg>`;
  }

  // Curves on two transparent sheets follow the rim at different rates.
  function silk(reverse) {
    const tone = reverse ? "jade" : "gold";
    return `<svg class="gm-silk gm-${tone}" viewBox="0 0 1200 540" preserveAspectRatio="none" fill="none">
      <defs><linearGradient id="gm-${tone}">
        <stop stop-color="currentColor" stop-opacity="0"/>
        <stop offset=".32" stop-color="currentColor" stop-opacity=".8"/>
        <stop offset=".67" stop-color="currentColor"/>
        <stop offset="1" stop-color="currentColor" stop-opacity="0"/>
      </linearGradient></defs>
      <g stroke="url(#gm-${tone})" stroke-width=".9">
        ${series(22, (i) => `<path opacity="${0.08 + (1 - i / 22) ** 4 * 0.4}"
          d="M-40 ${380 - i * 3} C270 ${50 + i * 12} 410 ${560 - i * 7} 710 ${302 - i * 3} S1020 ${176 + i * 11} 1240 ${50 + i * 2}"/>`)}
      </g>
    </svg>`;
  }

  function bloom() {
    return `<svg class="gm-bloom" viewBox="-200 -200 400 400">
      <defs>
        <linearGradient id="gm-leaf" x2="0" y2="1">
          <stop stop-color="#ffe7ae" stop-opacity=".8"/>
          <stop offset=".35" stop-color="#82e5ca" stop-opacity=".4"/>
          <stop offset="1" stop-color="#277d72" stop-opacity=".06"/>
        </linearGradient>
        <g id="gm-petal">
          <path d="M0 0 Q-76 -80 0 -174 Q76 -80 0 0" fill="url(#gm-leaf)" stroke="#ffe7ae" stroke-opacity=".7"/>
          ${series(9, (i) => `<path d="M0 0 Q${(i - 4) * 16} -84 0 -174" fill="none" stroke="#fff6d3" stroke-width=".65" opacity=".5"/>`)}
        </g>
        <radialGradient id="gm-core">
          <stop offset=".05" stop-color="#fffce9"/><stop offset=".24" stop-color="#ffdd94"/>
          <stop offset="1" stop-color="#ffb74b" stop-opacity="0"/>
        </radialGradient>
      </defs>
      ${series(3, (j) => `<g class="gm-whorl">${series(10, (i) => `<use href="#gm-petal" transform="rotate(${i * 36 + j * 16})"/>`)}</g>`)}
      <circle r="55" fill="url(#gm-core)"/>
      ${series(30, (i) => `<circle cy="-${18 + (i % 4) * 5}" r="1.7" fill="#fff6bf" transform="rotate(${i * 12})"/>`)}
    </svg>`;
  }

  function instrument() {
    const { photo } = G.ui;
    return `<div class="gm-art" aria-hidden="true">
      ${silk(false)}${silk(true)}
      <div class="gm-dial">
        ${bezel()}
        <i class="gm-pin"></i><i class="gm-grip"></i>
        <div class="gm-lens">
          <div class="gm-plate gm-bust">${photo({ art: "care" })}<canvas></canvas></div>
          <div class="gm-plate gm-smile">
            ${photo({ art: "expression", side: 0 })}${photo({ art: "expression", side: 1 })}<i></i>
          </div>
          <div class="gm-plate">${bloom()}</div>
          <div class="gm-plate gm-album">
            ${photo({ art: "city" })}${photo({ art: "jaw", side: 0 })}${photo({ art: "outline", side: 0 })}
          </div>
          <i class="gm-seam"></i>
        </div>
        <div class="gm-shine"></div>
      </div>
    </div>`;
  }

  G.showcase = (main, ctx) => {
    const { photo, icon, b, circle, clamp } = G.ui;
    const air = ctx.config.camera && location.protocol !== "file:";
    const modes = [
      ["model", "3D 立体展台", "转动头模，从不同角度观察面部轮廓与骨骼。", "转动头模", { art: "care" }],
      ["mirror", "微笑互动镜", "切换放松与微笑，看光点在两颊绽放。", "切换表情", { art: "expression", side: 1 }],
      ["light", "掌心花园", "指尖划过花瓣，探索四个科室的案例。", "开合花瓣", { art: "palm" }],
      ["browse", air ? "隔空导览" : "展厅图册", air ? "移动掌心选资料，挥手翻阅案例与医生介绍。" : "滑动翻阅案例与医生介绍，长按查看简介。", "展开图册", { art: "outline", side: 0 }],
    ];
    main.innerHTML = `<section class="g-studio" aria-label="互动体验">
      <div class="gm-stage">
        <div class="gm-copy">
          <div class="g-kicker">互动体验 <span class="gm-index"></span></div>
          <div class="gm-intro" aria-live="polite" aria-atomic="true"><h1></h1><p></p></div>
          <div class="gm-controls">
            ${b("startStudio", "进入体验" + icon("arrow-right"), "g-pill gold")}
            <div class="gm-arrows">
              ${circle("previewPrev", "chevron-left", "预览上一项", 'data-step="-1"')}
              ${circle("previewNext", "chevron-right", "预览下一项", 'data-step="1"')}
            </div>
          </div>
          <div class="gm-help">${icon("rotate-ccw")} 横滑或转动外圈切换 <span></span>${icon("move-vertical")}<output></output></div>
        </div>
        ${instrument()}
      </div>
      <div class="gm-shortcuts" role="group" aria-label="直接进入体验">
        ${modes.map(([key, title, , , art]) =>
          b(key, photo(art) + `<span>${title}</span>` + icon("arrow-up-right"), "g-activity"),
        ).join("")}
      </div>
      <small>AI 形象与通用模型仅供互动，不用于诊断或效果预测。无需开启摄像头即可体验。</small>
    </section>`;

    const q = (selector) => main.querySelector(selector);
    const stage = q(".gm-stage"),
      dial = q(".gm-dial"),
      rim = q(".gm-graduations"),
      copy = q(".gm-intro"),
      previous = q('[data-step="-1"]'),
      next = q('[data-step="1"]'),
      start = q('[data-g="startStudio"]'),
      plates = [...main.querySelectorAll(".gm-plate")],
      shortcuts = [...main.querySelectorAll(".g-activity")],
      petals = [...main.querySelectorAll(".gm-whorl")],
      pages = [...main.querySelectorAll(".gm-album .g-photo")],
      bust = q(".gm-bust"),
      reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const pose = { yaw: -0.64, tilt: 0, zoom: 1, part: "surface", contours: true };
    let active = -1,
      position = ctx.view.preview ?? 0,
      target = position,
      velocity = 0,
      detail = 0,
      frame = 0,
      last = 0,
      drag,
      canvas = q(".gm-bust canvas"),
      model,
      disposed = false;

    function select(n) {
      if (n === active) return;
      const first = active < 0;
      active = ctx.view.preview = n;
      const [key, title, body, hint] = modes[n];
      stage.dataset.preview = key;
      q(".gm-index").textContent = `0${n + 1}　/　04`;
      copy.firstElementChild.textContent = title;
      copy.lastElementChild.textContent = body;
      q(".gm-help output").textContent = n === 0 && canvas.hidden ? "轻触查看示意" : "竖滑" + hint;
      start.setAttribute("aria-label", "进入" + title);
      shortcuts.forEach((item, i) => item.classList.toggle("gm-selected", i === n));
      if (!first && !reduced.matches) {
        copy.getAnimations().forEach((a) => a.cancel());
        copy.animate([{ opacity: 0.55, translate: "0 .5em" }, { opacity: 1, translate: "0" }], {
          duration: 300,
          easing: "cubic-bezier(.14,.8,.18,1)",
        });
      }
    }

    const smile = q(".gm-smile .g-photo.side1"),
      smileEdge = q(".gm-smile i"),
      grip = q(".gm-grip"),
      seam = q(".gm-seam"),
      silkGold = q(".gm-gold"),
      silkJade = q(".gm-jade"),
      light = q(".gm-shine");
    function draw() {
      const nearest = Math.round(position);
      select(wrap(nearest));
      const value = reduced.matches ? nearest : position;
      const phase = value * Math.PI * 0.5;
      rim.style.transform = `rotate(${-value * 90}deg)`;
      silkGold.style.transform = `translateY(${9 * Math.sin(phase) + detail * 6}%)`;
      silkJade.style.transform = `scaleY(-1) translateY(${8 * Math.cos(phase) - detail * 7}%)`;
      light.style.transform = `rotate(${-value * 90 + detail * 45}deg)`;
      // A single illuminated split travels with the hand. A crossfade would
      // superimpose unrelated faces if the visitor stopped between two items.
      const split = (Math.ceil(value) - value) * 100;
      seam.hidden = split < 0.3 || split > 99.7;
      seam.style.left = split + "%";
      plates.forEach((plate, i) => {
        const offset = wrap(i - value + 2) - 2;
        const d = Math.abs(offset);
        plate.hidden = d >= 1;
        if (plate.hidden) return;
        const cut = d * 59;
        plate.style.clipPath = !d ? "none" : offset > 0 ? `inset(0 0 0 ${cut}%)` : `inset(0 ${cut}% 0 0)`;
        plate.style.transform = `translateX(${offset * 41}%)`;
        if (i === 0 && model) {
          // CPU fallback draws only on explicit inspection, never on a dial sweep.
          const yaw = -0.64 + detail * (detail > 0 ? 1.96 : 0.89) + (canvas.dataset.renderer === "webgl" ? 0.38 * offset : 0);
          if (Math.abs(pose.yaw - yaw) > 0.001) {
            pose.yaw = yaw;
            pose.tilt = detail * 0.11;
            model.paint();
          }
        } else if (i === 1) {
          const amount = Math.abs(detail) * 100;
          smile.style.clipPath = detail > 0 ? `inset(0 0 ${amount}% 0)` : `inset(${amount}% 0 0 0)`;
          smileEdge.style.top = (detail > 0 ? 100 - amount : amount) + "%";
        } else if (i === 2) {
          petals.forEach((node, j) => {
            node.style.transform = `rotate(${offset * 75 + (j + 1) * detail * 25}deg) scale(${(0.91 - j * 0.19) * (1 + detail * (0.18 + j * 0.14))})`;
          });
        } else if (i === 3) {
          pages.forEach((node, j) => {
            const angle = [1, -1, 0][j] * (17 + 16 * detail) + offset * 20;
            node.style.transform = `translate(${angle * 1.46}%,${8 - j * 4}%) rotate(${angle}deg)`;
          });
        }
      });
    }

    // Exact damped spring solution. The result is independent of frame rate.
    // Retouching the rim interrupts at its rendered position, even mid-rebound.
    function tick(now) {
      frame = 0;
      if (reduced.matches) return settle(target);
      const dt = Math.max(0, (now - last) / 1000);
      last = now;
      const t = position - target,
        w = 12,
        friction = 13,
        rate = Math.exp(-friction * dt),
        a = (velocity + friction * t) / w,
        s = Math.sin(w * dt),
        c = Math.cos(w * dt);
      position = target + rate * (t * c + a * s);
      velocity = rate * (velocity * c - (w * t + friction * a) * s);
      detail *= Math.exp(-dt * 9);
      if (Math.abs(position - target) + Math.abs(velocity) / w + Math.abs(detail) < 0.001) {
        position = target;
        velocity = detail = 0;
        stage.removeAttribute("data-moving");
      } else frame = requestAnimationFrame(tick);
      draw();
    }
    function pause() {
      cancelAnimationFrame(frame);
      frame = 0;
      stage.removeAttribute("data-moving");
    }
    function settle(index, speed = 0) {
      pause();
      drag = null;
      stage.classList.remove("gm-dragging");
      target = index;
      velocity = speed;
      if (reduced.matches || (target === position && !speed && !detail)) {
        position = target;
        detail = velocity = 0;
        draw();
      } else {
        stage.dataset.moving = "";
        last = performance.now();
        frame = requestAnimationFrame(tick);
      }
    }

    stage.onpointerdown = (e) => {
      if (!e.isPrimary && drag) return settle(drag.restore);
      if (e.button || !e.isPrimary || e.target.closest("button") || drag) return;
      const { left, top, width } = dial.getBoundingClientRect();
      const cx = left + width / 2,
        cy = top + width / 2,
        x = e.clientX,
        y = e.clientY,
        r = Math.hypot(x - cx, y - cy) / width;
      pause();
      drag = {
        id: e.pointerId, x, y, cx, cy, width, origin: position, initial: detail, restore: Math.round(position),
        angle: Math.atan2(y - cy, x - cx), ring: r > 0.4 && r < 0.51, center: r <= 0.4,
        time: e.timeStamp, speed: 0,
      };
      stage.setPointerCapture(e.pointerId);
    };
    stage.onpointermove = (e) => {
      if (e.pointerId !== drag?.id) return;
      const dx = e.clientX - drag.x,
        dy = e.clientY - drag.y;
      if (!drag.axis) {
        if (Math.hypot(dx, dy) < 7) return;
        drag.axis = drag.ring ? "rim" : Math.abs(dx) >= Math.abs(dy) ? "slide" : "inspect";
        rim.getAnimations().forEach((animation) => animation.finish());
        stage.classList.add("gm-dragging");
      }
      ctx.touch();
      const before = position;
      if (drag.axis === "rim") {
        const x = e.clientX - drag.cx,
          y = e.clientY - drag.cy,
          angle = Math.atan2(y, x),
          delta = angle - drag.angle;
        if (Math.hypot(x, y) > drag.width * 0.15)
          position -= Math.atan2(Math.sin(delta), Math.cos(delta)) * 4 / tau;
        drag.angle = angle;
      } else if (drag.axis === "slide") {
        position = drag.origin - dx / (drag.width * 0.68);
      } else {
        position = drag.restore;
        detail = clamp(drag.initial - dy / (drag.width * 0.34), -1, 1);
      }
      const dt = Math.max(4, e.timeStamp - drag.time);
      drag.speed += (clamp((position - before) * 1000 / dt, -6, 6) - drag.speed) * (1 - Math.exp(-dt / 34));
      drag.time = e.timeStamp;
      const direction = Math.atan2(e.clientY - drag.cy, e.clientX - drag.cx);
      grip.style.transform = `rotate(${direction}rad)`;
      draw();
    };
    function release(e) {
      if (e.pointerId !== drag?.id) return;
      if (e.type !== "pointerup") return settle(drag.restore);
      if (!drag.axis && drag.center && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 7)
        return shortcuts[active].click();
      const speed = drag.speed * Math.exp(-Math.max(0, e.timeStamp - drag.time) / 65);
      const advance = drag.axis === "inspect" ? 0 : clamp(speed * 0.115, -0.42, 0.42);
      settle(Math.round(position + advance), speed);
    }
    stage.onpointercancel = stage.onlostpointercapture = stage.onpointerup = release;
    previous.onclick = () => settle(target - 1);
    next.onclick = () => settle(target + 1);
    start.onclick = () => shortcuts[active].click();
    shortcuts.forEach((item, i) => {
      item.onclick = () => { ctx.view.preview = i; };
    });
    const preference = () => {
      if (reduced.matches) copy.getAnimations().forEach((animation) => animation.cancel());
      settle(drag ? Math.round(position) : target);
    };
    reduced.addEventListener("change", preference);
    draw();
    function onPaint() {
      if (disposed) return;
      bust.classList.add("gm-ready");
      pose.onPose = null;
    }
    function still() {
      if (disposed) return;
      canvas.hidden = true;
      bust.classList.remove("gm-ready");
      if (active === 0) q(".gm-help output").textContent = "轻触查看示意";
    }
    function fallback() {
      if (disposed) return;
      canvas.removeEventListener("webglcontextlost", fallback);
      model?.dispose();
      model = null;
      const replacement = document.createElement("canvas");
      canvas.replaceWith(replacement);
      canvas = replacement;
      try {
        pose.onPose = onPaint;
        model = G.model(canvas, pose, true);
      } catch {
        still();
      }
    }
    G.loadSculpture().then(() => {
      if (disposed) return;
      try {
        pose.onPose = onPaint;
        model = G.model(canvas, pose);
        canvas.addEventListener("webglcontextlost", fallback, { once: true });
      } catch {
        fallback();
      }
    }).catch(still);
    return () => {
      disposed = true;
      pause();
      reduced.removeEventListener("change", preference);
      canvas.removeEventListener("webglcontextlost", fallback);
      model?.dispose();
    };
  };
})();
