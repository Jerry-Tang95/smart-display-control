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
  ["寄语管理", "mail"],
  ["红包抽奖", "gift"],
];
let page = 0,
  catalog,
  status,
  pending,
  toastTimer,
  refreshTimer,
  refreshLetters,
  lotteryPanel,
  navigation = 0,
  sessionEpoch = 0;
const views = ["dashboard", "media", "scenes", "plans", "devices", "settings", "logs", "music", "hall"];
const loadCatalog = (id) => api(id === 10 ? "lottery" : id === 9 ? "letters" : "catalog?view=" + views[id]);
const icon = (name) => '<i class="icon-' + name + '"></i>';
const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const localClock = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", hour12: false, dateStyle: "short", timeStyle: "medium",
});
const date = (seconds) => localClock.format(seconds * 1000);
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
const controlLabels = {prev:"上一条",next:"下一条",resume:"继续",pause:"暂停",replay:"重新播放",mute:"视频原声静音或取消静音",close:"关闭",
  up:"上移一条",down:"下移一条",remove:"从列表移除"};
const tag = (text) => '<span class="tag">' + esc(text) + "</span>";
const thumb = (id) => (id ? '<img loading="lazy" decoding="async" src="/thumb/' + id + '" alt="">' : "");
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
  const epoch = sessionEpoch;
  let response, result;
  try {
    response = await fetch("/api/" + path, {
      method: method || (body ? "POST" : "GET"),
      headers: { "X-Display": "1", "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: window.Guangda.deadline(["backup", "backup/verify", "backup/refill", "restore"].includes(path) ? 600000 :
        path === "diagnostics" ? 90000 : path.startsWith("lottery/records?") || body?.action === "cards" ? 45000 : 10000),
    });
    result = await response.json();
  } catch {
    throw Error(body || method === "DELETE" ? "尚未确认操作结果，请恢复连接后核对，避免重复提交" : "无法连接播控服务，请检查网络后重试");
  }
  if (epoch !== sessionEpoch) throw Error("登录状态已变化，请重新操作");
  if (!response.ok) {
    // boot() owns the initial login. Only an existing session can expire here.
    // login() clears status synchronously, so concurrent 401s cannot replace the form.
    if (response.status === 401 && status && path !== "login") await login();
    throw Object.assign(Error(result.error || "请求失败"), { status: response.status });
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
function unavailable() {
  status = null;
  clearInterval(refreshTimer);
  $("#sidebar").hidden = true;
  $("#workspace").className = "login";
  main.innerHTML = '<div id="login" role="alert"><h1>暂时无法连接播控服务</h1>' +
    '<p>请确认播放电脑正在运行，手机已接入同一局域网。</p>' +
    '<button type="button" class="primary">重新连接</button></div>';
  $("#login button").onclick = handle(async (event) => {
    event.target.disabled = true;
    await boot();
  });
}
async function login() {
  sessionEpoch++;
  navigation++;
  clearInterval(refreshTimer);
  status = catalog = pending = null;
  refreshLetters = null;
  lotteryPanel?.destroy();
  lotteryPanel = null;
  modal.close();
  modal.replaceChildren();
  main.replaceChildren();
  $("#networkNotice").hidden = true;
  $("#sidebar").hidden = true;
  $("#workspace").className = "login";
  let setup;
  try {
    setup = (await api("setup")).needed;
  } catch {
    return unavailable();
  }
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
        <span class="edition">${esc($("#sidebar .brand small").textContent)}</span>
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
  const attempt = sessionEpoch;
  try {
    status = await api("status");
    catalog = await loadCatalog(0);
  } catch (error) {
    if (error.status === 401) return attempt === sessionEpoch ? login() : undefined;
    return unavailable();
  }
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
  renderNavigation();
  render(0);
  clearInterval(refreshTimer);
  refreshTimer = setInterval(() => {
    if (!document.hidden) refresh();
  }, 1000);
}
function renderNavigation() {
  const ids = admin() ? [0, 8, 9, 10, 1, 2, 3, 7, 4, 5, 6] : status.lottery_staff ? [0, 10] : [0];
  $("#nav").innerHTML = ids.map(id => btn(icon(pages[id][1]) + pages[id][0], "nav", id,
    id === page ? "selected" : "")).join("");
}
let refreshingScenes = false;
async function refreshScenes() {
  if (refreshingScenes || status.scene_epoch <= catalog.scene_epoch) return;
  const previous = catalog;
  refreshingScenes = true;
  try {
    const next = await loadCatalog(0);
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
let refreshing, lastRead = 0;
function refresh(force = false) {
  if (!status) return;
  if (refreshing) return force ? refreshing.then(() => refresh(true)) : refreshing;
  if (!force && page !== 0 && page !== 4 && !pending && performance.now() - lastRead < 3800) return;
  lastRead = performance.now();
  refreshing = readStatus().finally(() => { refreshing = null; });
  return refreshing;
}
async function readStatus() {
  const epoch = sessionEpoch;
  const prior = status.state;
  let value;
  try {
    value = await api("status?since=" + prior.version);
  } catch {
    if (status && sessionEpoch === epoch) {
      $("#networkNotice").hidden = false;
      status.screen.online = false;
      if (page === 0) dashboard();
      if (page === 4) devices();
    }
    return;
  }
  try {
    if (!status || epoch !== sessionEpoch || value.version < status.state.version) return;
    if (!value.state) {
      if (value.version !== prior.version) return;
      value.state = prior;
    }
    const accessChanged = status.lottery_staff !== value.lottery_staff;
    status = value;
    if (accessChanged) renderNavigation();
    if (page === 10 && !status.lottery_staff) {
      lotteryPanel?.destroy();
      lotteryPanel = null;
      main.replaceChildren();
      toast("当前账号的放行与核销权限已收回");
      return actions.nav(0);
    }
    $("#networkNotice").hidden = true;
    staffBrand();
    $("#clock").textContent = date(status.now) + "  北京时间";
    const r = status.screen.report;
    if (pending && status.screen.online) {
      if (status.state.version > pending) {
        toast("指令已被更新的操作替代");
        pending = null;
      } else if (r.version === pending) {
        toast(r.error || r.music?.error || "电视已确认执行");
        pending = null;
      }
    }
    if (page === 0) {
      dashboard();
      refreshScenes();
    }
    if (page === 4) devices();
    if (page === 10) lotteryPanel?.tick();
    if (page === 9) {
      if (!admin()) return login();
      refreshLetters();
    }
    if (page === 3 && $("#effective"))
      $("#effective").textContent = effective();
  } catch (error) {
    console.error(error);
    toast("状态界面更新失败，请刷新页面");
  }
}
$("#retryService").onclick = () => refresh(true);
window.addEventListener("online", () => refresh(true));
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh(true);
});
async function control(action, id, volume, extra = {}) {
  const minutes = Number($("#minutes")?.value ?? 15);
  const result = await api("control", {
    action,
    id,
    minutes,
    volume,
    ...extra,
  });
  if (result.version < (pending || 0) || result.version < status.state.version) return;
  pending = result.version;
  toast(
    result.online
      ? "指令已发送，等待电视确认"
      : "电视离线，已保存指令，连接后同步",
    0,
  );
  await refresh(true);
  if (pending === result.version && result.online) {
    setTimeout(() => { if (pending === result.version) refresh(true); }, 180);
  }
}
function render(id, filters) {
  lotteryPanel?.destroy();
  lotteryPanel = null;
  page = id;
  $("#sidebar").classList.remove("open");
  $("#crumb").innerHTML =
    "管理后台 " + icon("chevron-right") + " <b>" + pages[page][0] + "</b>";
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.classList.toggle("selected", +b.dataset.id === id));
  main.innerHTML = "";
  refreshLetters = id === 9 ? renderLetters() : null;
  if (id === 9) return;
  if (id === 10) {
    lotteryPanel = renderLottery(catalog);
    return;
  }
  [dashboard, () => media("", filters), () => scenes(filters), plans, devices, settings, logs, musicLibrary, handle(hallAdmin.edit)][id]();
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
  liveConsole.update();
}
function trackOptions(first, tracks = catalog.music) {
  return [[0, first], ...tracks.map(m => [m.id, m.name])];
}
function musicControls(state) {
  const music = state.music;
  const scene = state.scene;
  const configured = scene.music_id || scene.items.some(entry => entry.music_id);
  return '<section class="panel soundtrack"><div class="row"><h2>' + icon("music-2") +
    '背景音乐</h2><label class="check"><input id="musicEnabled" type="checkbox" ' +
    (music.enabled ? "checked " : "") + (music.override || configured ? "" : "disabled") +
    '>开启音乐</label><span class="gap"></span><small class="ell"></small></div>' +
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
  devicePanel.update();
}
function dialog(title, body, submit) {
  modal.innerHTML =
    '<div class="line"><h2 id="dialogTitle">' +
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
      const label = save.textContent;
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
        save.textContent = label;
        if (saved && form.isConnected) modal.close();
      }
    });
}
async function reload() {
  const id = page, serial = ++navigation;
  let filters;
  if (id === 1 && $("#search"))
    filters = { category: $("#category").value, query: $("#search").value, kind: $("#kind").value };
  if (id === 2 && $("#sceneFilter"))
    filters = { query: $("#sceneFilter").value, enabled: $("#sceneStatus").value };
  const next = await loadCatalog(id);
  await refresh(true);
  if (!status || serial !== navigation) return;
  catalog = next;
  render(id, filters);
}
function folders(media = catalog.media) {
  const groups = new Map();
  for (const item of media) {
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
function media(folder = "", filters) {
  const groups = folders();
  const choices = [...groups].map(([name, items]) => [
    "folder:" + name, (name || "未分类") + " · " + items.length + " 份"
  ]);
  main.innerHTML =
    bar(btn(icon("folder-up") + "上传文件夹", "uploadFolder") + btn(icon("upload") + "上传素材", "upload", "", "primary")) +
    '<div class="bar"><select id="category" aria-label="素材文件夹">' +
    options([["", "全部文件夹"], ...choices], filters?.category || (folder ? "folder:" + folder : "")) +
    '</select><input id="search" aria-label="搜索素材" type="search" placeholder="搜索名称、标签、文件夹"><select id="kind" aria-label="素材类型">' +
    options([["", "全部类型"], ["image", "图片"], ["video", "视频"]], filters?.kind || "") +
    '</select><span class="gap"></span><label class="check"><input type="checkbox" id="selectAll">全选当前结果</label>' +
    btn("移动到文件夹", "moveMedia") + btn("批量删除", "batchDeleteMedia", "", "danger") +
    btn("用所选建场景", "buildScene", "", "primary") +
    '</div><p id="mediaCount" role="status"></p><div class="tiles"></div>';
  $("#search").value = filters?.query || "";
  const all = $("#selectAll");
  const move = $('[data-action="moveMedia"]');
  const remove = $('[data-action="batchDeleteMedia"]');
  const build = $('[data-action="buildScene"]');
  const enabled = new Set(catalog.media.filter(m => m.enabled).map(m => m.id));
  const names = catalog.media.map(m => window.Guangda.searchable([m.name, m.tags, m.category].join(" ")));
  let selected = [];
  const syncSelection = () => {
    const checked = [...$(".tiles").querySelectorAll("input:checked")];
    const count = checked.length;
    const total = $(".tiles").querySelectorAll("input").length;
    selected = checked.map(el => +el.value).filter(id => enabled.has(id));
    all.disabled = total === 0;
    all.checked = count > 0 && count === total;
    all.indeterminate = count > 0 && count < total;
    move.disabled = count === 0;
    move.textContent = count ? "移动到文件夹 (" + count + ")" : "移动到文件夹";
    remove.disabled = count === 0;
    remove.textContent = count ? "批量删除 (" + count + ")" : "批量删除";
    build.disabled = !selected.length || selected.length > 500;
    $("#mediaCount").textContent = "共 " + total + " 份" + (count ?
      " · 已选 " + count + " 份，建场景将按文件名顺序加入 " + selected.length + " 份启用素材" : "") +
      (selected.length > 500 ? "。单个场景最多 500 份，请减少选择。" : "");
  };
  build.onclick = () => editScene(0, false, selected);
  all.onchange = () => {
    $(".tiles").querySelectorAll("input").forEach(el => el.checked = all.checked);
    syncSelection();
  };
  $(".tiles").onchange = syncSelection;
  const filter = () => {
    const query = $("#search").value, kind = $("#kind").value, category = $("#category").value;
    $(".tiles").innerHTML =
      catalog.media
        .filter(
          (m, i) => (!kind || m.kind === kind) &&
            (!category || "folder:" + m.category === category) &&
            window.Guangda.matches(names[i], query),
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
function checkedMediaIds() {
  return [...$(".tiles").querySelectorAll("input:checked")].map(el => +el.value);
}
function moveMedia() {
  const ids = checkedMediaIds();
  dialog("移动 " + ids.length + " 份素材", folderInput(), async data => {
    await api("folders", { ids, category: data.category });
  });
  modal.querySelector("[name=category]").required = true;
}
function batchDeleteMedia() {
  const ids = checkedMediaIds();
  if (!ids.length) return;
  const selected = new Set(ids);
  const names = catalog.media.filter(m => selected.has(m.id)).map(m =>
    '<li>' + esc(m.name) + ' <small>· ' + esc(m.category || "未分类") + '</small></li>'
  );
  dialog("批量删除 " + ids.length + " 份素材",
    '<p>删除后无法撤销。当前播放清单、场景和互动展厅草稿或已发布资料引用的素材会自动跳过。</p>' +
    '<details><summary>查看所选素材</summary><ul class="media-delete-list">' + names.join("") + '</ul></details>' +
    '<div class="actions">' + btn("取消", "close") +
    '<button type="button" class="danger" id="confirmMediaDelete">确认删除</button></div>');
  const confirmButton = $("#confirmMediaDelete");
  confirmButton.onclick = handle(async () => {
    if (modal.inert) return;
    const preventCancel = event => event.preventDefault();
    modal.addEventListener("cancel", preventCancel);
    modal.inert = true;
    confirmButton.textContent = "删除中…";
    try {
      const result = await api("media/batch-delete", { ids });
      const skipped = result.skipped.map(item =>
        '<li><strong>' + esc(item.name || "素材 #" + item.id) + '</strong><small>' + esc(item.reason) + '</small></li>'
      );
      const summary = "已删除 " + result.deleted + " 份，跳过 " + skipped.length + " 份";
      const details = skipped.length ? '<ul class="media-delete-list">' + skipped.join("") + '</ul>' : "";
      const warning = result.incomplete.length ?
        '<p class="danger">部分文件未能清理，请联系维护人员。' + esc(result.incomplete.join("、")) + '</p>' : "";
      dialog("批量删除结果", '<p role="status">' + summary + '</p>' + details + warning +
        '<div class="actions">' + btn("完成", "close", "", "primary") + '</div>');
      try {
        await reload();
      } catch {
        if (modal.open) throw Error("已完成删除，列表刷新失败，请重新打开素材管理");
      }
    } finally {
      modal.removeEventListener("cancel", preventCancel);
      modal.inert = false;
      confirmButton.textContent = "确认删除";
    }
  });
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
  devicePanel.usage("music", id);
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
  devicePanel.usage("media", id);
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
function preview(id, entry) {
  // Operators receive the active playlist without the administrator's media catalog.
  const m = entry || find(catalog.media || [], id) || find(status.state.scene.items, id);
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

function scenes(filters) {
  main.innerHTML =
    bar(btn(icon("plus") + "新建场景", "editScene", 0, "primary")) +
    '<div class="bar"><input type="search" id="sceneFilter" placeholder="按名称查找场景" aria-label="查找场景">' +
    '<select aria-label="筛选场景状态" id="sceneStatus">' +
    options([["","全部状态"],["1","已启用"],["0","已停用"]], "") +
    '</select><small id="sceneCount" role="status"></small></div><div class="tiles">' +
    catalog.scenes
      .map(
        (s) =>
          '<article class="tile"><div data-action="previewScene" data-id="' +
          s.id +
          '">' +
          thumb(s.cover_id) +
          '</div><div class="info"><div class="line"><h3 class="ell">' +
          esc(s.name) +
          "</h3>" +
          tag(s.enabled ? "已启用" : "已停用") +
          "</div><small>" +
          s.item_count +
          " 条素材 · " + time(s.seconds) + " · " +
          (s.loop ? "循环" : "单次") +
          " · " +
          (s.muted ? "原声静音" : "原声 " + s.volume + "%") +
          (s.music_enabled ? " · 有配乐" : "") +
          '</small><div class="actions">' +
          btn("编辑", "editScene", s.id) +
          btn("复制", "copy", s.id) +
          btn("预览", "previewScene", s.id) +
          (s.enabled ? switchButton("立即切换", s, "primary") : "") +
          btn("删除", "deleteScene", s.id, "danger") +
          "</div></div></article>",
      )
      .join("") +
    "</div>";
  const tiles = main.querySelectorAll(".tiles .tile");
  const names = catalog.scenes.map(s => window.Guangda.searchable(s.name));
  function filter() {
    const value = $("#sceneStatus").value;
    const term = $("#sceneFilter").value;
    let count = 0;
    tiles.forEach((tile, i) => {
      tile.hidden = !!((value && +value !== catalog.scenes[i].enabled) || !window.Guangda.matches(names[i], term));
      if (!tile.hidden) count++;
    });
    $("#sceneCount").textContent = count ? "共 " + count + " 个场景" : "没有匹配的场景";
  }
  $("#sceneFilter").oninput = $("#sceneStatus").onchange = filter;
  if (filters) {
    $("#sceneFilter").value = filters.query;
    $("#sceneStatus").value = filters.enabled;
  }
  filter();
}
let sceneRequest = 0;
async function openScene(id, operation) {
  const requested = ++sceneRequest, serial = navigation;
  const revision = find(catalog.scenes, id)?.revision || 0;
  const source = await api("scenes/" + id + "?revision=" + revision + "&preview=" + (operation === "preview"));
  if (requested !== sceneRequest || serial !== navigation || modal.open || page !== 2) return;
  if (operation === "preview") previewScene(source.scene);
  else editScene(id, operation === "copy", [], source);
}
function previewScene(s) {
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
  const view = modal.querySelector(".preview");
  function clearMedia() {
    clearTimeout(timer);
    const previous = view.querySelector("video,img");
    if (!previous) return;
    previous.onended = previous.onerror = null;
    previous.pause?.();
    previous.removeAttribute("src");
    previous.load?.();
  }
  const draw = () => {
    clearMedia();
    if (!view.isConnected || !modal.open) return;
    const item = s.items[index];
    if (!item) return;
    view.innerHTML =
      item.kind === "video"
        ? '<video muted playsinline controls autoplay src="/media/' + item.id + '"></video>'
        : '<img src="/media/' + item.id + '">';
    view.firstChild.style.objectFit = s.fit;
    view.firstChild.onerror = () => {
      clearMedia();
      music?.pause();
      view.textContent = "此条素材暂不可用，请查看下一条或进行播放自检。";
    };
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
  modal.addEventListener("close", () => {
    clearMedia();
    music?.pause();
    if (music) {
      music.onerror = null;
      music.removeAttribute("src");
      music.load();
    }
  }, { once: true });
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
    '<section class="panel agenda" aria-label="自动计划预览"></section>' +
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
  agenda.mount($(".agenda"));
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
    size(catalog.used) +
    " / " +
    size(catalog.quota) +
    "<br>磁盘剩余 " +
    size(catalog.free) +
    "</p>" +
    '<button class="primary">保存设置</button></form><div class="actions">' +
    btn("创建备份", "backup") +
    btn("校验备份", "verifyArchive") +
    btn("恢复备份", "restore", "", "danger") +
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
async function remove(resource, id, revision = "", message = "确认删除？") {
  if (!confirm(message)) return;
  await api(resource + "/" + id + (revision ? "?revision=" + revision : ""), null, "DELETE");
  await reload();
  toast("已删除");
}
const actions = {
  shuffle: setShuffle,
  exhibit: (id) => control("exhibit", undefined, undefined, {target: hallAdmin.routes[id]}),
  guide: hallAdmin.guide,
  nav: async (id) => {
    if (lotteryPanel && !lotteryPanel.leave()) return;
    if (main.querySelector(".he-board[data-dirty]") &&
        !confirm("互动设置尚未保存。确认放弃本次设置并离开？")) return;
    const serial = ++navigation;
    const next = await loadCatalog(id);
    if (!status || serial !== navigation) return;
    catalog = next;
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
  batchDeleteMedia,
  preview,
  metadata,
  editScene: id => openScene(id, "edit"),
  previewScene: id => openScene(id, "preview"),
  editPlan,
  account,
  copy: id => openScene(id, "copy"),
  deleteMedia: (id) => remove("media", id),
  deleteScene: (id) => {
    const scene = find(catalog.scenes, id);
    return remove("scenes", id, scene.revision,
      `确认删除场景「${scene.name}」及其播放清单？素材库、背景音乐和展厅资料会保留。`);
  },
  deletePlan: (id) => remove("schedules", id, find(catalog.plans, id).revision),
  togglePlan: async (id) => {
    const plan = find(catalog.plans, id);
    await api("schedules", { id, revision: plan.revision, enabled: +!plan.enabled });
    await reload();
  },
  backup: async () => {
    const button = $('[data-action="backup"]');
    const actions = button.closest(".actions").querySelectorAll("button");
    actions.forEach(el => el.disabled = true);
    button.textContent = "正在备份…";
    try {
      const result = await api("backup", {});
      toast("备份完成 · " + result.name);
    } finally {
      actions.forEach(el => el.disabled = false);
      button.textContent = "创建备份";
    }
  },
  verifyArchive: async () => {
    const serial = navigation;
    const list = await api("backups");
    if (serial !== navigation || modal.open) return;
    if (!list.length) return toast("暂无可用备份");
    dialog("校验备份", select("name", "备份文件", list.map(name => [name, name])) +
      "<p>逐项核对数据库、文件清单、大小和 SHA-256。只读检查，不恢复数据。</p>" +
      '<button type="button" class="primary" id="verifyArchive">开始校验</button>' +
      '<p role="status" id="archiveResult"></p><div id="archiveMissing"></div>');
    devicePanel.verify();
  },
  restore: async () => {
    const serial = navigation;
    const list = await api("backups");
    if (serial !== navigation || modal.open) return;
    if (!list.length) return toast("暂无可用备份");
    dialog(
      "恢复备份",
      select(
        "name",
        "备份文件",
        list.map((s) => [s, s]),
      ) + "<p>恢复会替换当前数据，期间可能暂停响应播控指令。请在非接待时段操作。恢复前自动备份，完成后需重新登录并配对。</p>",
      async (data) => {
        if (!confirm("确认将当前数据替换为备份 " + data.name + " 并重新配对？")) throw Error("已取消");
        await api("restore", { ...data, confirm: true });
        location.reload();
      },
    );
    modal.querySelector("form > button.primary").textContent = "恢复所选备份";
  },
};
document.addEventListener(
  "click",
  handle(async (e) => {
    const el = e.target.closest("[data-action]");
    if (!el) return;
    const { action, id } = el.dataset;
    if (action === "preview" && el.closest(".queue")) return liveConsole.previewQueue(el);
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
