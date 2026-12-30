// All effects belong to one dialog view. Interrupting playback never waits for a transition.
window.Guangda.letterEffects = function (part, turn) {
  const dialog = part("Dialog"),
    paper = part("Paper"),
    ink = part("Ink"),
    reading = part("Reading");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const ease = "cubic-bezier(.18,.75,.2,1)",
    soft = "cubic-bezier(.38,.02,.18,1)";
  const settle = "cubic-bezier(.16,.85,.28,1.09)";
  const clamp = (x, low, high) => Math.min(high, Math.max(low, x));
  const effects = new Set(),
    timers = new Set();
  let swipe, held, recent;

  function animate(el, frames, duration, easing = ease, delay = 0, fill = "backwards") {
    if (reduced.matches) return;
    const effect = el.animate(frames, { duration, easing, delay, fill });
    effects.add(effect);
    effect.onfinish = () => {
      if (fill !== "forwards") effects.delete(effect);
    };
  }
  function later(fn, ms) {
    const id = setTimeout(() => {
      timers.delete(id);
      fn();
    }, ms);
    timers.add(id);
  }
  function removeEnvelope() {
    part("Float")?.remove();
    part("Pocket")?.remove();
  }
  function stop() {
    timers.forEach(clearTimeout);
    timers.clear();
    effects.forEach((effect) => effect.cancel());
    effects.clear();
    removeEnvelope();
    paper.querySelector(".old")?.remove();
    paper.style.visibility = "";
    const restore = paper.inert && dialog.open;
    paper.inert = false;
    if (restore) paper.focus({ preventScroll: true });
    ink.style.transform = "";
    swipe = held = null;
  }
  function enter(fresh) {
    if (fresh) animate(part("Shade"), [{ opacity: 0 }, { opacity: 1 }], 415);
    animate(
      paper,
      [
        { transform: "translateY(25px) scale(.955)", opacity: 0 },
        { transform: "none", opacity: 1 },
      ],
      330,
    );
    animate(
      part("Actions"),
      [
        { opacity: 0, transform: "translateY(8px)" },
        { opacity: 1, transform: "none" },
      ],
      245,
      ease,
      65,
    );
  }
  function leave(finish) {
    if (reduced.matches || paper.inert) return finish();
    stop();
    paper.inert = true;
    animate(paper, [{ opacity: 1, transform: "none" },
      { opacity: 0, transform: "translateY(6%) scale(.955)" }], 180, soft, 0, "forwards");
    animate(part("Shade"), [{ opacity: 1 }, { opacity: 0 }], 180, soft, 0, "forwards");
    later(finish, 180);
  }
  function envelope() {
    const base = document.createElement("div"),
      flight = document.createElement("div");
    const pocket = document.createElement("div");
    base.id = "letterFloat";
    flight.id = "letterFlight";
    flight.dataset.letterSkin = dialog.dataset.letterSkin;
    flight.innerHTML = '<span class="inside"></span><span class="face"></span><span class="flap"></span>';
    pocket.id = "letterPocket";
    pocket.className = "letter-sample";
    pocket.dataset.letterSkin = dialog.dataset.letterSkin;
    base.setAttribute("aria-hidden", "true");
    pocket.setAttribute("aria-hidden", "true");
    base.append(flight);
    dialog.append(base, pocket);
    const target = base.getBoundingClientRect(),
      sheet = paper.getBoundingClientRect();
    const width = (target.width * 0.9) / sheet.width,
      height = (target.height * 0.85) / sheet.height;
    const top = target.top + target.height * 0.47 - innerHeight / 2;
    const pose = (y, angle = 0) => `translateY(${y}px) rotate(${angle}deg) scale(${width}, ${height})`;
    return {
      base,
      flight,
      pocket,
      target,
      inside: pose(top),
      outside: pose(top - target.height * 0.69, -0.75),
    };
  }
  // One curved path shared by position, rotation and size. Animating transforms keeps layout stable.
  function trajectory(start, target) {
    const dx = start.x - innerWidth / 2,
      dy = start.y - innerHeight * 0.56;
    const scale = Math.min(0.84, start.width / target.width);
    const bend = clamp(Math.abs(dx) * 0.23 + 34, 27, innerHeight * 0.133);
    return Array.from({ length: 33 }, (_, i) => {
      const t = i / 32,
        arc = Math.sin(t * Math.PI),
        side = arc * Math.sign(dx || 1);
      const x = (1 - t) * dx + side * Math.max(12, Math.abs(dy) * 0.12);
      const y = (1 - t) * dy - arc * bend;
      const angle = start.angle * (1 - t) + side * 9;
      const size = scale + (1 - scale) * (t + 0.11 * arc * t);
      return { transform: `translate3d(${x}px,${y}px,0) rotate(${angle}deg) scale(${size})` };
    });
  }
  function origin(source) {
    if (!source || reduced.matches) return;
    const box = source.getBoundingClientRect();
    if (!box.width) return;
    const matrix = new DOMMatrix(getComputedStyle(source).transform);
    return {
      x: box.left + box.width / 2,
      y: box.top + box.height / 2,
      angle: (Math.atan2(matrix.b, matrix.a) * 180) / Math.PI,
      width: source.offsetWidth * Math.hypot(matrix.a, matrix.b),
    };
  }
  function open(start, fresh) {
    if (!start) return enter(fresh);
    const { base, flight, pocket, target, inside, outside } = envelope();
    const rise = fresh ? 465 : 290,
      draw = rise + 169;
    if (fresh) animate(part("Shade"), [{ opacity: 0 }, { opacity: 1 }], 415);
    animate(base, trajectory(start, target), rise, "cubic-bezier(.26,.04,.14,1.08)");
    later(() => flight.classList.add("open"), rise - 55);
    // The real paper passes between two layers sampled from the same envelope.
    animate(paper, [{ opacity: 0 }, { opacity: 0, offset: 0.93 }, { opacity: 1 }], draw, "linear");
    animate(
      paper,
      [
        { transform: inside, boxShadow: "none", easing: soft },
        { transform: outside, offset: 0.49, boxShadow: "0 -2px 8px #573c2a26", easing: ease },
        { transform: "translateY(-4px) scale(1.007)", offset: 0.84, easing: ease },
        { transform: "none" },
      ],
      640,
      "linear",
      draw,
    );
    animate(pocket, [{ opacity: 0 }, { opacity: 0 }], draw - 32);
    for (const layer of [base, pocket])
      animate(
        layer,
        [
          { transform: "none", opacity: 1 },
          { transform: "translateY(29%) rotate(1deg)", opacity: 1, offset: 0.65 },
          { transform: "translateY(60%) rotate(1.2deg)", opacity: 0 },
        ],
        355,
        "linear",
        draw,
        "forwards",
      );
    paper.inert = true;
    later(() => {
      paper.inert = false;
      paper.focus({ preventScroll: true });
    }, draw + 275);
    later(removeEnvelope, draw + 385);
    const reveal = [
      ink.firstElementChild,
      part("Title"),
      part("Text"),
      ink.lastElementChild,
      part("Actions"),
      part("Close"),
    ];
    reveal.forEach((el, i) =>
      animate(
        el,
        [
          { opacity: 0, transform: "translateY(6px)" },
          { opacity: 1, transform: "none" },
        ],
        180,
        ease,
        draw + 171 + 31 * i,
      ),
    );
  }
  function deliver(finish) {
    if (reduced.matches) return finish();
    paper.inert = true;
    const { base, flight, pocket, inside, outside } = envelope();
    flight.classList.add("open");
    for (const el of [base, pocket]) {
      animate(
        el,
        [
          { transform: "translateY(200%)", opacity: 0 },
          { transform: "none", opacity: 1 },
        ],
        345,
      );
      animate(
        el,
        [
          { transform: "none", opacity: 1 },
          { transform: "translateY(-28%) rotate(-3deg) scale(.92)", opacity: 1, offset: 0.32 },
          { transform: "translate(50%,-190%) rotate(17deg) scale(.47)", opacity: 0 },
        ],
        300,
        "cubic-bezier(.38,0,.84,.52)",
        895,
        "forwards",
      );
    }
    animate(
      paper,
      [{ transform: "none" }, { transform: outside, offset: 0.55 }, { transform: inside }],
      540,
      soft,
      0,
      "forwards",
    );
    for (const el of [part("Form"), part("Close"), part("Actions")])
      animate(el, [{ opacity: 1 }, { opacity: 0 }], 200, ease, 0, "forwards");
    later(() => {
      flight.classList.remove("open");
      paper.style.visibility = "hidden";
    }, 520);
    later(finish, 1140);
  }
  function confirm() {
    animate(
      part("Done").querySelector(".seal"),
      [
        { transform: "scale(1.5) rotate(-18deg)", opacity: 0 },
        { transform: "none", opacity: 1 },
      ],
      325,
      settle,
      50,
    );
  }
  function stagger(button, i) {
    if (i < 12)
      animate(
        button,
        [
          { opacity: 0, transform: "translateY(13px) scale(.97)" },
          { opacity: 1, transform: "none" },
        ],
        310,
        ease,
        38 * i + 30,
      );
  }
  function flip(dir, offset) {
    if (reduced.matches) return;
    const old = ink.cloneNode(true);
    old.removeAttribute("id");
    old.removeAttribute("aria-live");
    old.querySelectorAll("[id]").forEach((el) => {
      el.dataset.copy = el.id;
      el.removeAttribute("id");
    });
    old.className = "old";
    old.setAttribute("aria-hidden", "true");
    // Clip the departing text to the visible reading area, including a scrolled long letter.
    const area = reading.getBoundingClientRect(),
      box = paper.getBoundingClientRect();
    Object.assign(old.style, {
      top: area.top - box.top + "px",
      left: area.left - box.left + "px",
      width: area.width + "px",
      height: area.height + "px",
    });
    paper.append(old);
    old.scrollTop = reading.scrollTop;
    animate(
      old,
      [
        { opacity: 1, transform: `translateX(${offset}px)` },
        { opacity: 0, transform: `translateX(${-dir * 20}%) rotate(${-dir * 4}deg)` },
      ],
      206,
      soft,
    );
    later(() => old.remove(), 195);
    animate(
      ink,
      [
        {
          transform: `perspective(1000px) translateX(${dir * 22}%) rotateY(${dir * -14}deg) rotate(${dir * 2}deg)`,
          opacity: 0,
        },
        { transform: "none", opacity: 1 },
      ],
      365,
      ease,
      78,
    );
    animate(
      part("Next").querySelector("i"),
      [{ transform: "none" }, { transform: "translateX(40%)" }, { transform: "none" }],
      320,
    );
  }

  reading.onpointerdown = (e) => {
    if (e.button !== 0 || !e.isPrimary || part("Next").hidden) return;
    swipe = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0 };
    reading.setPointerCapture(e.pointerId);
  };
  reading.onpointermove = (e) => {
    if (swipe?.id !== e.pointerId) return;
    const dx = e.clientX - swipe.x,
      dy = e.clientY - swipe.y;
    if (!swipe.dx && (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(dy) * 1.35)) return;
    swipe.dx = dx;
    if (!reduced.matches)
      ink.style.transform = `translateX(${clamp(dx * 0.52, -126, 126)}px) rotate(${clamp(dx * 0.013, -3, 3)}deg)`;
  };
  reading.onpointerup =
    reading.onpointercancel =
    reading.onlostpointercapture =
      (e) => {
        if (swipe?.id !== e.pointerId) return;
        const { dx } = swipe;
        swipe = null;
        if (Math.abs(dx) > Math.min(60, innerWidth * 0.115) && e.type === "pointerup")
          turn(dx < 0 ? 1 : -1, clamp(dx * 0.52, -126, 126));
        else if (dx) {
          animate(ink, [{ transform: ink.style.transform }, { transform: "none" }], 245, settle);
          ink.style.transform = "";
        }
      };
  document.addEventListener("keydown", (e) => {
    if (dialog.open && !reading.hidden && !paper.inert && ["ArrowRight", "ArrowLeft"].includes(e.key)) {
      e.preventDefault();
      turn(e.key === "ArrowRight" ? 1 : -1, 0);
    }
  });

  function pulse(e) {
    const button = e.target.closest("button:not(:disabled)");
    if (!button || reduced.matches || !e.isPrimary || e.button) return;
    const node = document.createElement("i");
    node.className = "letter-pulse";
    node.style.left = e.clientX + "px";
    node.style.top = e.clientY + "px";
    if (dialog.open && !button.classList.contains("primary")) node.style.borderColor = "#aa833b99";
    (dialog.open ? dialog : document.body).append(node);
    const a = node.animate(
      [
        { opacity: 0.95, transform: "scale(.18)" },
        { opacity: 0.58, transform: "scale(.68)", offset: 0.38 },
        { opacity: 0, transform: "scale(1.28)" },
      ],
      { duration: 410, easing: ease },
    );
    a.onfinish = a.oncancel = () => node.remove();
  }
  part("Sky").addEventListener("pointerdown", pulse);
  // Some touchscreens omit click immediately after a flick. Only handle letter actions;
  // keyboard, mouse and all other player controls retain their native event handling.
  for (const root of [dialog, part("Read"), part("Write")]) {
    root.addEventListener("pointerdown", (e) => {
      pulse(e);
      const key = e.target.closest("button:not(:disabled)");
      if (e.pointerType !== "touch" || !e.isPrimary || !key) return;
      e.preventDefault();
      held = { key, x: e.clientX, y: e.clientY, id: e.pointerId };
    });
    root.addEventListener("pointercancel", (e) => {
      if (held?.id === e.pointerId) held = null;
    });
    root.addEventListener("pointermove", (e) => {
      if (held?.id === e.pointerId && Math.hypot(e.clientX - held.x, e.clientY - held.y) > 15)
        held.moved = true;
    });
    root.addEventListener("pointerup", (e) => {
      if (held?.id !== e.pointerId) return;
      const action = held;
      held = null;
      recent = { at: performance.now(), id: e.pointerId, x: e.clientX, y: e.clientY };
      if (
        !action.moved &&
        action.key.isConnected &&
        document.elementFromPoint(e.clientX, e.clientY)?.closest("button") === action.key
      )
        action.key.click();
    });
  }
  // A touch released over "Back" can generate a second click on the underlying
  // player after the dialog closes. Consume only the same touch event.
  document.addEventListener("click", e => {
    if (!recent || !e.detail || e.pointerType !== "touch" || e.pointerId !== recent.id) return;
    if (performance.now() - recent.at < 440 && Math.hypot(e.clientX - recent.x, e.clientY - recent.y) < 20) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
    recent = null;
  }, true);
  return { stop, origin, open, enter, leave, flip, stagger, deliver, confirm };
};
