// This dialog is a sibling of the scene form. Preview and selection must never
// replace the form, submit it, or issue commands to the paired screen.
const sceneMedia = (() => {
  function thumbnail(m, gallery = false) {
    // The existing hall cover avoids black opening frames and respects video rotation.
    const url = "/thumb/" + m.id + (gallery && m.kind === "video" ? "?cover=1" : "");
    return `<img draggable="false" loading="lazy" decoding="async" src="${url}" alt="">` +
      (m.kind === "video" ? `<span class="sm-duration">${icon("play")}${time(m.duration)}</span>` : "");
  }

  function missingThumbnail(event) {
    const image = event.target;
    if (!image.matches(".scene-thumb > img")) return;
    image.outerHTML = '<span class="sm-missing" title="封面不可用，点按仍可预览">' + icon("image-off") + "</span>";
  }

  function open({ library, groups, items, searchText, folder, title, preview, add }) {
    const browsing = preview === null;
    const capacity = 500 - items.length;
    const existing = new Map();
    items.forEach((item, i) => {
      if (!existing.has(item.id)) existing.set(item.id, i + 1);
    });
    const chosen = new Set();
    const panel = document.createElement("dialog");
    panel.className = "scene-media";
    panel.setAttribute("aria-labelledby", "sm-title");
    panel.innerHTML = `
      <div class="sm-head">
        <button class="flat sm-back" type="button">${icon("arrow-left")}返回素材库</button>
        <h2 id="sm-title">${icon(browsing ? "images" : "layers")}${browsing ? "选择素材" : "清单预览"}</h2>
        <span class="ell">${esc(title.trim() || "新建场景")}</span>
        <button class="flat sm-close" type="button" aria-label="${browsing ? "关闭素材库" : "关闭预览"}">${icon("x")}</button>
      </div>
      <div class="sm-body">
        <section class="sm-library" aria-label="素材库">
          <div class="sm-filters">
            <label class="sm-search">${icon("search")}
              <input type="search" id="choiceFilter" placeholder="搜索名称、文件夹或标签" aria-label="搜索素材">
            </label>
            <select id="sm-folder" aria-label="筛选素材文件夹">
              ${options([["", "全部文件夹"], ...groups.map((g, i) => [String(i), g.name])], folder)}
            </select>
          </div>
          <div class="sm-toolbar">
            <div class="sm-kinds" role="group" aria-label="素材类型">
              <button type="button" data-kind="" aria-pressed="true">全部</button>
              <button type="button" data-kind="image" aria-pressed="false">图片</button>
              <button type="button" data-kind="video" aria-pressed="false">视频</button>
            </div>
            <small id="sm-results" role="status"></small>
            <label class="check"><input type="checkbox" id="sm-unused">只看未添加</label>
          </div>
          <div class="sm-grid" aria-label="可选素材"></div>
        </section>
        <section class="sm-view" aria-label="素材预览">
          <div class="sm-nav">
            <strong>画面预览</strong>
            <button type="button" class="flat sm-prev" aria-label="上一份">${icon("chevron-left")}</button>
            <span class="sm-index"></span>
            <button type="button" class="flat sm-next" aria-label="下一份">${icon("chevron-right")}</button>
            <button type="button" class="flat sm-zoom">${icon("expand")}放大</button>
          </div>
          <div class="sm-stage"></div>
          <div class="sm-info">
            <div><h3></h3><small></small></div>
            <button type="button" class="sm-select"></button>
          </div>
          <small class="sm-note">${icon("monitor")}仅在此窗口预览，不影响大屏播放</small>
        </section>
      </div>
      <div class="sm-foot">
        <div class="sm-summary"><strong role="status"></strong><small>按勾选顺序添加</small></div>
        <div class="sm-strip" aria-label="已选素材，点击可移除"></div>
        <button class="flat sm-clear" type="button">清空</button>
        <button class="sm-cancel" type="button">取消</button>
        <button class="primary sm-add" type="button">加入清单</button>
      </div>`;
    const get = selector => panel.querySelector(selector);
    const grid = get(".sm-grid"), stage = get(".sm-stage"), view = get(".sm-view");
    const query = get("#choiceFilter"), category = get("#sm-folder"), unused = get("#sm-unused");
    const strip = get(".sm-strip"), select = get(".sm-select"), apply = get(".sm-add");
    const narrow = matchMedia("(max-width: 879px)");
    let kind = "", results = [], index = -1, enlarged = !browsing;

    function release() {
      const media = stage.querySelector("img,video");
      if (media) {
        media.onerror = media.onload = media.onloadedmetadata = null;
        media.pause?.();
        media.removeAttribute("src");
        media.load?.();
      }
      stage.classList.remove("sm-tall");
      stage.replaceChildren();
    }

    function loadMedia(play) {
      release();
      const m = results[index];
      if (!m || (!enlarged && narrow.matches)) return;
      const movie = m.kind === "video";
      const media = document.createElement(movie ? "video" : "img");
      const cover = "/thumb/" + m.id + "?cover=1";
      const original = "/media/" + m.id;
      media.onerror = () => {
        if (!movie && media.getAttribute("src") === cover) {
          media.src = original;
          return;
        }
        release();
        stage.innerHTML = '<div class="sm-error">暂时无法预览这份素材<button type="button">重试</button></div>';
        stage.querySelector("button").onclick = () => loadMedia(true);
      };
      if (movie) {
        media.onloadedmetadata = () => stage.classList.toggle("sm-tall", media.videoHeight > media.videoWidth);
        media.controls = media.playsInline = media.muted = true;
        media.preload = "none";
        media.poster = cover;
        media.src = original;
      } else {
        media.onload = () => stage.classList.toggle("sm-tall", media.naturalHeight > media.naturalWidth);
        media.alt = m.name;
        media.src = enlarged ? original : cover;
        if (browsing && !enlarged) media.onclick = () => expand(true);
      }
      stage.append(media);
      if (movie && play) media.play().catch(() => {}); // Native controls remain available.
    }

    function updateSelect() {
      const m = results[index];
      if (!m || !browsing) return;
      const checked = chosen.has(m.id);
      select.disabled = !checked && chosen.size >= capacity;
      select.setAttribute("aria-pressed", String(checked));
      select.innerHTML = checked ? icon("check") + "已选中" : select.disabled ? "清单已满" :
        icon("plus") + (existing.has(m.id) ? "再选一次" : "选中素材");
    }

    function show(next, play = false) {
      index = next;
      const m = results[index];
      view.hidden = !m;
      grid.querySelector('[aria-current="true"]')?.removeAttribute("aria-current");
      if (browsing && index >= grid.childElementCount) moreCards();
      grid.children[index]?.querySelector(".scene-thumb")?.setAttribute("aria-current", "true");
      if (m) {
        get(".sm-index").textContent = `${index + 1} / ${results.length}`;
        get(".sm-prev").disabled = !index;
        get(".sm-next").disabled = index + 1 === results.length;
        get(".sm-info h3").textContent = m.name;
        const info = [m.category || "未分类", m.kind === "video" ? "视频 · " + time(m.duration) :
          browsing ? "图片" : "图片 · " + items[index].seconds + " 秒"];
        if (browsing && existing.has(m.id)) info.push("已在清单第 " + existing.get(m.id) + " 条");
        get(".sm-info small").textContent = info.join("　·　");
        updateSelect();
      }
      loadMedia(play);
    }

    function setExpanded(value) {
      enlarged = value;
      panel.classList.toggle("sm-expanded", value);
      get(".sm-close").setAttribute("aria-label", value ? "关闭预览" : "关闭素材库");
    }

    function expand(value) {
      setExpanded(value);
      const video = stage.querySelector("video");
      if (!video || (!value && narrow.matches)) loadMedia(false);
      else if (!value) video.pause();
      if (value) get(".sm-back").focus();
      else {
        const button = grid.children[index]?.querySelector(".scene-thumb");
        button?.focus({ preventScroll: true });
        button?.scrollIntoView({ block: "nearest" });
      }
    }

    function step(offset) {
      const next = index + offset;
      if (next < 0 || next >= results.length) return;
      show(next, true);
      if (!enlarged) grid.children[index]?.scrollIntoView({ block: "nearest" });
    }

    function markCards() {
      const order = new Map([...chosen].map((id, i) => [id, i + 1]));
      for (const input of grid.querySelectorAll("input")) {
        const n = order.get(+input.value);
        input.checked = !!n;
        input.disabled = !n && chosen.size >= capacity;
        const card = input.closest(".sm-card");
        card.classList.toggle("sm-picked", !!n);
        const number = card.querySelector(".sm-number");
        if (number.textContent !== String(n || "")) number.textContent = n || "";
      }
    }

    function selection() {
      markCards();
      get(".sm-summary strong").textContent = `已选 ${chosen.size} 份`;
      get(".sm-summary small").textContent = chosen.size === capacity ? "已达 500 条上限" : "按勾选顺序添加";
      get(".sm-clear").hidden = !chosen.size;
      apply.disabled = !chosen.size;
      apply.textContent = chosen.size ? `加入清单 (${chosen.size})` : "加入清单";
      updateSelect();
    }

    function toggle(id) {
      if (chosen.delete(id)) strip.querySelector(`[data-remove="${id}"]`).remove();
      else if (chosen.size < capacity) {
        chosen.add(id);
        const m = library.get(id);
        strip.insertAdjacentHTML("beforeend", `<button type="button" class="scene-thumb"
          data-remove="${id}" title="移除 ${esc(m.name)}" aria-label="移除已选的${esc(m.name)}">
          ${thumbnail(m)}${icon("x")}</button>`);
        strip.scrollLeft = strip.scrollWidth;
      }
      selection();
    }

    // Avoid creating the entire catalog for every keypress. The preview arrows
    // can also advance across a batch boundary, including in the enlarged view.
    function moreCards() {
      const offset = grid.childElementCount;
      if (offset >= results.length) return;
      grid.insertAdjacentHTML("beforeend", results.slice(offset, offset + 40).map((m, i) => `
        <div class="sm-card">
          <button type="button" data-pos="${offset + i}" class="scene-thumb"
            title="${m.kind === "video" ? "试播视频" : "预览图片"}" aria-label="预览${esc(m.name)}">
            ${thumbnail(m, true)}${existing.has(m.id) ? '<span class="sm-used">已添加</span>' : ""}
            <span class="sm-number"></span>
          </button>
          <label title="${esc(m.name)}"><input type="checkbox" value="${m.id}" aria-label="选择${esc(m.name)}">
            <span class="ell">${esc(m.name)}</span></label>
        </div>`).join(""));
      markCards();
    }
    grid.onscroll = () => {
      if (grid.scrollHeight - grid.scrollTop - grid.clientHeight < 420) moreCards();
    };
    function filter() {
      const source = groups[category.value]?.items || [...library.values()];
      results = source.filter(m => m.enabled && (!kind || m.kind === kind) &&
        !(unused.checked && existing.has(m.id)) && window.Guangda.matches(searchText.get(m.id), query.value));
      get("#sm-results").textContent = `共 ${results.length} 份`;
      grid.replaceChildren();
      if (results.length) moreCards();
      else grid.innerHTML = `<div class="sm-empty">${icon("search")}没有匹配的素材
          <button type="button" class="flat">清除筛选</button></div>`;
      grid.scrollTop = 0;
      show(results.length ? 0 : -1);
    }

    function chooseKind(value) {
      kind = value;
      for (const button of panel.querySelectorAll("[data-kind]"))
        button.setAttribute("aria-pressed", String(button.dataset.kind === kind));
      filter();
    }
    get(".sm-kinds").onclick = e => {
      const button = e.target.closest("button");
      if (button) chooseKind(button.dataset.kind);
    };
    query.oninput = category.onchange = unused.onchange = filter;
    grid.onchange = e => toggle(+e.target.value);
    grid.onclick = e => {
      const button = e.target.closest("button");
      if (!button) return;
      if (button.dataset.pos === undefined) {
        query.value = category.value = "";
        unused.checked = false;
        return chooseKind("");
      }
      const next = +button.dataset.pos;
      if (narrow.matches) {
        setExpanded(true);
        get(".sm-back").focus();
      }
      show(next, true);
    };
    strip.onclick = e => {
      const button = e.target.closest("button");
      if (button) toggle(+button.dataset.remove);
    };
    get(".sm-prev").onclick = () => step(-1);
    get(".sm-next").onclick = () => step(1);
    get(".sm-zoom").onclick = () => expand(true);
    get(".sm-back").onclick = () => expand(false);
    select.onclick = () => toggle(results[index].id);
    get(".sm-clear").onclick = () => { chosen.clear(); strip.replaceChildren(); selection(); };
    apply.onclick = () => {
      if (!chosen.size || chosen.size > capacity || !panel.open) return;
      panel.close();
      add([...chosen]);
    };
    get(".sm-cancel").onclick = () => panel.close();
    get(".sm-close").onclick = () => browsing && enlarged ? expand(false) : panel.close();
    panel.oncancel = e => {
      if (browsing && enlarged) {
        e.preventDefault();
        expand(false);
      }
    };
    panel.onkeydown = e => {
      if (e.isComposing || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "Escape" && e.target === query && query.value) {
        e.preventDefault();
        query.value = "";
        return filter();
      }
      if (e.target.matches("input,select,video")) return;
      if ((!enlarged && narrow.matches) || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      step(e.key === "ArrowLeft" ? -1 : 1);
    };
    const resize = () => { if (!enlarged) loadMedia(false); };
    const close = () => panel.close();
    const pause = () => { if (document.hidden) stage.querySelector("video")?.pause(); };
    document.addEventListener("visibilitychange", pause);
    panel.addEventListener("error", missingThumbnail, true);
    narrow.addEventListener("change", resize);
    modal.addEventListener("close", close);
    panel.onclose = () => {
      release();
      document.removeEventListener("visibilitychange", pause);
      narrow.removeEventListener("change", resize);
      modal.removeEventListener("close", close);
      panel.remove();
    };
    modal.append(panel);
    if (browsing) {
      selection();
      filter();
    } else {
      panel.classList.add("sm-expanded", "sm-readonly");
      results = items.map(item => library.get(item.id));
    }
    panel.showModal();
    if (!browsing) show(preview, true);
  }

  return { open, thumbnail, missingThumbnail };
})();
