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

  G.loadSculpture = sculpture;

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
                  ? "举起一只手，移动掌心对准目标。"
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
                ? result.count > 1 ? "检测到多只手，请只举起一只手。" : "在屏幕前举起一只手。"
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
                  ? "掌心控制中 · 光环转满即选中"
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
        flip ? "隔空导览" : "展厅图册",
        flip ? "移动掌心选资料，挥手翻页" : "拖动翻页，长按读简介",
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
      // Low-frame-rate cameras may deliver only a few samples per sweep.
      // Keep the resting position during the cooldown, never the old sweep.
      if (at < until) {
        recent = [sample];
        return;
      }
      if (recent.length && at - recent.at(-1).at > 460) recent = [];
      recent = recent.filter((point) => at - point.at <= 820);
      const start = recent.find((point) =>
        Math.abs(point.palm - palm) > 0.22 && Math.abs(point.palmY - sample.palmY) < 0.13,
      );
      if (!start) {
        recent.push(sample);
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
  // Magnify the underlying photos without changing their crop or aspect
  // ratio. A case pair follows the same relative position on both photos.
  function readingLens(room) {
    const { clamp } = G.ui;
    const spread = room.querySelector(".g-spread");
    let lenses = [];
    function close() {
      for (const { lens } of lenses) lens.remove();
      lenses = [];
      room.classList.remove("magnifying");
    }
    function open() {
      for (const frame of spread.querySelectorAll(".g-frame")) {
        const original = frame.querySelector(".g-photo");
        const lens = document.createElement("span");
        lens.className = "air-lens";
        lens.setAttribute("aria-hidden", "true");
        const photo = original.cloneNode(true);
        lens.append(photo);
        frame.append(lens);
        lenses.push({ frame, lens, photo });
      }
      room.classList.add("magnifying");
    }
    function move(x, y, hand) {
      const boxes = lenses.map(({ frame }) => frame.getBoundingClientRect());
      const source = boxes.find((r) => x >= r.left && x <= r.right);
      // Allow a small gap when crossing the seam or following a shaky hand.
      if (!source || y < source.top - 18 || y > source.bottom + 18) {
        if (hand && !boxes.some((r) => x > r.left - 18 && x < r.right + 18 && y > r.top - 18 && y < r.bottom + 18))
          close();
        return;
      }
      const u = clamp((x - source.left) / source.width, 0, 1);
      const v = clamp((y - source.top) / source.height, 0, 1);
      lenses.forEach(({ lens, photo }, i) => {
        const { width, height } = boxes[i];
        const r = Math.min(width, height) * 0.246;
        const cx = clamp(u * width, r, width - r);
        const cy = clamp(v * height, r, height - r);
        const sx = clamp(u * width, r / 2, width - r / 2);
        const sy = clamp(v * height, r / 2, height - r / 2);
        lens.style.width = lens.style.height = r * 2 + "px";
        lens.style.transform = `translate3d(${cx - r}px,${cy - r}px,0)`;
        photo.style.width = width + "px";
        photo.style.height = height + "px";
        photo.style.transform = `translate3d(${r - 2 * sx}px,${r - 2 * sy}px,0) scale(2)`;
      });
    }
    return { open, move, close, active: () => !!lenses.length };
  }

  // One cursor for the camera and deliberate touch holds. Never dwell on a
  // permission prompt, a generic toolbar button or a different page.
  function guideCursor(room, activate, touch) {
    const { clamp } = G.ui;
    const pointer = room.querySelector(".air-pointer");
    const lens = readingLens(room);
    const tail = [...room.querySelectorAll(".air-tail span")];
    const ring = pointer.querySelector("circle");
    let x, y, tx, ty, active, heldAt, heldX, heldY, last, fresh, lock, motion = 0, frame = 0;
    let hand = false, pausedUntil = 0, distance = 0;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const trail = [];
    function focus(target, now) {
      if (target === active) return;
      active?.classList.remove("air-focus");
      active = target;
      heldAt = now;
      heldX = x;
      heldY = y;
      active?.classList.add("air-focus");
    }
    function block(now) {
      lens.close();
      pausedUntil = now + 580;
      focus(null, now);
      ring.style.strokeDashoffset = 100;
    }
    function clear() {
      cancelAnimationFrame(frame);
      frame = 0;
      lens.close();
      lock = null;
      focus(null);
      trail.length = 0;
      ring.style.strokeDashoffset = 100;
      pointer.hidden = pointer.parentElement.hidden = true;
    }
    function tick() {
      const now = performance.now();
      if (room.closest("[inert]") || !room.isConnected || (hand && now - fresh > 380)) return clear();
      const k = hand && !still ? 1 - Math.exp((last - now) / 62) : 1;
      x += k * (tx - x);
      y += k * (ty - y);
      const bounds = room.getBoundingClientRect();
      const point = (a, b) => "translate3d(" + (a - bounds.left) + "px," + (b - bounds.top) + "px,0)";
      pointer.style.transform = point(x, y);
      if (!still) {
        trail.unshift([x, y]);
        if (trail.length > tail.length * 2) trail.pop();
        tail.forEach((el, i) => (el.style.transform = point(...(trail[i * 2] || trail.at(-1)))));
      }
      const under = document.elementFromPoint(x, y);
      const hit = under?.closest("button:not(:disabled),.g-spread");
      const inScope = hit && room.contains(hit) && !hit.closest(".g-camera");
      const picture = inScope && under.closest(".g-frame");
      const inspect = picture && !picture.querySelector(".air-video") && picture.querySelector("img")?.naturalWidth;
      const action = inScope ? hit.dataset.g || (inspect && "airLens") : null;
      // Holding a hand still after opening an item must never trigger the
      // button that has just appeared underneath it.
      if (lock && Math.hypot(x - lock.x, y - lock.y) > lock.radius) lock = null;
      if (lens.active()) lens.move(x, y, hand);
      const armed = !lens.active() && !lock && now >= pausedUntil && action && action !== "airOpen";
      focus(armed ? hit : null, now);
      if (active) {
        // Passing through an image on the way to a button is not a hold.
        if (action === "airLens" && Math.hypot(x - heldX, y - heldY) > Math.max(18, bounds.height * 0.055)) {
          heldAt = now;
          heldX = x;
          heldY = y;
        }
        const progress = Math.min(1, (now - heldAt) / (hand ? 920 : 660));
        ring.style.strokeDashoffset = 100 * (1 - progress);
        if (progress >= 1 && (!hand || now - fresh < 210)) {
          lock = { x, y, radius: Math.max(25, Math.min(72, active.offsetHeight * 0.66)) };
          block(now);
          if (action === "airLens") lens.open();
          else activate(action);
        }
      } else ring.style.strokeDashoffset = 100;
      if (hand) {
        const body = room.querySelector(".air-copy");
        if (body?.contains(under) && body.scrollHeight > body.clientHeight + 1) {
          const rect = body.getBoundingClientRect();
          const edge = (y - rect.y) / rect.height;
          if (edge < 0.19 || edge > 0.81) body.scrollTop += Math.sign(edge - 0.5) * (now - last) * 0.18;
        }
      }
      last = now;
      frame = requestAnimationFrame(tick);
    }
    function move(a, b, fromCamera) {
      const now = performance.now();
      if (!frame || hand !== fromCamera) {
        clear();
        pointer.hidden = pointer.parentElement.hidden = false;
        hand = fromCamera;
        x = tx = a;
        y = ty = b;
        last = now;
        frame = requestAnimationFrame(tick);
      }
      distance += Math.hypot(a - tx, b - ty);
      if (distance > 70 && now - motion > 500) {
        motion = now;
        distance = 0;
        touch();
      }
      tx = a;
      ty = b;
      fresh = now;
    }
    return {
      block: () => block(performance.now()),
      clear,
      move,
      magnifying: lens.active,
      follow(sample) {
        if (!sample) return clear();
        const rect = room.getBoundingClientRect();
        // Fit the full stage to a comfortable reach at arm's length.
        const u = clamp((sample.palm - 0.5) * 1.68 + 0.5, 0.015, 0.985);
        const v = clamp((sample.palmY - 0.52) * 1.9 + 0.5, 0.018, 0.982);
        const y0 = Math.max(rect.top, room.parentElement.getBoundingClientRect().top);
        const y1 = Math.min(rect.bottom, room.parentElement.getBoundingClientRect().bottom);
        move(rect.left + rect.width * u, y0 + (y1 - y0) * v, true);
      },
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
    function items() {
      const all = catalog[view.kind];
      const filtered = view.dept && all.filter((c) => c.department === view.dept &&
        (!view.jawGroup || c.jaw_groups?.includes(view.jawGroup)));
      if (filtered?.length) return filtered;
      view.dept = "";
      view.jawGroup = "";
      return all;
    }
    view.kind = columns.includes(view.kind) ? view.kind : columns[0];
    view.index ??= 0;
    const tabs = columns.map((key) => b("album:" + key, icon(G.sections[key][1]) + G.sections[key][0]));
    main.innerHTML = `<div class="g-browse air">
      <header class="air-band">
        <div class="air-title">${icon(flip ? "hand" : "book-open")}${flip ? "隔空导览" : "展厅图册"}</div>
        <div class="air-tabs" aria-label="导览栏目">${tabs.join("")}</div>
        <div class="g-camera"></div>
      </header>
      <div class="g-book">
        <div class="air-stage">
          <div class="g-spread"><div class="air-page"></div></div>
          <div class="air-guide">${icon("move-horizontal")}<span></span></div>
        </div>
        <article>
          <div class="air-tools">
            <div class="air-stat"><span class="g-count"></span><span class="air-line"><span></span></span></div>
            ${b("airSave", "", "air-save")}
          </div>
          <div class="g-book-text" aria-live="polite"></div>
          <div class="air-copy" hidden></div>
          <div class="air-rail">
            ${circle("previousPage", "chevron-left", "上一页")}
            <div class="air-reel" aria-label="选择资料"></div>
            ${circle("nextPage", "chevron-right", "下一页")}
          </div>
          <div class="air-actions">
            ${pill("readMore", "查看详情", "arrow-up-right", "gold")}
            ${pill("airReturn", "返回图册", "arrow-left", "gold")}
            ${pill("airOpen", "轻触看原页", "arrow-up-right")}
            <small class="air-help"></small>
          </div>
        </article>
      </div>
      <div class="air-trace" aria-hidden="true" hidden>
        <div class="air-tail">${"<span></span>".repeat(9)}</div>
        <div class="air-pointer"><svg viewBox="0 0 60 60"><circle cx="30" cy="30" r="27" pathLength="100"/></svg></div>
      </div>
    </div>`;
    const q = (s) => main.querySelector(s);
    const room = q(".air"), spread = q(".g-spread"), front = q(".air-page");
    const rail = q(".air-reel"), save = q(".air-save"), copy = q(".air-copy");
    const guide = q(".air-guide span"), help = q(".air-help");
    let reading = false, pointer, waitForTouch = 0, touchActivated = false, swipeBlock = false;
    const current = () => items()[view.index];
    const cursor = guideCursor(room, (action) => {
      if (pointer) touchActivated = true;
      select(action, true);
    }, ctx.touch);
    function showSave() {
      save.hidden = !ctx.toggleSaved;
      const selected = Boolean(ctx.isSaved?.(current()));
      save.setAttribute("aria-pressed", String(selected));
      save.innerHTML = icon(selected ? "bookmark-check" : "bookmark") + (selected ? "已收藏" : "收藏");
    }
    let tracking = false;
    function hints(on) {
      tracking = on;
      const zoom = current().media[0].kind === "image";
      guide.textContent = tracking
        ? "左右挥手翻页" + (zoom ? " · 悬停大图放大" : "")
        : "左右拖动翻页" + (zoom ? " · 长按移动放大" : "");
      help.textContent = tracking
        ? "移到目标上，停留一秒"
        : "长按按钮快速阅读";
    }
    function read(value) {
      reading = value;
      room.classList.toggle("reading", value);
      copy.hidden = !value;
      const c = current();
      copy.innerHTML = value
        ? `<p>${h(c.body || c.subtitle)}</p>${c.question ? `<small>面诊时可以问</small><p>${h(c.question)}</p>` : ""}`
        : "";
      copy.scrollTop = 0;
      q('[data-g="readMore"]').hidden = value;
      q('[data-g="airReturn"]').hidden = !value;
      q('[data-g="airOpen"]').hidden = !value;
      help.hidden = value;
    }
    function content(c) {
      const pair = c.kind === "cases" && c.media.length > 1 && c.media.slice(0, 2).every((m) => m.kind === "image");
      const media = c.media.slice(0, pair ? 2 : 1);
      const credit = c.sample
        ? { doctors: "AI 虚拟人物 · 非本院医生", cases: "AI 示意 · 非疗效展示",
            hospital: "AI 意境图 · 非院区实景", projects: "AI 示意 · 具体项目请咨询医生" }[c.kind]
        : "";
      const markup = media.map((m) => `<div class="g-frame">
        ${photo(m, "", c.title, m.kind === "video")}
        ${m.caption ? `<span class="g-caption">${h(m.caption)}</span>` : ""}
        ${m.kind === "video" ? `<span class="air-video">${icon("play")} 视频封面</span>` : ""}
        </div>`).join("");
      return `<div class="air-sheet${pair ? " pair" : ""}">${markup}
        ${credit ? `<span class="g-badge">${credit}</span>` : ""}</div>`;
    }
    function turn(step = 0) {
      const cards = items();
      const n = cards.length;
      view.index = (view.index + step + n) % n;
      const c = cards[view.index];
      front.style.transform = "";
      front.innerHTML = content(c);
      q(".g-book-text").innerHTML =
        `<div class="g-kicker">${G.departments[c.department] || "广大医院"}　/　${G.sections[c.kind][0]}</div>
        <h1>${h(c.title)}</h1><p>${h(c.subtitle)}</p>`;
      q(".g-count").textContent = view.index + 1 + " / " + n;
      q(".air-line span").style.width = ((view.index + 1) / n * 100) + "%";
      for (const el of room.querySelectorAll(".air-tabs button")) {
        el.setAttribute("aria-pressed", el.dataset.g === "album:" + view.kind);
      }
      for (const el of room.querySelectorAll(".g-round")) el.disabled = n < 2;
      const from = Math.floor(view.index / 4) * 4;
      rail.innerHTML = cards.slice(from, from + 4).map((card, i) => {
        const j = from + i;
        return b("airCard:" + j, photo(card.media[0], "", "", true),
          "air-tile", `aria-label="${h(card.title)}" aria-pressed="${j === view.index}"`);
      }).join("");
      showSave();
      read(reading);
      hints(tracking);
      if (step && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        front.animate([
          { opacity: 0.36, transform: `translateX(${Math.sign(step) * 8}%)` },
          { opacity: 1, transform: "none" }
        ], {duration: 360, easing: "cubic-bezier(.2,.7,.15,1)"});
      }
      ctx.touch();
    }
    function select(action, linger) {
      if (!action || room.closest("[inert]")) return;
      const c = current();
      const [act, arg] = action.split(":");
      ctx.touch();
      if (act === "previousPage" || act === "nextPage") return turn(act === "previousPage" ? -1 : 1);
      if (act === "album") {
        view.kind = arg;
        view.index = 0;
        view.dept = "";
        view.jawGroup = "";
        reading = false;
        turn();
      } else if (act === "airCard") {
        const step = Number(arg) - view.index;
        if (step) turn(step);
        else read(!reading);
      } else if (act === "airSave") {
        ctx.toggleSaved?.(c);
        showSave();
      } else if (act === "airReturn") read(false);
      else if (act === "readMore" && linger) read(true);
      else if (act === "readMore" || act === "airOpen")
        ctx.go(view.kind, c.story ? { tab: c.id } : { detail: c.id, dept: view.dept, jawGroup: view.jawGroup });
    }
    let resumeWave;
    function restartWave() {
      resumeWave = wave((step) => {
        if (items().length > 1) {
          cursor.block();
          turn(step);
        }
      });
    }
    function trackHand(r) {
      if (pointer) return;
      if (!r || room.closest("[inert]")) {
        cursor.clear();
        if (tracking) hints(false);
        restartWave();
        return;
      }
      if (performance.now() < waitForTouch) return;
      if (!tracking) hints(true);
      cursor.follow(r);
      if (cursor.magnifying() || r.palmY < 0.36 || r.palmY > 0.68) restartWave();
      else resumeWave(r);
    }
    // Single-finger and mouse drags preview the adjacent page before release.
    // A short tap keeps the usual detail navigation. Long holds share the
    // dwell controls and must not also fire a synthetic click.
    room.onpointerdown = (e) => {
      if (!e.isPrimary || e.button !== 0) return;
      if (e.target.closest(".g-camera")) {
        waitForTouch = 0;
        return;
      }
      cursor.clear();
      touchActivated = false;
      swipeBlock = false;
      restartWave();
      pointer = { id: e.pointerId, x: e.clientX, y: e.clientY, page: spread.contains(e.target) };
      if (pointer.page) spread.setPointerCapture(e.pointerId);
      cursor.move(e.clientX, e.clientY, false);
    };
    room.onpointermove = (e) => {
      if (e.pointerId !== pointer?.id || touchActivated) return;
      const dx = e.clientX - pointer.x, dy = e.clientY - pointer.y;
      if (cursor.magnifying() || !pointer.page || items().length === 1 || (!swipeBlock && Math.abs(dx) < 12)) {
        cursor.move(e.clientX, e.clientY, false);
        return;
      }
      if (!swipeBlock && Math.abs(dx) < Math.abs(dy)) return;
      swipeBlock = true;
      cursor.clear();
      const direction = Math.sign(dx) || 1;
      const cards = items();
      if (pointer.direction !== direction) {
        pointer.direction = direction;
        front.querySelector(".air-next")?.remove();
        const next = cards[(view.index - direction + cards.length) % cards.length];
        front.insertAdjacentHTML("beforeend", `<div class="air-next" aria-hidden="true" style="left:${-direction*100}%">${content(next)}</div>`);
      }
      const distance = clamp(dx / spread.clientWidth, -1, 1);
      front.style.transform = `translateX(${distance * 100}%)`;
    };
    const release = (e) => {
      if (e.pointerId !== pointer?.id) return;
      const dx = e.clientX - pointer.x;
      const dy = e.clientY - pointer.y;
      const wasPage = pointer.page;
      if (cursor.magnifying()) touchActivated = true;
      cursor.clear();
      pointer = null;
      waitForTouch = performance.now() + 450;
      if (wasPage && e.type === "pointerup" && !touchActivated &&
          Math.abs(dx) > 46 && Math.abs(dy) < Math.abs(dx) * 0.65 && items().length > 1)
        turn(dx > 0 ? -1 : 1);
      else if (wasPage && swipeBlock) {
        front.querySelector(".air-next")?.remove();
        front.style.transform = "";
      }
    };
    room.onpointerup = room.onpointercancel = room.onlostpointercapture = release;
    room.onpointerleave = (e) => {
      if (pointer?.id === e.pointerId && !pointer.page) release(e);
    };
    room.onclick = (e) => {
      const button = e.target.closest("button");
      if (e.detail && (touchActivated || swipeBlock)) {
        e.preventDefault();
        return;
      }
      if (button) select(button.dataset.g, false);
    };
    restartWave();
    turn();
    const stop = camera(q(".g-camera"), "hand", ctx, trackHand, null, true);
    return () => {
      stop();
      cursor.clear();
    };
  }
  G.studio = (main, page, ctx) => ({ studio: menu, model, mirror, light, browse })[page](main, ctx);
})();
