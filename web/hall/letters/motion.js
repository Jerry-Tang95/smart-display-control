// The player supplies only public letters. Motion and pointer capture stay local.
window.Guangda.letterSky = function (open) {
  const sky = document.querySelector("#letterSky");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const random = (low, high) => low + Math.random() * (high - low);
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const drops = [];
  let items, poster, frame, last, drag, replenish;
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
  function reset(drop, initial) {
    // Seed the first frame in free space. Let later batches drift in from above.
    drop.y = random(-15, -4);
    drop.x = random(4, 96);
    for (let attempt = 0; initial && attempt < 64; attempt++) {
      const x = random(4, 96), y = random(5, 80);
      if (opacity(x, y) < .8 || drops.some(other => other !== drop &&
          Math.abs(other.x - x) < 7 && Math.abs(other.y - y) < 9)) continue;
      drop.x = x;
      drop.y = y;
      break;
    }
    drop.fade = 1;
    drop.released = 0;
    drop.speed = random(3.4, 6.8);
    drop.phase = random(0, Math.PI * 2);
    drop.drift = random(-2, 2);
    drop.turn = random(1, 3);
    drop.scale = random(.78, 1);
    drop.item = items[Math.floor(Math.random() * items.length)];
    drop.button.setAttribute("aria-label", "打开" + drop.item.data[0]);
  }
  function paint(drop) {
    const { button, x, y } = drop;
    const visible = drag?.drop === drop ? 1 : Math.max(drop.released, opacity(x, y) * drop.fade);
    const angle = Math.sin(drop.phase) * 12 + drop.drift * 2;
    button.style.transform = `translate3d(${x}vw,${y}vh,0) translate(-50%,-50%) rotate(${angle}deg) scale(${drop.scale})`;
    button.style.opacity = visible;
    const hit = visible > .55;
    if (hit !== drop.hit) {
      drop.hit = hit;
      button.style.pointerEvents = hit ? "auto" : "none";
      button.tabIndex = hit ? 0 : -1;
      button.setAttribute("aria-hidden", String(!hit));
    }
  }
  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now - last < 30) return;
    const dt = Math.min((now - last) / 1000, .1);
    last = now;
    let visible = 0, hidden;
    for (const drop of drops) {
      if (drag?.drop === drop || drop.button.matches(":focus-visible")) continue;
      drop.fade = Math.min(1, drop.fade + dt * 1.6);
      drop.released = Math.max(0, drop.released - dt);
      drop.phase += dt;
      drop.y += drop.speed * dt;
      drop.turn -= dt;
      if (drop.turn < 0) {
        drop.turn = random(1.8, 4.5);
        drop.drift = random(-2.2, 2.2);
      }
      drop.x += (Math.sin(drop.phase) * 1.8 + drop.drift) * dt;
      if (drop.x < 4 || drop.x > 96) {
        drop.drift = drop.x < 4 ? 2 : -2;
        drop.x = clamp(drop.x, 4, 96);
      }
      if (drop.y > 86) reset(drop, false);
      paint(drop);
      if (drop.hit) visible++;
      else if (drop.y > 18 && drop.button.style.opacity === "0") hidden = drop;
    }
    // On a dense poster most paths can be hidden by the text and faces at once.
    // Fade a fully hidden envelope into fresh, unoccupied space without moving visible ones.
    if (hidden && visible < 4 && now >= replenish) {
      reset(hidden, true);
      hidden.fade = 0;
      replenish = now + 700;
    }
  }
  function release() {
    if (!drag) return;
    const { drop, id, moved } = drag;
    drag = null;
    if (moved) drop.released = 1;
    if (drop.button.hasPointerCapture(id)) drop.button.releasePointerCapture(id);
    paint(drop);
  }
  function createDrop() {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "mail letter-sample";
    const drop = { button };
    button.onpointerdown = event => {
      if (drag || event.button !== 0) return;
      button.setPointerCapture(event.pointerId);
      drag = { drop, id: event.pointerId, x: event.clientX, y: event.clientY, moved: false };
    };
    button.onpointermove = event => {
      if (drag?.drop !== drop || drag.id !== event.pointerId) return;
      if (!drag.moved && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 8) return;
      drag.moved = true;
      drop.x = clamp(event.clientX / innerWidth * 100, 4, 96);
      drop.y = clamp(event.clientY / innerHeight * 100, 4, 82);
      paint(drop);
    };
    button.onpointerup = event => {
      if (drag?.drop !== drop || drag.id !== event.pointerId) return;
      const tapped = !drag.moved;
      release();
      if (tapped) open(drop.item, button);
    };
    button.onlostpointercapture = button.onpointercancel = event => {
      if (drag?.id === event.pointerId) release();
    };
    button.onclick = event => {
      if (event.detail === 0) open(drop.item, button);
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
    if (!sky.hidden && items === list && (poster === welcomeIndex || !reduced.matches)) {
      poster = welcomeIndex;
      return;
    }
    stop();
    items = list;
    poster = welcomeIndex;
    sky.dataset.letterSkin = skin;
    const count = innerWidth < 640 ? 8 : 14;
    while (drops.length > count) drops.pop().button.remove();
    while (drops.length < count) drops.push(createDrop());
    for (const drop of drops) drop.y = -20;
    for (const [index, drop] of drops.entries()) {
      reset(drop, index < 8);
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
  reduced.addEventListener("change", resize);
  window.addEventListener("resize", resize);
  return { show, stop };
};
