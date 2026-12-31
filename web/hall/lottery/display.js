(() => {
  "use strict";
  const G = window.Guangda;
  const covers = {
    kapok: ["木棉金印", "轻点金印，打开红包"],
    silk: ["云锦丝带", "轻触如意结，解开丝带"],
    window: ["西关花窗", "轻叩双环，推开花窗"],
    moon: ["珠江映月", "轻触明珠，点亮江面"],
  };
  const kinds = Object.keys(covers);
  const esc = s => String(s ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const pct = rate => Number((rate / 100).toFixed(2)) + "%";
  const beijing = n => new Date((n + 28800) * 1000).toISOString().slice(0, 16).replace("T", " ");
  const num = n => String(n).padStart(4, "0");
  const cross = "cubic-bezier(.17,.8,.21,1)";
  const skin = kind => `<span class="gd-packet" data-kind="${kind}"><span class="gd-skin"></span></span>`;
  G.packetCovers = covers;
  G.packetSkin = skin;
  const folder = document.currentScript.src ? new URL(".", document.currentScript.src) : null;
  let prepared = false;
  G.preparePackets = fast => {
    if (!fast) G.warmLottery?.();
    if (prepared || !folder) return;
    prepared = true;
    for (const file of [innerWidth > 1.2*innerHeight ? "river.webp" : "portrait.webp","velvet.webp","packets.webp","gifts.webp"]) {
      const img = new Image();
      img.src = new URL(file,folder).href;
      img.decode?.().catch(()=>{});
    }
  };
  const classic = {gift:"限定礼盒",coaster:"花窗杯垫",bookmark:"木棉书签",flower:"木棉花"};
  G.prizeGroups = {
    香氛美妆: {perfume:"山茶香水",cream:"凝玉面霜",handcream:"花香护手霜",skincare:"旅行护肤套装"},
    数码好物: {camera:"即拍相机",earbuds:"无线耳机",speaker:"蓝牙音箱",watch:"智能手表"},
    居家生活: {flask:"随行保温杯",candle:"琥珀香薰蜡烛",tea:"青瓷茶具",lamp:"月兔小夜灯"},
    岭南文创: {lion:"醒狮玩偶",fan:"广绣团扇",sachet:"锦缎香囊",scarf:"木棉丝巾"},
    节日礼遇: {voucher:"花礼代金券",pass:"星光体验卡",bouquet:"春日花束",chocolate:"巧克力礼盒"},
    经典图案: classic,
  };
  const illustrations = Object.assign({}, ...Object.values(G.prizeGroups));
  const seams = {
    kapok: ["M161 226C157 142 13 150 3 4","M164 226C179 14 320 85 321 5","M164 235C145 285 12 234 2 381","M166 240C180 282 310 247 323 172"],
    silk: ["M171 227C113 277 16 240 0 302","M187 226C220 134 322 143 324 55","M168 238C116 292 70 346 41 507","M179 243L179 332"],
    window: ["M162 280V0","M162 280V562","M158 280H59V123L113 61Q114 17 156 17","M166 280H266V123L211 61Q210 17 168 17"],
    moon: ["M144 219C137 101 313 163 323 5","M156 238C179 345 11 311 1 410","M145 237C138 302 40 249 0 299"],
  };
  G.packetArt = function (art, eid) {
    const pic = Number.isSafeInteger(art) && art > 0;
    if (!pic && (typeof art !== "string" || !Object.hasOwn(illustrations, art))) art = "flower";
    const src = pic ? (eid ? `/api/lottery/art/${eid}/${art}` : `/media/${art}`) :
      Object.hasOwn(classic, art) ? "" : new URL(`prizes/${art}.webp`,folder).href;
    return `<span class="gd-prize" data-art="${pic ? "custom" : art}">${src ? `<img alt="" src="${src}">` : ""}</span>`;
  };

  // A very short paper rustle and three harmonics. This creates no media
  // element or microphone input and is instantiated only by a local tap.
  function chimes(volume) {
    let ctx, out;
    function update() {
      if (out) out.gain.value = Math.min(1, Math.max(0, volume())) * .21;
    }
    function play(key) {
      if (!volume() || !window.AudioContext) return;
      try {
        if (!ctx) {
          ctx = new AudioContext();
          out = ctx.createGain();
          out.connect(ctx.destination);
        }
        update();
        ctx.resume().catch(() => {});
        const at = ctx.currentTime;
        if (key === "paper") {
          const length = Math.round(ctx.sampleRate * .42);
          const src = ctx.createBufferSource();
          src.buffer = ctx.createBuffer(1, length, ctx.sampleRate);
          const data = src.buffer.getChannelData(0);
          let z = 0;
          for (let i = 0; i < length; i++) {
            z = .91 * z + (Math.random() - .5) * .09;
            data[i] = z * Math.sin(Math.PI * i / length) ** 2;
          }
          src.connect(out);
          src.start();
          return;
        }
        const notes = key === "bell" ? [523.25, 783.99, 1046.5] : [659.25];
        notes.forEach((note, i) => {
          const osc = ctx.createOscillator(), gain = ctx.createGain(), t = at + i * .09;
          osc.frequency.value = note;
          gain.gain.setValueAtTime(.001, t);
          gain.gain.exponentialRampToValueAtTime(.26 / (i + 1), t + .021);
          gain.gain.exponentialRampToValueAtTime(.001, t + 1.17);
          osc.connect(gain).connect(out);
          osc.start(t);
          osc.stop(t + 1.2);
        });
      } catch { /* An unavailable audio device cannot block a guest. */ }
    }
    return { play, update, close() { ctx?.close().catch(() => {}); } };
  }

  function rules(c) {
    const pool = c.mode === "pool", n = c.capacity;
    const dates = (c.starts ? beijing(c.starts) : "开放时") + " 至 " + (c.ends ? beijing(c.ends) : "活动结束");
    const access = { staff: "由工作人员逐次放行", card: "每张活动卡可抽一次，兑奖请保留原卡", self: "自助参与，两次开封至少间隔 8 秒" };
    return `<h3>${esc(c.name)}</h3><p>${dates}（北京时间） · ${access[c.access]}</p>
      <p>${pool ? `共 ${n} 次，整场中奖占比 ${pct(c.rate)}。每拆一封就少一份，单次机会随剩余份数变化。` :
        `最多 ${n} 次，每次独立抽取，中奖率 ${pct(c.rate)}。任一奖品抽完即停止新抽奖。`}每款封面的中奖机会相同，确认开封才计次。</p>
      ${c.prizes.map(p => `<div class="gd-tier"><span>${esc(p.name)}${p.price ? " · ¥" + (p.price / 100).toFixed(2) : ""}${p.sold ? "（已抽完）" : ""}</span>
        <b>${pool ? `${n * p.rate / 10000} 份 · ` : ""}${pct(p.rate)}</b></div>`).join("")}
      <div class="gd-tier"><span>未中奖</span><b>${pool ? `${n * (10000 - c.rate) / 10000} 份 · ` : ""}${pct(10000 - c.rate)}</b></div>
      <p>${esc(c.rules)}</p><p>领奖地点　${esc(c.location)}${c.claim_by ? "\n兑奖截止　" + beijing(c.claim_by) : ""}</p>
      <p>主办方　${esc(c.organizer)}<br>活动咨询　${esc(c.contact)}</p>`;
  }

  function build(c, preview) {
    const choices = c.style === "choice" ? kinds : [c.style === "random" ? kinds[Math.floor(Math.random() * 4)] : c.style];
    const dialog = document.createElement("dialog");
    dialog.className = "gd-flowers";
    dialog.setAttribute("aria-label", "今日花开");
    dialog.innerHTML = `<div class="gd-film">
      <div class="gd-garden">
        <div class="gd-verse"><h1>今日花开</h1><p>${choices.length > 1 ? "轻触喜欢的红包" : "轻触这封红包"}</p></div>
        <div class="gd-lineup">${choices.map((k, i) => `<button type="button" class="gd-pick"
          aria-label="${covers[k][0]}" data-k="${k}" style="--n:${i}">${skin(k)}</button>`).join("")}</div>
      </div>
      <div class="gd-velvet" hidden>
        ${Array.from({length: 21}, (_, i) => `<span class="gd-firefly" style="--px:${i * 83 % 98}%;--py:${i * 29 % 86}%;--delay:-${i * 17 % 11}s"></span>`).join("")}
        <h2>花开见礼</h2>
        <button type="button" class="gd-open">
          <span class="gd-hold"><span class="gd-packet">
            <span class="gd-foil"></span><span class="gd-skin gd-panel-a"></span><span class="gd-skin gd-panel-b"></span>
            <span class="gd-skin gd-whole"></span>
            <svg class="gd-seams" viewBox="0 0 324 562" aria-hidden="true"></svg>
            <span class="gd-skin gd-clasp"></span><span class="gd-crest"></span>
          </span></span>
        </button>
        <p class="gd-cue" role="status"></p>
      </div>
      <div class="gd-award" hidden><div class="gd-slip" aria-live="polite"></div>
        <button type="button" class="gd-extend" aria-label="延长停留"></button></div>
      <button type="button" class="gd-back">返回</button>
      <button type="button" class="gd-skip" hidden>跳过动画</button>
      <div class="gd-expiring" hidden></div>
    </div><canvas hidden aria-hidden="true"></canvas>
    ${preview ? '<div class="gd-rehearsal">演练 · 不兑奖</div>' : ""}`;
    return dialog;
  }

  // "choice" and "seal" spend nothing. There is exactly one transition
  // that can call submit(). A skipped animation never re-enters that path.
  G.packetSession = function ({ offer, origin, preview, volume, change, submit, exit }) {
    const cfg = offer.config, reduce = matchMedia("(prefers-reduced-motion: reduce)");
    const dialog = build(cfg, preview), $ = (sel, root = dialog) => root.querySelector(sel);
    const page = $(".gd-film"), garden = $(".gd-garden"), velvet = $(".gd-velvet"), award = $(".gd-award");
    const gate = $(".gd-open"), cue = $(".gd-cue"), back = $(".gd-back");
    const skip = $(".gd-skip"), extend = $(".gd-extend");
    let sheet, terms;
    const reading = () => !!sheet && !sheet.hidden;
    const fx = G.packetMotion($("canvas"), !!cfg.fast || reduce.matches), clock = () => performance.now();
    const audio = chimes(() => cfg.sound ? volume() : 0);
    let step = "choice", ticket = offer.ticket, freeAt = clock() + offer.available_in * 1000;
    let selected, deadline, ticker, pointer, lastWait, seen = !!ticket;
    let fallback, chime, outcome, failed = false, pull;
    const fast = () => !!cfg.fast || reduce.matches;
    const stage = () => reading() ? "rules" : step === "seal" && !ready() ? "waiting" : step;
    const ready = () => ticket && clock() >= freeAt && !failed;
    const focus = el => el?.focus({preventScroll: true});
    const defaultTTL = () => step === "result" ? cfg.seconds : 75;
    function refresh() {
      deadline = clock() + defaultTTL() * 1000;
      $(".gd-expiring").hidden = true;
    }
    function state(next) {
      dialog.dataset.step = step = next;
      const interactive = next === "choice" || next === "seal";
      back.hidden = !interactive;
      if (terms) terms.hidden = !interactive;
      skip.hidden = next !== "drawing" || fast();
      garden.inert = next !== "choice";
      velvet.inert = next !== "seal";
      award.inert = next !== "result";
      refresh();
      change();
    }
    function status() {
      if (step !== "seal" || failed) return;
      const wait = Math.max(0, Math.ceil((freeAt - clock()) / 1000));
      const text = ready() ? covers[selected][1] : wait ? `再等 ${wait} 秒即可开启` :
        cfg.access === "card" ? "请出示活动卡，等待工作人员放行" : "请工作人员放行后开封";
      if (text === lastWait) return;
      cue.toggleAttribute("data-wait", !ready());
      cue.textContent = lastWait = text;
      gate.setAttribute("aria-label", text);
      gate.setAttribute("aria-disabled", String(!ready()));
      change();
    }
    function tick() {
      if (step === "closed") return;
      const left = Math.ceil((deadline - clock()) / 1000);
      if (left <= 0) return close();
      if (step === "result") {
        const label = "延长停留  ·  " + left + "s";
        if (label !== extend.textContent) extend.textContent = label;
      } else if (left <= 10) {
        const msg = $(".gd-expiring");
        msg.textContent = `${left} 秒后返回 · 轻触继续`;
        msg.hidden = false;
      }
      status();
    }
    function cancelEffects() {
      fx.clear();
      $(".gd-liftoff")?.remove();
      clearTimeout(fallback);
      clearTimeout(chime);
      page.style.clipPath = "";
    }
    function close() {
      if (step === "closed") return;
      const unused = (step === "choice" || step === "seal") ? ticket : "";
      step = "closed";
      cancelEffects();
      clearInterval(ticker);
      audio.close();
      reduce.removeEventListener("change", adjust);
      document.removeEventListener("visibilitychange", onHide);
      dialog.close();
      dialog.remove();
      // The GPU canvas is reused. Detach it so the reusable engine cannot
      // keep an earlier visitor's receipt or event handlers alive.
      dialog.replaceChildren();
      exit(unused);
    }
    function onHide() {
      if (document.hidden) close();
    }
    function showResult() {
      if (step !== "drawing" || !outcome) return;
      cancelEffects();
      velvet.hidden = true;
      state("result");
      tick();
      focus($(".gd-done"));
    }
    function adjust() {
      dialog.classList.toggle("gd-fast", fast());
      if (!fast()) return;
      cancelEffects();
      dialog.getAnimations({subtree: true}).forEach(a => a.cancel());
      showResult();
    }
    function fly(from, to) {
      const a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
      const dx = a.x - b.x + (a.width - b.width) * .5, dy = a.y - b.y + (a.height - b.height) * .5;
      const end = getComputedStyle(to).transform;
      to.animate([
        {transform: `translate(${dx}px, ${dy}px) scale(${a.width/b.width}) rotateY(-5deg) ${end === "none" ? "" : end}`},
        {transform: end},
      ], {duration: 680, easing: "cubic-bezier(.16,.84,.2,1.05)"});
    }
    function select(el) {
      if (step !== "choice" || reading()) return;
      cancelEffects();
      delete page.dataset.arrival;
      selected = el.dataset.k;
      pull = {x:0,y:0};
      gate.style.cssText = "";
      $(".gd-seams").innerHTML = seams[selected].map(d => `<path d="${d}" pathLength="1"/>`).join("");
      velvet.dataset.kind = $(".gd-open .gd-packet").dataset.kind = selected;
      velvet.hidden = false;
      back.textContent = $(".gd-lineup").childElementCount > 1 ? "换一封" : "返回";
      lastWait = null;
      state("seal");
      status();
      if (!fast()) {
        audio.play("paper");
        fly($(".gd-packet", el), $(".gd-hold"));
        velvet.animate([{opacity: .1}, {opacity: 1}], {duration: 420, easing: cross});
        $(".gd-velvet h2").animate([{opacity: 0, transform: "translateY(18%)"}, {opacity: 1, transform: "none"}],
          {duration: 630, delay: 120, fill: "backwards", easing: cross});
      }
      garden.hidden = true;
      focus(gate);
    }
    function goBack() {
      if (reading()) {
        sheet.hidden = true;
        garden.inert = step !== "choice";
        velvet.inert = step !== "seal";
        terms.inert = back.inert = false;
        focus(terms);
        change();
      } else if (step === "seal" && !failed) {
        garden.hidden = false;
        const el = $(`.gd-pick[data-k="${selected}"]`);
        if (!fast()) fly($(".gd-hold"), el);
        velvet.hidden = true;
        back.textContent = "返回";
        state("choice");
        focus(el);
      } else if (step === "drawing") showResult();
      else if (step !== "request") close();
    }
    function reveal(result) {
      outcome = result;
      const {won, name, art, price, message, id, claim_by, location} = result;
      const size = name.length <= 7 ? "" : name.length <= 14 ? 'data-long="yes"' : 'data-long="extra"';
      const card = cfg.access === "card";
      $(".gd-slip").innerHTML = `<p class="gd-kicker">${won ? "恭喜中奖" : "送你一朵木棉"}${won && price ? `<span class="gd-value">价值 ¥${(price / 100).toFixed(2)}</span>` : ""}</p>
        <h2 ${size}>${esc(name)}</h2>${G.packetArt(art, preview ? 0 : offer.id)}
        <div class="gd-detail" tabindex="0">
          ${message ? `<p class="gd-dedication">${esc(message)}</p>` : ""}
          ${won ? `<p><span class="gd-number">${preview ? "演练" : (card ? "卡号 " : "编号 ") + num(id)}</span>　请${card ? "凭原卡" : ""}前往${esc(location)}领取</p>
          ${claim_by ? `<small>请在 ${beijing(claim_by)} 前领取</small>` : ""}` : ""}
        </div><button type="button" class="gd-done">完成</button>`;
      const img = $(".gd-prize img");
      if (img) img.onerror = () => { img.parentElement.dataset.art = "gift"; img.remove(); };
      $(".gd-done").onclick = close;
      award.toggleAttribute("data-miss", !won);
      award.hidden = false;
      // Finish on the actual flower of the bookmark or the centre of the
      // configured artwork. Measure before the paper's entrance transform.
      const r = $(".gd-prize").getBoundingClientRect();
      const offset = {bookmark:[.50,.32,.22],gift:[.41,.53,.16],flower:[.5,.56,.45]}[art] || [.5,.5,.2];
      const landing = [2*(r.left+r.width*offset[0])/innerWidth - 1, 1-2*(r.top+r.height*offset[1])/innerHeight,
        r.width * offset[2] / Math.min(innerWidth,innerHeight)];
      state("drawing");
      if (fast()) return showResult();
      audio.play("paper");
      chime = setTimeout(() => audio.play(won ? "bell" : "note"), 1090);
      fallback = setTimeout(showResult, 2680);
      fx.bloom(selected, showResult, pull, landing);
    }
    async function draw() {
      if (step !== "seal" || reading()) return;
      if (!ready()) {
        if (!fast()) cue.animate([{opacity: .3}, {opacity: 1}], {duration: 400});
        return;
      }
      cue.textContent = "正在开封…";
      state("request");
      try {
        const result = await submit(selected, ticket);
        if (step === "request") reveal(result);
      } catch (error) {
        if (step !== "request") return;
        failed = true;
        cue.textContent = error.message || "请让工作人员核对本轮记录";
        cue.setAttribute("data-wait", "");
        gate.setAttribute("aria-disabled", "true");
        back.textContent = "返回";
        state("seal");
        focus(back);
      }
    }
    function release(e) {
      if (pointer?.id !== e.pointerId) return;
      const moved = pointer.moved;
      pointer = null;
      gate.removeAttribute("data-held");
      gate.style.removeProperty("--lift");
      if (moved && e.type === "pointerup") draw();
      else if (e.type !== "pointerup") gate.style.cssText = "";
    }
    gate.onpointerdown = e => {
      if (!e.isPrimary || e.button || step !== "seal" || !ready()) return;
      const rect = gate.getBoundingClientRect();
      pointer = {x: e.clientX, y: e.clientY, id: e.pointerId, at:clock(), width:rect.width};
      pull = {x: (e.clientX-rect.x)/rect.width-.5, y: (e.clientY-rect.y)/rect.height-.5};
      gate.setPointerCapture(e.pointerId);
      if (!fast()) {
        gate.dataset.held = "";
        gate.style.setProperty("--lift", ".97");
      }
    };
    gate.onpointermove = e => {
      if (pointer?.id !== e.pointerId) return;
      const dx = e.clientX - pointer.x, dy = e.clientY - pointer.y;
      if (Math.hypot(dx, dy) > 14) pointer.moved = true;
      if (fast()) return;
      const force = Math.min(2, 1 + 82 / Math.max(24,clock()-pointer.at));
      pull.x = Math.tanh(dx * 1.9 / pointer.width);
      pull.y = Math.tanh(dy * 1.9 / pointer.width);
      gate.style.setProperty("--tiltX", (-15 * pull.y) + "deg");
      gate.style.setProperty("--tiltY", (21 * pull.x) + "deg");
      gate.style.setProperty("--dx", (pull.x*force*6) + "%");
      gate.style.setProperty("--dy", (pull.y*force*4) + "%");
      gate.style.setProperty("--lift", String(.97 + Math.min(.09, Math.hypot(pull.x,pull.y) * .11)));
    };
    gate.onpointerup = gate.onpointercancel = gate.onlostpointercapture = release;
    gate.onclick = draw;
    dialog.oncancel = e => { e.preventDefault(); goBack(); };
    dialog.onpointerdown = dialog.onkeydown = dialog.onwheel = refresh;
    dialog.onclick = e => e.stopPropagation();
    for (const el of dialog.querySelectorAll(".gd-pick")) el.onclick = () => select(el);
    function syncRules(config) {
      if (!!config.show_rules === !!terms) return;
      if (!config.show_rules) {
        if (reading()) goBack();
        if (document.activeElement === terms) focus(step === "seal" ? gate : back);
        terms.remove();
        sheet.remove();
        terms = sheet = null;
        return;
      }
      page.insertAdjacentHTML("beforeend", `<button type="button" class="gd-terms">活动规则</button>
        <div class="gd-veil" hidden><div class="gd-page" role="dialog" aria-label="活动规则" aria-modal="true">
          <h2>活动规则</h2><button type="button" class="gd-quit">关闭</button>
          <div class="gd-conditions" tabindex="0">${rules(config)}</div></div></div>`);
      sheet = $(".gd-veil");
      terms = $(".gd-terms");
      terms.onclick = () => {
        cancelEffects();
        sheet.hidden = false;
        terms.inert = back.inert = garden.inert = velvet.inert = true;
        $(".gd-conditions").scrollTop = 0;
        focus($(".gd-quit"));
        change();
      };
      $(".gd-quit").onclick = goBack;
    }
    syncRules(cfg);
    back.onclick = goBack;
    skip.onclick = showResult;
    extend.onclick = () => { refresh(); tick(); };
    function start() {
      document.body.append(dialog);
      dialog.showModal();
      focus(back);
      reduce.addEventListener("change", adjust);
      document.addEventListener("visibilitychange", onHide);
      adjust();
      if (!fast()) {
        if (origin.width) {
          const launch = document.createElement("span");
          launch.className = "gd-liftoff";
          launch.style.cssText = `width:${origin.width}px;left:${origin.x*100}%;top:${origin.y*100}%`;
          launch.innerHTML = skin("kapok");
          dialog.append(launch);
          launch.onanimationend = () => launch.remove();
        }
        page.dataset.arrival = "";
        page.style.clipPath = "inset(0 100% 0 0)";
        audio.play("paper");
        fallback = setTimeout(cancelEffects, 1470);
        fx.enter(page, origin, cancelEffects);
      }
      refresh();
      ticker = setInterval(tick, 250);
      change();
    }
    function update(next) {
      audio.update();
      if (["request", "drawing", "result"].includes(step)) return;
      if (!next || next.id !== offer.id || (ticket && ticket !== next.ticket)) return close();
      syncRules(next.config);
      ticket = next.ticket;
      freeAt = clock() + next.available_in * 1000;
      if (!seen && ticket) {
        seen = true;
        if (step === "seal") refresh();
      }
      status();
    }
    return { start, update, close, sound: audio.update, stage: () => step === "request" ? "drawing" : stage(),
      get pending() { return ["request","drawing","result"].includes(step); } };
  };

  G.packetEntry = function (tap) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "gd-float";
    node.setAttribute("aria-label", "红包抽奖");
    node.innerHTML = skin("kapok");
    node.hidden = true;
    node.onclick = e => {
      e.stopPropagation();
      const r = node.getBoundingClientRect();
      tap({x: (r.x + r.width / 2) / innerWidth, y: (r.y + r.height * .42) / innerHeight, width:r.width});
    };
    function display(c) {
      if (c) {
        G.preparePackets(c.fast);
        node.style.setProperty("--x", c.x + "%");
        node.style.setProperty("--y", c.y + "%");
        node.style.setProperty("--zoom", c.size / 100);
        node.classList.toggle("gd-fast", !!c.fast);
      }
      node.hidden = !c;
    }
    return {node, display};
  };

  // The host provides a specific local sample. A rehearsal never calls the
  // paired device API, including when the browser also has a device cookie.
  G.rehearseLottery = function (config, index, done, origin = {x: config.x / 100, y: config.y / 100}) {
    const p = index < 0 ? null : config.prizes[index];
    const session = G.packetSession({
      offer: {config, ticket: "sample", available_in: 0}, origin, preview: true, volume: () => .65,
      change() {}, exit: done,
      async submit() {
        return {won: !!p, name: p ? p.name : "本次未中奖", message: p ? p.message : config.miss,
          art: p ? p.art : "flower", price: p ? p.price : 0, location: config.location, claim_by: config.claim_by};
      },
    });
    session.start();
    return session;
  };
})();
