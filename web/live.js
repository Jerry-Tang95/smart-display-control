// Keep input, focus and scroll nodes in place across automatic item changes.
// Each subtree depends only on the part of the published state it displays.
const liveConsole = (() => {
  "use strict";
  let lastCatalog, actionKey, guideKey, trackKey, queueScene, queueOrder, liveItem;
  function mount() {
    lastCatalog = actionKey = guideKey = trackKey = queueScene = queueOrder = liveItem = null;
    main.innerHTML = bar('<div id="playActions"></div>') + `
      <div id="liveGuide"></div>
      <div class="grid">
        <section class="monitor panel">
          <div class="line"><h2>${icon("monitor")}<span id="screenName"></span></h2><div class="row" id="mode"></div></div>
          <div class="preview">
            <div id="monitorImage"></div>
            <div class="overlay">
              <div class="line"><div><h2 id="nowTitle"></h2><span class="muted" id="nowItem"></span></div>
                <span id="times"></span></div>
              <div class="progress"><div id="progress"></div></div>
            </div>
          </div>
          <div class="controls">
            ${btn(icon("skip-back"), "prev")}
            ${btn(icon("pause"), "pause", "", "primary")}
            ${btn(icon("skip-forward"), "next")}
            ${btn(icon("rotate-ccw"), "replay")}
            <span class="gap"></span>
            ${btn(icon("volume-x"), "mute")}
            <input aria-label="音量" id="volume" type="range" min="0" max="100"><span class="muted" id="volumeLevel"></span>
          </div>
          <div class="next-line"><span id="playPosition"></span><span class="ell" id="following"></span></div>
        </section>
        <section class="panel quick">
          <div class="line"><h2 id="quickTitle"></h2>
            <select aria-label="接管时长" id="minutes">${options(durationOptions, 15)}</select></div>
          <small class="he-warning" id="quickNote"></small>
          <input type="search" id="sceneSearch" aria-label="搜索场景" placeholder="按名称找场景" hidden>
          <div class="cards"></div>
          <small id="noScene" hidden>没有匹配的场景，请换个名称试试。</small>
        </section>
      </div>
      <div id="musicPanel"></div>
      <section class="panel queue">
        <div class="line"><h2>播放队列</h2><span class="muted" id="queueInfo"></span></div>
        <small class="shuffle-info" hidden></small>
        <div class="queue-find" hidden>
          <input type="search" id="queueSearch" aria-label="查找队列素材" placeholder="按名称或序号查找">
          <button type="button" id="locate">${icon("locate-fixed")}定位当前</button>
        </div>
        <div class="items"></div>
        <small id="noItem" hidden>没有匹配的条目，请调整关键词。</small>
      </section>`;
    $("#volume").oninput = (event) => text("#volumeLevel", event.target.value + "%");
    $("#volume").onchange = handle((event) => control("volume", 0, +event.target.value));
    $("#sceneSearch").oninput = () => filter("#sceneSearch", ".cards", "#noScene");
    $("#queueSearch").oninput = () => filter("#queueSearch", ".queue .items", "#noItem");
    $("#locate").onclick = () => {
      $("#queueSearch").value = "";
      $("#queueSearch").oninput();
      liveItem?.focus({ preventScroll: true });
      liveItem?.scrollIntoView({ block: "nearest" });
    };
  }
  function text(selector, value) {
    const el = $(selector);
    if (el.textContent !== value) el.textContent = value;
  }
  function filter(input, selector, empty) {
    const term = $(input).value.normalize("NFKC").toLowerCase().trim();
    let count = 0;
    for (const button of $(selector).children) {
      const name = button.querySelector(".ell").textContent.normalize("NFKC").toLowerCase();
      button.hidden = !!term && !name.includes(term) && button.dataset.number !== term;
      if (!button.hidden) count++;
    }
    $(empty).hidden = count > 0 || !term;
  }
  function covers(state) {
    if (lastCatalog !== catalog) {
      const available = catalog.scenes.filter((s) => s.enabled && s.id !== catalog.standby);
      $(".cards").innerHTML = available.map((s) => switchButton(
        thumb(s.cover_id ?? s.items?.[0]?.id) + `<div class="caption"><span class="ell" title="${esc(s.name)}">${esc(s.name)}</span>
          ${icon("play")}</div>`, s)).join("");
      $("#sceneSearch").hidden = available.length <= 6;
      if ($("#sceneSearch").hidden) $("#sceneSearch").value = "";
      $("#sceneSearch").oninput();
    }
    const key = [catalog.scene_epoch, state.hall?.standby, !!state.shuffle, shuffleUnavailable(state)].join("|");
    if (key !== actionKey) {
      actionKey = key;
      $("#playActions").innerHTML = playbackActions(state);
    }
    lastCatalog = catalog;
    text("#quickTitle", state.hall?.enabled ? "人工接管" : "快捷切换");
    let note = state.hall?.enabled ? "切换会结束顾客互动。陪同浏览请用互动导览。" : "";
    if (state.manual) {
      const end = state.manual.until;
      note = end ? "接管剩余 " + time(Math.max(0, Math.ceil(end - status.now))) + " · " +
        date(end).split(" ").pop() + " 恢复自动" : "接管中 · 直到手动恢复";
    }
    text("#quickNote", note);
    $("#quickNote").hidden = !note;
    $("#quickNote").classList.toggle("is-manual", !!state.manual);
  }
  function guide(state, screen, fallback) {
    const key = [state.hall?.revision, state.mode, state.hall?.standby, screen.online, screen.report.hall, fallback].join("|");
    if (guideKey === key) return;
    guideKey = key;
    $("#liveGuide").innerHTML = hallAdmin.controls(state, screen);
  }
  function monitor(state, screen, actual, fallback) {
    const r = screen.report;
    const section = screen.online && !fallback && hallAdmin.title(r.hall);
    const scene = actual && state.scene;
    const packet = screen.online && !fallback && !section && r.lottery && r.lottery.stage !== "entry"
      && lotteryStageName(r.lottery.stage);
    const title = fallback ? "正在显示保底画面" : section || (packet ? "红包抽奖 · " + packet :
      screen.online ? r.scene || "等待电视回报" : "电视离线");
    const mode = fallback ? "故障保底" : screen.online ? r.mode || "同步中" : "待连接";
    text("#screenName", screen.name);
    const marker = online() + tag(mode);
    if ($("#mode").dataset.last !== marker) {
      $("#mode").dataset.last = marker;
      $("#mode").innerHTML = marker;
    }
    const picture = packet ? '<img src="/assets/hall/lottery/river.webp" alt="抽奖背景示意">' :
      section ? '<img src="/assets/hall/art/cover.webp" alt="展厅封面">' :
      screen.online && !fallback && r.id ? thumb(r.id) : '<div class="monitor-off">' + icon("monitor-off") + '</div>';
    if ($("#monitorImage").dataset.last !== picture) {
      $("#monitorImage").dataset.last = picture;
      $("#monitorImage").innerHTML = picture;
    }
    text("#nowTitle", title);
    text("#nowItem", !screen.online ? "等待终端连接" : r.error ||
      (fallback ? "等待恢复播放" : packet ? "原轮播继续计时 · 不回传顾客画面" :
        section ? "AI 示意封面 · 不回传现场画面" : scene?.items?.[r.index]?.name) || "正在同步画面");
    const pos = screen.online && !fallback && !r.hall ? r.position || 0 : 0;
    text("#times", fallback ? "" : screen.online && r.hall ? "互动中" : time(pos) + " / " + time(screen.online ? r.duration || 0 : 0));
    $("#progress").style.width = (r.duration ? Math.min(100, pos / r.duration * 100) : 0) + "%";
    const play = $(".controls .primary");
    const action = r.ended ? "replay" : r.paused ? "resume" : "pause";
    if (play.dataset.action !== action) {
      play.dataset.action = action;
      play.setAttribute("aria-label", controlLabels[action]);
      play.title = controlLabels[action];
      play.innerHTML = icon(action === "pause" ? "pause" : "play");
    }
    $(".controls [data-action=mute] i").className = (actual ? r.muted : state.muted) ? "icon-volume-x" : "icon-volume-2";
    const volume = $("#volume");
    if (!volume.matches(":active") && volume.dataset.level !== String(state.volume)) {
      volume.dataset.level = volume.value = state.volume;
      text("#volumeLevel", state.volume + "%");
    }
    const previous = $(".cards .active");
    const next = scene && !fallback && scene.id > 0 ? $(`.cards [data-id="${scene.id}"]`) : null;
    if (next !== previous) {
      previous?.classList.remove("active");
      if (previous) previous.querySelector("i").className = "icon-play";
      next?.classList.add("active");
      if (next) next.querySelector("i").className = "icon-audio-lines";
    }
  }
  function soundtrack(state, report, actual, catalogChanged) {
    const key = JSON.stringify([state.cursor, state.music]);
    if (key !== trackKey || catalogChanged) {
      trackKey = key;
      $("#musicPanel").innerHTML = musicControls(state);
      $("#musicSelect").onchange = handle((e) => {
        const id = +e.target.value;
        const configured = state.scene.music_id || state.scene.items.some((entry) => entry.music_id);
        return control("music", id, undefined, { enabled: +(id > 0 || !!configured) });
      });
      $("#musicEnabled").onchange = handle(e => control("music", undefined, undefined, { enabled: +e.target.checked }));
      $("#musicLoop").onchange = handle(e => control("music", undefined, undefined, { loop: +e.target.checked }));
      $("#musicVolume").oninput = e => text("#musicLevel", e.target.value + "%");
      $("#musicVolume").onchange = handle(e => control("music", undefined, +e.target.value));
    }
    const track = find(catalog.music, report.music?.id);
    text(".soundtrack small", !actual ? "等待电视回报" : report.music?.error ||
      (report.music?.playing ? "正在播放 · " + (track?.name || "背景音乐") :
        state.music.enabled ? (state.paused ? "已暂停" : "当前无音乐播放") : "已关闭"));
  }
  function queue(state, screen, actual, fallback) {
    const r = screen.report;
    const scene = state.scene;
    const order = state.shuffle && ((r.cursor === state.cursor && r.order) || state.shuffle);
    const count = scene.items.length;
    const sameScene = queueScene?.id === scene.id;
    const sameItems = scene === queueScene || (sameScene && scene.loop === queueScene.loop &&
      count === queueScene.items.length && scene.items.every((entry, i) => {
        const old = queueScene.items[i];
        return old.id === entry.id && old.name === entry.name && itemTime(old) === itemTime(entry);
      }));
    const sameOrder = order === queueOrder || (order && queueOrder && order.length === queueOrder.length &&
      order.every((value, i) => value === queueOrder[i]));
    queueScene = scene;
    queueOrder = order;
    if (!sameItems || !sameOrder) {
      liveItem = null;
      $(".queue .items").innerHTML = Array.from(order || scene.items.keys(), (i, slot) => {
        const entry = scene.items[i];
        return `<button type="button" data-action="preview" data-id="${entry.id}" data-index="${i}" data-number="${slot + 1}" class="item">
          ${thumb(entry.id)}
          <span class="item-title"><strong class="ell">${esc(entry.name)}</strong>
          <small>${slot + 1} · ${itemTime(entry)}<span></span></small></span>${icon("expand")}
        </button>`;
      }).join("");
      $(".queue-find").hidden = count <= 8;
      if (!sameScene || count <= 8) $("#queueSearch").value = "";
      $("#queueSearch").oninput();
      $(".shuffle-info").hidden = !state.shuffle;
      text(".shuffle-info", state.shuffle ? "随机播放已开启 · " +
        (scene.loop ? "每轮重新打乱顺序" : "仅播放一轮") + "。切换场景、切换计划或恢复自动后按原顺序播放。" : "");
    }
    const ready = actual && !fallback && count > 0;
    const slot = ready ? (order ? order.indexOf(r.index) : r.index) : -1;
    const next = ready ? $(".queue .items").children[slot] : null;
    if (liveItem !== next) {
      if (liveItem) {
        liveItem.classList.remove("playing");
        liveItem.removeAttribute("aria-current");
        liveItem.querySelector("small span").textContent = "";
      }
      liveItem = next;
      if (liveItem) {
        liveItem.classList.add("playing");
        liveItem.setAttribute("aria-current", "true");
      }
    }
    if (liveItem) text(".queue .playing small span", " · " +
      (r.hall ? "后台轮播" : r.ended ? "已结束" : r.paused ? "已暂停" : "播放中"));
    $("#locate").disabled = !liveItem;
    text("#queueInfo", count + " 条素材 · " + (scene.loop ? "循环播放" : "单次播放"));
    text("#playPosition", ready ? `第 ${slot + 1} / ${count} 条` : fallback ? "故障保底" : "等待同步");
    const last = slot + 1 >= count;
    let following = "";
    if (ready && count > 1) {
      if (last && !scene.loop) following = r.ended ? "本轮已结束" : "最后一条，播完停留";
      else if (last && order) following = "下一轮将重新随机排序";
      else {
        const position = last ? 0 : slot + 1;
        following = "下一条 · " + scene.items[order ? order[position] : position].name;
      }
    }
    text("#following", following);
    $("#following").title = following;
  }
  function previewQueue(button) {
    const { state, screen } = status;
    const r = screen.report;
    const index = +button.dataset.index, slot = +button.dataset.number - 1;
    const item = state.scene.items[index];
    if (!item || item.id !== +button.dataset.id) return toast("队列已更新，请重新选择");
    preview(item.id, item);
    const footer = document.createElement("div");
    footer.className = "queue-footer";
    const hint = document.createElement("small");
    hint.textContent = `第 ${slot + 1} 条 · ${itemTime(item)} · 仅在本机预览`;
    footer.append(hint);
    if (state.scene.id > 0 && !state.hall?.standby && state.scene.items.length > 1) {
      const jump = document.createElement("button");
      jump.className = "primary";
      jump.type = "button";
      jump.innerHTML = icon("monitor-play") + "从这条播放";
      jump.disabled = !screen.online || r.version !== state.version || !!r.hall || !!r.fallback;
      if (jump.disabled) hint.textContent = r.hall ? "顾客互动中，请先返回轮播" : "大屏未同步，暂不可跳播";
      jump.onclick = async () => {
        if (jump.disabled) return;
        jump.disabled = true;
        try {
          await control("jump", item.id, undefined, { index, slot, version: state.version, cursor: state.cursor });
          if (jump.isConnected) modal.close();
        } catch (error) {
          hint.textContent = error.message;
          hint.setAttribute("role", "alert");
          hint.classList.add("danger");
        }
      };
      footer.append(jump);
    }
    modal.append(footer);
  }
  function update() {
    if (!main.querySelector(".monitor")) mount();
    const { screen, state } = status;
    const actual = screen.online && screen.report.version === state.version;
    const fallback = screen.online && screen.report.fallback && screen.report.cursor === state.cursor;
    const changed = lastCatalog !== catalog;
    covers(state);
    guide(state, screen, fallback);
    monitor(state, screen, actual, fallback);
    soundtrack(state, screen.report, actual, changed);
    queue(state, screen, actual, fallback);
  }
  return { update, previewQueue };
})();
