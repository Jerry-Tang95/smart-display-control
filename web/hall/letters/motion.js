// The player supplies only public letters. Motion and pointer capture stay local.
window.Guangda.letterSky = function (open) {
  const sky = document.querySelector("#letterSky");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const random = (low, high) => low + Math.random() * (high - low);
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const drops = [];
  let items, poster, frame, last, drag, replenish, margin;
  // Coordinates of the text and portraits on the four supplied welcome posters.
  const protectedAreas = [
    [[4, 22, 40, 73], [52, 0, 87, 68]],
    [[4, 22, 42, 72], [69, 0, 82, 70]],
    [[4, 22, 42, 72], [54, 13, 78, 68]],
    [[5, 21, 96, 84], [71, 6, 96, 16]],
  ];
  const portrait = [[12, 14, 88, 76]];
  const generic = [[19, 16, 81, 77]];
  function opacity(x, y) {
    const narrow = innerWidth <= innerHeight * .8;
    const areas = narrow ? portrait : protectedAreas[poster] || generic;
    const bottom = innerWidth <= 580 ? 74 : 83;
    let distance = Math.min(y, bottom - y,
      Math.max(x - (narrow ? 58 : 39), y - 18),
      Math.max(Math.abs(x - 50) - 4, Math.abs(y - 44) - 10));
    for (const [left, top, right, bottom] of areas) {
      const edge = Math.max(left - x, x - right, top - y, y - bottom);
      distance = Math.min(distance, edge - (narrow ? 2 : 2.5));
    }
    return clamp(distance / 3, 0, 1);
  }
  function setItem(drop, item = items[Math.floor(Math.random() * items.length)]) {
    drop.item = item;
    drop.button.setAttribute("aria-label", "打开" + item.data[0]);
  }
  function refresh(list) {
    items = list;
    const published = new Map(list.map(item => [item.id, item]));
    for (const drop of drops) {
      const current = published.get(drop.item.id);
      if (!current) {
        // Neither pointer-up nor a pending Space key may open the replacement.
        if (drag?.drop === drop) release();
        if (document.activeElement === drop.button) drop.button.blur();
      }
      setItem(drop, current);
    }
  }
  function reset(drop, initial) {
    // Seed the first frame in free space. Let later batches drift in from above.
    drop.y = random(-12, -3);
    drop.x = random(margin, 100 - margin);
    for (let attempt = 0; initial && attempt < 110; attempt++) {
      const x = clamp(random(4, 96), margin, 100 - margin), y = random(4, 80);
      if (opacity(x, y) < .8 || opacity(x, y + 4) < .8 || drops.some(other => other !== drop &&
          Math.abs(other.x - x) < 7.8 && Math.abs(other.y - y) < 9.8)) continue;
      drop.x = x;
      drop.y = y;
      break;
    }
    drop.fade = 1;
    drop.visible = 0;
    drop.vx = drop.vy = drop.tilt = 0;
    drop.speed = random(3.2, 5.8);
    drop.phase = random(0, Math.PI * 2);
    drop.wind = drop.drift = random(-1.8, 1.8);
    drop.turn = random(1, 4);
    drop.scale = random(.82, 1.02);
    setItem(drop);
  }
  function paint(drop, blend = 1) {
    const { button, x, y } = drop;
    const target = drag?.drop === drop ? 1 : opacity(x, y) * drop.fade;
    drop.visible += (target - drop.visible) * blend;
    if (Math.abs(drop.visible - target) < .005) drop.visible = target;
    const angle = Math.sin(drop.phase) * 9 + drop.drift * 2 + drop.tilt;
    button.style.transform = `translate3d(${x}vw,${y}vh,0) translate(-50%,-50%) rotate(${angle}deg) scale(${drop.scale})`;
    button.style.opacity = drop.visible;
    const hit = drop.visible > .56;
    if (hit !== drop.hit) {
      drop.hit = hit;
      button.style.pointerEvents = hit ? "auto" : "none";
      button.tabIndex = hit ? 0 : -1;
      button.setAttribute("aria-hidden", String(!hit));
    }
  }
  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now - last < 15) return;
    const dt = Math.min((now - last) / 1000, .052);
    last = now;
    // Integrate the decaying throw in viewport units, independent of frame rate.
    const friction = Math.exp(-dt / .24), coast = .24 * (1 - friction);
    const straighten = Math.exp(-dt / .15), blend = 1 - Math.exp(-dt * 12);
    let visible = 0, hidden;
    for (const drop of drops) {
      if (drag?.drop === drop || (document.activeElement === drop.button && drop.button.matches(":focus-visible"))) continue;
      drop.fade = Math.min(1, drop.fade + dt * 1.25);
      drop.phase += dt * 1.16;
      drop.turn -= dt;
      if (drop.turn < 0) {
        drop.turn = random(1.4, 4.6);
        drop.wind = random(-2, 2);
      }
      drop.drift += (drop.wind - drop.drift) * (1 - friction);
      drop.x += (Math.sin(drop.phase) * 1.45 + drop.drift) * dt + drop.vx * coast;
      drop.y += (drop.speed + .55 * Math.cos(1.8 * drop.phase)) * dt + drop.vy * coast;
      drop.vx *= friction;
      drop.vy *= friction;
      drop.tilt *= straighten;
      if (drop.x < margin || drop.x > 100 - margin) {
        drop.wind = drop.x < margin ? 2 : -2;
        drop.vx *= -.32;
        drop.x = clamp(drop.x, margin, 100 - margin);
      }
      if (drop.y > 87) reset(drop, false);
      paint(drop, blend);
      if (drop.hit) visible++;
      else if (drop.y > 18 && drop.visible === 0) hidden = drop;
    }
    // On a dense poster most paths can be hidden by the text and faces at once.
    // Fade a fully hidden envelope into fresh, unoccupied space without moving visible ones.
    if (hidden && visible < 4 && now >= replenish) {
      reset(hidden, true);
      hidden.fade = 0;
      replenish = now + 700;
    }
  }
  function release(cancel = true) {
    if (!drag) return;
    const { drop, id, moved, startX, startY, stamp } = drag;
    drag = null;
    const { button } = drop;
    if (button.hasPointerCapture(id)) button.releasePointerCapture(id);
    button.classList.remove("held", "lift");
    if (reduced.matches) {
      // A stationary envelope must never stay parked on a face or the poster text.
      if (opacity(drop.x, drop.y) < .8) {
        drop.x = startX;
        drop.y = startY;
      }
      paint(drop);
    } else if (cancel || performance.now() - stamp > 105) {
      drop.vx = drop.vy = 0;
    }
    if (!moved && !cancel) open(drop.item, button);
  }
  function createDrop() {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "mail";
    const sample = document.createElement("span");
    sample.className = "letter-sample";
    button.append(sample);
    const drop = { button };
    button.onpointerdown = event => {
      if (drag || event.button !== 0 || !event.isPrimary) return;
      button.setPointerCapture(event.pointerId);
      button.classList.add("held");
      drop.vx = drop.vy = 0;
      drag = { drop, id: event.pointerId, x: event.clientX, y: event.clientY,
        startX: drop.x, startY: drop.y, stamp: performance.now(), moved: false };
      paint(drop);
    };
    button.onpointermove = event => {
      if (drag?.drop !== drop || drag.id !== event.pointerId) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!drag.moved) {
        if (Math.hypot(dx, dy) < 8) return;
        drag.moved = true;
        button.classList.add("lift");
      }
      // Keep the exact grab point under the finger, even on the enlarged touch target.
      const x = clamp(drag.startX + dx / innerWidth * 100, margin, 100 - margin);
      const y = clamp(drag.startY + dy / innerHeight * 100, 4, 81);
      if (!reduced.matches) {
        const now = performance.now(), dt = clamp((now - drag.stamp) / 1000, .008, .1);
        const blend = 1 - Math.exp(-dt * 21);
        drop.vx += (clamp((x - drop.x) / dt, -36, 36) - drop.vx) * blend;
        drop.vy += (clamp((y - drop.y) / dt, -34, 34) - drop.vy) * blend;
        drop.tilt += (-drop.vx * .42 - drop.tilt) * blend;
        drag.stamp = now;
      }
      drop.x = x;
      drop.y = y;
      paint(drop);
    };
    button.onpointerup = event => {
      if (drag?.drop !== drop || drag.id !== event.pointerId) return;
      release(false);
    };
    button.onlostpointercapture = button.onpointercancel = event => {
      if (drag?.id === event.pointerId) release();
    };
    button.onclick = event => {
      if (event.detail === 0 && !drag && drop.hit && !sky.hidden) open(drop.item, button);
    };
    sky.append(button);
    return drop;
  }
  function stop() {
    cancelAnimationFrame(frame);
    release();
    sky.hidden = true;
  }
  function show(list, skin, welcomeIndex) {
    if (!list.length) return stop();
    if (!sky.hidden && sky.dataset.letterSkin === String(skin) && (poster === welcomeIndex || !reduced.matches)) {
      poster = welcomeIndex;
      if (items !== list) refresh(list);
      return;
    }
    stop();
    items = list;
    poster = welcomeIndex;
    // Reserve 24px for the touch target on small screens, within the portrait gutter.
    margin = clamp(24 / innerWidth * 100, 4, 7.5);
    sky.dataset.letterSkin = skin;
    const count = innerWidth < 640 ? 8 : 14;
    while (drops.length > count) drops.pop().button.remove();
    while (drops.length < count) drops.push(createDrop());
    for (const drop of drops) drop.y = -20;
    for (const [index, drop] of drops.entries()) {
      reset(drop, index < (count === 8 ? 5 : 7));
      paint(drop);
    }
    sky.hidden = false;
    last = performance.now();
    replenish = last;
    if (!reduced.matches) frame = requestAnimationFrame(tick);
  }
  function resize() {
    if (sky.hidden) return;
    stop();
    show(items, sky.dataset.letterSkin, poster);
  }
  // The captured pointer handles taps. Suppress Edge's extra click after a
  // takeover hides the target, and its scroll-stop gesture after a throw.
  sky.addEventListener("touchstart", event => {
    if (event.cancelable && event.target === drag?.drop.button) event.preventDefault();
  }, { passive: false });
  reduced.addEventListener("change", resize);
  window.addEventListener("resize", resize);
  return { show, stop };
};
