(() => {
  "use strict";
  const G = window.Guangda;
  let atlas;
  function sculpture() {
    return (atlas ??= Promise.all(
      ["model.js", "software.js", "atlas.js", "sculpture.js"].map(
        (name) =>
          new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = G.base + name;
            script.onload = resolve;
            script.onerror = () => {
              atlas = null;
              reject(Error("Model unavailable"));
            };
            document.head.append(script);
          }),
      ),
    ));
  }

  // A camera belongs to one visible activity. Async grants must not outlive that activity.
  function camera(area, kind, context, receive, feed, flipping = false) {
    const { config, base, touch } = context;
    const { pill } = G.ui;
    const video = document.createElement("video");
    // Keep the live element offscreen. Only the frame just checked by the local
    // detector may appear in the mirror, never unexamined video from the camera.
    const screen = feed?.getContext("2d");
    let sample;
    function mirrorFrame(show = false) {
      if (!feed) return;
      if (show && sample) {
        if (feed.width !== sample.width || feed.height !== sample.height) {
          feed.width = sample.width;
          feed.height = sample.height;
        }
        screen.drawImage(sample, 0, 0);
        feed.hidden = false;
      } else {
        feed.hidden = true;
        screen.clearRect(0, 0, feed.width, feed.height);
      }
      sample?.close();
      sample = null;
    }
    video.muted = true;
    video.playsInline = true;
    let epoch = 0,
      stream,
      worker,
      timer,
      loop,
      busy,
      started,
      seen,
      absent = false;
    if (!config.camera || location.protocol === "file:") {
      area.innerHTML =
        "<small>" +
        (!config.camera ? "本屏为触控模式" : "直接打开时使用触控模式，摄像头体验请从本机服务进入。") +
        "</small>";
      return () => {};
    }
    const label = kind === "hand" ? "开启隔空互动" : feed ? "开启实时镜像" : "开启转头跟随";
    area.innerHTML = `<div class="g-row">${pill("consent", label, "camera")}</div><small role="status"></small>`;
    const row = area.firstElementChild,
      msg = area.lastElementChild;
    function stop(reason = "") {
      epoch++;
      clearTimeout(timer);
      clearInterval(loop);
      if (worker) {
        worker.onmessage = worker.onerror = null;
        worker.terminate();
      }
      worker = null;
      // A host or a device driver may retain the ended track. Its handler
      // must never keep a previous visitor's view alive.
      for (const track of stream?.getTracks() || []) {
        track.onended = null;
        track.stop();
      }
      stream = null;
      video.pause();
      video.srcObject = null;
      mirrorFrame();
      area.classList.remove("on");
      row.innerHTML = pill("consent", label, "camera");
      msg.textContent = reason;
      receive(null);
    }
    async function start() {
      const run = ++epoch;
      busy = false;
      absent = false;
      area.classList.add("on");
      row.innerHTML = pill("stopCamera", "关闭摄像头", "camera-off", "gold");
      msg.textContent = "等待摄像头授权…";
      if (!navigator.mediaDevices?.getUserMedia || !window.isSecureContext)
        return stop("请通过播放电脑的本机地址使用摄像头，可继续触控。");
      timer = setTimeout(() => stop("请求超时，可稍后重试。"), 20000);
      try {
        const source = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
        });
        if (run !== epoch || document.hidden) {
          source.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = source;
        source.getVideoTracks()[0].onended = () => {
          if (run === epoch) stop("设备已断开，仍可触控。");
        };
        video.srcObject = source;
        await video.play();
        if (run !== epoch) return;
        msg.textContent = "摄像头已开启，正在加载本地模型…";
        started = seen = performance.now();
        worker = new Worker(base + "vision-worker.js");
        const fail = () => {
          if (run === epoch) stop("识别暂不可用，摄像头已关闭。可继续触控。");
        };
        worker.onerror = fail;
        let sent = 0;
        worker.onmessage = (e) => {
          if (run !== epoch) return;
          const result = e.data;
          if (result.failed) return fail();
          if (result.ready) {
            clearTimeout(timer);
            seen = performance.now();
            msg.textContent =
              kind === "hand"
                ? flipping
                  ? "举起一只手，向左或向右挥动。"
                  : "举起一只手，让指尖靠近光点。"
                : "请一人面向摄像头。";
            loop = setInterval(async () => {
              const at = performance.now();
              if (at - started > 90000 || at - seen > 12000) return stop("本次摄像头体验已结束。");
              if (feed && at - seen > 900 && !feed.hidden) {
                mirrorFrame();
                receive(null);
              }
              if (busy || video.readyState < 2 || run !== epoch || document.hidden) return;
              busy = true;
              sent = at;
              try {
                const frame = await createImageBitmap(video);
                const copy = feed ? await createImageBitmap(frame) : null;
                if (run !== epoch) {
                  frame.close();
                  copy?.close();
                  return;
                }
                sample = copy;
                worker.postMessage({ frame, at }, [frame]);
              } catch {
                fail();
              }
            }, 85);
            return;
          }
          busy = false;
          if (result.count !== 1 || performance.now() - sent > 900) {
            mirrorFrame();
            if (!absent) receive(null);
            absent = true;
            msg.textContent =
              kind === "hand"
                ? "在屏幕前举起一只手。"
                : result.count > 1
                  ? "画面中有多人，已暂停显示。"
                  : "请在镜头前稍作停留。";
          } else {
            absent = false;
            seen = performance.now();
            mirrorFrame(true);
            msg.textContent =
              kind === "hand"
                ? flipping
                  ? "挥手翻页中 · 可随时改用触控"
                  : "移动指尖点亮花瓣，左右挥手换一组。"
                : feed
                  ? "镜像中 · 微笑试试看"
                  : "跟随中 · 轻轻转动头部";
            receive({ ...result, at: sent });
          }
        };
        worker.postMessage({ kind });
      } catch (e) {
        if (run !== epoch) return;
        stop(
          e.name === "NotAllowedError"
            ? "没有获得摄像头权限，可继续触控。"
            : "摄像头不可用或被占用，可继续触控。",
        );
      }
    }
    area.onclick = (e) => {
      const act = e.target.closest("button")?.dataset.g;
      if (!act) return;
      e.stopPropagation();
      touch();
      if (act === "consent") {
        row.innerHTML = pill("allow", "同意并开启", "camera", "gold") + pill("cancel", "取消", "x");
        msg.textContent =
          (feed ? "将实时显示镜像，" : "仅用于动作互动，") +
          "仅在本机处理，不录音、不存图、不上传。请确认镜头内只有自己，最长 90 秒。";
      } else if (act === "allow") start();
      else stop();
    };
    return () => stop();
  }

  function menu(main, ctx) {
    const { photo, icon, b } = G.ui;
    const flip = ctx.config.camera && location.protocol !== "file:";
    const cards = [
      ["model", "care", "3D 立体展台", "转动头模，点亮面部骨骼", "box"],
      ["mirror", "expression", "微笑互动镜", "看表情变化，让光点绽放", "scan-face"],
      ["light", "palm", "掌心花园", "点亮花瓣，探索四个科室", "hand"],
      [
        "browse",
        "outline",
        flip ? "隔空翻页" : "展厅图册",
        flip ? "挥手或轻触，浏览展厅图册" : "左右滑动，浏览四个栏目",
        "book-open",
      ],
    ];
    main.innerHTML = `<div class="g-studio">
      <div class="g-heading"><h1>互动体验</h1><span class="g-kicker">轻触开启</span></div>
      <div class="g-studio-cards">${cards
        .map(([key, art, title, detail, ic]) =>
          b(
            key,
            photo({ art, side: key === "mirror" ? 1 : key === "browse" ? 0 : undefined }) +
              `<div>${icon(ic)}<h2>${title}</h2><span>${detail}</span></div>`,
            "g-activity",
          ),
        )
        .join("")}
      </div>
      <small>不使用摄像头也可体验。演示画面仅供互动，不用于诊断或效果预测。</small>
    </div>`;
  }
  function model(main, ctx) {
    const { icon, b, circle, pill, clamp } = G.ui;
    const parts = {
      surface: ["整体轮廓", "左右拖动，双指缩放。点选下方部位，切换到骨骼示意。", -0.55],
      cheek: ["颧骨", "选中左右颧骨，转到斜侧方，看看它们在面中部的位置。", -0.6],
      upper: ["上颌骨", "转动模型，看看上颌骨与鼻部、眼眶之间的位置关系。", -0.45],
      lower: ["下颌骨", "从耳前沿着下颌骨的下缘，找到正中的颏部。", -0.97],
    };
    main.innerHTML = `<div class="g-workshop g-model">
      <div class="g-stage">
        <div class="g-orbit"></div>
        <canvas aria-label="可旋转的三维头模"></canvas>
        <div class="g-zoom">${circle("closer", "plus", "放大头模")}${circle("farther", "minus", "缩小头模")}${circle("reset", "rotate-ccw", "重置视角")}</div>
        <div class="g-angles">${b("left", "左侧")}${b("front", "正面")}${b("right", "右侧")}</div>
      </div>
      <article>
        <div class="g-kicker">3D 立体展台　/　颌面外科</div>
        <h1>整体轮廓</h1><p>${parts.surface[1]}</p>
        <div class="g-parts">${Object.entries(parts)
          .map(([id, [name]]) => b("part:" + id, name, "", `aria-pressed="${id === "surface"}"`))
          .join("")}</div>
        <label class="g-opacity" hidden>独立观察<input type="range" min="0" max="100" value="60" aria-label="周围骨骼显示程度">周围骨骼</label>
        <div class="g-finish g-row">${b("weave", "等高线", "", "aria-pressed=true")}${b("jade", "玉石质感", "", "aria-pressed=false")}</div>
        <div class="g-camera"></div>
        ${pill("departmentCases", "浏览颌面外科案例", "images", "gold")}
        <small>外观雕塑与解剖模型独立展示，均为科普示意。<br>BodyParts3D © The Database Center for Life Science · CC BY 4.0</small>
      </article>
    </div>`;
    let canvas = main.querySelector("canvas");
    const data = { yaw: -0.55, tilt: 0, zoom: 1, part: "surface", context: 0.6, contours: true };
    let scene,
      disposed = false,
      stop;
    const strength = main.querySelector(".g-opacity input");
    strength.oninput = () => {
      data.context = strength.valueAsNumber / 100;
      scene?.paint();
    };
    const set = (key) => {
      data.part = key;
      data.yaw = parts[key][2];
      data.tilt = 0;
      main.querySelector("h1").textContent = parts[key][0];
      main.querySelector("p").textContent = parts[key][1];
      strength.parentElement.hidden = key === "surface";
      stage.querySelector(".g-finish").hidden = key !== "surface";
      main
        .querySelectorAll(".g-parts button")
        .forEach((el) => el.setAttribute("aria-pressed", el.dataset.g === "part:" + key));
    };
    const stage = main.querySelector(".g-model");
    stage.onclick = (e) => {
      const action = e.target.closest("button")?.dataset.g;
      if (!action) return;
      if (action === "departmentCases") return ctx.go("cases", { dept: "jaw" });
      const previous = { ...data };
      if (action === "weave" || action === "jade") {
        data.contours = action === "weave";
        for (const button of stage.querySelectorAll(".g-finish button"))
          button.setAttribute("aria-pressed", button.dataset.g === action);
      }
      if (action.startsWith("part:")) set(action.split(":")[1]);
      if (["left", "right", "front", "reset"].includes(action)) {
        data.yaw = { left: -1.45, right: 1.45, front: 0, reset: parts[data.part][2] }[action];
        data.tilt = 0;
        if (action === "reset") data.zoom = 1;
      }
      if (["closer", "farther"].includes(action))
        data.zoom = clamp(data.zoom + (action === "closer" ? 0.18 : -0.18), 0.7, 1.9);
      if (["left", "right", "front", "reset"].includes(action) || action.startsWith("part:"))
        scene?.transition(previous);
      else scene?.paint();
    };
    function fallback() {
      if (disposed) return;
      canvas.removeEventListener("webglcontextlost", fallback);
      scene?.dispose();
      scene = null;
      try {
        const replacement = canvas.cloneNode(false);
        canvas.replaceWith(replacement);
        canvas = replacement;
        scene = G.model(canvas, data, true);
        return;
      } catch {}
      stop?.();
      stop = null;
      stage.querySelector(".g-stage").innerHTML =
        G.ui.photo({ art: "outline", side: 1 }) +
        '<span class="g-caption">AI 侧面示意 · 三维图形暂不可用</span>';
      stage.querySelector(".g-parts").hidden = true;
      stage.querySelector(".g-finish").hidden = true;
      strength.parentElement.hidden = true;
      stage.querySelector(".g-camera").hidden = true;
      stage.querySelector("p").textContent = "可以先从示意案例查看正面和侧面。";
    }
    sculpture()
      .then(() => {
        if (disposed) return;
        try {
          scene = G.model(canvas, data);
          canvas.addEventListener("webglcontextlost", fallback, { once: true });
        } catch {
          fallback();
        }
        if (scene)
          stop = camera(main.querySelector(".g-camera"), "face", ctx, (result) => {
            if (!result) return;
            data.yaw = 0.65 * data.yaw + 0.35 * clamp(result.yaw * 1.7, -1.55, 1.55);
            data.tilt = 0.65 * data.tilt + 0.35 * clamp(result.tilt, -0.7, 0.7);
            scene?.paint();
          });
      })
      .catch(fallback);
    return () => {
      disposed = true;
      stop?.();
      canvas.removeEventListener("webglcontextlost", fallback);
      scene?.dispose();
    };
  }
  // A kinetic petal field. Coordinates are normalised so the same gesture works on either orientation.
  function petals(canvas, mirror) {
    const ctx = canvas.getContext("2d");
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const dots = Array.from({ length: 140 }, () => [Math.random(), Math.random(), Math.random()]);
    const colors = ["#f6c673", "#ffad92", "#9bd9fa", "#a5f7c5"];
    let w = 1,
      h = 1,
      frame,
      trail = [],
      pulse = 0,
      color = 0,
      last = -Infinity;
    const resize = new ResizeObserver(() => {
      const scale = Math.min(
        1.5,
        devicePixelRatio,
        1400 / Math.max(canvas.clientWidth, canvas.clientHeight, 1),
      );
      w = canvas.width = Math.max(1, Math.floor(canvas.clientWidth * scale));
      h = canvas.height = Math.max(1, Math.floor(canvas.clientHeight * scale));
    });
    resize.observe(canvas);
    function bloom(x = 0.5, y = 0.5, strength = 1) {
      const t = performance.now();
      if (t - last < 32) return;
      last = t;
      pulse = Math.max(pulse, strength);
      for (let i = 0; i < Math.ceil(strength * 36); i++) {
        const a = Math.random() * Math.PI * 2;
        const v = (Math.random() * 0.26 + 0.02) * strength;
        trail.push({ x, y, dx: v * Math.cos(a), dy: v * Math.sin(a), t, size: Math.random() + 0.5 });
      }
      if (trail.length > 340) trail.splice(0, trail.length - 340);
    }
    const circle = (x, y, r, fill) => {
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    };
    let previous = 0;
    function draw(time) {
      frame = requestAnimationFrame(draw);
      if (time - previous < (reduce ? 65 : 30)) return;
      const dt = Math.min(100, time - previous);
      previous = time;
      pulse *= Math.exp(-dt * 0.0018);
      ctx.clearRect(0, 0, w, h);
      const size = Math.min(w, h);
      ctx.globalCompositeOperation = "lighter";
      const t = reduce ? 0 : time * 0.0004;
      const ink = colors[color];
      for (const [x, y, r] of dots) {
        ctx.globalAlpha = 0.45 + 0.32 * Math.sin(t * 4 + 12 * x);
        circle(w * x, h * ((y + t * 0.03 * r) % 1), 0.003 * size * (0.4 + r), ink);
      }
      if (!mirror) {
        ctx.save();
        ctx.translate(w / 2, h / 2);
        const radius = size * (0.345 + 0.022 * Math.sin(t) + pulse * 0.085);
        ctx.rotate(t * 0.15);
        const stop = ctx.createRadialGradient(0, 0, 0.04 * radius, 0, 0, radius * 1.24);
        stop.addColorStop(0, ink + "b0");
        stop.addColorStop(0.36, ink + "33");
        stop.addColorStop(0.85, ink + "55");
        stop.addColorStop(1, ink + "00");
        ctx.lineWidth = Math.max(0.8, size / 850);
        ctx.strokeStyle = stop;
        for (let j = 0; j < 12; j++) {
          ctx.rotate(Math.PI / 6);
          for (let k = 0; k < 13; k++) {
            const f = k / 12;
            const R = radius * (0.52 + 0.6 * f + 0.05 * Math.sin(t * 2 + f * 4));
            const offset = radius * 0.5 * (0.9 - 0.45 * f + 0.12 * Math.sin(t * 2 + f * 6));
            ctx.globalAlpha = 0.38;
            ctx.beginPath();
            ctx.moveTo(0, 0);
            ctx.bezierCurveTo(-offset, -R * 0.36, -offset * 0.58, -R * 0.78, 0, -R);
            ctx.bezierCurveTo(offset * 0.75, -R * 0.66, offset, -R * 0.42, 0, 0);
            ctx.stroke();
            if (k % 3 === 0) circle(0, -R, size * 0.0035, ink);
          }
        }
        ctx.globalAlpha = 0.7;
        ctx.fillStyle = stop;
        ctx.beginPath();
        ctx.arc(0, 0, radius * 0.27, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
      trail = trail.filter((p) => time - p.t < 1150);
      for (const p of trail) {
        const a = Math.max(0, time - p.t) * 0.001;
        const x = w * p.x + p.dx * size * a,
          y = h * p.y + (p.dy * a + 0.035 * a * a) * size;
        ctx.globalAlpha = (1 - a / 1.16) ** 1.5;
        circle(x, y, size * 0.005 * p.size, ink);
        ctx.globalAlpha *= 0.24;
        circle(x, y, size * 0.015 * p.size, ink);
      }
      ctx.globalAlpha = 1;
    }
    frame = requestAnimationFrame(draw);
    return {
      bloom,
      shade: (n) => (color = n),
      dispose() {
        cancelAnimationFrame(frame);
        resize.disconnect();
        trail = [];
      },
    };
  }

  function mirror(main, ctx) {
    const { b, pill, photo } = G.ui;
    main.innerHTML = `<div class="g-workshop g-mirror">
      <div class="g-stage">
        <div class="g-poses">${photo({ art: "expression", side: 0 })}</div>
        <canvas class="g-feed" aria-label="本机镜像" hidden></canvas>
        <canvas class="g-bloom" aria-hidden="true"></canvas>
        <span class="g-caption">AI 动作示意</span>
      </div>
      <article>
        <div class="g-kicker">互动体验　/　微笑互动镜</div>
        <h1>看见微笑</h1>
        <p>轻点切换表情，试试让光点在面颊旁绽放。也可以跟着画面做一遍。</p>
        <div class="g-parts">${b("relax", "自然放松", "", "aria-pressed=true")}${b("smile", "轻轻微笑", "", "aria-pressed=false")}</div>
        <div class="g-camera"></div>
        ${pill("showExpression", "看无创科案例", "images", "gold")}
        <small>互动仅展示表情，不分析肤质或评判外貌。</small>
      </article></div>`;
    const feed = main.querySelector(".g-feed"),
      caption = main.querySelector(".g-caption");
    const effect = petals(main.querySelector(".g-bloom"), true);
    const poses = main.querySelector(".g-poses");
    let last = 0;
    const flash = () => {
      const t = performance.now();
      if (t - last < 500) return;
      last = t;
      effect.bloom(0.25, 0.55, 1.2);
      setTimeout(() => {
        if (poses.isConnected) effect.bloom(0.75, 0.55, 1.2);
      }, 100);
    };
    const stop = camera(
      main.querySelector(".g-camera"),
      "face",
      ctx,
      (result) => {
        poses.hidden = !!result;
        caption.textContent = result ? "本机镜像 · 不录像" : "AI 动作示意";
        if (result?.smile > 0.42) flash();
      },
      feed,
    );
    main.querySelector(".g-mirror").onclick = (e) => {
      const a = e.target.closest("button")?.dataset.g;
      if (a === "showExpression") return ctx.go("cases", { dept: "aesthetic" });
      if (!["relax", "smile"].includes(a)) return;
      stop();
      poses.innerHTML = photo({ art: "expression", side: +(a === "smile") });
      main
        .querySelectorAll(".g-parts button")
        .forEach((el) => el.setAttribute("aria-pressed", el.dataset.g === a));
      if (a === "smile") {
        last = -Infinity;
        flash();
      }
    };
    return () => {
      stop();
      effect.dispose();
    };
  }

  // Fast movement can interrupt tracking for a frame. Keep a short rolling
  // window, tolerate a brief gap and consume each complete wave only once.
  function wave(turn) {
    let recent = [],
      until = 0;
    return (sample) => {
      const { at, palm } = sample;
      if (at < until) return;
      if (recent.length && at - recent.at(-1).at > 360) recent = [];
      recent = recent.filter((point) => at - point.at <= 680);
      const start = recent.find((point) => Math.abs(point.palm - palm) > 0.24);
      if (!start) {
        recent.push({ at, palm });
        return;
      }
      recent = [];
      until = at + 1000;
      turn(palm < start.palm ? 1 : -1);
    };
  }

  function light(main, ctx) {
    const { pill, b, clamp, photo, icon } = G.ui;
    const keys = Object.keys(G.departments);
    const data = G.build(ctx.config);
    main.innerHTML = `<div class="g-workshop g-light">
      <div class="g-stage">
        <canvas aria-hidden="true"></canvas>
        ${keys.map((key, i) => b("petal:" + i, `<span>${icon("sparkles")}</span>${G.departments[key]}`, "g-petal", 'aria-pressed="false"')).join("")}
        <div class="g-tip" hidden></div>
      </div>
      <article>
        <div class="g-kicker">互动体验　/　掌心花园</div>
        <h1>点亮四朵花</h1><p>划过花朵，留下一道光。依次点亮四个科室，看看花园盛开的样子。</p>
        <div class="g-reveal"></div>
        <div class="g-camera"></div>
        <div class="g-row">${pill("nextFlower", "切换科室", "arrow-right", "gold")}${pill("again", "重新点亮", "rotate-ccw")}</div>
      </article></div>`;
    const field = main.querySelector(".g-stage"),
      canvas = field.querySelector("canvas");
    const track = petals(canvas, false),
      tip = main.querySelector(".g-tip");
    const buttons = Array.from(field.querySelectorAll("button"));
    const lit = new Set();
    let current = -1,
      burst,
      prefer = -1,
      hover = 0;
    function update(i) {
      current = i;
      const dept = keys[i];
      const card = data.cases.find((c) => c.department === dept);
      track.shade(i);
      lit.add(i);
      buttons[i].setAttribute("aria-pressed", true);
      const rect = field.getBoundingClientRect(),
        item = buttons[i].getBoundingClientRect();
      track.bloom(
        (item.x + item.width / 2 - rect.x) / rect.width,
        (item.y + item.height / 2 - rect.y) / rect.height,
        1.5,
      );
      main.querySelector("h1").textContent = lit.size === 4 ? "四季花开" : "已点亮 " + lit.size + " / 4";
      main.querySelector(".g-reveal").innerHTML = card
        ? b(
            "visit",
            photo(card.media[0], "", "", true) +
              `<span><small>${G.departments[dept]} · ${card.sample ? "AI 示意" : "案例展示"}</small><strong>${G.ui.h(card.title)}</strong></span>${icon("arrow-up-right")}`,
            "g-project",
          )
        : pill("visit", "查看全部案例", "images");
      if (lit.size === 4) {
        let k = 0;
        clearInterval(burst);
        burst = setInterval(() => {
          const a = k * Math.PI * 0.2;
          track.bloom(0.5 + 0.31 * Math.sin(a), 0.5 + 0.31 * Math.cos(a), 1.1);
          if (++k > 10) clearInterval(burst);
        }, 100);
      }
    }
    function follow(x, y, at, hand) {
      const rect = field.getBoundingClientRect();
      if (hand) {
        tip.hidden = false;
        tip.style.left = 100 * x + "%";
        tip.style.top = 100 * y + "%";
      }
      const i = buttons.findIndex((btn) => {
        const b = btn.getBoundingClientRect();
        return (
          Math.hypot(
            b.x + b.width / 2 - rect.x - x * rect.width,
            b.y + b.height / 2 - rect.y - y * rect.height,
          ) < Math.max(b.width * 0.56, rect.height * 0.12)
        );
      });
      if (prefer !== i) {
        hover = at;
        prefer = i;
      }
      if (i !== -1 && i !== current && (!hand || at - hover > 270)) update(i);
      track.bloom(x, y, 0.38);
    }
    const checkWave = wave((step) => {
      update((Math.max(0, current) + step + 4) % 4);
      ctx.touch();
    });
    const stop = camera(main.querySelector(".g-camera"), "hand", ctx, (r) => {
      if (!r) {
        tip.hidden = true;
        prefer = -1;
        return;
      }
      const x = clamp((r.x - 0.5) * 1.4 + 0.5, 0, 1),
        y = clamp((r.y - 0.5) * 1.4 + 0.5, 0, 1);
      follow(x, y, r.at, true);
      checkWave(r);
    });
    field.onpointermove = (e) => {
      if (e.pointerType === "mouse" && !e.buttons) return;
      const r = field.getBoundingClientRect();
      follow((e.clientX - r.x) / r.width, (e.clientY - r.y) / r.height, performance.now(), false);
    };
    main.querySelector(".g-light").onclick = (e) => {
      const a = e.target.closest("button")?.dataset.g;
      if (a?.startsWith("petal:")) update(+a.split(":")[1]);
      if (a === "nextFlower") update((current + 1) % 4);
      if (a === "visit") {
        const dept = keys[current];
        ctx.go("cases", { dept: data.cases.some((c) => c.department === dept) ? dept : "" });
      }
      if (a === "again") {
        current = -1;
        lit.clear();
        clearInterval(burst);
        buttons.forEach((btn) => btn.setAttribute("aria-pressed", false));
        main.querySelector("h1").textContent = "点亮四朵花";
        main.querySelector(".g-reveal").replaceChildren();
      }
    };
    return () => {
      stop();
      clearInterval(burst);
      track.dispose();
    };
  }
  function browse(main, ctx) {
    const { b, icon, pill, circle, h, photo, clamp } = G.ui;
    const { view, catalog } = ctx;
    const flip = ctx.config.camera && location.protocol !== "file:";
    const columns = Object.keys(catalog).filter((key) => catalog[key].length);
    if (!columns.length) {
      main.innerHTML = '<div class="g-empty">请先添加展厅卡片。</div>';
      return;
    }
    const items = () => {
      const all = catalog[view.kind];
      return view.dept ? all.filter((c) => c.department === view.dept) : all;
    };
    view.kind = columns.includes(view.kind) ? view.kind : columns[0];
    view.index ??= 0;
    main.innerHTML = `<div class="g-browse">
       <div class="g-heading"><h1>${flip ? "隔空翻页" : "展厅图册"}</h1>
       <div class="g-filter">${columns.map((key) => b("album:" + key, G.sections[key][0])).join("")}</div></div>
       <div class="g-book">
         <div class="g-spread"></div>
         <article>
           <div class="g-book-text"></div>
           <div class="g-row">
             ${circle("previousPage", "chevron-left", "上一页")}
             <strong class="g-count"></strong>
             ${circle("nextPage", "chevron-right", "下一页")}
             ${pill("readMore", "查看详情", "arrow-up-right", "gold")}
           </div>
           <div class="g-swipe"><div>${icon("arrow-left")}<span>向左翻下一页</span></div>
             <div class="g-track"><span></span></div><div><span>向右翻上一页</span>${icon("arrow-right")}</div></div>
           <div class="g-camera"></div>
           <small>${flip ? "可直接滑动画面。开启隔空互动后，举起一只手，左右挥动即可翻页。" : "左右滑动画面，或用箭头翻页。点开详情，可以把喜欢的资料加入面诊清单。"}</small>
         </article>
       </div></div>`;
    const q = (s) => main.querySelector(s);
    const spread = q(".g-spread"),
      indicator = q(".g-track span");
    function turn(step = 0) {
      const cards = items();
      if (!cards.length) return;
      view.index = (view.index + step + cards.length) % cards.length;
      const c = cards[view.index];
      const pair =
        c.kind === "cases" && c.media.length >= 2 && c.media.slice(0, 2).every((m) => m.kind === "image");
      const media = c.media.slice(0, pair ? 2 : 1);
      const credit = c.sample
        ? {
            doctors: "AI 虚拟人物 · 非本院医生",
            cases: "AI 示意 · 非疗效展示",
            hospital: "AI 意境图 · 非院区实景",
            projects: "AI 示意 · 具体项目请咨询医生",
          }[c.kind]
        : "";
      spread.innerHTML =
        media
          .map(
            (m) => `<div class="g-frame">
        ${photo(m, "", c.title, m.kind === "video")}
        ${m.caption ? `<span class="g-caption">${h(m.caption)}</span>` : ""}
        </div>`,
          )
          .join("") + (credit ? `<span class="g-badge">${credit}</span>` : "");
      spread.classList.toggle("pair", pair);
      q(".g-book-text").innerHTML =
        `<div class="g-kicker">${G.departments[c.department] || "广大医院"}　/　${G.sections[c.kind][0]}</div>
        <h1>${h(c.title)}</h1><p>${h(c.subtitle)}</p>`;
      q(".g-count").textContent = view.index + 1 + " / " + cards.length;
      main
        .querySelectorAll(".g-filter button")
        .forEach((el) =>
          el.setAttribute("aria-pressed", el.dataset.g === "album:" + view.kind && !view.dept),
        );
      main.querySelectorAll(".g-round").forEach((el) => (el.disabled = cards.length < 2));
      if (step !== 0) {
        ctx.touch();
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
          spread.animate(
            [
              { opacity: 0.35, transform: "translateX(" + step * 2 + "%)" },
              { opacity: 1, transform: "none" },
            ],
            { duration: 260, easing: "ease-out" },
          );
        }
      }
    }
    let start = null;
    const checkWave = wave((step) => {
      if (items().length > 1) turn(step);
    });
    spread.onpointerdown = (e) => {
      if (e.isPrimary) {
        spread.setPointerCapture(e.pointerId);
        start = { x: e.clientX, y: e.clientY };
      }
    };
    spread.onpointercancel = () => (start = null);
    spread.onpointerup = (e) => {
      if (!start) return;
      const delta = e.clientX - start.x;
      if (Math.abs(delta) > 48 && Math.abs(e.clientY - start.y) < Math.abs(delta) * 0.6)
        turn(delta > 0 ? -1 : 1);
      start = null;
    };
    q(".g-browse").onclick = (e) => {
      const act = e.target.closest("button")?.dataset.g;
      if (act === "previousPage" || act === "nextPage") turn(act === "previousPage" ? -1 : 1);
      if (act?.startsWith("album:")) {
        view.kind = act.split(":")[1];
        view.index = 0;
        view.dept = "";
        turn();
      }
      if (act === "readMore") ctx.go(view.kind, { detail: items()[view.index].id, dept: view.dept });
    };
    turn();
    return camera(
      q(".g-camera"),
      "hand",
      ctx,
      (r) => {
        if (!r) {
          indicator.style.left = "50%";
          return;
        }
        indicator.style.left = clamp(r.palm * 100, 1, 99) + "%";
        checkWave(r);
      },
      null,
      true,
    );
  }
  G.studio = (main, page, ctx) => ({ studio: menu, model, mirror, light, browse })[page](main, ctx);
})();
