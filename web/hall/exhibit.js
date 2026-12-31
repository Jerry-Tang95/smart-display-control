// Gesture layers for the local exhibit. All positions refer to the fixed AI artwork.
// No landmark data from visitors is used by the portrait navigator.
(() => {
  "use strict";
  const G = window.Guangda;
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const chapters = ["面部图谱", "立体观察", "走进广大"];
  const areas = [
    ["brow", 0.639, 0.237, "额部表情", "观察抬眉与放松时，额部线条的细微变化。", 4],
    ["eyes", 0.672, 0.342, "眼周神采", "从睁眼到闭眼，留意上睑与眼尾的线条。", 2],
    ["nose", 0.597, 0.427, "鼻部线条", "沿着鼻背向下，观察鼻尖与侧脸的衔接。", 3],
    ["cheek", 0.685, 0.433, "颧颊起伏", "换一个角度，看颧弓与面颊的明暗交界。", 0],
    ["skin", 0.735, 0.49, "肌肤纹理", "在两束不同的光下，观察同一处面颊。", 6],
    ["jaw", 0.715, 0.579, "下颌轮廓", "从耳下到下巴，顺着光影看下颌缘的转折。", 1],
    ["chin", 0.65, 0.638, "颏部形态", "从正面到侧面，观察下巴与嘴唇的位置关系。", 0],
  ];
  const home = (view, config) => {
    const { b, photo, pill, icon } = G.ui;
    const n = view.slide || 0;
    const air = config.camera && location.protocol !== "file:";
    const scene = !n
      ? `
      ${photo({ art: "cover" }, "g-hero-pic")}
      <div class="g-shade"></div>
      <div class="gx-lens" aria-hidden="true">
        <svg class="gx-thread" aria-hidden="true" width="100%" height="100%">
          <defs><linearGradient id="gx-thread-tint" x1="0" x2="1">
            <stop stop-color="#e6dbac" stop-opacity=".36"/><stop offset="45%" stop-color="#acebdd"/>
            <stop offset="100%" stop-color="#ffe8b1"/>
          </linearGradient></defs>
          <path/><path/><path/><path/>
        </svg>
        <div class="gx-rim"><div class="gx-glass"><img draggable="false" src="${G.base}art/cover.webp" alt=""></div>
          <i></i><span></span></div>
        <div class="gx-tip">${icon("hand")} 拖动光圈</div>
      </div>
      <div class="gx-lead">
        <div class="gx-focus" aria-live="polite"></div>
        <div class="gx-scale">
          <div class="gx-groove"><i></i></div>
          <div class="gx-stops">${areas.map(([id]) => `<span>${G.regions[id]}</span>`).join("")}</div>
          <input aria-label="滑动选择面部位置" type="range" min="0" max="6" step="1" />
        </div>
        <div class="gx-paths"></div>
        <div class="gx-actions">${pill("model", "3D 立体展台", "box")}
        ${pill("browse", air ? "隔空导览" : "展厅图册", air ? "hand" : "book-open")}</div>
      </div>`
      : n === 1
        ? `
      <div class="gx-orb"><div></div><canvas aria-label="拖动旋转立体头像，双指缩放"></canvas></div>
      <div class="gx-lead">
        <div class="g-kicker">形态与结构　 /　 3D</div><h1>立体观察</h1>
        <p>拖动转身，双指放大。沿刻度从左侧看到右侧。</p>
        <div class="gx-yaw"><input aria-label="转动头模角度" type="range" min="-180" max="180" value="-34">
          <span>左侧</span><output>−34°</output><span>右侧</span></div>
        <div class="gx-actions">${pill("model", "进入立体展台", "box", "gold")}${pill("projects", "项目介绍", "layers")}</div>
      </div>`
        : `${photo({ art: "city" }, "g-hero-pic")}<div class="g-shade"></div>
      <div class="gx-lead"><div class="g-kicker">广州　 /　 荔湾</div>
      <h1>走进广大</h1><p>从西湾路开始，认识医院与四个科室。</p>
      <div class="gx-actions">${pill("hospital", "医院介绍", "landmark", "gold")}${pill("doctors", "医生团队", "stethoscope")}</div></div>`;
    return `<div class="g-hero gx-scene gx-chapter${n}">${scene}
      <div class="gx-tabs">${chapters.map((name, i) => b("chapter:" + i, `<i>0${i + 1}</i>${name}`, "", `aria-pressed="${n === i}"`)).join("")}</div>
      <span class="g-credit">${["AI 形象示意", "通用三维雕塑", "AI 城市意境图"][n]}</span>
    </div>`;
  };
  function pathways(ctx, region) {
    const { h, b, photo, icon } = G.ui;
    const [id, , , , , topic] = region;
    const options = ctx.catalog.projects.filter((c) => c.regions?.includes(id));
    const published = options.filter((c) => !c.sample);
    const pool = published.length ? published : options;
    const focus = (id === "chin" && pool.find((c) => c.jaw_groups?.includes("genioplasty"))) ||
      pool.find((c) => c.topic === topic) || pool[0];
    const dept = focus?.department;
    const groups = id === "chin" && focus?.jaw_groups?.includes("genioplasty")
      ? ["genioplasty"]
      : focus?.jaw_groups || [];
    const shared = (card) => groups.find((group) => card?.jaw_groups?.includes(group));
    function shortcut(kind) {
      if (!focus || kind === "projects") return focus;
      const linked = ctx.linked(focus, kind);
      if (linked.length) return linked.find(shared) || linked[0];
      // Unlinked items must share the specialty and provenance. When there
      // is no suitable card, offer the section instead of guessing a person.
      const candidates = ctx.catalog[kind].filter((c) =>
        c.department === dept && !!c.sample === !!focus.sample && (!groups.length || shared(c)),
      );
      return candidates.find((c) => c.topic === topic) || candidates[0];
    }
    const shortcuts = ["cases", "projects", "doctors"]
      .map((kind, i) => {
        const entry = shortcut(kind);
        const group = groups.length === 1 && shared(entry);
        const action = !entry
          ? "section:" + kind
          : kind === "projects"
            ? "atlas:" + id
            : "direct:" + kind + ":" + entry.id + (group ? ":" + group : "");
        const title = entry ? entry.title : G.sections[kind][0];
        return b(
          action,
          `${entry ? photo(entry.media[0], "", "", true) : icon(G.sections[kind][1])}
        <span><small>${["案例", "项目", "医生"][i]}${entry?.sample ? " · 示意" : ""}</small>
        <strong>${h(title)}</strong></span>${icon("arrow-up-right")}`,
          "gx-path",
        );
      })
      .join("");
    return { shortcuts, department: G.departments[dept] || "面部图谱" };
  }

  // Flex the connecting curves towards the moving lens, with progressively
  // slower followers. No active animation frame when the portrait rests.
  function filament(hero, scale) {
    const paths = [...hero.querySelectorAll(".gx-thread path")];
    let origin, destination, frame, previous;
    const nodes = paths.map(() => ({ x: 0, y: 0 }));
    function animate(time) {
      const dt = Math.min(48, time - previous);
      previous = time;
      const [x, y] = destination,
        [u, v] = origin;
      const horizontal = x - u > Math.abs(v - y) * 0.38;
      let pending = false;
      nodes.forEach((node, i) => {
        const rate = 1 - Math.exp(-dt / (27 + i * 37));
        node.x += (x - node.x) * rate;
        node.y += (y - node.y) * rate;
        const bend = (i - 1.5) * 8;
        const a = horizontal ? [u + (x - u) * 0.48, v + bend] : [u + bend, v + (y - v) * 0.4];
        const b = horizontal
          ? [node.x - (x - u) * 0.33, node.y + bend * 1.6]
          : [node.x + bend * 1.6, node.y - (y - v) * 0.4];
        paths[i].setAttribute("d", `M${u},${v} C${a} ${b} ${x},${y}`);
        if (Math.abs(x - node.x) + Math.abs(y - node.y) > 0.45) pending = true;
      });
      frame = pending ? requestAnimationFrame(animate) : 0;
    }
    return {
      aim(x, y, r) {
        if (reduced()) return;
        const rect = scale.getBoundingClientRect();
        const horizontal = rect.right < x - r;
        origin = horizontal ? [rect.right, rect.y] : [rect.left + rect.width * 0.84, rect.y];
        const angle = Math.atan2(origin[1] - y, origin[0] - x);
        destination = [x + Math.cos(angle) * r, y + Math.sin(angle) * r];
        if (!frame) {
          if (!previous)
            nodes.forEach((p) => {
              p.x = x;
              p.y = y;
            });
          previous = performance.now();
          frame = requestAnimationFrame(animate);
        }
      },
      stop() {
        cancelAnimationFrame(frame);
        frame = 0;
      },
    };
  }
  function portrait(hero, ctx) {
    const { clamp } = G.ui;
    const q = (s) => hero.querySelector(s);
    const lens = q(".gx-lens"),
      rim = q(".gx-rim"),
      zoom = q(".gx-glass img");
    const scale = q(".gx-scale"),
      slider = q("input"),
      photo = q(".g-hero-pic");
    const thread = filament(hero, scale);
    const page = edgePreview(hero, ctx, false);
    let index = -1,
      points = [],
      box,
      diameter,
      factor = 1.55,
      pinch = 0,
      swiping = false;
    const fingers = new Map();
    const dots = areas.map((_, i) => {
      const dot = document.createElement("i");
      dot.className = "gx-dot";
      dot.dataset.index = i;
      lens.append(dot);
      return dot;
    });
    function magnify(x, y, value) {
      zoom.style.width = box.w * value + "px";
      zoom.style.height = box.h * value + "px";
      zoom.style.transform = `translate3d(${diameter / 2 - (x - box.x) * value}px,${diameter / 2 - (y - box.y) * value}px,0)`;
    }
    function position(x, y) {
      rim.style.transform = `translate3d(${x - diameter / 2}px,${y - diameter / 2}px,0)`;
      magnify(x, y, factor);
      if (hero.classList.contains("gx-tracking")) thread.aim(x, y, diameter * 0.55);
    }
    function choose(next, snap = true) {
      if (index !== next) {
        index = ctx.view.region = next;
        const area = areas[next],
          data = pathways(ctx, area);
        q(".gx-focus").innerHTML = `<div class="g-kicker">${data.department}　 /　 面部图谱</div>
          <h1>${area[3].slice(0, 2)}<span>${area[3].slice(2)}</span></h1><p>${area[4]}</p>`;
        q(".gx-paths").innerHTML = data.shortcuts;
        dots.forEach((dot, i) => dot.classList.toggle("chosen", i === index));
        scale.querySelectorAll(".gx-stops span").forEach((s, i) => s.classList.toggle("on", i === index));
        scale.style.setProperty("--step", next / 6);
        slider.value = next;
        slider.setAttribute("aria-valuetext", G.regions[area[0]]);
        hero.dataset.region = area[0];
      }
      if (snap && points[index]) position(...points[index]);
    }
    function layout() {
      const w = photo.clientWidth,
        h = photo.clientHeight;
      const ratio = Math.max(w / 1672, h / 941);
      const compact = matchMedia("(max-aspect-ratio: 4/5), (max-width: 640px)").matches;
      box = {
        w: 1672 * ratio,
        h: 941 * ratio,
        x: (w - 1672 * ratio) * (compact ? 0.8 : 0.655),
        y: (h - 941 * ratio) * 0.365,
      };
      const img = q(".g-hero-pic img");
      Object.assign(img.style, {
        width: box.w + "px",
        height: box.h + "px",
        left: box.x + "px",
        top: box.y + "px",
      });
      diameter = rim.offsetWidth;
      points = areas.map(([, x, y], i) => {
        const pos = [box.x + x * box.w, box.y + y * box.h];
        dots[i].style.left = pos[0] + "px";
        dots[i].style.top = pos[1] + "px";
        return pos;
      });
      if (index >= 0) position(...points[index]);
    }
    const size = new ResizeObserver(layout);
    size.observe(photo);
    layout();
    choose(ctx.view.region ?? 5);
    function pick(x, y) {
      let nearest = 0,
        distance = Infinity;
      points.forEach(([u, v], i) => {
        const d = (x - u) ** 2 + (y - v) ** 2;
        if (d < distance) {
          distance = d;
          nearest = i;
        }
      });
      return [nearest, Math.sqrt(distance)];
    }
    const span = () => {
      const [a, b] = [...fingers.values()];
      return Math.hypot(a.x - b.x, a.y - b.y);
    };
    const engage = (on) => {
      hero.classList.toggle("gx-tracking", on);
      hero.classList.add("gx-used");
      if (!on) thread.stop();
    };
    slider.oninput = () => {
      ctx.touch();
      engage(true);
      choose(+slider.value);
    };
    slider.onpointerup = slider.onpointercancel = slider.onblur = slider.onkeyup = () => engage(false);
    let anchor,
      pinched = false;
    hero.onpointerdown = (e) => {
      if (e.button !== 0 || e.target.closest("button,input,.gx-scale,.gx-tabs")) return;
      const { clientX: x, clientY: y } = e;
      if (!fingers.size) {
        anchor = { x, y };
        pinched = false;
        swiping = pick(x, y)[1] > Math.max(diameter * 0.85, box.w * 0.063);
      }
      fingers.set(e.pointerId, { x, y });
      hero.setPointerCapture(e.pointerId);
      if (fingers.size === 2) {
        pinched = true;
        page.cancel(true);
        swiping = false;
        pinch = span() || 1;
      }
      if (!swiping) {
        engage(true);
        move(e);
      }
    };
    function move(e) {
      if (!fingers.has(e.pointerId)) return;
      const x = e.clientX,
        y = e.clientY;
      ctx.touch();
      fingers.set(e.pointerId, { x, y });
      if (swiping) {
        const dx = x - anchor.x;
        if (Math.abs(dx) > Math.abs(y - anchor.y) * 1.2) page.pull(dx);
        else page.cancel(true);
        return;
      }
      let u = x,
        v = y;
      if (fingers.size === 2) {
        const [a, b] = [...fingers.values()];
        u = (a.x + b.x) / 2;
        v = (a.y + b.y) / 2;
        const d = span();
        factor = clamp((factor * d) / pinch, 1.08, 3);
        pinch = d || 1;
      }
      u = clamp(u, box.x + 0.56 * box.w, box.x + 0.804 * box.w);
      v = clamp(v, box.y + 0.17 * box.h, box.y + 0.69 * box.h);
      position(u, v);
      choose(pick(u, v)[0], false);
    }
    function release(e) {
      if (!fingers.delete(e.pointerId) || fingers.size) return;
      engage(false);
      choose(index);
      const dx = e.clientX - anchor.x,
        dy = e.clientY - anchor.y;
      const across = (swiping && Math.abs(dx) > 64) || Math.abs(dx) > hero.clientWidth * 0.31;
      if (!pinched && e.type === "pointerup" && across && Math.abs(dx) > Math.abs(dy) * 1.7)
        ctx.act("slide:" + (dx < 0 ? 1 : -1));
      else page.cancel();
    }
    hero.onpointermove = move;
    hero.onpointerup = hero.onpointercancel = hero.onlostpointercapture = release;
    return () => {
      size.disconnect();
      thread.stop();
    };
  }

  function spin(hero, ctx) {
    let scene,
      live = true;
    const canvas = hero.querySelector("canvas"),
      input = hero.querySelector("input");
    const output = hero.querySelector("output");
    const data = {
      yaw: -0.59,
      tilt: 0,
      zoom: 1.07,
      part: "surface",
      context: 0.6,
      contours: true,
      onPose({ yaw }) {
        const deg = Math.round((Math.atan2(Math.sin(yaw), Math.cos(yaw)) * 180) / Math.PI);
        input.value = deg;
        output.value = deg + "°";
        hero.style.setProperty("--azimuth", yaw + "rad");
      },
    };
    G.loadSculpture()
      .then(() => {
        if (!live) return;
        try {
          scene = G.model(canvas, data);
        } catch {
          scene = G.model(canvas, data, true);
        }
        canvas.addEventListener("pointermove", (e) => {
          if (e.buttons) ctx.touch();
        });
        input.oninput = () => {
          ctx.touch();
          data.yaw = (Number(input.value) * Math.PI) / 180;
          scene.paint();
        };
      })
      .catch(() => {
        if (live) hero.querySelector(".gx-orb").textContent = "立体模型暂时不可用，请返回面部图谱。";
      });
    return () => {
      live = false;
      scene?.dispose();
    };
  }

  function tray(pick) {
    const { b, icon, h, photo } = G.ui;
    return `<div class="gx-tray" role="status">${
      pick
        ? b(
            "pick:",
            photo(pick.media[0], "", "", true) + h(pick.title) + icon("x"),
            "gx-selection",
            'aria-label="取消已选卡片"',
          )
        : icon("panels-top-left")
    }<span>${pick ? "再向下拖一张，并排查看" : "下拉或长按任意两张卡片，并排查看"}</span></div>`;
  }
  function compare(cards, bookmarks) {
    const { b, h, pill, photo, icon } = G.ui;
    return `<section class="g-duo"><header><h1>并排查看</h1><span>按住拖动，同步放大</span></header>
      ${cards
        .map(
          (c) => `<article>
        <div class="g-frame">${photo(c.media[0], "", c.title, c.media[0].kind === "video")}
          ${c.sample ? '<span class="g-badge">AI 示意</span>' : ""}
        </div>
        <div class="gx-facts"><div class="gx-duo-title"><div><small>${h(G.departments[c.department])}</small><h2>${h(c.title)}</h2></div>
          ${b("saveCard:" + c.id, icon(bookmarks.has(c) ? "bookmark-check" : "bookmark"), "g-round", `aria-label="收藏${h(c.title)}" aria-pressed="${bookmarks.has(c)}"`)}</div>
        <p>${h(c.subtitle)}</p>${pill("direct:" + c.kind + ":" + c.id, "查看详情", "arrow-up-right")}</div>
      </article>`,
        )
        .join("")}
      <small>${cards.some((c) => c.sample) ? "AI 示意仅用于导览。" : ""}图片按画面相对位置同步，实际比例与拍摄角度可能不同。</small>
    </section>`;
  }
  // Capture geometry only, never a snapshot or a copy of a visitor's screen.
  // The route and the paired-screen report change synchronously. Transitions
  // run on the destination, so interrupting one cannot open an older item.
  function journey(main, from, to, step, previewGroup) {
    if (reduced() || from.page !== to.page || from.full || to.full) return;
    const q = (selector) => main.querySelector(selector);
    const entrance = { duration: 420, easing: "cubic-bezier(.16,.82,.22,1)" };
    if (step && q(".g-tiles")) {
      const old = q(".g-tiles");
      const extent = old.clientWidth + (parseFloat(getComputedStyle(old).columnGap) || 0);
      const offset = old.firstElementChild.style.translate || "0px";
      const distance = q(".gx-incoming")?.style.translate || step * extent + "px";
      const outgoing = previewGroup(0);
      return () => {
        const row = q(".g-tiles");
        if (!row) return;
        row.parentElement.style.animation = "none";
        row.getAnimations({ subtree: true }).forEach((a) => a.cancel());
        row.classList.add("gx-sliding");
        for (const card of row.children) {
          card.animate([{ translate: distance }, { translate: "0px" }], { ...entrance, id: "hall-turn" });
        }
        // Keep the trailing edge visible until the arriving row fills the stage.
        // This is inert thumbnail markup, with no live controls or media players.
        row.insertAdjacentHTML("beforeend", outgoing);
        const trailing = row.lastElementChild;
        trailing.classList.add("gx-outgoing");
        const turn = trailing.animate([{ translate: offset }, { translate: -step * extent + "px" }], {
          ...entrance, fill: "forwards",
        });
        turn.onfinish = () => {
          if (!trailing.isConnected) return;
          trailing.remove();
          row.classList.remove("gx-sliding");
        };
      };
    }
    if (step && from.detail !== undefined && to.detail !== undefined) {
      return () => {
        q(".g-viewport")?.animate([{ translate: `${step * 10}%`, opacity: .4 }, { translate: "0px", opacity: 1 }], entrance);
      };
    }
    const opening = to.detail !== undefined;
    if (opening === (from.detail !== undefined)) return;
    const id = opening ? to.detail : from.detail;
    const tile = `[data-g="detail:${id}"]`;
    const source = q(opening ? tile : ".g-viewport");
    if (!source || source.querySelector("video")) return;
    const rect = source.getBoundingClientRect();
    return () => {
      const target = q(opening ? ".g-viewport" : tile);
      if (!target || target.querySelector("video")) return;
      target.getAnimations().forEach((a) => a.cancel());
      main.firstElementChild.style.animation = "none";
      const dest = target.getBoundingClientRect();
      if (!dest.width || !dest.height || dest.top > innerHeight || dest.bottom < 0) return;
      // Keep the returning card inside the list, clear of filters and the tray.
      const area = (opening ? main : target.parentElement).getBoundingClientRect();
      const scale = G.ui.clamp(Math.min(rect.width / dest.width, rect.height / dest.height), 0.4, opening ? 1.1 : 1);
      const shift = (origin, edge, size, start, end) => {
        const radius = size * scale / 2;
        return G.ui.clamp(origin, start + radius, end - radius) - edge - size / 2;
      };
      const x = shift(rect.x + rect.width / 2, dest.x, dest.width, area.left, area.right);
      const y = shift(rect.y + rect.height / 2, dest.y, dest.height, area.top, area.bottom);
      target.animate([
        { transform: `translate(${x}px,${y}px) scale(${scale})`, opacity: .72 },
        { transform: "none", opacity: 1 },
      ], { ...entrance, id: "hall-focus" });
      if (opening) {
        q(".g-detail article").animate([{ opacity: .25, translate: "0 1em" }, { opacity: 1, translate: "0px" }], entrance);
      } else {
        target.animate([{ boxShadow: "0 0 0 2px #f3d9a8" }, { boxShadow: "0 0 0 2px #f3d9a800" }], {
          duration: 1050,
          easing: "ease-in",
        });
      }
    };
  }
  function deck(row, ctx) {
    const tray = row.parentElement.querySelector(".gx-tray");
    const paged = !!row.parentElement.querySelector(".g-pager");
    let timer, drag, incoming, direction, returnSlide;
    const cards = [...row.children];
    function resetSlide() {
      returnSlide?.cancel();
      incoming?.remove();
      row.querySelector(".gx-outgoing")?.remove();
      returnSlide = incoming = null;
      row.classList.remove("gx-sliding");
      for (const card of cards) {
        card.style.translate = "";
        card.getAnimations().forEach((a) => {
          if (a.id === "hall-turn") a.cancel();
        });
      }
    }
    function slide(dx) {
      const dir = dx < 0 ? 1 : -1;
      if (paged && (!incoming || direction !== dir)) {
        incoming?.remove();
        row.insertAdjacentHTML("beforeend", ctx.previewGroup(dir));
        incoming = row.lastElementChild;
        incoming.classList.add("gx-incoming");
        direction = dir;
      }
      const limit = paged ? drag.width : Math.min(48, drag.width * .08);
      const shift = -dir * limit * Math.tanh(Math.abs(dx) / limit);
      for (const card of cards) card.style.translate = shift + "px";
      if (incoming) incoming.style.translate = shift + dir * (drag.width + drag.gap) + "px";
    }
    function rebound() {
      if (reduced()) return resetSlide();
      const options = { duration: 350, easing: "cubic-bezier(.15,.85,.2,1.09)", id: "hall-turn" };
      for (const card of cards) {
        const translate = card.style.translate;
        card.style.translate = "";
        returnSlide = card.animate([{ translate }, { translate: "0px" }], options);
      }
      if (incoming) {
        const translate = incoming.style.translate;
        incoming.style.translate = direction * 101 + "%";
        incoming.animate([{ translate }, { translate: incoming.style.translate }], options);
      }
      returnSlide.onfinish = resetSlide;
    }
    function drop(card) {
      ctx.act("pick:" + card.dataset.g.split(":")[1]);
    }
    cards.forEach((card, i) => {
      const selected = ctx.view.pick === +card.dataset.g.split(":")[1];
      if (selected) card.classList.add("gx-chosen");
      if (!reduced())
        card.animate(
          [
            { opacity: 0, transform: "translateY(3.2vh) scale(.97)" },
            { opacity: 1, transform: "none" },
          ],
          { duration: 430, delay: i * 56, easing: "cubic-bezier(.14,.79,.23,1)", fill: "backwards" },
        );
      card.onkeydown = (e) => {
        if (tray && e.key === " " && !e.repeat) {
          e.preventDefault();
          drop(card);
        }
      };
      card.onpointerdown = (e) => {
        if (e.button !== 0 || !e.isPrimary) return;
        resetSlide();
        card.getAnimations().forEach((a) => a.cancel());
        drag = {
          card, id: e.pointerId, x: e.clientX, y: e.clientY,
          width: Math.max(1, row.clientWidth), gap: parseFloat(getComputedStyle(row).columnGap) || 0,
        };
        card.setPointerCapture(e.pointerId);
        card.onclick = null;
        if (tray)
          timer = setTimeout(() => {
            if (drag?.card === card) drop(card);
          }, 520);
      };
      card.onpointermove = (e) => {
        if (!drag || drag.id !== e.pointerId) return;
        const dx = e.clientX - drag.x,
          dy = e.clientY - drag.y;
        if (!drag.axis && Math.hypot(dx, dy) < 9) return;
        clearTimeout(timer);
        ctx.touch();
        card.onclick = (ev) => {
          if (!ev.detail) return;
          ev.preventDefault();
          ev.stopPropagation();
          card.onclick = null;
        };
        drag.axis ||= Math.abs(dx) > Math.abs(dy) ? "x" : "y";
        if (drag.axis === "x") {
          row.classList.add("gx-sliding");
          slide(dx);
        } else if (tray) {
          const progress = Math.tanh(Math.max(0, dy) / 72);
          card.classList.add("gx-drag");
          card.style.transform = `translate3d(${dx * 0.25}px,${dy * 0.6}px,0) rotate(${progress * 2}deg) scale(${1 - progress * 0.18})`;
          tray.classList.toggle("gx-ready", dy > 38);
        }
      };
      card.onpointercancel =
        card.onlostpointercapture =
        card.onpointerup =
          (e) => {
            if (!drag || drag.id !== e.pointerId) return;
            const dx = e.clientX - drag.x,
              dy = e.clientY - drag.y,
              axis = drag.axis;
            clearTimeout(timer);
            drag = null;
            const from = card.style.transform;
            card.classList.remove("gx-drag");
            tray?.classList.remove("gx-ready");
            card.style.transform = "";
            if (e.type === "pointerup") {
              if (axis === "x" && Math.abs(dx) > 55 && paged)
                return ctx.step(dx < 0 ? 1 : -1);
              if (axis === "y" && dy > 38 && tray) return drop(card);
            }
            if (axis === "x") return rebound();
            if (from && !reduced())
              card.animate([{ transform: from }, { transform: "none" }], {
                duration: 410,
                easing: "cubic-bezier(.18,.94,.26,1.22)",
              });
          };
    });
    return () => {
      clearTimeout(timer);
      returnSlide?.cancel();
    };
  }
  function synchronize(pair, ctx) {
    const frames = [...pair.querySelectorAll(".g-frame")];
    const fingers = new Map();
    if (pair.classList.contains("g-pair")) {
      const hint = document.createElement("span");
      hint.className = "gx-zoom-hint";
      hint.textContent = "按住拖动 · 同步放大";
      pair.append(hint);
    }
    let zoom = 2,
      distance = 0;
    function draw() {
      const [a, b] = [...fingers.values()];
      if (!a) {
        pair.classList.remove("gx-magnifying");
        return;
      }
      let { x, y } = a;
      if (b) {
        const span = Math.hypot(a.px - b.px, a.py - b.py);
        if (distance) zoom = G.ui.clamp((zoom * span) / distance, 1.1, 4);
        distance = span;
        if (a.frame === b.frame) {
          x = (x + b.x) / 2;
          y = (y + b.y) / 2;
        }
      } else distance = 0;
      pair.style.setProperty("--px", x * 100 + "%");
      pair.style.setProperty("--py", y * 100 + "%");
      pair.style.setProperty("--magnification", zoom);
      pair.classList.add("gx-magnifying");
    }
    frames.forEach((frame) => {
      const reticle = document.createElement("span");
      reticle.className = "gx-target";
      frame.append(reticle);
      const move = (e) => {
        const r = frame.getBoundingClientRect();
        fingers.set(e.pointerId, {
          frame,
          x: G.ui.clamp((e.clientX - r.left) / r.width, 0, 1),
          y: G.ui.clamp((e.clientY - r.top) / r.height, 0, 1),
          px: e.clientX,
          py: e.clientY,
        });
        ctx.touch();
        draw();
      };
      frame.onpointerdown = (e) => {
        if (e.button !== 0) return;
        G.ui.originals(pair);
        frame.setPointerCapture(e.pointerId);
        move(e);
      };
      frame.onpointermove = (e) => {
        if (fingers.has(e.pointerId)) move(e);
      };
      frame.onpointerup =
        frame.onpointercancel =
        frame.onlostpointercapture =
          (e) => {
            if (fingers.delete(e.pointerId)) draw();
          };
    });
  }

  function explore(plane, ctx) {
    const marks = [...plane.querySelectorAll(".g-beacon")];
    let active;
    function seek(e) {
      if (e.pointerId !== active) return;
      let best,
        dist = Infinity;
      marks.forEach((m) => {
        const r = m.getBoundingClientRect();
        const d = (r.x + r.width / 2 - e.clientX) ** 2 + (r.y + r.height / 2 - e.clientY) ** 2;
        if (d < dist) {
          best = m;
          dist = d;
        }
      });
      ctx.touch();
      const key = best?.dataset.g.split(":")[1];
      if (!best || best.getAttribute("aria-pressed") === "true") return;
      marks.forEach((m) => {
        m.parentElement.classList.toggle("chosen", m === best);
        m.parentElement.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", m === best));
      });
      ctx.view.area = key;
      const html = document.createElement("template");
      html.innerHTML = ctx.faceMap();
      plane.closest(".g-map").querySelector("article").replaceWith(html.content.querySelector("article"));
    }
    plane.onpointerdown = (e) => {
      if (e.button || !e.isPrimary || e.target.closest(".g-site")) return;
      active = e.pointerId;
      plane.setPointerCapture(active);
      seek(e);
    };
    plane.onpointermove = seek;
    plane.onpointerup =
      plane.onpointercancel =
      plane.onlostpointercapture =
        (e) => {
          if (active === e.pointerId) active = null;
        };
  }
  // Pull in only a thumbnail. Browsing across the edge never mounts a second
  // 3D renderer, requests a video, or changes what is reported to the host.
  function edgePreview(scene, ctx, hospital) {
    const entries = hospital ? ctx.catalog.hospital : chapters;
    const n = (hospital ? ctx.view.tab : ctx.view.slide) || 0;
    const next = (dir) => (n + dir + entries.length) % entries.length;
    let preview;
    function pull(dx) {
      if (Math.abs(dx) < 8) return cancel(true);
      const dir = dx < 0 ? 1 : -1;
      const index = next(dir);
      if (preview?.dataset.side !== String(dir)) {
        cancel(true);
        const title = hospital ? entries[index].title : entries[index];
        const media = hospital ? entries[index].media[0] : { art: ["cover", "care", "city"][index] };
        const sample = !hospital || entries[index].sample;
        scene.insertAdjacentHTML("beforeend",
          `<div class="gx-peek" data-side="${dir}" aria-hidden="true">
            ${G.ui.photo(media, "", "", true)}
            <div><strong>${G.ui.h(title)}</strong>${sample ? "<small>AI 示意</small>" : ""}</div>
          </div>`);
        preview = scene.lastElementChild;
      }
      const width = Math.max(scene.clientWidth, 1);
      const amount = Math.tanh(Math.abs(dx) / width);
      preview.style.transform = `translateX(${dir * (1 - amount) * 100}%)`;
      preview.firstElementChild.style.transform = `translateX(${-dir * (1 - amount) * 43}%)`;
      preview.lastElementChild.style.transform = `translateX(${-dir * (1 - amount) * 50}%)`;
      preview.lastElementChild.style.opacity = G.ui.clamp((amount * width - 95) / 100, 0, 1);
    }
    function cancel(instant = false) {
      if (!preview) return;
      const pane = preview;
      preview = null;
      if (instant || reduced()) return pane.remove();
      const retreat = pane.animate([
        { transform: pane.style.transform },
        { transform: `translateX(${pane.dataset.side * 100}%)` },
      ], { duration: 270, easing: "cubic-bezier(.2,.78,.25,1)", fill: "forwards" });
      retreat.onfinish = () => pane.remove();
    }
    return { pull, cancel, next };
  }
  function turn(scene, ctx, hospital) {
    if (hospital && ctx.catalog.hospital.length < 2) return;
    let start;
    const page = edgePreview(scene, ctx, hospital);
    if (hospital) scene.insertAdjacentHTML("beforeend", '<span class="gx-swipe-hint">←　左右滑动　→</span>');
    scene.addEventListener("pointerdown", (e) => {
      if (e.button || !e.isPrimary || e.target.closest("button,canvas,input,.g-rail")) return;
      start = { id: e.pointerId, x: e.clientX, y: e.clientY };
      scene.setPointerCapture(e.pointerId);
    });
    scene.addEventListener("pointermove", (e) => {
      if (e.pointerId !== start?.id) return;
      const dx = e.clientX - start.x;
      ctx.touch();
      if (Math.abs(dx) > Math.abs(e.clientY - start.y) * 1.3) page.pull(dx);
      else page.cancel(true);
    });
    function release(e) {
      if (e.pointerId !== start?.id) return;
      const dx = e.clientX - start.x,
        dy = e.clientY - start.y,
        dir = dx < 0 ? 1 : -1;
      start = null;
      if (e.type === "pointerup" && Math.abs(dx) > Math.max(52, Math.abs(dy) * 1.3))
        ctx.act(hospital ? "tab:" + page.next(dir) : "slide:" + dir);
      else page.cancel();
    }
    for (const name of ["pointerup", "pointercancel", "lostpointercapture"])
      scene.addEventListener(name, release);
  }
  function bind(main, ctx) {
    const q = (s) => main.querySelector(s);
    const scene = q(".gx-scene");
    if (scene) {
      if (!ctx.view.slide) return portrait(scene, ctx);
      turn(scene, ctx, false);
      if (ctx.view.slide === 1) return spin(scene, ctx);
    }
    if (q(".g-plane")) explore(q(".g-plane"), ctx);
    if (q(".g-tiles")) return deck(q(".g-tiles"), ctx);
    if (q(".g-pair,.g-duo")) synchronize(q(".g-pair,.g-duo"), ctx);
    if (q(".g-story")) turn(q(".g-story"), ctx, true);
  }
  G.exhibit = { home, compare, tray, bind, journey };
})();
