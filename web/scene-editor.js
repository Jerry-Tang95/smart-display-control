// The editor owns a private list. Only saving the complete form persists a scene.
function editScene(id, copy = false, selection = [], sourceCatalog = catalog) {
  const library = new Map(sourceCatalog.media.map(m => [m.id, m]));
  const order = new Intl.Collator("zh-CN", { numeric: true });
  const byName = (a, b) => order.compare(a.name, b.name) || a.id - b.id;
  const picked = [...new Set(selection)].map(key => library.get(key)).filter(m => m?.enabled).sort(byName);
  if (picked.length > 500) return toast("场景最多 500 条，请减少选择");
  const folder = picked[0]?.category;
  const s = sourceCatalog.scene || {
    name: folder && picked.every(m => m.category === folder) ? folder : "",
    enabled: 1,
    loop: 1,
    muted: 1,
    fade: 1,
    volume: 80,
    fit: "contain",
    items: picked.map(m => ({ id: m.id, seconds: 10 })),
  };
  let items = window.Guangda.copy(s.items);
  const groups = [...folders(sourceCatalog.media)].map(([name, members]) => ({
    name: name || "未分类",
    items: members.filter(m => m.enabled).sort(byName),
  })).filter(group => group.items.length);
  const G = window.Guangda;
  const searchText = new Map(sourceCatalog.media.map(m =>
    [m.id, G.searchable([m.name, m.category, m.tags].join(" "))]));
  dialog(
    id && !copy ? "编辑场景" : "新建场景",
    '<div class="scene-layout">' +
      field("name", "场景名称", copy ? s.name + " 副本" : s.name) +
      '<section class="scene-options"><div class="fields">' +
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
      select("music_id", "背景音乐", trackOptions("无默认配乐", sourceCatalog.music), s.music_id || 0) +
      field("music_volume", "音乐音量 (%)", s.music_volume ?? 30, "number", 'min="0" max="100"') +
      check("music_enabled", "开启背景音乐", s.music_enabled) +
      check("music_loop", "音乐循环", s.music_loop ?? 1) +
      '</div><small>可为单条素材选曲。连续使用同一首音乐时，切换画面会接着播。</small></div>' +
      '<div id="batchTools"><label>图片统一为 <input type="number" id="bulkSeconds" min="1" max="86400" value="10"> 秒</label>' +
      btn("应用到全部图片", "applySeconds") + '</div>' +
      '<details id="reorderList"><summary>按序号移动</summary><div class="row">' +
      '<label>将第<input type="number" min="1" id="moveFrom" required value="1">条</label>' +
      '<label>移到第<input type="number" min="1" id="moveTo" required value="2">条</label>' +
      btn("移动", "applyMove") + '</div></details>' +
      '<small>保存后不会中断正在播放的清单。重新切换到此场景时应用修改。</small>' +
      '</section><section class="scene-list">' +
      '<div class="scene-heading"><div><h2>播放清单</h2><small id="sceneTotal" role="status"></small></div>' +
      btn(icon("images") + "从素材库添加", "append", "", "primary") + '</div>' +
      '<div class="folder-picker"><div class="row"><select id="folderChoice" aria-label="素材文件夹" class="gap">' +
      options([["", "选择素材文件夹"], ...groups.map((group,i) => [String(i), group.name + " · " + group.items.length + " 份"])], "") +
      "</select>" + btn("添加整个文件夹", "appendFolder") +
      '</div><small id="folderHint"></small></div>' +
      '<div class="scene-tools"><small id="batchNote"></small>' +
      btn(icon("undo-2") + "撤销列表操作", "undoList", "", "flat") + '</div>' +
      '<div id="listLocator" hidden>' +
      '<input type="search" id="listFind" aria-label="定位清单条目" placeholder="定位序号或素材名">' +
      '<small role="status" aria-live="polite"></small>' +
      '<button type="button" aria-label="上一个匹配项">' + icon("chevron-up") + '</button>' +
      '<button type="button" aria-label="下一个匹配项">' + icon("chevron-down") + '</button></div>' +
      '<div id="items"></div></section></div>',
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
  const form = modal.querySelector("form");
  const rows = $("#items");
  const batch = $("#bulkSeconds");
  const undo = $('[data-action="undoList"]');
  const history = [];
  const finder = $("#listFind"), locator = $("#listLocator");
  const [previous, next] = locator.querySelectorAll("button");
  let matches = [], matchIndex = 0;
  function locate(step = 0) {
    rows.querySelector(".located")?.classList.remove("located");
    const term = G.searchable(finder.value);
    if (!step) {
      matches = [];
      if (/^\d+$/.test(term) && +term >= 1 && +term <= items.length) matches.push(+term - 1);
      else if (term) items.forEach((item, i) => {
        if (G.matches(searchText.get(item.id), term)) matches.push(i);
      });
      matchIndex = 0;
    } else if (matches.length) matchIndex = (matchIndex + step + matches.length) % matches.length;
    previous.disabled = next.disabled = matches.length < 2;
    locator.querySelector("small").textContent = !term ? "" :
      matches.length ? `${matchIndex + 1} / ${matches.length}` : "未找到";
    const row = rows.children[matches[matchIndex]];
    if (!row) return;
    row.classList.add("located");
    // Only move the list. Scrolling the dialog would hide the keyboard or search field.
    const box = row.getBoundingClientRect(), bounds = rows.getBoundingClientRect();
    rows.scrollTop += box.top - bounds.top - (bounds.height - box.height) / 2;
  }
  finder.oninput = () => locate();
  finder.onkeydown = e => {
    if (e.isComposing) return;
    if (e.key === "Escape" && finder.value) {
      e.preventDefault();
      finder.value = "";
      return locate();
    }
    if (e.key !== "Enter") return;
    e.preventDefault();
    locate(e.shiftKey ? -1 : 1);
  };
  previous.onclick = () => locate(-1);
  next.onclick = () => locate(1);
  const defaults = trackOptions("跟随场景配乐", sourceCatalog.music);
  const trackNames = new Map(defaults);
  const choiceCache = new Map();
  const isImage = item => library.get(item.id).kind === "image";
  const duration = item => isImage(item) ? item.seconds : library.get(item.id).duration;
  function trackChoices(id) {
    if (!choiceCache.has(id)) choiceCache.set(id, options(defaults, id));
    return choiceCache.get(id);
  }
  function remember() {
    history.push(items.map(item => ({ ...item })));
    if (history.length > 20) history.shift();
    undo.disabled = false;
  }
  function total() {
    const seconds = items.reduce((sum, item) => sum + duration(item), 0);
    const invalid = items.some(item => isImage(item) &&
      (!Number.isInteger(item.seconds) || item.seconds < 1 || item.seconds > 86400));
    const length = seconds >= 3600 ? Math.floor(seconds / 3600) + " 小时 " + time(seconds % 3600) : time(seconds);
    $("#sceneTotal").textContent = items.length + " / 500 条 · " +
      (invalid ? "请检查秒数" : "每轮约 " + length);
    form.querySelector(":scope > button.primary").disabled = !items.length || invalid;
  }
  function folderStatus() {
    const selected = new Set(items.map(item => item.id));
    const group = groups[$("#folderChoice").value];
    const count = group?.items.filter(m => !selected.has(m.id)).length || 0;
    $('[data-action="appendFolder"]').disabled = !count || items.length + count > 500;
    $('[data-action="append"]').disabled = !groups.length || items.length >= 500;
    $("#folderHint").textContent = group
      ? items.length + count > 500 ? "场景最多 500 份素材，请分组添加" :
        count ? "可添加 " + count + " 份，已在列表中的素材会跳过" : "该文件夹的素材已全部添加"
      : "整组添加按文件名排序，自动跳过已添加的素材。";
  }
  function row(item, i) {
    const m = library.get(item.id);
    const track = item.music_id || 0;
    // Avoid constructing thousands of identical options before a track is edited.
    const lazy = items.length * defaults.length > 6000;
    const music = sourceCatalog.music.length ? `<select class="item-music" aria-label="单条素材配乐"
      ${lazy ? "data-lazy" : ""}>${lazy ? options([[track, trackNames.get(track)]], track) : trackChoices(track)}</select>` : "";
    return `<div class="listrow" draggable="true" data-index="${i}">
      <span class="position">${i + 1}</span>
      <button type="button" class="scene-thumb" data-action="previewItem" data-id="${i}"
        aria-label="预览第 ${i + 1} 条 ${esc(m.name)}" title="预览第 ${i + 1} 条">
        ${sceneMedia.thumbnail(m)}</button>
      <div class="scene-caption"><div class="gap ell" title="${esc(m.name)}">${esc(m.name)}</div>${music}</div>
      ${isImage(item) ? `<label class="input-seconds"><input aria-label="展示秒数" type="number" min="1" max="86400"
        required value="${item.seconds}"> 秒</label>` : `<span class="scene-time">${time(m.duration)}</span>`}
      <span class="scene-arrows">${btn(icon("arrow-up"), "up", i, "flat")}${btn(icon("arrow-down"), "down", i, "flat")}${btn(icon("trash-2"), "remove", i, "flat")}</span>
      </div>`;
  }
  function draw(focusIndex) {
    const count = items.filter(isImage).length;
    batch.disabled = $("#batchTools").hidden = !count;
    undo.disabled = !history.length;
    $("#reorderList").hidden = items.length < 2;
    $("#moveFrom").max = $("#moveTo").max = items.length;
    $("#batchNote").textContent = items.length === 500 ? "已达到 500 条上限。" :
      items.length ? `${count} 张图片 · ${items.length - count} 段视频 · 点封面预览` :
      groups.length ? "从素材库选择图片或视频，或添加整个文件夹。" : "请先在素材管理中上传或启用素材。";
    total();
    folderStatus();
    rows.innerHTML = items.map(row).join("");
    locator.hidden = items.length <= 8;
    if (locator.hidden) finder.value = "";
    locate();
    if (items.length) {
      rows.querySelector('[data-action="up"]').disabled = true;
      rows.lastElementChild.querySelector('[data-action="down"]').disabled = true;
    }
    rows.children[focusIndex]?.scrollIntoView({ block: "nearest" });
  }
  function move(from, to) {
    if (!Number.isInteger(from) || from < 0 || from >= items.length || to < 0 || to >= items.length || from === to) return;
    remember();
    items.splice(to, 0, items.splice(from, 1)[0]);
    draw(to);
  }
  function append(ids) {
    if (!ids.length || items.length + ids.length > 500) return;
    const first = items.length;
    remember();
    items.push(...ids.map(id => ({ id, seconds: 10 })));
    finder.value = "";
    draw();
    // Show the whole new batch if it fits, otherwise start at its first entry.
    const row = rows.children[first];
    rows.scrollTop += row.getBoundingClientRect().top - rows.getBoundingClientRect().top;
    rows.scrollIntoView({ block: "nearest" });
    row.querySelector(".scene-thumb").focus({ preventScroll: true });
    for (let i = first; i < items.length; i++) rows.children[i].classList.add("appended");
  }
  let source;
  rows.ondragstart = e => {
    source = +e.target.closest(".listrow").dataset.index;
    e.dataTransfer.setData("text/plain", String(source));
  };
  rows.ondragover = e => e.preventDefault();
  rows.ondragend = () => { source = undefined; };
  rows.ondrop = e => {
    e.preventDefault();
    const target = e.target.closest(".listrow");
    if (target) move(source, +target.dataset.index);
    source = undefined;
  };
  function expandTrack(e) {
    if (!e.target.matches(".item-music[data-lazy]")) return;
    e.target.innerHTML = trackChoices(+e.target.value);
    delete e.target.dataset.lazy;
  }
  rows.onpointerdown = expandTrack;
  rows.addEventListener("error", sceneMedia.missingThumbnail, true);
  rows.addEventListener("focusin", expandTrack);
  rows.oninput = e => {
    if (!e.target.matches("input")) return;
    if (!e.target.dataset.editing) remember();
    e.target.dataset.editing = "1";
    items[+e.target.closest(".listrow").dataset.index].seconds = +e.target.value;
    total();
  };
  rows.addEventListener("focusout", e => { delete e.target.dataset.editing; });
  rows.onchange = e => {
    if (!e.target.matches(".item-music")) return;
    remember();
    items[+e.target.closest(".listrow").dataset.index].music_id = +e.target.value;
    if (+e.target.value) form.elements.music_enabled.checked = true;
  };
  // This helper does not participate in form validation until the user applies it.
  batch.required = true;
  for (const input of [batch, $("#moveFrom"), $("#moveTo"), finder])
    input.setAttribute("form", "listToolsOnly");
  batch.onkeydown = e => {
    if (e.key === "Enter") {
      e.preventDefault();
      $('[data-action="applySeconds"]').click();
    }
  };
  form.onclick = (e) => {
    const button = e.target.closest("button[data-action]");
    if (!button) return;
    const index = +button.dataset.id;
    switch (button.dataset.action) {
      case "appendFolder": {
        const group = groups[$("#folderChoice").value];
        const existing = new Set(items.map(item => item.id));
        const added = group.items.filter(m => !existing.has(m.id));
        if (!form.elements.name.value.trim()) form.elements.name.value = group.name;
        return append(added.map(m => m.id));
      }
      case "previewItem":
      case "append":
        return sceneMedia.open({
          library, groups, items, searchText, folder: $("#folderChoice").value,
          title: form.elements.name.value, preview: button.dataset.action === "previewItem" ? index : null,
          add: append,
        });
      case "up": return move(index, index - 1);
      case "down": return move(index, index + 1);
      case "applyMove":
        if (!$("#moveFrom").reportValidity() || !$("#moveTo").reportValidity()) return;
        return move(+$("#moveFrom").value - 1, +$("#moveTo").value - 1);
      case "remove":
        remember();
        items.splice(index, 1);
        break;
      case "applySeconds":
        if (!batch.reportValidity()) return;
        if (!items.some(item => isImage(item) && item.seconds !== +batch.value)) return;
        remember();
        for (const item of items) if (isImage(item)) item.seconds = +batch.value;
        break;
      case "undoList":
        if (!history.length) return;
        items = history.pop();
        if (!+form.elements.music_id.value && !items.some(item => item.music_id))
          form.elements.music_enabled.checked = false;
        break;
      default: return;
    }
    draw();
  };
  $("#folderChoice").onchange = folderStatus;
  form.elements.music_id.onchange = e => {
    if (+e.target.value) form.elements.music_enabled.checked = true;
  };
  draw();
  // Compare only fields that would be saved, excluding search and batch helpers.
  const snapshot = () => JSON.stringify([
    [...new FormData(form)], items.map(item => [item.id, item.seconds, item.music_id || 0]),
  ]);
  const original = snapshot();
  function protect(event) {
    if (!modal.open || !form.isConnected || form.inert || snapshot() === original) return;
    if (event.type === "beforeunload") {
      event.preventDefault();
      event.returnValue = true;
    } else if (!confirm("场景有未保存的修改。确认放弃并关闭？")) {
      event.preventDefault();
      event.stopPropagation();
    }
  }
  modal.querySelector('[data-action="close"]').addEventListener("click", protect);
  modal.addEventListener("cancel", protect);
  window.addEventListener("beforeunload", protect);
  modal.addEventListener("close", () => {
    modal.removeEventListener("cancel", protect);
    window.removeEventListener("beforeunload", protect);
  }, { once: true });
}
