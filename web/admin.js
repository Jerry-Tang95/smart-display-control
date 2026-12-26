const $ = (selector) => document.querySelector(selector);
const main = $("#main"),
  modal = $("#modal");
const pages = [
  ["播控中心", "layout-dashboard"],
  ["素材管理", "images"],
  ["场景管理", "layers"],
  ["播放计划", "calendar-days"],
  ["设备管理", "monitor"],
  ["系统设置", "settings"],
  ["操作日志", "file-clock"],
  ["背景音乐", "music-2"],
  ["互动展厅", "sparkles"],
];
let page = 0,
  catalog,
  status,
  pending,
  toastTimer,
  refreshTimer,
  signature = "";
const icon = (name) => '<i class="icon-' + name + '"></i>';
const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const date = (seconds) =>
  new Date(seconds * 1000).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour12: false,
  });
const time = (n) =>
  [Math.floor(n / 60), Math.floor(n % 60)]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
const size = (n) => (n / 1048576).toFixed(1) + " MB";
const btn = (label, action, id = "", cls = "") =>
  '<button type="button" class="' +
  cls +
  (controlLabels[action] ? '" aria-label="' + controlLabels[action] + '" title="' + controlLabels[action] : "") +
  '" data-action="' +
  action +
  '" data-id="' +
  id +
  '">' +
  label +
  "</button>";
const controlLabels = {prev:"上一条",next:"下一条",resume:"继续",pause:"暂停",replay:"重新播放",mute:"视频原声静音或取消静音",close:"关闭"};
const tag = (text) => '<span class="tag">' + esc(text) + "</span>";
const thumb = (id) => (id ? '<img src="/thumb/' + id + '" alt="">' : "");
const field = (name, title, value = "", type = "text", extra = "") =>
  "<label>" +
  title +
  '<input name="' +
  name +
  '" type="' +
  type +
  '" value="' +
  esc(value) +
  '" ' +
  extra +
  " required></label>";
const check = (name, title, value) =>
  '<label class="check"><input type="checkbox" name="' +
  name +
  '" ' +
  (value ? "checked" : "") +
  ">" +
  title +
  "</label>";
const options = (values, key) =>
  values
    .map(
      ([id, text]) =>
        '<option value="' +
        esc(id) +
        '" ' +
        (id == key ? "selected" : "") +
        ">" +
        esc(text) +
        "</option>",
    )
    .join("");
const select = (name, title, values, key) =>
  "<label>" +
  title +
  '<select name="' +
  name +
  '">' +
  options(values, key) +
  "</select></label>";
const sceneOptions = () =>
  catalog.scenes.filter((s) => s.enabled).map((s) => [s.id, s.name]);
const admin = () => status.account.role === "admin";
const find = (list, id) => list.find((x) => x.id === id);
const online = () =>
  '<span class="badge ' +
  (status.screen.online ? "" : "off") +
  '">' +
  (status.screen.online ? "在线" : "离线") +
  "</span>";
const bar = (content) =>
  '<div class="bar"><h1>' + pages[page][0] + "</h1>" + content + "</div>";
const itemTime = (item) =>
  item.kind === "video" ? time(item.duration) : item.seconds + " 秒";
function toast(text, delay = 3500) {
  clearTimeout(toastTimer);
  $("#toast").textContent = text;
  if (delay)
    toastTimer = setTimeout(() => ($("#toast").textContent = ""), delay);
}
async function api(path, body, method) {
  const response = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: { "X-Display": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(10000),
  });
  const result = await response.json();
  if (!response.ok) {
    // boot() owns the initial login. Only an existing session can expire here.
    // login() clears status synchronously, so concurrent 401s cannot replace the form.
    if (response.status === 401 && status && path !== "login") await login();
    throw Error(result.error || "请求失败");
  }
  return result;
}
function handle(fn) {
  return async (event) => {
    try {
      await fn(event);
    } catch (error) {
      toast(error.message);
    }
  };
}
async function login() {
  clearInterval(refreshTimer);
  status = null;
  modal.close();
  $("#sidebar").hidden = true;
  $("#workspace").className = "login";
  const setup = (await api("setup")).needed;
  main.innerHTML =
    `<div class="welcome-art">
      <div class="welcome-copy">
        <span>GUANGDA HOSPITAL</span>
        <p>光影之间<br>看见轮廓</p>
      </div>
      <small>AI 形象示意</small>
    </div>
    <div id="login">
      <div class="brand-mark">广大医院</div>
      <div class="welcome-title">
        <span class="edition">光影展厅 2.0</span>
        <h1>${setup ? "创建管理员" : "登录播控中心"}</h1>
      </div>
      <form>` +
    (setup ? field("code", "初始化码（本机 data/setup.txt）") : "") +
    field("name", "账号", "", "text", 'autocomplete="username"') +
    field(
      "password",
      setup ? "密码（至少 12 位）" : "密码",
      "",
      "password",
      `minlength="12" autocomplete="${setup ? "new-password" : "current-password"}"`,
    ) +
    '<button class="primary">' +
    (setup ? "创建并登录" : "登录") + icon("arrow-right") +
    '</button></form>' + hallAdmin.sampleLink() + "</div>";
  window.Guangda.wordmark($("#login .brand-mark"), {}, true);
  main.querySelector("form").onsubmit = handle(async (e) => {
    e.preventDefault();
    await api("login", Object.fromEntries(new FormData(e.target)));
    await boot();
  });
}
function staffBrand() {
  const brand = status.state.hall?.enabled ? status.state.hall : {};
  for (const mark of document.querySelectorAll("#sidebar .brand-mark, #mast-mark"))
    window.Guangda.wordmark(mark, brand, true);
}
async function boot() {
  try {
    status = await api("status");
  } catch {
    return login();
  }
  catalog = await api("catalog");
  staffBrand();
  $("#clock").textContent = date(status.now) + "  北京时间";
  $("#sidebar").hidden = false;
  $("#workspace").className = "";
  $("#profile").innerHTML =
    '<span class="avatar">' +
    esc(status.account.name[0]) +
    '</span><span class="profile-name">' +
    esc(status.account.name) +
    "</span>" +
    icon("chevron-down");
  // Keep the guest journey and the materials it draws on together.
  $("#nav").innerHTML = (admin() ? [0, 8, 1, 2, 3, 7, 4, 5, 6] : [0])
    .map((id) => btn(icon(pages[id][1]) + pages[id][0], "nav", id))
    .join("");
  render(0);
  clearInterval(refreshTimer);
  refreshTimer = setInterval(refresh, 650);
}
let refreshingScenes = false;
async function refreshScenes() {
  if (refreshingScenes || status.scene_epoch <= catalog.scene_epoch) return;
  const previous = catalog;
  refreshingScenes = true;
  try {
    const next = await api("catalog");
    if (page === 0 && status && catalog === previous && next.scene_epoch >= status.scene_epoch) {
      catalog = next;
      dashboard();
    }
  } catch {
    // The next status poll retries. The server also checks every rendered button.
  } finally {
    refreshingScenes = false;
  }
}
async function refresh() {
  if (!status) return;
  try {
    const value = await api("status");
    if (!status || value.now < status.now) return;
    status = value;
    staffBrand();
    $("#clock").textContent = date(status.now) + "  北京时间";
    const r = status.screen.report;
    if (pending && status.screen.online) {
      if (r.version === pending) {
        toast(r.error || r.music?.error || "电视已确认执行");
        pending = null;
      } else if (status.state.version > pending) {
        toast("指令已被更新的操作替代");
        pending = null;
      }
    }
    if (page === 0) {
      dashboard();
      refreshScenes();
    }
    if (page === 4) devices();
    if (page === 3 && $("#effective"))
      $("#effective").textContent = effective();
  } catch {
    if (status) {
      status.screen.online = false;
      if (page === 0) dashboard();
    }
  }
}
async function control(action, id, volume, extra = {}) {
  const minutes = Number($("#minutes")?.value ?? 0);
  const result = await api("control", {
    action,
    id,
    minutes,
    volume,
    ...extra,
  });
  pending = result.version;
  toast(
    result.online
      ? "指令已发送，等待电视确认"
      : "电视离线，已保存指令，连接后同步",
    0,
  );
  await refresh();
}
function render(id) {
  page = id;
  signature = "";
  $("#sidebar").classList.remove("open");
  $("#crumb").innerHTML =
    "管理后台 " + icon("chevron-right") + " <b>" + pages[page][0] + "</b>";
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.classList.toggle("selected", +b.dataset.id === id));
  main.innerHTML = "";
  [dashboard, media, scenes, plans, devices, settings, logs, musicLibrary, handle(hallAdmin.edit)][id]();
}
const durationOptions = [
  [5, "接管 5 分钟"],
  [15, "接管 15 分钟"],
  [30, "接管 30 分钟"],
  [60, "接管 60 分钟"],
  [0, "直到手动恢复"],
];
function switchButton(label, scene, style = "") {
  return `<button type="button" class="${style}" data-action="switch" data-id="${scene.id}"
    data-revision="${scene.revision}" data-standby="${scene.id === catalog.standby}">${label}</button>`;
}
let shufflePending = false;
function shuffleUnavailable(state) {
  if (state.hall?.standby) return "待机时不能随机播放";
  if (state.mode === "安全保底") return "安全保底时不能随机播放";
  const items = state.scene.items;
  return items.some((item) => item.id !== items[0].id) ? "" : "随机播放需要当前场景有至少两种不同素材";
}
function playbackActions(state) {
  const active = !!state.shuffle?.length;
  const reason = shuffleUnavailable(state);
  const hint = active
    ? "点击关闭，按场景原顺序继续播放"
    : "从下一条开始随机播放当前场景的素材，保留原始顺序";
  return `<div class="play-actions">
    ${admin() ? switchButton(icon("moon") + "待机", find(catalog.scenes, catalog.standby)) : ""}
    <button type="button" data-action="shuffle" data-id="${+!active}" aria-pressed="${active}"
      title="${reason || hint}" ${reason ? 'aria-describedby="shuffle-note"' : ""}
      ${reason || shufflePending ? "disabled" : ""}>
      ${icon("shuffle")}随机播放<span class="shuffle-switch" aria-hidden="true"></span>
    </button>
    ${btn(icon("rotate-ccw") + "恢复自动", "auto", "", "primary")}
  </div>${reason ? `<small id="shuffle-note">${reason}</small>` : ""}`;
}
async function setShuffle(enabled) {
  if (shufflePending || !status || shuffleUnavailable(status.state)) return;
  shufflePending = true;
  $('[data-action="shuffle"]').disabled = true;
  try {
    await control("shuffle", undefined, undefined, { enabled, cursor: status.state.cursor });
  } finally {
    shufflePending = false;
    const button = $('[data-action="shuffle"]');
    if (button && status) button.disabled = !!shuffleUnavailable(status.state);
  }
}
function dashboard() {
  const { screen, state } = status,
    r = screen.report;
  const actual = screen.online && r.version === state.version;
  const fallback = screen.online && r.fallback && r.cursor === state.cursor;
  const scene = actual ? state.scene : null;
  const item = scene?.items[r.index];
  const key = JSON.stringify([
    state.version,
    r.version,
    r.index,
    r.order,
    fallback,
    r.ended,
    r.muted,
    screen.online,
    r.error,
    r.music,
    r.hall,
    state.hall,
    catalog.scene_epoch,
    catalog.scenes,
  ]);
  if (key !== signature) {
    signature = key;
    // The report indexes the published scene, even when the player reshuffles each round.
    const order = r.order?.length ? r.order : state.shuffle?.length ? state.shuffle : scene?.items.keys();
    const minutes = $("#minutes")?.value ?? 15;
    const section = screen.online && !fallback && hallAdmin.title(r.hall);
    const title = fallback ? "正在显示保底画面" : section || (screen.online ? r.scene || "等待电视回报" : "电视离线");
    const mode = fallback ? "故障保底" : screen.online ? r.mode || "同步中" : "待连接";
    const buttons = catalog.scenes
      .filter((s) => s.enabled && s.id !== catalog.standby)
      .map((s) => {
        const active = !fallback && scene?.id === s.id;
        return switchButton(
          thumb(s.items[0]?.id) +
            '<div class="caption"><span class="ell">' +
            esc(s.name) +
            "</span>" +
            icon(active ? "audio-lines" : "play") +
            "</div>",
          s,
          active ? "active" : "",
        );
      })
      .join("");
    main.innerHTML =
      bar(playbackActions(state)) +
      hallAdmin.controls(state, screen) +
      '<div class="grid"><section class="monitor panel"><div class="line"><h2>' +
      icon("monitor") +
      esc(screen.name) +
      '</h2><div class="row">' +
      online() +
      tag(mode) +
      "</div></div>" +
      '<div class="preview">' +
      (section ? '<img src="/assets/hall/art/cover.webp" alt="展厅封面">' :
        screen.online && !fallback ? thumb(r.id) : '<div class="monitor-off">' + icon("monitor-off") + '</div>') +
      '<div class="overlay"><div class="line"><div><h2>' +
      esc(title) +
      '</h2><span class="muted">' +
      esc(
        screen.online
          ? r.error || (fallback ? "等待恢复播放" : section ? "AI 示意封面 · 不回传现场画面" : item?.name) || "正在同步画面"
          : "等待终端连接",
      ) +
      '</span></div><span id="times"></span></div><div class="progress"><div id="progress"></div></div></div></div>' +
      '<div class="controls">' +
      btn(icon("skip-back"), "prev") +
      btn(
        icon(r.paused || r.ended ? "play" : "pause"),
        r.ended ? "replay" : r.paused ? "resume" : "pause",
        "",
        "primary",
      ) +
      btn(icon("skip-forward"), "next") +
      btn(icon("rotate-ccw"), "replay") +
      '<span class="gap"></span>' +
      btn(icon((actual ? r.muted : state.muted) ? "volume-x" : "volume-2"), "mute") +
      '<input aria-label="音量" id="volume" type="range" min="0" max="100" value="' +
      state.volume +
      '"><span class="muted">' +
      state.volume +
      "%</span></div></section>" +
      '<section class="panel quick"><div class="line"><h2>' +
      (state.hall?.enabled ? "人工接管" : "快捷切换") +
      '</h2><select aria-label="接管时长" id="minutes">' +
      options(durationOptions, minutes) +
      '</select></div>' +
      (state.hall?.enabled ? '<small class="he-warning">切换场景会结束顾客互动。陪同浏览请用上方互动导览。</small>' : "") +
      '<div class="cards">' +
      buttons +
      "</div></section></div>" +
      musicControls(state, r, actual) +
      '<section class="panel queue"><div class="line"><h2>播放队列</h2><span class="muted">' +
      (scene
        ? scene.items.length +
          " 条素材 · " +
          (scene.loop ? "循环播放" : "单次播放")
        : "等待同步") +
      "</span></div>" +
      (scene && state.shuffle?.length
        ? '<small class="shuffle-info">随机播放已开启 · ' +
          (scene.loop ? "每轮重新打乱顺序" : "仅播放一轮") +
          "。切换场景、切换计划或恢复自动后按原顺序播放。</small>"
        : "") +
      '<div class="items">' +
      (scene
        ? Array.from(order, (i) => {
            const entry = scene.items[i];
            const playing = !fallback && r.index === i;
            const progress = r.ended ? "已结束" : r.paused ? "已暂停" : "播放中";
            return `<button type="button" data-action="preview" data-id="${entry.id}" class="item ${playing ? "playing" : ""}">
              ${thumb(entry.id)}
              <span class="item-title"><strong class="ell">${esc(entry.name)}</strong>
              <small>${itemTime(entry)}${playing ? " · " + progress : ""}</small></span>
              ${icon("expand")}
            </button>`;
          }).join("")
        : "") +
      "</div></section>";
    if (actual && state.manual) {
      const end = state.manual.until;
      const label = end ? "接管至 " + date(end) : "直到手动恢复";
      const info = document.createElement("small");
      info.textContent = label;
      $(".quick").append(info);
    }
    $("#volume").onchange = handle((e) =>
      control("volume", 0, +e.target.value),
    );
    $("#musicSelect").onchange = handle(e => {
      const id = +e.target.value;
      const configured = state.scene.music_id || state.scene.items.some(entry => entry.music_id);
      return control("music", id, undefined, {enabled: +(id > 0 || !!configured)});
    });
    $("#musicEnabled").onchange = handle(e => control("music", undefined, undefined, {enabled: +e.target.checked}));
    $("#musicLoop").onchange = handle(e => control("music", undefined, undefined, {loop: +e.target.checked}));
    $("#musicVolume").oninput = e => $("#musicLevel").textContent = e.target.value + "%";
    $("#musicVolume").onchange = handle(e => control("music", undefined, +e.target.value));
  }
  const pos = screen.online && !fallback && !r.hall ? r.position || 0 : 0;
  $("#times").textContent =
    fallback ? "" : screen.online && r.hall ? "互动中" : time(pos) + " / " + time(screen.online ? r.duration || 0 : 0);
  $("#progress").style.width =
    (r.duration ? Math.min(100, (pos / r.duration) * 100) : 0) + "%";
}
function trackOptions(first) {
  return [[0, first], ...catalog.music.map(m => [m.id, m.name])];
}
function musicControls(state, report, actual) {
  const music = state.music;
  const scene = state.scene;
  const configured = scene.music_id || scene.items.some(entry => entry.music_id);
  const track = find(catalog.music, report.music?.id);
  const hint = !actual ? "等待电视回报" : report.music?.error ||
    (report.music?.playing ? "正在播放 · " + (track?.name || "背景音乐") :
      music.enabled ? (state.paused ? "已暂停" : "当前无音乐播放") : "已关闭");
  return '<section class="panel soundtrack"><div class="row"><h2>' + icon("music-2") +
    '背景音乐</h2><label class="check"><input id="musicEnabled" type="checkbox" ' +
    (music.enabled ? "checked " : "") + (music.override || configured ? "" : "disabled") +
    '>开启音乐</label><span class="gap"></span><small class="ell">' + esc(hint) + '</small></div>' +
    '<div class="row"><select id="musicSelect" class="gap" aria-label="选择背景音乐">' +
    options(trackOptions(configured ? "跟随场景配乐" : "选择音乐"), music.override || 0) +
    '</select><label class="check"><input id="musicLoop" type="checkbox" ' +
    (music.loop ? "checked" : "") + '>循环</label><label class="row">' +
    icon("volume-2") + '<input id="musicVolume" aria-label="背景音乐音量" type="range" min="0" max="100" value="' +
    music.volume + '"><span id="musicLevel">' + music.volume + '%</span></label>' +
    (admin() && !catalog.music.length ? btn("上传音乐", "uploadMusic") : "") +
    '</div></section>';
}
function devices() {
  const { screen } = status,
    r = screen.report;
  main.innerHTML =
    bar("") +
    '<div class="panel"><div class="line"><h2>' +
    esc(screen.name) +
    "</h2>" +
    online() +
    "</div>" +
    "<p>设备 ID · " +
    screen.id +
    "　分组 · " +
    screen.group_id +
    '</p><div class="listrow">' +
    (screen.online ? thumb(r.id).replace("<img", '<img class="mini"') : "") +
    "<div><h3>" +
    esc(r.scene || "等待连接") +
    "</h3><small>最近心跳 " +
    (screen.seen ? date(screen.seen) : "暂无") +
    "</small></div></div>" +
    "<p>期望版本 " +
    status.state.version +
    " · 执行版本 " +
    (r.version || "—") +
    "</p><p>" +
    esc(r.error || r.music?.error || "暂无异常") +
    "</p></div>";
}
function dialog(title, body, submit) {
  modal.innerHTML =
    '<div class="line"><h2>' +
    title +
    "</h2>" +
    btn(icon("x"), "close", "", "flat") +
    "</div>" +
    (submit
      ? "<form>" + body + '<button class="primary">保存</button></form>'
      : body);
  if (!modal.open) modal.showModal();
  if (submit)
    modal.querySelector("form").onsubmit = handle(async (e) => {
      e.preventDefault();
      const form = e.target;
      if (form.inert) return;
      const data = Object.fromEntries(new FormData(form));
      for (const el of form.querySelectorAll("input[type=checkbox]"))
        data[el.name] = +el.checked;
      // Keep the saved list and the visible list in sync. Closing before reload
      // lets a stale render erase a selection or preview the previous scene.
      const close = modal.querySelector('[data-action="close"]');
      const save = form.querySelector(":scope > button.primary");
      const preventCancel = (event) => event.preventDefault();
      modal.addEventListener("cancel", preventCancel);
      form.inert = close.disabled = true;
      save.textContent = "保存中…";
      let saved = false;
      try {
        await submit(data);
        saved = true;
        await reload();
        toast("已保存");
      } catch (error) {
        if (saved) throw Error("已保存，列表刷新失败，请重新打开页面查看");
        throw error;
      } finally {
        modal.removeEventListener("cancel", preventCancel);
        form.inert = close.disabled = false;
        save.textContent = "保存";
        if (saved && form.isConnected) modal.close();
      }
    });
}
async function reload() {
  catalog = await api("catalog");
  await refresh();
  render(page);
}
function folders() {
  const groups = new Map();
  for (const item of catalog.media) {
    if (!groups.has(item.category)) groups.set(item.category, []);
    groups.get(item.category).push(item);
  }
  return groups;
}
function folderInput(value = "") {
  const names = [...folders().keys()].filter(Boolean);
  return '<label>素材文件夹<input name="category" maxlength="60" list="folderNames" placeholder="选择已有文件夹或输入新名称" value="' +
    esc(value) + '"></label><datalist id="folderNames">' + options(names.map(name => [name, name])) + '</datalist>';
}
function media(folder = "") {
  const groups = folders();
  const choices = [...groups].map(([name, items]) => [
    "folder:" + name, (name || "未分类") + " · " + items.length + " 份"
  ]);
  main.innerHTML =
    bar(btn(icon("folder-up") + "上传文件夹", "uploadFolder") + btn(icon("upload") + "上传素材", "upload", "", "primary")) +
    '<div class="bar"><select id="category" aria-label="素材文件夹">' +
    options([["", "全部文件夹"], ...choices], folder ? "folder:" + folder : "") +
    '</select><input id="search" placeholder="搜索名称、标签、文件夹"><select id="kind" aria-label="素材类型">' +
    options([["", "全部类型"], ["image", "图片"], ["video", "视频"]], "") +
    '</select><span class="gap"></span><label class="check"><input type="checkbox" id="selectAll">全选当前结果</label>' +
    btn("移动到文件夹", "moveMedia") + '</div><div class="tiles"></div>';
  const all = $("#selectAll");
  const move = $('[data-action="moveMedia"]');
  const syncSelection = () => {
    const count = $(".tiles").querySelectorAll("input:checked").length;
    const total = $(".tiles").querySelectorAll("input").length;
    all.checked = count > 0 && count === total;
    all.indeterminate = count > 0 && count < total;
    move.disabled = count === 0;
    move.textContent = count ? "移动到文件夹 (" + count + ")" : "移动到文件夹";
  };
  all.onchange = () => {
    $(".tiles").querySelectorAll("input").forEach(el => el.checked = all.checked);
    syncSelection();
  };
  $(".tiles").onchange = syncSelection;
  const filter = () => {
    const query = $("#search").value.toLowerCase();
    $(".tiles").innerHTML =
      catalog.media
        .filter(
          (m) =>
            (!$("#kind").value || m.kind === $("#kind").value) &&
            (!$("#category").value || "folder:" + m.category === $("#category").value) &&
            [m.name, m.tags, m.category]
              .join(" ")
              .toLowerCase()
              .includes(query),
        )
        .map(
          (m) =>
            '<article class="tile"><label class="pick"><input type="checkbox" aria-label="选择素材" value="' + m.id + '"></label><div data-action="preview" data-id="' +
            m.id +
            '">' +
            thumb(m.id) +
            '</div><div class="info"><h3 class="ell">' +
            esc(m.name) +
            "</h3><small>" +
            m.width +
            " × " +
            m.height +
            " · " +
            size(m.bytes) +
            (m.duration ? " · " + time(m.duration) : "") +
            "</small><small>" +
            date(m.created) +
            '</small><div class="ell">' +
            tag(m.enabled ? m.category || "未分类" : "已停用") +
            " " +
            esc(m.tags) +
            '</div><div class="actions">' +
            btn("编辑", "metadata", m.id) +
            btn("删除", "deleteMedia", m.id, "danger") +
            (m.enabled ? btn("插播", "insert", m.id) : "") +
            "</div></div></article>",
        )
        .join("") || "暂无匹配素材";
    syncSelection();
  };
  $("#search").oninput = $("#kind").onchange = $("#category").onchange = filter;
  filter();
}
function moveMedia() {
  const ids = [...$(".tiles").querySelectorAll("input:checked")].map(el => +el.value);
  dialog("移动 " + ids.length + " 份素材", folderInput(), async data => {
    await api("folders", { ids, category: data.category });
  });
  modal.querySelector("[name=category]").required = true;
}
function musicLibrary() {
  main.innerHTML = bar(btn(icon("upload") + "上传音乐", "uploadMusic", "", "primary")) +
    '<section class="panel"><div class="line"><h2>音乐素材</h2><small>MP3、WAV、M4A、OGG</small></div>' +
    (catalog.music.map(track =>
      '<div class="listrow music-row"><div class="gap"><h3 class="ell">' + esc(track.name) +
      '</h3><small>' + time(track.duration) + ' · ' + size(track.bytes) + '</small></div>' +
      '<audio controls preload="none" src="/music/' + track.id + '"></audio>' +
      '<div class="actions">' + btn("在电视播放", "playMusic", track.id, "primary") +
      btn("重命名", "renameMusic", track.id) + btn("删除", "deleteMusic", track.id, "danger") +
      '</div></div>').join("") || '<p class="muted">上传音乐后，可以在这里试听，或在场景管理中选择配乐。</p>') +
    '</section>';
  main.querySelectorAll("audio").forEach(audio => {
    audio.onplay = () => main.querySelectorAll("audio").forEach(other => {
      if (other !== audio) other.pause();
    });
    audio.onerror = () => toast("音乐无法试听，请检查网络或音频格式");
  });
}
function renameMusic(id) {
  const track = find(catalog.music, id);
  dialog("重命名音乐", field("name", "音乐名称", track.name),
    data => api("music-name", {id, name: data.name}));
}
function upload(directory = false, audio = false) {
  const current = $("#category")?.value.slice(7) || "";
  const extensions = audio ? ".mp3,.wav,.m4a,.ogg" : ".jpg,.jpeg,.webp,.png,.mp4";
  dialog(
    audio ? "上传音乐" : directory ? "上传文件夹" : "上传素材",
    "<p>仅上传经审核的公开内容，禁止上传患者信息。单个文件上限 " +
      size(catalog.limit) + "。</p>" +
      (audio ? '<p class="muted">请选择 MP3、WAV、M4A 或 OGG 音频，可批量上传。</p>' : folderInput(directory ? "" : current)) +
      (directory ? '<p class="muted">选择电脑上的文件夹，默认使用其名称，包括子文件夹内的图片和视频。</p>' : "") +
      '<input id="files" type="file" multiple ' + (directory ? "webkitdirectory" : "") +
      ' accept="' + extensions + '"><div id="uploads"></div>',
  );
  const destination = modal.querySelector("[name=category]");
  $("#files").onchange = async (e) => {
    const selected = Array.from(e.target.files);
    const files = selected.filter(file => extensions.split(",").some(ext => file.name.toLowerCase().endsWith(ext)));
    const skipped = selected.length - files.length;
    const output = $("#uploads");
    if (!files.length) {
      output.textContent = audio ? "没有可上传的音乐文件" : "没有可上传的图片或 MP4 视频";
      return;
    }
    if (directory && !destination.value.trim()) {
      destination.value = files[0].webkitRelativePath.split("/")[0];
    }
    const category = destination?.value.trim() || "";
    if (category.length > 60) {
      output.textContent = "文件夹名称最多 60 个字符，请修改后重新选择";
      return;
    }
    output.textContent = skipped ? "已跳过 " + skipped + " 个不支持的文件" : "";
    e.target.disabled = true;
    if (destination) destination.disabled = true;
    let uploaded = 0;
    for (const file of files) {
      const row = document.createElement("div");
      row.className = "listrow";
      row.textContent = file.name;
      const progress = document.createElement("progress");
      row.append(progress);
      output.append(row);
      try {
        await new Promise((resolve, reject) => {
          const xhr = new XMLHttpRequest();
          xhr.open("POST", audio ? "/api/music" : "/api/media");
          xhr.setRequestHeader("X-Display", "1");
          xhr.upload.onprogress = (event) =>
            (progress.value = event.loaded / event.total);
          xhr.onload = () =>
            xhr.status === 200
              ? resolve()
              : reject(Error(xhr.response?.error || "上传失败"));
          xhr.onerror = () => reject(Error("连接中断"));
          xhr.responseType = "json";
          const form = new FormData();
          form.append("file", file, file.name);
          form.append("category", category);
          xhr.send(form);
        });
        uploaded++;
        row.textContent = file.name + " · 上传完成";
      } catch (error) {
        row.textContent = file.name + " · " + error.message;
      }
    }
    e.target.disabled = false;
    if (destination) destination.disabled = false;
    if (uploaded) {
      catalog = await api("catalog");
      if (page === 1) media(category);
      if (audio && page === 7) musicLibrary();
      if (audio && page === 0) render(0);
    }
    toast("上传成功 " + uploaded + " 份，失败 " + (files.length - uploaded) + " 份");
  };
}
function metadata(id) {
  const m = find(catalog.media, id);
  dialog(
    "编辑素材",
    field("name", "名称", m.name) +
      folderInput(m.category) +
      field("tags", "标签", m.tags, "text", "data-optional") +
      check("enabled", "启用素材", m.enabled),
    (data) => api("metadata", { ...data, id }),
  );
  modal
    .querySelectorAll("[data-optional]")
    .forEach((el) => (el.required = false));
}
function insertMedia(id) {
  const item = find(catalog.media, id);
  dialog("临时插播", '<p class="ell">' + esc(item.name) + '</p>' +
    select("music_id", "背景音乐", trackOptions("无背景音乐"), 0) +
    select("minutes", "接管时长", durationOptions, 15),
    data => control("insert", id, undefined, {music_id: +data.music_id, minutes: +data.minutes}));
  modal.querySelector('form > button.primary').textContent = "立即播放";
}
function preview(id) {
  // Operators receive the active playlist without the administrator's media catalog.
  const m = find(catalog.media || [], id) || find(status.state.scene.items, id);
  if (!m) return toast("素材已更新，请刷新后重试");
  dialog(
    esc(m.name),
    m.kind === "video"
      ? '<video controls muted playsinline autoplay></video>'
      : '<div class="preview"><img alt="" draggable="false"></div>',
  );
  const media = modal.querySelector("img, video");
  media.onerror = () => {
    const message = document.createElement("p");
    message.className = "preview-error";
    message.textContent = "素材暂时无法预览，请检查网络或重新登录后再试。";
    (media.closest(".preview") || media).replaceWith(message);
  };
  media.src = "/media/" + id;
  modal.addEventListener("close", () => {
    media.onerror = null;
    media.pause?.();
    media.removeAttribute("src");
  }, { once: true });
}

function scenes() {
  main.innerHTML =
    bar(btn(icon("plus") + "新建场景", "editScene", 0, "primary")) +
    '<div class="tiles">' +
    catalog.scenes
      .map(
        (s) =>
          '<article class="tile"><div data-action="previewScene" data-id="' +
          s.id +
          '">' +
          thumb(s.items[0]?.id) +
          '</div><div class="info"><div class="line"><h3 class="ell">' +
          esc(s.name) +
          "</h3>" +
          tag(s.enabled ? "已启用" : "已停用") +
          "</div><small>" +
          s.items.length +
          " 条素材 · " +
          (s.loop ? "循环" : "单次") +
          " · " +
          (s.muted ? "原声静音" : "原声 " + s.volume + "%") +
          (s.music_enabled ? " · 有配乐" : "") +
          '</small><div class="actions">' +
          btn("编辑", "editScene", s.id) +
          btn("复制", "copy", s.id) +
          btn("预览", "previewScene", s.id) +
          (s.enabled ? switchButton("立即切换", s, "primary") : "") +
          "</div></div></article>",
      )
      .join("") +
    "</div>";
}
function editScene(id, copy = false) {
  const s = find(catalog.scenes, id) || {
    enabled: 1,
    loop: 1,
    muted: 1,
    fade: 1,
    volume: 80,
    fit: "contain",
    items: [],
  };
  const items = structuredClone(s.items);
  const order = new Intl.Collator("zh-CN", { numeric: true });
  const groups = [...folders()].map(([name, members]) => ({
    name: name || "未分类",
    items: members.filter(m => m.enabled).sort((a,b) => order.compare(a.name,b.name) || a.id-b.id),
  })).filter(group => group.items.length);
  const choices = catalog.media.filter(m => m.enabled).map(m => [m.id, m.name]);
  dialog(
    id && !copy ? "编辑场景" : "新建场景",
    field("name", "场景名称", copy ? s.name + " 副本" : s.name) +
      '<div class="fields">' +
      select(
        "fit",
        "展示比例",
        [
          ["contain", "保持比例"],
          ["cover", "裁切填充"],
        ],
        s.fit,
      ) +
      field("volume", "音量 (%)", s.volume, "number", 'min="0" max="100"') +
      check("loop", "循环播放", s.loop) +
      check("fade", "淡入淡出", s.fade) +
      check("muted", "视频原声静音", s.muted) +
      check("enabled", "启用场景", s.enabled) +
      "</div>" +
      '<div class="folder-picker"><div class="fields">' +
      select("music_id", "背景音乐", trackOptions("无默认配乐"), s.music_id || 0) +
      field("music_volume", "音乐音量 (%)", s.music_volume ?? 30, "number", 'min="0" max="100"') +
      check("music_enabled", "开启背景音乐", s.music_enabled) +
      check("music_loop", "音乐循环", s.music_loop ?? 1) +
      '</div><small>可为单条素材选曲。连续使用同一首音乐时，切换画面会接着播。</small></div>' +
      '<div class="folder-picker"><div class="row"><select id="folderChoice" aria-label="素材文件夹" class="gap">' +
      options([["", "选择素材文件夹"], ...groups.map((group,i) => [String(i), group.name + " · " + group.items.length + " 份"])], "") +
      "</select>" + btn("添加整个文件夹", "appendFolder", "", "primary") +
      '</div><small id="folderHint">按文件名顺序添加已启用素材，保存后固定清单。</small></div>' +
      '<details><summary>单独添加素材</summary><div class="row"><select id="choice" class="gap" aria-label="单个素材">' +
      options(choices) + "</select>" + btn("添加素材", "append") +
      '</div></details><div id="items"></div>',
    (data) =>
      api("scenes", {
        ...data,
        volume: +data.volume,
        music_id: +data.music_id,
        music_volume: +data.music_volume,
        id: copy ? 0 : id,
        revision: s.revision,
        items,
      }),
  );
  let source;
  const draw = () => {
    const selected = new Set(items.map(item => item.id));
    const group = groups[$("#folderChoice").value];
    const count = group?.items.filter(m => !selected.has(m.id)).length || 0;
    const button = $('[data-action="appendFolder"]');
    button.disabled = !count || items.length + count > 500;
    $("#folderHint").textContent = group
      ? items.length + count > 500 ? "场景最多 500 份素材，请分组添加" :
        count ? "可添加 " + count + " 份，已在列表中的素材会跳过" : "该文件夹的素材已全部添加"
      : "按文件名顺序添加已启用素材，保存后固定清单。";
    $("#items").innerHTML = items
      .map((item, i) => {
        const m = find(catalog.media, item.id);
        return (
          '<div class="listrow" draggable="true" data-index="' +
          i +
          '">' +
          icon("grip-vertical") +
          '<div class="gap ell">' +
          esc(m.name) +
          "</div>" +
          (m.kind === "image"
            ? '<input aria-label="展示秒数" type="number" min="1" max="86400" required style="width:78px" value="' +
              item.seconds +
              '"> 秒'
            : time(m.duration)) +
          btn(icon("arrow-up"), "up", i, "flat") +
          btn(icon("arrow-down"), "down", i, "flat") +
          btn(icon("trash-2"), "remove", i, "flat") +
          (catalog.music.length
            ? '<select class="item-music" aria-label="单条素材配乐">' +
              options(trackOptions("跟随场景配乐"), item.music_id || 0) + '</select>'
            : "") +
          "</div>"
        );
      })
      .join("");
    $("#items")
      .querySelectorAll(".listrow")
      .forEach((row, i) => {
        row.ondragstart = (e) => {
          source = i;
          e.dataTransfer.setData("text/plain", String(i));
        };
        row.ondragover = (e) => e.preventDefault();
        row.ondrop = (e) => {
          e.preventDefault();
          move(source, i);
        };
        const input = row.querySelector("input");
        if (input) input.oninput = () => (items[i].seconds = +input.value);
        const music = row.querySelector(".item-music");
        if (music) music.onchange = () => {
          items[i].music_id = +music.value;
          if (items[i].music_id) modal.querySelector("[name=music_enabled]").checked = true;
        };
      });
  };
  const move = (from, to) => {
    if (from >= 0 && to >= 0 && to < items.length)
      items.splice(to, 0, items.splice(from, 1)[0]);
    draw();
  };
  modal.querySelector("form").onclick = (e) => {
    const button = e.target.closest("button[data-action]");
    if (!button) return;
    const index = +button.dataset.id;
    switch (button.dataset.action) {
      case "appendFolder": {
        const group = groups[$("#folderChoice").value];
        const existing = new Set(items.map(item => item.id));
        const added = group.items.filter(m => !existing.has(m.id));
        items.push(...added.map(m => ({ id: m.id, seconds: 10 })));
        const input = modal.querySelector("[name=name]");
        if (!input.value.trim()) input.value = group.name;
        break;
      }
      case "append":
        if ($("#choice").value)
          items.push({ id: +$("#choice").value, seconds: 10 });
        break;
      case "up":
        move(index, index - 1);
        break;
      case "down":
        move(index, index + 1);
        break;
      case "remove":
        items.splice(index, 1);
        break;
    }
    draw();
  };
  $("#folderChoice").onchange = draw;
  modal.querySelector("[name=music_id]").onchange = e => {
    if (+e.target.value) modal.querySelector("[name=music_enabled]").checked = true;
  };
  draw();
}
function previewScene(id) {
  const s = find(catalog.scenes, id);
  let index = 0,
    timer;
  const music = s.music_enabled ? new Audio() : null;
  if (music) {
    music.volume = s.music_volume / 100;
    music.loop = !!s.music_loop;
    music.onerror = () => toast("背景音乐无法试听");
  }
  dialog(
    esc(s.name),
    '<div class="preview"></div><div class="actions">' +
      btn("上一条", "previous") +
      btn("下一条", "following") +
      '<span class="muted" id="count"></span>' +
      (music ? '<label class="check"><input type="checkbox" id="previewMusic">试听配乐</label>' : "") +
      '</div>',
  );
  const previewMusic = () => {
    if (!music) return;
    const track = s.items[index].music_id || s.music_id;
    if (!track || !$("#previewMusic").checked) {
      music.pause();
      return;
    }
    const url = "/music/" + track;
    if (music.getAttribute("src") !== url) music.src = url;
    if (music.paused && !music.ended) music.play().catch(() => toast("请再次点击试听配乐"));
  };
  if (music) $("#previewMusic").onchange = previewMusic;
  const draw = () => {
    clearTimeout(timer);
    const item = s.items[index];
    if (!item) return;
    const view = modal.querySelector(".preview");
    view.innerHTML =
      item.kind === "video"
        ? '<video muted controls autoplay src="/media/' + item.id + '"></video>'
        : '<img src="/media/' + item.id + '">';
    view.firstChild.style.objectFit = s.fit;
    previewMusic();
    $("#count").textContent = index + 1 + " / " + s.items.length;
    const next = () => {
      if (index + 1 < s.items.length || s.loop) {
        index = (index + 1) % s.items.length;
        draw();
      } else music?.pause();
    };
    if (item.kind === "video") view.firstChild.onended = next;
    else timer = setTimeout(next, item.seconds * 1000);
  };
  modal.onclose = () => {
    clearTimeout(timer);
    music?.pause();
    modal.querySelector("video")?.pause();
  };
  modal.querySelector(".actions").onclick = (e) => {
    const action = e.target.closest("button")?.dataset.action;
    if (action) {
      index =
        (index + (action === "previous" ? -1 : 1) + s.items.length) %
        s.items.length;
      draw();
    }
  };
  draw();
}
const dayNames = ["一", "二", "三", "四", "五", "六", "日"];
function effective() {
  const current = find(catalog.plans, status.state.plan);
  return (
    "当前自动计划 · " +
    (current?.name || "默认场景") +
    (status.state.manual ? "（人工接管中）" : "")
  );
}
function plans() {
  main.innerHTML =
    bar(btn(icon("plus") + "新建计划", "editPlan", 0, "primary")) +
    '<section class="panel"><div class="line"><h2 id="effective">' +
    esc(effective()) +
    "</h2>" +
    tag("北京时间") +
    "</div>" +
    '<p class="muted">活动优先于常规，同类按优先级从高到低，平级取最早创建的计划。</p>' +
    (catalog.plans
      .map((p) => {
        const minute = (t) => +t.slice(0, 2) * 60 + +t.slice(3);
        const start = minute(p.start),
          end = minute(p.end);
        const segment = (a, b) =>
          '<span style="left:' +
          a / 14.4 +
          "%;width:" +
          (b - a) / 14.4 +
          '%"></span>';
        const timeline =
          start < end
            ? segment(start, end)
            : segment(start, 1440) + segment(0, end);
        return (
          `<div class="listrow" data-plan-revision="${p.revision}"><div class="gap"><h3>` +
          esc(p.name) +
          " " +
          tag(p.enabled ? (p.special ? "活动" : "常规") : "已关闭") +
          " " +
          tag("优先级 " + p.priority) +
          "</h3>" +
          "<small>" +
          p.first +
          " 至 " +
          p.last +
          " · 周" +
          Array.from(p.days, (d) => dayNames[d]).join("、") +
          " · " +
          p.start +
          " – " +
          p.end +
          (start >= end ? " 次日" : "") +
          " · " +
          esc(find(catalog.scenes, p.scene).name) +
          "</small>" +
          '<div class="timeline">' +
          timeline +
          "</div>" +
          (p.conflicts.length
            ? '<span class="warn">同级冲突 · ' +
              p.conflicts
                .map((id) => esc(find(catalog.plans, id).name))
                .join("、") +
              "</span>"
            : "") +
          "</div>" +
          btn("编辑", "editPlan", p.id) +
          btn(p.enabled ? "关闭" : "启用", "togglePlan", p.id) +
          btn("删除", "deletePlan", p.id, "danger") +
          "</div>"
        );
      })
      .join("") || '<div class="listrow">暂无计划，全天播放默认场景</div>') +
    "</section>";
}
function editPlan(id) {
  const today = new Date(status.now * 1000 + 28800000)
    .toISOString()
    .slice(0, 10);
  const p = find(catalog.plans, id) || {
    first: today,
    last: today,
    start: "09:00",
    end: "18:00",
    priority: 10,
    days: "0123456",
    enabled: 1,
  };
  dialog(
    id ? "编辑计划" : "新建计划",
    field("name", "计划名称", p.name) +
      '<div class="fields">' +
      select("scene", "场景", sceneOptions(), p.scene) +
      field("priority", "优先级", p.priority, "number", 'min="0" max="9999"') +
      field("first", "开始日期", p.first, "date") +
      field("last", "结束日期", p.last, "date") +
      field("start", "开始时间", p.start, "time") +
      field("end", "结束时间（早于或等于开始时为次日）", p.end, "time") +
      "</div>" +
      '<div class="actions">' +
      dayNames
        .map((d, i) => check("day" + i, "周" + d, p.days.includes(i)))
        .join("") +
      "</div>" +
      '<div class="actions">' +
      btn("每日", "daily") +
      btn("周一至周五", "workdays") +
      btn("单日", "once") +
      "</div>" +
      check("special", "特殊活动", p.special) +
      check("enabled", "启用计划", p.enabled),
    (data) =>
      api("schedules", {
        ...data,
        id,
        revision: p.revision,
        scene: +data.scene,
        priority: +data.priority,
        days: dayNames.map((d, i) => (data["day" + i] ? i : "")).join(""),
      }),
  );
  modal.querySelector(".actions:last-of-type").onclick = (e) => {
    const action = e.target.closest("button")?.dataset.action;
    if (!action) return;
    dayNames.forEach(
      (d, i) =>
        (modal.querySelector("[name=day" + i + "]").checked =
          action !== "workdays" || i < 5),
    );
    if (action === "once")
      modal.querySelector("[name=last]").value =
        modal.querySelector("[name=first]").value;
  };
}
function settings() {
  const choices = sceneOptions().filter(
    ([id]) => find(catalog.scenes, id).loop,
  );
  main.innerHTML =
    bar("") +
    '<div class="grid"><section class="panel"><h2>播放与存储</h2><form class="info">' +
    field("name", "终端名称", status.screen.name) +
    select("default", "默认场景", choices, catalog.default) +
    select("standby", "待机场景", choices, catalog.standby) +
    field(
      "volume",
      "全局音量 (%)",
      status.state.master,
      "number",
      'min="0" max="100"',
    ) +
    "<p>素材占用 " +
    size([...catalog.media, ...catalog.music].reduce((sum, m) => sum + m.bytes, 0)) +
    " / " +
    size(catalog.quota) +
    "<br>磁盘剩余 " +
    size(catalog.free) +
    "</p>" +
    '<button class="primary">保存设置</button></form><div class="actions">' +
    btn("创建备份", "backup") +
    btn("恢复备份", "restore") +
    "</div></section>" +
    '<section class="panel"><div class="line"><h2>账号权限</h2>' +
    btn("添加账号", "account", 0) +
    "</div>" +
    catalog.users
      .map(
        (u) =>
          '<div class="listrow"><div class="gap">' +
          esc(u.name) +
          "<br><small>" +
          (u.role === "admin" ? "管理员" : "播控员") +
          (u.enabled ? "" : " · 已停用") +
          "</small></div>" +
          btn("编辑", "account", u.id) +
          "</div>",
      )
      .join("") +
    "</section></div>";
  main.querySelector("form").onsubmit = handle(async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target));
    await api("settings", {
      ...data,
      default: +data.default,
      standby: +data.standby,
      volume: +data.volume,
    });
    await reload();
    toast("设置已保存");
  });
}
function account(id) {
  const u = find(catalog.users, id) || { role: "operator", enabled: 1 };
  dialog(
    id ? "编辑账号" : "添加账号",
    field("name", "账号", u.name) +
      select(
        "role",
        "角色",
        [
          ["operator", "播控员"],
          ["admin", "管理员"],
        ],
        u.role,
      ) +
      field(
        "password",
        id ? "新密码（留空保留原密码）" : "密码（至少 12 位）",
        "",
        "password",
        'minlength="12"',
      ) +
      check("enabled", "启用账号", u.enabled),
    (data) => api("users", { ...data, id }),
  );
  if (id) modal.querySelector("[name=password]").required = false;
}
function logs() {
  main.innerHTML =
    bar(btn("刷新", "reload")) +
    '<div class="panel">' +
    catalog.logs
      .map(
        (l) =>
          '<div class="listrow"><small>' +
          date(l.time) +
          "</small><b>" +
          esc(l.actor) +
          "</b><span>" +
          esc(l.action) +
          "</span></div>",
      )
      .join("") +
    "</div>";
}
async function remove(resource, id, revision = "") {
  if (!confirm("确认删除？")) return;
  await api(resource + "/" + id + (revision ? "?revision=" + revision : ""), null, "DELETE");
  await reload();
  toast("已删除");
}
const actions = {
  shuffle: setShuffle,
  exhibit: (id) => control("exhibit", undefined, undefined, {target: hallAdmin.routes[id]}),
  guide: hallAdmin.guide,
  nav: async (id) => {
    catalog = await api("catalog");
    render(id);
  },
  close: () => modal.close(),
  reload,
  upload: () => upload(),
  uploadFolder: () => upload(true),
  uploadMusic: () => upload(false, true),
  playMusic: id => control("music", id, undefined, {enabled: 1}),
  renameMusic,
  deleteMusic: id => remove("music", id),
  insert: insertMedia,
  moveMedia,
  preview,
  metadata,
  editScene,
  previewScene,
  editPlan,
  account,
  copy: (id) => editScene(id, true),
  deleteMedia: (id) => remove("media", id),
  deletePlan: (id) => remove("schedules", id, find(catalog.plans, id).revision),
  togglePlan: async (id) => {
    const plan = find(catalog.plans, id);
    await api("schedules", { id, revision: plan.revision, enabled: +!plan.enabled });
    await reload();
  },
  backup: async () => {
    const result = await api("backup", {});
    toast("备份完成 · " + result.name);
  },
  restore: async () => {
    const list = await api("backups");
    if (!list.length) return toast("暂无可用备份");
    dialog(
      "恢复备份",
      select(
        "name",
        "备份文件",
        list.map((s) => [s, s]),
      ) + "<p>恢复前自动备份当前数据。恢复后需重新登录并配对。</p>",
      async (data) => {
        if (!confirm("确认恢复所选备份？")) throw Error("已取消");
        await api("restore", { ...data, confirm: true });
        location.reload();
      },
    );
  },
};
document.addEventListener(
  "click",
  handle(async (e) => {
    const el = e.target.closest("[data-action]");
    if (!el) return;
    const { action, id } = el.dataset;
    // A catalog response can arrive while the old list is still visible.
    const row = el.closest("[data-plan-revision]");
    if (row) {
      if (row.dataset.planRevision !== find(catalog.plans, +id)?.revision)
        return toast("计划已更新，请核对后再操作");
      const buttons = row.querySelectorAll("button");
      buttons.forEach((button) => button.disabled = true);
      try {
        await actions[action](+id);
      } finally {
        buttons.forEach((button) => button.disabled = false);
      }
      return;
    }
    if (action === "switch") {
      const standby = el.dataset.standby === "true";
      if (standby && !confirm("确认切换到待机画面？")) return;
      await control(action, +id, undefined, { revision: +el.dataset.revision, confirm: standby });
    } else if (actions[action]) await actions[action](+id);
    else if (
      [
        "auto",
        "pause",
        "resume",
        "mute",
        "next",
        "prev",
        "replay",
        "insert",
      ].includes(action)
    )
      await control(action, +id);
  }),
);
$("#menu").onclick = () => $("#sidebar").classList.toggle("open");
$("#workspace").addEventListener("click", (e) => {
  if (!e.target.closest("#menu")) $("#sidebar").classList.remove("open");
});
$("#profile").onclick = handle(async () => {
  if (confirm("确认退出登录？")) {
    await api("logout", {});
    await login();
  }
});
boot().catch((e) => toast(e.message));
