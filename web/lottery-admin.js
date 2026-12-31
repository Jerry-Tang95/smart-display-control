// No device tokens, claim codes or drafts are stored in the browser.
function lotteryStageName(key) {
  return {entry: "红包已显示", choice: "选择红包", rules: "查看规则", waiting: "等待放行",
    seal: "等待开封", drawing: "正在开封", result: "查看结果"}[key];
}

function renderLottery(initial) {
  "use strict";
  const G = window.Guangda, copy = G.copy;
  const labels = {draft: "草稿", live: "已发布", paused: "已暂停", ended: "已结束"};
  const methods = {staff: "工作人员放行", card: "一次性活动卡", self: "自助参与"};
  const modes = {pool: "固定总份数", fixed: "每次固定概率"};
  const arts = Object.assign({}, ...Object.values(G.prizeGroups));
  const tabs = {overview: "活动概览", look: "红包样式", pool: "奖池设置", desk: "现场核销", list: "抽奖记录"};
  const fmt = n => n == null ? "" : (n / 100).toFixed(2);
  const percent = n => fmt(n) + "%";
  const number = n => String(n).padStart(4, "0");
  const asTime = t => t ? new Date((t + 28800) * 1000).toISOString().slice(0,16) : "";
  const outside = (n, a, b) => !Number.isInteger(n) || n < a || n > b;
  const active = e => e && ["live", "paused"].includes(e.status);
  const button = (key, title, cls = "", extra = "") =>
    `<button type="button" data-lt="${key}" class="${cls}" ${extra}>${title}</button>`;
  const off = disabled => disabled ? "disabled" : "";
  function example() {
    return {
      name: "花开见礼", organizer: "", contact: "", location: "礼宾台",
      rules: "请在现场按工作人员指引参与。中奖后请向工作人员出示结果并核销领取。", miss: "愿你途经的每一座城，都有一树花开。",
      mode: "pool", access: "card", style: "choice", visibility: "always", x: 93, y: 69, size: 100,
      seconds: 15, sound: 0, fast: 0, show_rules: 0, capacity: 200, rate: 2000, starts: 0, ends: 0, claim_by: 0,
      prizes: [
        {name: "限定礼盒", art: "gift", price: 0, stock: 2, rate: 100, message: "这一份心意，等你亲手打开。"},
        {name: "花窗杯垫", art: "coaster", price: 0, stock: 8, rate: 400, message: "把岭南的一扇窗，留在茶香里。"},
        {name: "木棉书签", art: "bookmark", price: 0, stock: 30, rate: 1500, message: "愿你翻开的下一页，也有花开。"},
      ],
    };
  }

  const root = document.createElement("div");
  root.className = "lt";
  main.append(root);
  const get = s => root.querySelector(s);
  let data = initial, selected, cfg, dirty = false, changedElsewhere = false, tab, busy = false, closed = false;
  let box, preview, pageBefore = [], receipts, serial = 0, fetching = false, syncAt = 0, lastKey;
  let query = "", pendingOnly = false, cardNumber = "", editing = false;
  const isDraft = () => !selected || selected.status === "draft";
  const archived = () => !!selected?.deleted_at;
  const collection = (state = data) => archived() ? state.deleted : state.events;
  const editable = () => data.admin && !data.frozen && (isDraft() || (active(selected) && (editing || tab === "look")));
  const live = () => data.events.find(active);
  const statusTag = e => e?.deleted_at ? "已删除" : labels[e?.status] || "新草稿";
  const progress = () => active(selected) ? selected.reason || "进行中" : statusTag(selected);
  const totals = () => ({total:selected.stats.total, printed:selected.printed});
  const availableCards = () => cfg.capacity - selected.stats.total - selected.unused;
  const stage = () => {
    const screen = status.screen, item = screen.report.lottery;
    if (!active(selected)) return "";
    if (!screen.online) return "播放端离线";
    if (!data.playable) return "当前播控或展厅优先，请先恢复普通轮播";
    if (item && item.id === selected.id) return lotteryStageName(item.stage);
    if (selected.reason) return "红包入口未开放";
    if (!selected.gate && selected.config.visibility === "grant") return "放行后显示，请在「现场核销」放行一位";
    if (!selected.gate && selected.config.visibility === "periodic") return "间歇显示，每 30 秒出现约 13 秒";
    return "等待播放端显示红包，若长时间未出现请检查播放页";
  };
  const dirtyCheck = () => !dirty || confirm("当前抽奖设置尚未保存，确认放弃修改？");
  const leave = () => !busy && dirtyCheck();
  function beforeUnload(e) {
    if (dirty || busy || box?.classList.contains("lt-print")) {
      e.preventDefault();
      e.returnValue = "";
    }
  }
  window.addEventListener("beforeunload", beforeUnload);
  function destroy() {
    closed = true;
    serial++;
    preview?.close();
    box?.close();
    box?.remove();
    root.remove();
    window.removeEventListener("beforeunload", beforeUnload);
  }
  function choose(item, target, seed) {
    selected = item;
    editing = false;
    cfg = copy(seed || item?.config || example());
    tab = target || (data.admin ? "overview" : "desk");
    dirty = false;
    changedElsewhere = false;
    cardNumber = query = "";
    pendingOnly = false;
    receipts = lastKey = null;
    pageBefore = [];
    render();
  }
  function markDirty() {
    dirty = true;
    root.setAttribute("data-dirty", "");
    validate();
  }
  function getValue(path) {
    return path.split(".").reduce((obj, k) => obj[k], cfg);
  }
  function input(key, type = "text", limit, label = "") {
    const val = getValue(key);
    const decimal = type === "percent", integer = type === "integer", stamp = type === "date";
    const content = decimal ? fmt(val) : stamp ? asTime(val) : val;
    const attrs = decimal || integer ? `inputmode="${decimal ? "decimal" : "numeric"}" maxlength="9"` :
      stamp ? 'type="datetime-local"' : `maxlength="${limit}"`;
    return `<input autocomplete="off" data-field="${key}" data-type="${type}" value="${esc(content)}" ${attrs}
      ${label ? `aria-label="${esc(label)}"` : ""} ${off(!editable())}>`;
  }
  function textBox(key, title, max, tall = false) {
    return `<label>${title}${tall ? `<textarea rows="3" data-field="${key}" maxlength="${max}" ${off(!editable())}>${esc(cfg[key])}</textarea>` :
      input(key,"text",max)}</label>`;
  }
  const dropdown = (key, map) => `<select data-field="${key}" ${off(!editable())}>${options(Object.entries(map),cfg[key])}</select>`;
  const unit = (key, type, unit, title) => `<span class="lt-unit">${input(key,type,0,title)}<span>${unit}</span></span>`;
  const segment = (key, map) => `<div class="lt-segment">${Object.entries(map).map(([v,label]) => button("set", label, "",
    `data-key="${key}" data-to="${v}" aria-pressed="${cfg[key] === v}" ${off(!editable())}`)).join("")}</div>`;
  function nav() {
    const eventOptions = collection().map(e => [e.id, e.config.name + " · " + statusTag(e) + " #" + e.id]);
    if (!selected) eventOptions.unshift([0, data.admin ? "新建活动 · 草稿" : "暂无活动"]);
    const list = Object.keys(tabs).filter(k => data.admin || ["desk", "list"].includes(k));
    return `<div class="bar"><h1>红包抽奖</h1>
      <select id="lt-event" aria-label="切换活动">${options(eventOptions,selected?.id || 0)}</select>
      ${data.admin ? button("new", icon("plus") + "新建活动", "lt-new",off(!!data.frozen)) : ""}
      ${archived() ? button("back","返回活动列表") : data.deleted.length ? button("trash",`已删除 (${data.deleted.length})`,"lt-link") : ""}
      <span class="gap"></span>
      ${data.admin ? button("toggle", `总开关<span></span>`, "lt-toggle",
        `role="switch" aria-checked="${!!data.enabled}" ${off(data.frozen || editing || changedElsewhere)}`) :
        tag(data.enabled ? "总开关已开" : "总开关已关")}
      </div>
      <div class="lt-tabs">${list.map(key => button("tab",tabs[key],"",
        `data-tab="${key}" aria-pressed="${tab === key}" ${off(editing && ["desk","list"].includes(key))}`)).join("")}</div>
      <div class="lt-warning" id="lt-stale" ${changedElsewhere ? "" : "hidden"}>活动在另一台设备上有更新，刷新前请先保留未保存的内容。${button("reload", "刷新")}</div>
      ${data.frozen ? `<div class="lt-warning">备份已恢复。为防重复发奖，抽奖和核销已冻结。请先和现场流水核对。
        ${data.admin ? button("review", "确认已对账") : ""}</div>` : ""}`;
  }
  function stats() {
    if (!selected) return "";
    const s = selected.stats;
    return `<div class="lt-metrics">${[["已抽",s.total],["中奖",s.won],["待核销",s.pending],["已核销",s.claimed]]
      .map(([label, n]) => `<div>${label}<b>${n}</b></div>`).join("")}
      ${s.expired ? `<small>另有 ${s.expired} 份已过兑奖期限，未计入待核销。</small>` : ""}</div>`;
  }
  function overview() {
    const exists = !!selected && !isDraft();
    const locked = data.frozen || editing || dirty || changedElsewhere;
    const future = active(selected) && selected.config.starts > data.now;
    return `<div class="lt-overview">
      <section class="lt-card">
        <div class="lt-lead"><div class="lt-poster"><span>今日花开</span>
          <div>${Object.keys(G.packetCovers).map(G.packetSkin).join("")}</div></div>
          <div><div class="lt-caption">${statusTag(selected)}　·　${methods[cfg.access]}</div>
          <h2 id="lt-name">${esc(cfg.name)}</h2>
          <p>${modes[cfg.mode]}　${cfg.capacity} 次　·　中奖率 ${percent(cfg.rate)}</p>
          ${exists ? `<p><b id="lt-progress">${esc(progress())}</b>　${active(selected) ? `<span id="lt-screen">${stage()}</span>` : ""}</p>` :
            `<p>${data.enabled && !live() ? "总开关已开，请先发布活动。草稿不会在大屏显示。" :
              !selected ? "预填的是虚构奖品。请核对内容，补全主办方与咨询方式。" : "草稿仅用于预览，确认发布后才会在大屏生效。"}</p>`}
          ${future ? `<p id="lt-start">当前安排在北京时间 ${date(selected.config.starts)} 开始。要提前开放，请修改活动并清空开始时间。</p>` : ""}
          ${archived() ? "<p>已停止抽奖。记录保留，未过期的奖品仍可核销。</p>" : ""}
          <div class="lt-line">
          ${button("tab",editing ? "修改奖池" : "查看奖池","",'data-tab="pool"')}
          ${active(selected) && !editing ? button(selected.status === "live" ? "pause" : "resume",
            selected.status === "live" ? "暂停活动" : "恢复活动","",off(locked)) + button("end","结束活动","lt-danger",off(locked)) : ""}
          ${exists && !editing ? button("clone","复制为草稿","",off(locked)) +
            (archived() ? button("restore_event","还原至已结束","",off(locked)) : button("delete","删除活动","lt-danger",off(locked))) : ""}</div></div>
        </div>
        ${exists ? stats() : ""}
        <div class="lt-rules">
          ${button("rules","大屏显示活动规则<span></span>","lt-toggle",
            `role="switch" aria-checked="${!!cfg.show_rules}" ${off(data.frozen || changedElsewhere || (!isDraft() && (!active(selected) || (dirty && !editing))))}`)}
          <p>${cfg.show_rules ? "顾客可在「今日花开」查看活动说明、奖品及中奖率。" : "隐藏规则入口，抽奖与核销不受影响。"}
            ${active(selected) && !editing ? "切换后立即生效。" : editing ? "保存修改后生效。" : isDraft() ? "发布后生效。" : ""}</p>
        </div>
      </section>
      <section class="lt-card">
        <div class="lt-line"><h2>${editing ? "正在修改活动" : "活动信息"}</h2><span class="gap"></span>${button("access",icon("users")+"员工权限","",off(data.frozen || editing || changedElsewhere))}</div>
        ${editing ? "<p>保存前，大屏继续按原设置运行。修改仅影响后续抽奖，已中奖的顾客按原记录领奖。</p>" : ""}
        <div class="lt-fields">
          ${textBox("name", "活动名称", 24)}
          <label>参与方式${dropdown("access",methods)}</label>
          ${textBox("organizer", "主办方", 80)}${textBox("contact", "咨询方式", 100)}
          ${textBox("location", "领奖地点", 80)}
          <label>兑奖截止（选填）${input("claim_by","date")}</label>
          <label>开始时间（北京时间）${input("starts","date")}</label>
          <label>结束时间（北京时间）${input("ends","date")}</label>
        </div>
        <p id="lt-access">${accessHint()}</p>
        <p>开始时间留空，活动发布并开启总开关后即可开始。设置兑奖截止时间需填写结束时间。
          ${editable() ? button("clearStart","清空开始时间","lt-link") : ""}</p>
        ${textBox("rules", "活动说明与领取条件",800,true)}
      </section></div>`;
  }
  function accessHint() {
    return {
      staff: "工作人员每次放行一位，120 秒内有效。退出未开封会收回资格。礼品请在现场交付。",
      card: "发布后在现场核销页制卡。工作人员输入卡号放行，顾客凭原卡兑奖。核销码不在大屏显示。",
      self: "自助模式不核验身份，间隔 8 秒即可再抽，无法限定每人一次。限次活动建议使用活动卡。",
    }[cfg.access];
  }
  function look() {
    const visibility = {always:"持续悬浮",periodic:"间歇显示"};
    if (cfg.access !== "self") visibility.grant = "放行后显示";
    const toggle = (k,text) => `<label class="check"><input type="checkbox" data-field="${k}"
      ${cfg[k] ? "checked" : ""} ${off(!editable())}>${text}</label>`;
    return `<section class="lt-card">
      <div class="lt-line"><h2>选择红包封面</h2><span class="gap"></span>
        ${segment("style",{choice: "顾客自选",random: "随机一款"})}</div>
      <div class="lt-covers">${Object.entries(G.packetCovers).map(([style,[name]]) => button("set",
        G.packetSkin(style) + name,"",`data-key="style" data-to="${style}" aria-pressed="${cfg.style === style}" ${off(!editable())}`)).join("")}</div>
      <p>选择单款可固定封面。轮播时始终只显示一个木棉红包，各封面的中奖机会相同。</p>
      </section>
      <section class="lt-card lt-position">
        <div><h2>轮播入口</h2><div class="lt-screen-sample">${G.packetSkin("kapok")}</div>
          <p>可拖动示意屏中的红包，实际位置会避开屏幕边缘。</p></div>
        <div class="lt-settings">
          <label>出现方式${dropdown("visibility", visibility)}</label>
          ${[["x","水平位置",5,95],["y","垂直位置",12,80],["size","红包大小",65,150]].map(([k,label,min,max]) =>
            `<label class="lt-slider">${label}<input data-field="${k}" type="range" min="${min}" max="${max}" value="${cfg[k]}" ${off(!editable())}><output data-value="${k}">${cfg[k]}%</output></label>`).join("")}
          <div class="lt-line">结果停留${unit("seconds","integer","秒","结果停留")}<small>5 至 120 秒</small></div>
          <div class="lt-line">${toggle("sound","纸声与和弦")}${toggle("fast","简化动效")}</div>
          <p>间歇显示时每 30 秒出现约 13 秒，放行后持续可见。自助参与无需放行。静音时不播放音效。</p>
        </div>
      </section>`;
  }

  function awarded(p) {
    if (!editing || p.slot == null) return 0;
    const index = selected.config.prizes.findIndex(old => old.slot === p.slot);
    return selected.stats.counts[index] || 0;
  }
  function pool() {
    const fixed = cfg.mode === "fixed";
    return `<section class="lt-card">
      <div class="lt-line lt-mode"><b>抽奖方式</b>${segment("mode",modes)}
        <span class="gap"></span>共 ${unit("capacity","integer","次","总次数")}</div>
      <p>${fixed ? "每次独立抽取，实际中奖数会浮动。任一奖项库存用完即停止新抽奖。" :
        "按整场份数不放回抽取，每项必须是整份。提前结束时，已抽比例可能与整场不同。"}</p>
      <div class="lt-line lt-allocation"><b>总中奖率</b>${unit("rate","percent","%","总中奖率")}
        ${editable() ? button("sum","使用各档合计","lt-link") : ""}
        <span id="lt-sum"></span><span class="gap"></span><b id="lt-amount"></b></div>
      <div class="lt-pool">
        <div class="lt-prize lt-head"><span>奖项</span><span>红包内容</span><span>占全部抽奖</span>
        <span>${fixed ? "预期份数" : "对应份数"}</span><span>实际库存</span><span>${isDraft() ? "库存校验" : editing ? "已中 / 可再发" : "剩余可抽"}</span></div>
        ${cfg.prizes.map((p,i) => `<div class="lt-prize">
          <button type="button" class="lt-art lt-link" data-lt="details" data-index="${i}" aria-label="查看奖品 ${i+1} 的图片与详情">
            ${G.packetArt(p.art)}<small>${String(i+1).padStart(2,"0")}</small>
          </button>
          <div class="lt-prize-name">${input("prizes."+i+".name","text",36,"奖品 "+(i+1))}
            ${button("details",icon("image")+"图片、价值与祝福","lt-link",`data-index="${i}"`)}</div>
          <label><small>占全部抽奖</small>${unit("prizes."+i+".rate","percent","%","奖品 "+(i+1)+" 的中奖率")}</label>
          <span><small>${fixed ? "预计" : "对应"}份数</small><b data-count="${i}"></b></span>
          <label><small>实际库存</small>${input("prizes."+i+".stock","integer",0,"奖品 "+(i+1)+" 的库存")}</label>
          <span data-supply="${i}"></span>
          ${editable() ? button("remove",icon("minus"),"lt-remove",`aria-label="移除奖项 ${i+1}" data-index="${i}" ${off(cfg.prizes.length===1 || awarded(p))}`) : ""}
        </div>`).join("")}
        <div class="lt-prize lt-blank">
          <span>未中奖</span><label><small>祝福语</small>${input("miss","text",80,"未中奖祝福语")}</label>
          <span id="lt-blank"></span><span id="lt-blanks"></span><span>无需库存</span>
        </div>
      </div>
      ${editing ? "<p>份数按整场累计。已中奖档位可改内容，不能移除。已发份数会从各档名额中扣除。</p>" : ""}
      ${editable() ? `<div class="lt-line lt-add">${button("add",icon("plus")+"添加奖项","",off(cfg.prizes.length>=12))}
        ${button("balance","将剩余比例分给末档","lt-link")}<span class="gap"></span><small>最多 12 项，概率精确至 0.01%</small></div>` : ""}
      </section>`;
  }
  function checkPool() {
    const pool = cfg.mode === "pool";
    const total = cfg.prizes.reduce((n,p)=>n + (p.rate || 0),0);
    const count = n => n / 10000;
    const expected = count(cfg.rate * cfg.capacity);
    const show = (selector, value, bad = false) => {
      const el = get(selector);
      if (el) {
        el.textContent = value;
        el.classList.toggle("lt-bad",bad);
      }
    };
    show("#lt-sum", `已分配 ${percent(total)}　 未中奖 ${percent(10000-cfg.rate)}`, total !== cfg.rate);
    show("#lt-amount", (pool ? "" : "预计 ") + expected + " 份奖品", pool && !Number.isInteger(expected));
    show("#lt-blank", percent(10000-cfg.rate) + " · 自动");
    show("#lt-blanks", count((10000-cfg.rate) * cfg.capacity) + " 份");
    let issue = outside(cfg.capacity,1,100000) ? "总次数需在 1 到 100000 之间" :
      outside(cfg.rate,1,10000) ? "总中奖率需在 0.01% 到 100% 之间" :
      total !== cfg.rate ? `已分配与总中奖率相差 ${percent(Math.abs(cfg.rate-total))}，请核对各档比例` : "";
    if (!issue && editing) {
      const s = selected.stats, min = s.total + selected.unused;
      if (cfg.capacity < min) issue = `已抽 ${s.total} 次，另有 ${selected.unused} 张未使用卡，总次数至少为 ${min}`;
      else if (pool && cfg.capacity-expected < s.total-s.won) issue = `未中奖名额不能少于已有的 ${s.total-s.won} 次`;
      else if (selected.unused && cfg.access !== "card") issue = "切换参与方式前，请先处理未使用的活动卡";
      else if (selected.config.prizes.some(old => awarded(old) && !cfg.prizes.some(p=>p.slot === old.slot)))
        issue = "移除的奖项已有顾客中奖，请取消修改并重新核对";
    }
    const names = new Set();
    cfg.prizes.forEach((p,i) => {
      const n = count(p.rate * cfg.capacity), negative = p.stock < n, minor = pool && !Number.isInteger(n);
      const name = p.name.trim(), won = awarded(p), left = (pool ? n : p.stock) - won;
      const error = !name || names.has(name) ? "请填写不同的奖品名称" :
        outside(p.rate,1,10000) ? "概率需在 0.01% 到 100% 之间" :
        outside(p.stock,1,100000) ? "库存需在 1 到 100000 之间" :
        minor ? "无法换算为整份，请调整比例或次数" : pool && negative ? `库存不足，需 ${n} 份` :
        left < 0 ? `已中奖 ${won} 份，名额不能再少` : "";
      if (!issue && error) issue = `第 ${i+1} 项 · ${error}`;
      show(`[data-count="${i}"]`, n, minor);
      show(`[data-supply="${i}"]`, editing ? `已中 ${won} / 余 ${left}` : isDraft() ?
        (minor ? "非整份" : negative ? (pool ? "库存不足" : "低于预期") : "充足") :
        selected.stats.left[i] + " 份", minor || negative || !p.stock || left < 0);
      const remove = get(`[data-lt="remove"][data-index="${i}"]`);
      if (remove) remove.disabled = cfg.prizes.length===1 || won > 0;
      names.add(name);
    });
    return issue;
  }
  function validate() {
    if (!data.admin) return;
    const problem = checkPool() || (outside(cfg.seconds,5,120) ? "结果停留需在 5 至 120 秒之间" : "") ||
      (!cfg.miss.trim() ? "请填写未中奖祝福语" : "") ||
      (!cfg.name.trim() ? "请填写活动名称" : "");
    const info = get("#lt-validation");
    if (info) {
      info.classList.toggle("lt-bad", !!problem);
      info.textContent = problem || (editing ? "保存后仅影响后续抽奖" :
        !isDraft() ? (dirty ? "仅更新展示设置" : active(selected) ? "修改活动可调整时间、奖品和中奖率" : "历史活动可复制为草稿") :
        (dirty ? "有未保存的修改" : tab === "pool" ? "各档合计与总中奖率一致" : "演练不消耗名额"));
    }
    const publish = get('[data-lt="publish"]');
    if (publish) publish.disabled = !!problem || changedElsewhere || (editing ? !dirty : !!live());
    return problem;
  }
  function footer() {
    if (!data.admin || ["desk","list"].includes(tab)) return "";
    const draft = isDraft();
    return `<div class="lt-foot"><span id="lt-validation" role="status"></span>
      ${draft && selected && editable() ? button("discard","删除草稿","lt-link lt-danger") : ""}
      <span class="gap"></span>${button("preview",icon("play")+"预览演练")}
      ${editing ? button("cancel","取消修改") + button("publish","保存修改","primary") :
        draft && editable() ? button("save","保存草稿") + button("publish","确认发布","primary",live() ? 'disabled title="请先结束上一场活动"' : "") :
        active(selected) && !data.frozen ? button("edit","修改活动",tab==="look" ? "" : "primary") +
          (tab==="look" ? button("appearance","更新外观","primary",off(changedElsewhere)) : "") : ""}
      </div>`;
  }

  function service() {
    const self = cfg.access === "self", card = cfg.access === "card", open = selected.gate;
    const block = selected.reason || (!data.playable ? "请先恢复普通轮播并退出其他互动" : "");
    return `<section class="lt-card">
      <div class="lt-line"><h2>${esc(cfg.name)}</h2>${tag(methods[cfg.access])}<span class="gap"></span><span id="lt-screen">${stage()}</span></div>
      ${stats()}
      ${!active(selected) ? `<p>${statusTag(selected)} · 仅可查阅记录和办理核销，兑奖期限以每条记录为准。</p>` :
        tab === "desk" ? `<div class="lt-desk">
        <div><strong>${esc(block || (open ? number(open.id)+" 号已放行" : self ? "自助参与中" : "准备放行"))}</strong>
        <p id="lt-timer">${open ? "等待顾客开封" : card ? "输入卡号放行，核销时才使用核销码。未开封就退出，原卡可重新放行。" :
          self ? "自助模式无需放行。请当面核对结果，避免仅凭截图交付。" : "每次放行一位，120 秒内有效，开封后自动收回。"}</p></div>
        <span class="gap"></span>${open ? button("revoke","收回本轮资格") : self ? "" :
          `<form id="lt-grant">${card ? `<input aria-label="活动卡号" name="code" inputmode="numeric" placeholder="活动卡号" pattern="[0-9]+" required maxlength="15" value="${esc(cardNumber)}">` : ""}
             <button class="primary" type="submit" ${off(!!block)}>${icon("ticket-check")}放行一位</button></form>`}
        </div>
        ${card && data.admin ? `<div class="lt-line"><span>已制卡 ${selected.printed} 张 · 还可制 ${availableCards()} 张</span>
          ${button("cards","生成活动卡","",off(data.frozen || availableCards()<=0))}
          ${selected.unused ? button("void","作废未使用卡","lt-link lt-danger",off(data.frozen)) : ""}</div>` : ""}` : ""}
      </section>`;
  }
  function records() {
    return `<div class="lt-line"><h2>${tab==="desk" ? "发奖核销" : "抽奖记录"}</h2>
      <span class="gap"></span>${button("refresh",icon("refresh-cw")+"刷新")}
      ${data.admin && tab==="list" ? button("export",icon("download")+"导出记录") : ""}</div>
      <form id="lt-filter"><input type="search" inputmode="numeric" name="code" pattern="[0-9]*" maxlength="15" aria-label="按编号查找" placeholder="输入编号或卡号" value="${esc(query)}">
        <label class="check"><input type="checkbox" name="pending" ${pendingOnly?"checked":""}>仅待核销</label><button>查找</button>
        ${button("reset","全部","lt-link")}</form>
      <div id="lt-items" aria-live="polite"></div>`;
  }
  function paintRecords() {
    if (!get("#lt-items") || !receipts) return;
    const {records: rows, history} = receipts, page = pageBefore.length;
    get("#lt-items").innerHTML = (rows.length ? rows.map(r => {
      const expired = r.claim_by && r.claim_by <= data.now;
      const won = r.outcome >= 0, used = !!r.claimed;
      const label = used ? "已核销" : expired ? "已过期" : "待核销";
      const staff = data.admin ? `<small>${esc(r.issued_by)}${r.claimed_by ? " · "+esc(r.claimed_by)+" 核销" : ""}</small>` : "";
      return `<div class="lt-receipt" data-receipt="${r.id}">
        <strong>${number(r.id)}</strong><div>${esc(r.name)}<small>${G.packetCovers[r.style][0]} · ${date(r.drawn)}</small></div>
        <div>${won ? label : "—"}${used ? `<small>${date(r.claimed)}</small>` : ""}${staff}</div>
        <div>${won && !used && !expired ? button("claim", "确认核销","primary",off(data.frozen)) :
          used && data.admin ? button("correct","更正","lt-link",off(data.frozen)) : ""}</div>
        </div>`;
    }).join("") : '<div class="lt-empty">没有符合条件的记录</div>') +
      (page || rows.length===100 ? `<div class="lt-line lt-pages">${button("prev","上一页","",off(!page))} 第 ${page+1} 页
        ${button("next","下一页","",off(rows.length<100))}</div>` : "") +
      (data.admin && tab==="list" ? `<details><summary>最近 30 条操作</summary>${history.map(h =>
        `<p>${date(h.at)}　${esc(h.actor)}　${h.entry ? number(h.entry)+" 号 · " : ""}${esc(h.action)}</p>`).join("")}</details>` : "");
  }
  function desk() {
    if (isDraft()) return `<section class="lt-card lt-empty">${data.admin ? "活动发布后可在此放行顾客、核销奖品和查询记录。" : "暂无已发布活动。"}
      ${live() ? button("current","查看已发布活动") : ""}</section>`;
    return service() + `<section class="lt-card">${records()}</section>`;
  }
  async function readRecords() {
    if (isDraft() || !get("#lt-items")) return;
    const request = ++serial;
    const params = new URLSearchParams({event:selected.id, pending:+pendingOnly, code:query || 0, before:pageBefore.at(-1)||0});
    const result = await api("lottery/records?"+params);
    if (request !== serial || closed) return;
    receipts = result;
    paintRecords();
  }
  function render() {
    if (closed) return;
    serial++;
    root.toggleAttribute("data-dirty", dirty);
    root.innerHTML = nav() + `<div class="lt-content">${({overview, look, pool, desk, list:desk})[tab]()}</div>` + footer();
    if (tab === "look") position();
    if (get("#lt-items")) readRecords().catch(e => toast(e.message));
    validate();
  }

  function form(title, content, ok = "确定", configure, cls="") {
    const dialog = box = document.createElement("dialog");
    dialog.className = "lt-modal " + cls;
    dialog.setAttribute("aria-label", title);
    dialog.innerHTML = `<form autocomplete="off"><h2>${esc(title)}</h2>${content}
      <div class="lt-modal-buttons">
        <button type="button" data-cancel>${ok ? "取消" : "关闭"}</button>
        ${ok ? `<button type="submit" class="primary">${esc(ok)}</button>` : ""}
      </div></form>`;
    const f = dialog.querySelector("form");
    document.body.append(dialog);
    dialog.showModal();
    configure?.(f);
    return new Promise(resolve => {
      let values;
      f.onsubmit = e => {
        e.preventDefault();
        values = new FormData(f);
        dialog.close();
      };
      f.querySelector("[data-cancel]").onclick = () => dialog.close();
      dialog.onclose = () => {
        dialog.replaceChildren();
        dialog.remove();
        if (box === dialog) box = null;
        resolve(closed ? null : values);
      };
    });
  }
  async function confirmAction(title, body, ok) {
    return form(title, `<p>${esc(body)}</p>`, ok);
  }
  async function change(action, extra = {}, jump = tab, keep = false) {
    root.inert = true;
    const result = await api("lottery", {action, id:selected?.id || 0, revision:data.revision, ...extra});
    if (closed) return;
    const next = await api("lottery");
    if (closed) return;
    data = next;
    const item = action === "delete" ? null : (action === "restore_event" ? next.events : collection())
      .find(e => e.id === (result.selected ?? selected?.id));
    if (keep || ["grant","revoke","claim","correct","cards","void"].includes(action)) {
      selected = item;
      if (action === "grant") cardNumber = "";
      render();
    } else choose(item || live() || next.events[0],jump);
    toast(result.notice);
    return result;
  }
  async function previewDraw() {
    if (validate()) return toast(validate());
    G.preparePackets(cfg.fast);
    const v = await form("预览演练", `<p>仅在本页播放，不会放行、扣库存或生成核销记录。</p>
      <label>本次演练的结果<select name="index">
      ${options([...cfg.prizes.map((p,i)=>[i,p.name]),[-1,"本次未中奖"]], cfg.prizes.length-1)}</select></label>`,"开始演练");
    if (!v) return;
    preview = G.rehearseLottery(copy(cfg),Number(v.get("index")),() => { preview = null; });
  }
  async function details(i) {
    const p = cfg.prizes[i], locked = !editable();
    const media = locked ? [] : (await api("catalog?view=hall")).media.filter(m=>m.kind==="image" && m.enabled);
    if (closed) return;
    const groups = Object.entries(G.prizeGroups);
    const choices = [...Object.entries(arts), ...media.map(m=>[m.id, m.name])];
    if (typeof p.art === "number" && !media.some(m=>m.id===p.art)) choices.push([p.art,"素材 #"+p.art]);
    const gallery = locked ? "" : `<div class="lt-gallery">
      <div class="lt-collections" role="group" aria-label="奖品图片分类">
        ${groups.map(([name],i)=>`<button type="button" data-group="${i}">${name}</button>`).join("")}
      </div><div class="lt-thumbs" role="group" aria-label="选择内置奖品图"></div>
      <label class="check"><input type="checkbox" name="useName">同时使用图片名称作为奖品名</label>
      </div>`;
    const content = `<div class="lt-art-editor">
      <div id="lt-image">${G.packetArt(p.art)}</div>
      <div><label>奖品图片<select name="art" ${off(locked)}>${options(choices,p.art)}</select></label>
      <p>内置图片仅作示意，也可从上方选择素材库中已启用的实物图。</p></div></div>${gallery}
      <label>价值（元，填 0 隐藏）<input name="price" inputmode="decimal" required maxlength="8" type="number" min="0" max="50000" step="0.01"
        value="${fmt(p.price)}" ${off(locked)}></label>
      <label>中奖祝福语<textarea rows="3" name="message" maxlength="80" ${off(locked)}>${esc(p.message)}</textarea></label>`;
    const value = key => /^\d+$/.test(key) ? Number(key) : key;
    const v = await form(p.name || "奖品详情",content,locked ? "" : "应用", f => {
      if (locked) return;
      const field = f.elements.art, useName = f.elements.useName;
      const tiles = f.querySelector(".lt-thumbs");
      function showGroup(group) {
        f.querySelectorAll("[data-group]").forEach((btn,i)=>btn.setAttribute("aria-pressed",i===group));
        tiles.innerHTML = Object.entries(groups[group][1]).map(([key,title]) =>
          `<button type="button" data-pic="${key}" aria-pressed="${key===field.value}">
             ${G.packetArt(key)}<span>${title}</span></button>`).join("");
      }
      function selectArt() {
        const art = value(field.value);
        f.querySelector("#lt-image").innerHTML = G.packetArt(art);
        useName.disabled = !Object.hasOwn(arts,art);
        if (useName.disabled) useName.checked = false;
        tiles.querySelectorAll("[data-pic]").forEach(btn=>btn.setAttribute("aria-pressed",btn.dataset.pic===art));
      }
      f.querySelector(".lt-gallery").onclick = e => {
        const btn = e.target.closest("button");
        if (!btn) return;
        if (btn.hasAttribute("data-group")) showGroup(+btn.dataset.group);
        else { field.value = btn.dataset.pic; selectArt(); }
      };
      field.onchange = () => {
        showGroup(Math.max(0,groups.findIndex(([,items])=>Object.hasOwn(items,field.value))));
        selectArt();
      };
      field.onchange();
    },"lt-prize-modal");
    if (!v || locked) return;
    p.art = value(v.get("art"));
    if (v.has("useName") && Object.hasOwn(arts,p.art)) p.name = arts[p.art];
    p.price = Math.round(Number(v.get("price")) * 100);
    p.message = v.get("message").trim();
    markDirty();
    render();
  }
  async function cards() {
    const left = Math.min(100,availableCards());
    const v = await form("生成一次性活动卡", `<p>请使用可打印的设备。核销码仅展示一次，打印后妥善保管，工作人员放行时只输入卡号。</p>
      <label>本批数量（最多 ${left} 张）<input name="count" type="number" min="1" max="${left}" value="1" required></label>`, "生成活动卡");
    if (!v) return;
    const result = await change("cards", {count:+v.get("count"), printed:selected.printed});
    if (!result || closed) return;
    await form("请立即打印并妥善保管", `<p>关闭后不再显示核销码，请确认已打印并检查张数。请遮盖核销码，凭原卡刮开核对。</p>
      <button type="button" id="lt-print">${icon("printer")}打印本批 ${result.cards.length} 张</button>
      <div class="lt-cards">${result.cards.map(card =>
        `<div><b>${esc(cfg.name)}</b><span>卡号 ${number(card.id)}</span><span>核销码 ${card.pin}</span><small>每卡一次 · 凭原卡兑奖</small></div>`).join("")}</div>`,
      "", f => { f.querySelector("#lt-print").onclick = () => window.print(); }, "lt-print");
  }
  async function redeem(action, el) {
    const code = +el.closest("[data-receipt]").dataset.receipt;
    const r = receipts.records.find(row => row.id === code);
    const correction = action === "correct";
    const extra = correction ?
      '<label>更正理由<input name="note" required pattern=".*\\S.*" maxlength="120"></label><p>更正后可再次核销，操作将留在记录中。</p>' :
      r.card ? '<label>原卡上的 8 位核销码<input name="pin" type="password" autocomplete="new-password" inputmode="numeric" maxlength="8" pattern="[0-9]{8}" required></label>' :
      "<p>请当面核对编号和奖品。确认核销后再交付，不要仅凭截图发奖。</p>";
    const v = await form(correction ? "撤销本次核销" : "确认核销",
      `<p>${esc(r.event_name)} · ${number(code)} 号　${esc(r.name)}<br>${date(r.drawn)}<br>${esc(r.location)}
      ${r.claim_by ? " · 兑奖截止 "+date(r.claim_by) : ""}</p>${extra}`, correction ? "确认更正" : "确认并核销");
    if (v) await change(action,{code, confirm:true, claimed:r.claimed, ...Object.fromEntries(v)});
  }
  async function exportRecords() {
    const {records} = await api("lottery/records?event=" + selected.id + "&export=1");
    if (closed) return;
    const quote = val => {
      const text = String(val ?? "");
      return '"' + (/^\s*[=+\-@]/.test(text) ? "'" : "") + text.replaceAll('"','""') + '"';
    };
    const csv = [["活动","编号","开封时间（北京）","封面","抽奖结果","价值（元）","领奖地点","兑奖截止（北京）","放行人","核销时间（北京）","核销人"],
      ...records.map(r => [r.event_name, r.id, date(r.drawn), G.packetCovers[r.style][0], r.name, r.price ? fmt(r.price) : "",
        r.location, r.claim_by ? date(r.claim_by) : "",
        r.issued_by, r.claimed ? date(r.claimed) : "", r.claimed_by])].map(row => row.map(quote).join(",")).join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff",csv], {type:"text/csv;charset=utf-8"}));
    a.download = `红包抽奖-活动${selected.id}-全部记录.csv`;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  async function publish() {
    if (editing && cfg.show_rules !== selected.config.show_rules &&
        JSON.stringify({...cfg,show_rules:selected.config.show_rules}) === JSON.stringify(selected.config)) {
      return change("rules",{enabled:cfg.show_rules},"overview");
    }
    const issue = validate();
    if (issue) return toast(issue);
    const missing = ["organizer","location","contact","rules"].find(k=>!cfg[k].trim());
    if (missing) {
      tab = "overview";
      render();
      get(`[data-field="${missing}"]`).focus();
      return toast("请补全主办方、咨询方式、领奖地点和活动说明");
    }
    const counts = editing ? totals() : {};
    const v = await form(editing ? "确认修改本场活动" : "确认发布本场活动",`<p><b>${esc(cfg.name)}</b>　${methods[cfg.access]}<br>
      ${cfg.starts ? date(cfg.starts)+" 起" : "不限开始时间"}　${cfg.ends ? date(cfg.ends)+" 结束" : "手动结束"}<br>
      大屏活动规则 · ${cfg.show_rules ? "显示" : "隐藏"}<br>
      ${modes[cfg.mode]}　${cfg.capacity} 次　中奖率 ${percent(cfg.rate)}<br>
      ${cfg.prizes.map(p => `${esc(p.name)} · ${percent(p.rate)} · 库存 ${p.stock} 份${editing ? " · 已中 "+awarded(p)+" 份" : ""}`).join("<br>")}</p>
      ${editing ? `<p>已抽 ${counts.total} 次，未使用活动卡 ${selected.unused} 张。保留历史结果、原兑奖条件及活动卡。保存后大屏会退出本轮，未开封的资格需重新放行。</p>` : ""}
      <p>${selected?.status==="paused" ? "本场仍保持暂停，恢复后才会开放。" : data.enabled ? "总开关已开启，按活动时间和红包出现方式展示。" : "总开关已关闭，需另行开启。"}</p>
      <label class="check"><input type="checkbox" required>已核对真实奖品、库存、活动时间和领取条件</label>`, editing ? "确认修改" : "确认发布");
    if (v) await change(editing ? "revise" : "publish",{config:cfg, confirm:true, ...counts},"overview");
  }

  function position() {
    const mock = get(".lt-screen-sample .gd-packet");
    if (!mock) return;
    mock.style.cssText = `--zoom:${cfg.size/100};--x:${cfg.x}%;--y:${cfg.y}%`;
    for (const key of ["x","y","size"]) {
      get(`[data-field="${key}"]`).value = cfg[key];
      get(`[data-value="${key}"]`).textContent = cfg[key] + "%";
    }
  }
  let drag;
  root.onpointerdown = e => {
    const frame = e.target.closest(".lt-screen-sample");
    if (!frame || !editable() || e.button || !e.isPrimary) return;
    drag = e.pointerId;
    frame.setPointerCapture(drag);
    root.onpointermove(e);
  };
  root.onpointermove = e => {
    if (drag !== e.pointerId) return;
    const rect = get(".lt-screen-sample").getBoundingClientRect();
    cfg.x = Math.max(5,Math.min(95, Math.round((e.clientX-rect.x) * 100 / rect.width)));
    cfg.y = Math.max(12,Math.min(80, Math.round((e.clientY-rect.y) * 100 / rect.height)));
    position();
    markDirty();
  };
  root.onpointerup = root.onpointercancel = e => { if (drag === e.pointerId) drag = null; };

  root.oninput = e => {
    const el = e.target, field = el.dataset.field;
    if (el.closest("#lt-grant")) cardNumber = el.value;
    if (!field || !editable()) return;
    const path = field.split("."), k = path.pop();
    const owner = path.reduce((obj, key) => obj[key],cfg);
    const v = el.value.trim();
    let value = el.value;
    if (el.type === "range") value = +v;
    if (el.type === "checkbox") value = +el.checked;
    if (el.dataset.type === "integer") value = /^\d+$/.test(v) ? Number(v) : null;
    if (el.dataset.type === "percent") value = /^(?:\d+|\d*\.\d{1,2}|\d+\.)$/.test(v) ? Math.round(Number(v) * 100) : null;
    if (el.dataset.type === "date") value = v ? Date.parse(v+"+08:00") / 1000 : 0;
    owner[k] = value;
    if (field === "name") get("#lt-name").textContent = value;
    if (field === "access") {
      if (cfg.access === "self" && cfg.visibility === "grant") {
        cfg.visibility = "always";
        toast("自助参与无需放行，红包已改为持续悬浮，可在红包样式中改为间歇显示");
      }
      get("#lt-access").textContent = accessHint();
    }
    if (el.type === "range") position();
    markDirty();
  };
  root.onchange = e => {
    const el = e.target;
    if (el.id !== "lt-event") return;
    if (!leave()) { el.value = selected?.id || 0; return; }
    choose(collection().find(ev=>ev.id === +el.value));
  };
  const tasks = {
    tab(el) { tab = el.dataset.tab; render(); },
    set(el) { cfg[el.dataset.key] = el.dataset.to; markDirty(); render(); },
    new() { if (dirtyCheck()) choose(null); },
    current() { if (dirtyCheck()) choose(live()); },
    trash() { if (dirtyCheck()) choose(data.deleted[0]); },
    back() { if (dirtyCheck()) choose(live() || data.events[0]); },
    edit() { editing = true; render(); },
    cancel() { if (dirtyCheck()) choose(selected,tab); },
    clearStart() {
      cfg.starts = 0;
      get('[data-field="starts"]').value = "";
      markDirty();
    },
    async rules() {
      const enabled = +!cfg.show_rules;
      if (isDraft() || editing) {
        cfg.show_rules = enabled;
        markDirty();
        render();
      } else await change("rules",{enabled});
    },
    async delete() {
      const counts = totals(), pending = selected.stats.pending;
      const note = `「${cfg.name}」已抽 ${counts.total} 次，待核销 ${pending} 份，未使用卡 ${selected.unused} 张。删除会停止本场抽奖，未使用卡不再可用。可在「已删除」继续核销、查记录或还原为已结束活动。`;
      if (await confirmAction("删除活动",note,"确认删除"))
        await change("delete",{...counts,confirm:true},"overview");
    },
    async restore_event() {
      if (await confirmAction("还原活动",`将「${cfg.name}」还原至已结束列表，不会重新开放抽奖。`,"确认还原"))
        await change("restore_event",{confirm:true},"overview");
    },
    clone() {
      if (!dirtyCheck()) return;
      choose(null,"overview",{...cfg, name:cfg.name.slice(0,20)+" · 副本", starts:0, ends:0, claim_by:0, show_rules:0});
      markDirty();
    },
    async reload() {
      if (!dirtyCheck()) return;
      const next = await api("lottery");
      if (closed) return;
      data = next;
      choose(collection().find(e=>e.id===selected?.id) || live() || data.events[0]);
    },
    async access() {
      if (!data.staff.length) return toast("尚无启用的播控员，可在系统设置中添加");
      const v = await form("员工权限",`<p>勾选的播控员可放行顾客、查询结果和核销奖品，不能编辑活动或导出记录。</p>
        ${data.staff.map(s=>`<label class="check"><input type="checkbox" name="staff" value="${s.id}" ${s.allowed?"checked":""}>${esc(s.name)}</label>`).join("")}`);
      if (v) await change("access",{staff:v.getAll("staff").map(Number)},tab,true);
    },
    async toggle() {
      const enabled = data.enabled ? 0 : 1;
      const event = live();
      const note = enabled ? (!event ? "还没有已发布活动。发布后将按活动时间显示红包。" :
        event.status==="paused" ? "当前活动已暂停，请恢复活动后再查看红包。" :
        event.config.starts > data.now ? `活动将于北京时间 ${date(event.config.starts)} 开始。若需提前展示，请修改活动并清空开始时间。` :
        event.config.visibility==="grant" ? "本场设置为放行后显示，需工作人员先放行一位。" : "将在普通轮播时按活动时间和出现方式显示红包。") :
        "将退出当前抽奖、收回未开封资格。已中奖记录仍可正常核销。";
      if (await confirmAction(enabled ? "开启红包抽奖" : "关闭红包抽奖",note,enabled ? "开启" : "关闭入口"))
        await change("toggle",{enabled},tab,true);
    },
    async review() {
      if (await confirmAction("确认完成对账","请确认已逐笔核对备份之后的放行、中奖与核销记录。存在差异时请保留冻结状态。","解除冻结"))
        await change("review",{confirm:true},"overview");
    },
    async discard() {
      if (await confirmAction("删除草稿", "删除后无法恢复本场未发布内容。","确认删除"))
        await change("discard",{confirm:true},"overview");
    },
    async save() {
      const issue = validate();
      if (issue && cfg.prizes.some(p=>p.rate==null || p.stock==null)) return toast(issue);
      await change("save",{config:cfg});
    },
    async appearance() {
      if (validate()) return toast(validate());
      await change("appearance",{config:cfg});
    },
    publish, cards, export:exportRecords, preview:previewDraw,
    async void() {
      const v = await form("作废未使用卡",`<p>请在抽奖记录的操作历史中核对制卡批次。当前最大有效卡号 ${selected.last_card}。仅可作废本场未放行、未开封的原卡，一次最多 100 张。作废后原卡失效，可重新制卡。</p>
        <label>起始卡号<input type="number" min="1" name="first" required></label>
        <label>截止卡号（单张可留空）<input type="number" min="1" name="last"></label>`, "核对范围");
      if (!v) return;
      const first = +v.get("first"), last = +(v.get("last") || first);
      if (last < first || last-first>99) return toast("请检查卡号范围");
      if (await confirmAction("确认作废",`作废 ${first} 至 ${last} 号，共 ${last-first+1} 张。此操作无法撤销。`,"确认作废"))
        await change("void",{first,last,printed:selected.printed,confirm:true});
    },
    async pause() {
      if (await confirmAction("暂停抽奖","暂停将收回本轮未使用的资格。已中奖记录可以继续核销。","暂停"))
        await change("pause");
    },
    resume() { return change("resume"); },
    async end() {
      if (await confirmAction("结束本场活动","结束后不可恢复抽奖，中奖记录和未到期的核销资格仍会保留。","确认结束"))
        await change("end",{confirm:true});
    },
    details(el) { return details(+el.dataset.index); },
    add() {
      cfg.prizes.push({name:"",rate:0,price:0,stock:1,art:"gift",message:""});
      markDirty();
      render();
      get(`[data-field="prizes.${cfg.prizes.length-1}.name"]`).focus();
    },
    async remove(el) {
      if (cfg.prizes.length>1 && await confirmAction("移除奖项","请在移除后重新核对剩余奖项的中奖率。","移除")) {
        cfg.prizes.splice(+el.dataset.index,1);
        markDirty();
        render();
      }
    },
    balance() {
      const rest = cfg.rate - cfg.prizes.slice(0,-1).reduce((n,p)=>n + p.rate,0);
      if (outside(rest,1,10000)) return toast("末档没有可分配的比例，请调整总中奖率或其他奖项");
      cfg.prizes.at(-1).rate = rest;
      markDirty();
      render();
    },
    sum() {
      const total = cfg.prizes.reduce((n,p)=>n + p.rate,0);
      if (outside(total,1,10000)) return toast("请先将各档概率合计调至 0.01% 到 100% 之间");
      cfg.rate = total;
      markDirty();
      render();
    },
    async grant() {
      await change("grant",{total:selected.stats.total, code:Number(cardNumber)});
    },
    revoke() { return change("revoke",{code:selected.gate.id,expires:selected.gate.expires}); },
    claim(el) { return redeem("claim",el); },
    correct(el) { return redeem("correct",el); },
    filter(el) {
      const values = new FormData(el);
      query = values.get("code");
      pendingOnly = values.has("pending");
      pageBefore = [];
      return readRecords();
    },
    reset() { query = ""; pendingOnly = false; pageBefore=[]; render(); },
    next() { pageBefore.push(receipts.records.at(-1).id); return readRecords(); },
    prev() { pageBefore.pop(); return readRecords(); },
    refresh() { return tick(true); },
  };
  async function perform(action, el) {
    if (closed || busy || !tasks[action]) return;
    busy = true;
    try {
      await tasks[action](el);
    } catch (e) {
      if (!closed) {
        toast(e.message,5200);
        syncAt = 0;
      }
    } finally { busy = false; root.inert = false; }
  }
  root.onclick = e => {
    const el = e.target.closest("[data-lt]");
    if (el && !el.disabled) perform(el.dataset.lt,el);
  };
  root.onsubmit = e => {
    e.preventDefault();
    perform(e.target.id === "lt-grant" ? "grant" : "filter",e.target);
  };
  function statusLine() {
    if (get("#lt-screen")) get("#lt-screen").textContent = stage();
    if (get("#lt-timer") && selected?.gate)
      get("#lt-timer").textContent = `等待顾客开封，还剩 ${Math.max(0,Math.ceil(selected.gate.expires-status.now))} 秒`;
  }
  // Never replace a form while staff are typing. A different config revision
  // requires a deliberate refresh if this device has unsaved edits.
  async function tick(force = false) {
    if (closed || fetching || (!force && (busy || preview))) return;
    statusLine();
    if (!force && performance.now() < syncAt) return;
    syncAt = performance.now() + (["list","desk"].includes(tab) ? 2100 : 5200);
    const prior = data, id = selected?.id;
    fetching = true;
    try {
      const next = await api("lottery");
      if (closed || prior !== data || id !== selected?.id || (!force && busy)) return;
      if (next.revision !== data.revision && (dirty || editing)) {
        changedElsewhere = true;
        get("#lt-stale").hidden = false;
        validate();
        return;
      }
      const item = collection(next).find(e=>e.id === id);
      if (next.revision !== data.revision) {
        data = next;
        return choose(item || live() || next.events[0],tab);
      }
      data = next;
      if (!item) return;
      selected = item;
      const key = JSON.stringify([item.stats, item.gate, item.printed, item.reason, data.playable]);
      if (force || key !== lastKey) {
        lastKey = key;
        if (["desk","list"].includes(tab) && !isDraft()) {
          const field = get("#lt-grant input");
          const caret = field && field === document.activeElement && [field.selectionStart,field.selectionEnd];
          get(".lt-card").outerHTML = service();
          if (caret) {
            const nextField = get("#lt-grant input");
            nextField?.focus({preventScroll:true});
            nextField?.setSelectionRange(...caret);
          }
          statusLine();
          await readRecords();
        } else if (tab === "overview" && !isDraft()) {
          get(".lt-metrics").outerHTML = stats();
          get("#lt-progress").textContent = progress();
          if (item.config.starts <= data.now) get("#lt-start")?.remove();
          validate();
        } else if (tab === "pool") validate();
      }
    } catch (e) {
      if (!closed && force) toast(e.message);
    } finally { fetching = false; }
  }
  choose(live() || data.events[0]);
  return {destroy, tick, leave};
}
