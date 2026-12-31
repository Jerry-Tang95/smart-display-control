(() => {
  "use strict";
  const G = window.Guangda;
  const { base, departments, sections } = G;
  const h = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    );
  const icon = (name) => `<i class="icon-${name}" aria-hidden="true"></i>`;
  const b = (action, text, css = "", attrs = "") =>
    `<button type="button" class="${css}" data-g="${action}" ${attrs}>${text}</button>`;
  const pill = (action, text, ic, css = "") => b(action, (ic ? icon(ic) : "") + text, "g-pill " + css);
  const circle = (action, ic, label, attrs = "") =>
    b(action, icon(ic), "g-round", `aria-label="${label}" ${attrs}`);
  const pad = (n) => String(n).padStart(2, "0");
  const src = (m, thumb = false) =>
    m.art ? base + "art/" + m.art + ".webp" : thumb ? "/thumb/" + m.id + "?cover=1" : "/media/" + m.id;
  function imageSource(m, thumb) {
    if (m.doctor) {
      const original = "/media/" + Number(m.id);
      // A four-card wall can exceed the small preview's pixels on a UHD display.
      const wall = thumb === "wall";
      const largeWall = wall && Math.max(innerWidth, innerHeight) * devicePixelRatio >= 3000;
      return `decoding="async" ${thumb && !wall ? 'loading="lazy"' : 'fetchpriority="high"'}
        data-original="${original}" src="${original}?doctor=${thumb && !largeWall ? "card" : "detail"}"`;
    }
    return `${thumb ? 'loading="lazy" decoding="async"' : ""} src="${src(m, thumb)}"`;
  }
  function originals(container) {
    for (const image of container.querySelectorAll("img[data-original]")) {
      image.src = image.dataset.original;
      delete image.dataset.original;
    }
  }
  function photo(m, cls = "", alt = "", thumb = false) {
    if (m.diagram) return `<span class="g-photo gp-diagram ${cls}">${G.profile.diagram(m.diagram)}</span>`;
    if (m.portrait && thumb) return G.profile.portrait(m, cls, alt, thumb);
    const split = m.side !== undefined;
    return `<span class="g-photo ${cls} ${split ? "half side" + m.side : ""}"><img alt="${h(alt)}" draggable="false" ${imageSource(m, thumb)}></span>`;
  }
  const badge = (c) =>
    c.sample
      ? `<span class="g-badge">${c.kind === "doctors" ? "AI 虚拟人物" : c.kind === "hospital" ? "AI 意境图" : "AI 示意"}</span>`
      : "";
  const guide = {
    cases: "图像为 AI 生成的观察示例，不代表真实病例或治疗效果。",
    doctors: "虚拟人物仅用于科室导览，实际医生与出诊信息请向院方确认。",
    projects: "内容供面诊交流，具体项目、适用性和风险请与医生确认。",
    hospital: "配图为 AI 生成的意境图，不代表院内实景。",
  };
  const routes = Object.keys(sections);
  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
  G.ui = { h, icon, b, pill, circle, photo, imageSource, originals, clamp };
  G.mount = function (root, config, host = {}, entry = "home") {
    const catalog = G.build(config);
    const brand = document.createElement("span");
    G.wordmark(brand, config);
    const controller = new AbortController();
    const listener = (node, name, fn, opts = {}) =>
      node.addEventListener(name, fn, { ...opts, signal: controller.signal });
    const q = (selector) => root.querySelector(selector);
    const questions = new Set();
    const bookmarks = new Set();
    const recent = [];
    const savedCount = () => questions.size + bookmarks.size;
    const clearSelection = () => {
      questions.clear();
      bookmarks.clear();
      recent.length = 0;
    };
    const history = [];
    function destination(page, detail, jawGroup) {
      const item = catalog[page]?.[detail];
      if (!item) return {};
      if (item.story) return { tab: detail };
      return {
        detail,
        dept: item.department,
        jawGroup: item.jaw_groups?.includes(jawGroup) ? jawGroup : undefined,
      };
    }
    function guidedEntry(page, detail, jawGroup) {
      const target = destination(page, detail, jawGroup);
      if (detail !== undefined)
        history.push(target.jawGroup ? { page, dept: "jaw", jawGroup: target.jawGroup } : { page });
      return target;
    }
    let view = { page: entry, ...guidedEntry(entry, host.detail, host.jawGroup) },
      cleanup,
      pendingPortrait,
      timer,
      last = performance.now(),
      priorFocus,
      startPoint,
      disposed = false;
    const touch = () => {
      last = performance.now();
    };
    root.hidden = false;
    root.innerHTML = `<div class="g-shell">
      <header class="g-top"></header>
      <section class="g-main"></section>
      <nav class="g-nav" aria-label="展厅栏目"></nav>
    </div>
    <div class="g-expire" aria-modal="true" role="dialog" aria-label="即将结束本次体验" hidden>
      <div><h2>还在浏览吗？</h2><p><strong>15</strong> 秒后结束体验并清空选择</p>
      <div class="g-row">${pill("finish", "现在结束", "x")}${pill("stay", "继续浏览", "arrow-right", "gold")}</div></div>
    </div>
    <div class="g-toast" role="status" hidden></div>`;
    if (catalog.doctors.some((c) => c.profile)) root.insertAdjacentHTML("beforeend", G.profile.symbols);
    const shell = q(".g-shell"),
      expire = q(".g-expire"),
      main = q(".g-main"),
      nav = q(".g-nav"),
      header = q(".g-top");
    function notice(message) {
      const toast = q(".g-toast");
      toast.textContent = message;
      toast.hidden = false;
      clearTimeout(timer);
      timer = setTimeout(() => (toast.hidden = true), 2400);
    }
    function openView(next, step) {
      const enter = G.exhibit.journey(main, view, next, step, previewGroup);
      view = next;
      render();
      enter?.();
    }
    function go(page, params = {}, replace = false, step) {
      touch();
      if (page === "home" && !params.slide) history.length = 0;
      else if (!replace) {
        history.push({ ...view, scroll: main.scrollTop, listScroll: q(".g-projects,.g-map-results,.gf-results")?.scrollTop });
        if (history.length > 24) history.shift();
      }
      openView({ page, ...params }, step);
    }
    function back() {
      openView(history.pop() || { page: "home" });
    }
    function stopMedia() {
      pendingPortrait?.removeAttribute("src");
      pendingPortrait = null;
      cleanup?.();
      cleanup = null;
      main.querySelectorAll("video").forEach((video) => {
        video.onvolumechange = null;
        video.pause();
        video.removeAttribute("src");
        video.load();
      });
    }
    function dismiss() {
      expire.hidden = true;
      shell.inert = false;
      clearTimeout(timer);
      q(".g-toast").hidden = true;
      touch();
    }
    function destroy() {
      if (disposed) return;
      disposed = true;
      controller.abort();
      clearInterval(clock);
      clearTimeout(timer);
      stopMedia();
      clearSelection();
      history.length = 0;
      root.replaceChildren();
      root.hidden = true;
      delete root.dataset.page;
    }
    function finish() {
      if (disposed) return;
      if (host.exit) {
        destroy();
        host.exit();
      } else {
        dismiss();
        clearSelection();
        go("home");
      }
    }
    function tick() {
      if (disposed || (!host.exit && view.page === "home" && !savedCount() && !recent.length && !view.slide)) return;
      const remaining = config.idle - Math.floor((performance.now() - last) / 1000);
      if (remaining <= 0) return finish();
      if (remaining <= 15) {
        if (expire.hidden) {
          priorFocus = document.activeElement;
          expire.hidden = false;
          shell.inert = true;
          q('[data-g="stay"]').focus({ preventScroll: true });
        }
        expire.querySelector("strong").textContent = remaining;
      }
    }
    function chrome() {
      const home = view.page === "home",
        section = view.page;
      const studio = ["studio", "mirror", "model", "light", "browse"].includes(section);
      header.innerHTML = `<div class="g-row">
        ${home ? "" : circle("back", "arrow-left", "返回")}
        ${b("home", "", "g-brand", 'aria-label="广大医院首页"')}
        ${host.draft ? '<span class="g-badge">管理预览</span>' : ""}</div>
        <div class="g-row">
        ${host.chooseScene ? b("scenes", icon("layers") + "<span>切换场景</span>", "g-scenes", 'aria-label="切换场景" aria-controls="scenePicker"') : ""}
        ${G.finder ? b("find", icon("search") + "<span>查找资料</span>", "g-find", 'aria-label="查找资料" aria-pressed="' + (section === "find") + '"') : ""}
        ${b("list", icon("clipboard-list") + "<span>面诊清单</span>" + (savedCount() ? "<em>" + savedCount() + "</em>" : ""), "g-ask", 'aria-label="面诊清单"')}
        ${
          !host.exit && home && !savedCount() && !recent.length
            ? circle("fullscreen", document.fullscreenElement ? "minimize-2" : "maximize-2", "切换全屏")
            : b("finish", icon("x") + "<span>结束体验</span>", "g-pill exit", 'aria-label="结束体验"')
        }
        </div>`;
      q(".g-brand").append(brand);
      if (!nav.firstElementChild) {
        nav.innerHTML = routes.map((key) => {
          const [title, ic, en] = sections[key];
          return b(key, icon(ic) + `<span>${title}<small>${en}</small></span>`, "g-dock");
        }).join("") + '<span class="gx-indicator" aria-hidden="true"></span>';
      }
      const index = routes.indexOf(studio ? "studio" : section);
      routes.forEach((key, i) => {
        const node = nav.children[i];
        if (index === i) node.setAttribute("aria-current", "page");
        else node.removeAttribute("aria-current");
      });
      const indicator = nav.lastElementChild;
      indicator.style.opacity = index < 0 ? 0 : 1;
      if (index >= 0) indicator.style.transform = `translateX(${index * 100}%)`;
    }
    function homePage() {
      return G.exhibit.home(view, config);
    }
    function toggleSaved(card) {
      if (bookmarks.has(card)) bookmarks.delete(card);
      else if (bookmarks.size < 12) bookmarks.add(card);
      else {
        notice("最多收藏 12 张卡片");
        return false;
      }
      chrome();
      return bookmarks.has(card);
    }
    function heading(name, extra = "") {
      return `<div class="g-heading"><h1>${h(name)}</h1>${extra}</div>`;
    }
    function filters() {
      if (view.subset)
        return `<div class="g-row"><small>${h(view.source)} · 相关资料</small>${pill("filter:", "查看全部", "layers")}</div>`;
      const dept = view.dept || "";
      return `<div class="g-filter" aria-label="按科室筛选">${Object.entries({ "": "全部", ...departments })
        .map(([id, label]) => b("filter:" + id, label, "", `aria-pressed="${dept === id}"`))
        .join("")}</div>`;
    }
    const capacity = 4;
    const scope = () => ({ dept: view.dept, jawGroup: view.jawGroup });
    function jawFilters() {
      if (view.dept !== "jaw" || view.subset) return "";
      const choices = { "": "全部", ...G.jawGroups };
      return `<div class="g-jaw-groups" role="group" aria-label="颌面外科子分类">
        ${Object.entries(choices).map(([id, label]) =>
          b("jawGroup:" + id, label, "", `aria-pressed="${(view.jawGroup || "") === id}"`)
        ).join("")}</div>`;
    }
    function departmentName(card) {
      if (card.department !== "jaw" || !card.jaw_groups?.length) return departments[card.department];
      const group = view.jawGroup || (card.jaw_groups.length === 1 && card.jaw_groups[0]);
      return group ? departments.jaw + " · " + G.jawGroups[group] : departments.jaw;
    }
    const filtered = () =>
      catalog[view.page].filter(
        (c) => (!view.dept || view.dept === c.department) && (!view.subset || view.subset.includes(c.id))
          && (!view.jawGroup || c.jaw_groups?.includes(view.jawGroup)),
      );
    function emptyResults() {
      const group = G.jawGroups[view.jawGroup];
      return `<div class="g-empty">${group
        ? "「" + group + "」暂无已分类的" + sections[view.page][0] + "。" + pill("jawGroup:", "查看颌面外科全部", "layers")
        : "该科室还没有发布内容。" + pill("filter:", "查看全部", "layers")}</div>`;
    }
    function tiles(shown, preview = false) {
      const cards = shown.map((c) => {
        const line = c.kind === "doctors" ? [c.profile?.role, c.subtitle].filter(Boolean).join(" · ") : departmentName(c);
        const content = `${photo(c.media[0], "", c.title, "wall")}
          ${badge(c)}<div class="g-card-copy">
          <small>${h(line)}</small>
          <h2>${h(c.title)}</h2>
          </div><span class="g-jump">${icon("arrow-up-right")}</span>`;
        return preview ? `<div class="g-card">${content}</div>` : b("detail:" + c.id, content, "g-card");
      }).join("");
      return `<div class="g-tiles" data-count="${shown.length}"${preview ? ' inert aria-hidden="true"' : ""}>${cards}</div>`;
    }
    // Previews and committed page turns must always use the same filtered slice.
    function nextGroup(n, entries) {
      const total = Math.ceil(entries.length / capacity);
      return ((view.group || 0) + n + total) % total;
    }
    function previewGroup(n) {
      const entries = filtered();
      const offset = nextGroup(n, entries) * capacity;
      return tiles(entries.slice(offset, offset + capacity), true);
    }
    function grid() {
      const kind = view.page;
      if (view.duo)
        return G.exhibit.compare(
          view.duo.map((id) => catalog[kind][id]),
          bookmarks,
        );
      const entries = filtered();
      const count = capacity,
        total = Math.ceil(entries.length / count);
      const group = clamp(view.group || 0, 0, Math.max(0, total - 1));
      const shown = entries.slice(group * count, (group + 1) * count);
      const pager =
        total < 2
          ? ""
          : `<div class="g-pager">${circle("group:-1", "chevron-left", "上一组", 'data-step="-1"')}
        <span>${pad(group + 1)}　/　${pad(total)}</span>${circle("group:1", "chevron-right", "下一组", 'data-step="1"')}</div>`;
      const browse =
        entries.length > 1 && !view.subset
          ? pill(
              "browse",
              config.camera && location.protocol !== "file:" ? "隔空导览" : "翻阅图册",
              "book-open",
              "gold",
            )
          : "";
      return `<div class="g-gallery">
        <div class="g-heading"><div class="g-row"><h1>${sections[kind][0]}</h1>${browse}</div>${filters()}</div>
        ${jawFilters()}
        ${shown.length ? tiles(shown) : emptyResults()}
        ${catalog[kind].length > 1 && entries.length ? G.exhibit.tray(catalog[kind][view.pick]) : ""}
        <div class="g-meta"><span>${shown.some((c) => c.sample) ? guide[kind] : "详细信息以院方公示为准。"}</span>${pager}</div>
      </div>`;
    }
    function projectTile(c, featured = false) {
      return b(
        "detail:" + c.id,
        `${photo(c.media[0], "", "", true)}
          ${featured ? badge(c) : ""}
          <span class="g-project-copy"><small>${departmentName(c)}${c.specialist ? " · " + h(c.specialist) : ""}</small>
          <strong>${h(c.title)}</strong><span>${h(c.subtitle)}</span>
          ${featured ? `<span class="g-summary">${h(c.body)}</span>` : ""}</span>${icon("chevron-right")}`,
        "g-project",
      );
    }
    // Positions belong to the two fixed, fictional studio portraits only. They
    // are never computed from a guest's face or from an uploaded photograph.
    const spots = {
      brow: [[51, 28], [25, 28], 11, 22],
      eyes: [[65, 38], [27, 38], 89, 30],
      nose: [[49, 46], [17, 46], 11, 39],
      cheek: [[68, 45], [39, 44], 89, 48],
      skin: [[37, 48], [30, 51], 11, 56],
      jaw: [[67, 58], [47, 59], 89, 66],
      chin: [[51, 64], [23, 63], 11, 73],
    };
    function faceMap() {
      const candidates = filtered();
      const side = view.side || 0;
      const areas = Object.keys(spots).filter((key) =>
        candidates.some((c) => c.regions?.includes(key)),
      );
      const selected = areas.includes(view.area) ? view.area : areas.includes("jaw") ? "jaw" : areas[0];
      const projects = candidates.filter((c) => c.regions?.includes(selected));
      const marks = areas
        .map((key) => {
          const point = spots[key];
          const [u, y] = point[side],
            [, , lx, ly] = point,
            x = 12.5 + u * 0.75;
          const text = G.regions[key];
          const pressed = key === selected;
          return `<div class="g-mark ${pressed ? "chosen" : ""}">
          <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
          <path d="M${lx} ${ly}H${(lx + x) / 2}L${x} ${y}"/></svg>
          ${b("spot:" + key, text, "g-site", `aria-pressed="${pressed}" style="left:${lx}%;top:${ly}%"`)}
          ${b("spot:" + key, "<i></i>", "g-beacon", `aria-label="${text}位置" tabindex="-1" style="left:${x}%;top:${y}%"`)}
          </div>`;
        })
        .join("");
      return `<div class="g-map">
        <div class="g-map-panel">
          <div class="g-plane">
            ${photo({ art: "outline", side }, "", "AI 部位示意")}
            ${marks}
          </div>
          <span class="g-badge">AI 示意</span>
          <div class="g-angles">
           ${b("angle:0", "正面", "", `aria-pressed="${!side}"`)}
           ${b("angle:1", "侧面", "", `aria-pressed="${!!side}"`)}
          </div>
        </div>
        <article>
          <div class="g-row"><div class="g-kicker">${G.jawGroups[view.jawGroup] || "项目介绍"}</div>${pill("directory", view.dept ? "项目列表" : "全部项目", "list")}</div>
          <h1>${G.regions[selected]} <small>${pad(projects.length)} 项</small></h1>
          <p>在面部滑动，沿途查看不同部位的项目。</p>
          <div class="g-map-results">${projects.map((c) => projectTile(c)).join("")}</div>
          <small>${guide.projects}</small>
        </article>
      </div>`;
    }
    function projects() {
      const all = filtered();
      const featured = view.dept === "jaw" && !view.subset && all.length > 0 && all.length <= 4;
      const hasMap = all.some((c) => c.regions?.some((region) => Object.hasOwn(spots, region)));
      if (view.map && hasMap) return faceMap();
      const toggle = hasMap && !view.subset ? pill("faceMap", "看图找项目", "scan-face", "gold") : "";
      return `<div class="g-gallery">
        <div class="g-heading"><div class="g-row"><h1>项目介绍</h1>${toggle}</div>${filters()}</div>
        ${jawFilters()}
        <div class="g-projects${featured ? " g-featured" : ""}">${
          all.map((c) => projectTile(c, featured)).join("") || emptyResults()
        }</div>
        <div class="g-meta">${guide.projects}</div>
      </div>`;
    }
    function hospital() {
      const entries = catalog.hospital;
      if (!entries.length) return heading("请先配置医院介绍");
      const n = view.tab || 0,
        c = entries[n];
      const media = c.media[0];
      const timeline =
        c.story === "timeline"
          ? `<div class="g-timeline">
        <div><strong>1973</strong><span>医院前身创办</span></div>
        <div><strong>2011.04</strong><span>广州广大医院在西湾路现址运营</span></div></div>`
          : "";
      const specialties =
        c.story === "departments"
          ? `<div class="g-specialties">
        ${Object.entries(departments)
          .map(([key, name]) => b("specialty:" + key, name + icon("arrow-up-right"), "g-pill glass"))
          .join("")}
      </div>`
          : "";
      return `<div class="g-story">
        ${photo(media, "g-story-pic", "", media.kind === "video")}<div class="g-shade"></div>
        <article>
          <div class="g-kicker">走进广大　/　${h(c.subtitle)}</div>
          <h1>${h(c.title)}</h1><p>${h(c.body)}</p>${timeline}${specialties}
          <div class="g-row">
          ${
            c.sample
              ? c.story === "intro"
                ? pill(
                    "tab:" + entries.find((s) => s.story === "timeline").id,
                    "医院沿革",
                    "landmark",
                    "gold",
                  )
                : pill("projects", "探索项目", "layers", "gold")
              : pill("detail:" + c.id, media.kind === "video" ? "观看视频" : "打开图集", "expand", "gold")
          }
          ${pill("doctors", "认识医生", "stethoscope", "glass")}</div>
          ${c.sample ? "<small>" + guide.hospital + "</small>" : ""}
        </article>
        <div class="g-rail">${entries.map((e, i) => b("tab:" + i, `<span>${pad(i + 1)}</span> ${h(e.title)}`, "", `aria-pressed="${i === n}"`)).join("")}</div>
      </div>`;
    }
    const current = () => catalog[view.page]?.[view.detail];
    function galleryMedia(c) {
      const all = c.media,
        index = view.index || 0,
        item = all[index];
      const paired = all.length >= 2 && all[0].kind === "image" && all[1].kind === "image";
      const mode = view.mode || (paired ? (c.slide ? "split" : "pair") : "one");
      const caption = (m, i) => h(m.caption || "画面 " + (i + 1));
      const img = (m, i) =>
        `<div class="g-frame">${photo(m, "", caption(m, i))}${all.length > 1 || m.caption ? `<span class="g-caption">${caption(m, i)}</span>` : ""}</div>`;
      let display;
      if (mode === "pair") display = img(all[0], 0) + img(all[1], 1);
      else if (mode === "split")
        display = `<div class="g-split">
        ${img(all[1], 1)}${img(all[0], 0)}
        <span class="g-handle">${icon("chevrons-left-right")}</span>
        <input type="range" min="0" max="100" value="50" aria-label="拖动比较两张画面"></div>`;
      else if (item.kind === "video") {
        display = `<video controls playsinline preload="metadata" controlslist="nodownload nofullscreen noremoteplayback" disablepictureinpicture poster="${src(item, true)}" src="${src(item)}"></video>`;
      } else display = img(item, index);
      const tools = [];
      const choice = (act, text, on) => b(act, text, "", `aria-pressed="${!!on}"`);
      if (paired)
        tools.push(
          choice("mode:pair", "并排", mode === "pair"),
          choice("mode:split", "滑动对照", mode === "split"),
        );
      if (all.length > 1)
        tools.push(
          ...all.map((m, i) =>
            choice(
              "media:" + i,
              (m.kind === "video" ? icon("circle-play") : "") + caption(m, i),
              mode === "one" && index === i,
            ),
          ),
        );
      return `<div class="g-media ${view.full ? "is-full" : ""} ${c.sample ? "sample" : ""}">
        <div class="g-viewport g-${mode === "split" ? "compare" : mode}">${display}</div>
        <div class="g-tools"><div class="g-picks">${tools.join("")}</div>
          ${mode === "one" && item.kind !== "video" ? circle("zoom", view.zoom ? "zoom-out" : "zoom-in", view.zoom ? "还原大小" : "放大观察") : ""}
          ${circle("expand", view.full ? "minimize-2" : "expand", view.full ? "收起画面" : "放大画面")}
        </div>
        ${view.full ? `<div class="g-full-caption">${h(c.title)} ${badge(c)}</div>` : ""}
      </div>`;
    }
    // A shared case may lead to several jaw specialties. Retain the visitor's
    // choice, or infer the group only when the current card is unambiguous.
    function relatedGroup(c) {
      return view.jawGroup || (c.jaw_groups?.length === 1 ? c.jaw_groups[0] : undefined);
    }
    function linked(c, kind, group) {
      if (c.sample) return [];
      const matches = catalog[kind].filter(
        (t) =>
          !t.sample &&
          t.department === c.department &&
          (t.related?.includes(c.ref) || c.related?.includes(t.ref)),
      );
      const scoped = group && matches.filter((t) => t.jaw_groups?.includes(group));
      return scoped?.length ? scoped : matches;
    }
    function links(c) {
      const group = relatedGroup(c);
      return ["cases", "projects", "doctors"]
        .filter((k) => k !== c.kind)
        .map((k) => {
          const attachments = linked(c, k, group);
          if (attachments.length) {
            const label = { cases: "关联案例", projects: "关联项目", doctors: "关联医生" }[k];
            return b("linked:" + k, icon(sections[k][1]) + label + " · " + attachments.length, "g-link");
          }
          const target = catalog[k].find(
            (t) => c.topic !== undefined && t.topic === c.topic && t.department === c.department
              && (!group || t.jaw_groups?.includes(group)),
          );
          if (!target && !catalog[k].some((t) => t.department === c.department)) return "";
          const text = {
            cases: target ? "看相关案例" : "同科案例",
            projects: target ? "了解项目" : "同科项目",
            doctors: "看科室医生",
          }[k];
          return b(
            target ? `related:${k}:${target.id}` : "department:" + k,
            icon(sections[k][1]) + text,
            "g-link",
          );
        })
        .join("");
    }
    function detail() {
      const c = current(),
        saved = questions.has(c.question);
      if (c.profile && !view.bio)
        return G.profile.doctor(c, catalog, bookmarks.has(c), filtered().length > 1);
      if (c.feature) return G.profile.project(c, catalog, bookmarks.has(c), saved);
      const text =
        c.kind === "doctors" && c.sample ? "科室导览 · AI 虚拟人物" : departmentName(c) || "广大医院";
      return `<div class="g-detail">
        ${galleryMedia(c)}
        <article>
          <div class="g-detail-heading">
            <div class="g-kicker">${text}</div>
            ${b("bookmark", icon(bookmarks.has(c) ? "bookmark-check" : "bookmark") + (bookmarks.has(c) ? "已收藏" : "收藏"), "g-link", `aria-pressed="${bookmarks.has(c)}"`)}
          </div><h1>${h(c.title)}</h1>
          ${c.profile ? b("bio", icon("arrow-left") + "返回医生主页", "g-link") : ""}
          <h3>${h(c.subtitle)}</h3><p>${h(c.body)}</p>
          ${c.question ? b("add", `<span>${h(c.question)}<small>${saved ? "已加入 · 查看清单" : "加入面诊清单"}</small></span>${icon(saved ? "check" : "plus")}`, "g-question") : ""}
          <div class="g-row">${c.kind === "hospital" ? pill("hospital", "回到医院介绍", "landmark") : links(c)}
          ${c.department === "jaw" ? b("model", icon("box") + "3D 观察", "g-link") : ""}</div>
          ${c.sample ? `<small class="g-hint">${guide[c.kind]}</small>` : ""}
          ${filtered().length > 1 ? `<div class="g-next">${b("adjacent:-1", icon("arrow-left") + "上一条", "", "data-step='-1'")}
            ${b("adjacent:1", "下一条" + icon("arrow-right"), "", "data-step='1'")}</div>` : ""}
        </article>
      </div>`;
    }
    function listPage() {
      const general = [
        "有哪些不同选择，分别有什么限制和风险？",
        "面诊前需要准备哪些资料？",
        "后续复诊和护理如何安排？",
      ];
      const items = [...new Set([...questions, ...general])];
      return `<div class="g-list">
        <div><div class="g-kicker">本次体验　/　已选 ${savedCount()} 项</div>
        <h1>面诊清单</h1>
        <p>收藏想再看的资料，选好要问的问题。可以直接给医生看，本次体验结束后自动清空。</p>
        <div class="g-row">${pill("cases", "继续看案例", "images", "gold")}${savedCount() ? pill("clear", "清空选择", "trash-2") : ""}</div></div>
        <div class="g-items">
        ${
          bookmarks.size
            ? `<div class="g-kicker">本次收藏 · ${bookmarks.size}</div>
          ${[...bookmarks]
            .map(
              (t, i) => `<div class="g-saved">
            ${b("revisit:" + i, photo(t.media[0], "", "", true) + `<span><small>${sections[t.kind][0]}${t.sample ? "　·　AI 示意" : ""}</small>${h(t.title)}</span>`)}
            ${circle("forget:" + i, "x", "移除收藏")}</div>`,
            )
            .join("")}`
            : ""
        }
        <div class="g-kicker">面诊问题 · ${questions.size}</div>
        ${items.map((t, i) => b("item:" + i, `${icon(questions.has(t) ? "check" : "plus")}<span>${h(t)}</span>`, "", `aria-pressed="${questions.has(t)}"`)).join("")}</div>
      </div>`;
    }
    function enableZoom(frame) {
      const image = frame.querySelector(".g-photo");
      const button = q('[data-g="zoom"]');
      const fingers = new Map();
      const distance = () => {
        const [a, b] = [...fingers.values()];
        return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      };
      let span = 1;
      function apply(zoom, x = 0, y = 0) {
        view.zoom = clamp(zoom, 1, 4);
        const edge = (view.zoom - 1) / 2;
        view.x = clamp(x, -edge, edge);
        view.y = clamp(y, -edge, edge);
        const enlarged = view.zoom > 1;
        frame.classList.toggle("zoom", enlarged);
        image.style.transform = `translate(${view.x * 100}%,${view.y * 100}%) scale(${view.zoom})`;
        if (button.dataset.zoomed !== String(enlarged)) {
          if (enlarged) originals(image);
          button.innerHTML = icon(enlarged ? "zoom-out" : "zoom-in");
          button.dataset.zoomed = String(enlarged);
          button.setAttribute("aria-label", enlarged ? "还原大小" : "放大观察");
        }
      }
      apply(view.zoom || 1, view.x, view.y);
      button.onclick = (e) => {
        e.stopPropagation();
        apply(view.zoom > 1 ? 1 : 2);
      };
      frame.onpointerdown = (e) => {
        frame.setPointerCapture(e.pointerId);
        fingers.set(e.pointerId, e);
        if (fingers.size === 2) span = distance();
      };
      frame.onpointermove = (e) => {
        const previous = fingers.get(e.pointerId);
        if (!previous) return;
        fingers.set(e.pointerId, e);
        const r = frame.getBoundingClientRect();
        if (fingers.size === 2) {
          const length = distance();
          const factor = clamp((view.zoom * length) / (span || 1), 1, 4) / view.zoom;
          const [a, b] = [...fingers.values()];
          const x = ((a.clientX + b.clientX) / 2 - r.left) / r.width - 0.5;
          const y = ((a.clientY + b.clientY) / 2 - r.top) / r.height - 0.5;
          apply(view.zoom * factor, x + (view.x - x) * factor, y + (view.y - y) * factor);
          span = length;
        } else if (fingers.size === 1 && view.zoom > 1) {
          apply(
            view.zoom,
            view.x + (e.clientX - previous.clientX) / r.width,
            view.y + (e.clientY - previous.clientY) / r.height,
          );
        }
      };
      frame.onpointerup =
        frame.onlostpointercapture =
        frame.onpointercancel =
          (e) => fingers.delete(e.pointerId);
    }
    function render() {
      stopMedia();
      clearTimeout(timer);
      q(".g-toast").hidden = true;
      root.dataset.page = view.page;
      root.classList.toggle("is-expanded", !!view.full);
      chrome();
      const pages = { home: homePage, cases: grid, projects, doctors: grid, hospital, list: listPage, find: () => "" };
      const viewed = current() || (view.page === "hospital" && catalog.hospital[view.tab || 0]);
      if (viewed && recent[0] !== viewed) {
        const prior = recent.indexOf(viewed);
        if (prior >= 0) recent.splice(prior, 1);
        recent.unshift(viewed);
        if (recent.length > 12) recent.pop();
      }
      // Keep the already decoded card visible while the same doctor's detail downloads.
      const tile = viewed?.profile && !view.bio
        ? q(`[data-g="detail:${viewed.id}"] .gp-portrait img`) : null;
      main.innerHTML = current() ? detail() : pages[view.page]?.() || "";
      if (tile?.naturalWidth && tile.dataset.original) {
        const portrait = q(".p-sitter img");
        if (portrait && portrait.dataset.original === tile.dataset.original && portrait.src !== tile.src) {
          tile.alt = portrait.alt;
          portrait.replaceWith(tile);
          // Reassigning a detached image's src can blank it in Edge. Decode the new
          // element separately and discard a late response after navigation.
          pendingPortrait = portrait;
          portrait.decode().then(() => {
            if (pendingPortrait === portrait && tile.isConnected) tile.replaceWith(portrait);
          }, () => { /* Keep the matching card on failure. */ }).finally(() => {
            if (pendingPortrait === portrait) pendingPortrait = null;
          });
        }
      }
      host.setAudio?.(q(".g-media video"));
      nav.inert = header.inert = !!view.full;
      const article = q(".g-detail article");
      if (article) article.inert = !!view.full;
      if (view.page === "find") {
        G.finder(main, view, catalog, recent, (card) => {
          go(card.kind, destination(card.kind, card.id, view.groupFilter));
        });
      } else if (view.page === "home" || q(".g-tiles,.g-duo,.g-pair,.g-plane,.g-story")) {
        cleanup = G.exhibit.bind(main, {
          view,
          catalog,
          act,
          linked,
          faceMap,
          previewGroup,
          touch,
          notice,
          step: (n) => q(`[data-step="${n}"]`)?.click(),
        });
      } else if (!pages[view.page]) {
        cleanup = G.studio(main, view.page, {
          go,
          config,
          touch: () => {
            if (expire.hidden) touch();
          },
          notice,
          base,
          view,
          catalog,
          isSaved: (card) => bookmarks.has(card),
          toggleSaved,
        });
      }
      const input = q(".g-split input");
      if (input) input.oninput = () => input.parentElement.style.setProperty("--cut", input.value + "%");
      const frame = q(".g-one .g-frame");
      if (frame) enableZoom(frame);
      if (view.full) originals(main);
      const picked = q('.g-picks button[aria-pressed="true"]');
      if (picked) {
        const row = picked.parentElement;
        row.scrollLeft = picked.offsetLeft - row.offsetLeft - (row.clientWidth - picked.offsetWidth) / 2;
      }
      main.scrollTop = view.scroll || 0;
      const projectList = q(".g-projects,.g-map-results,.gf-results");
      if (projectList && view.listScroll) projectList.scrollTop = view.listScroll;
      const selected = q('.g-rail button[aria-pressed="true"]');
      if (selected)
        selected.parentElement.scrollLeft = selected.offsetLeft - selected.parentElement.offsetLeft - 16;
      host.report?.(view.page);
    }
    function toggle(t) {
      if (!t) return;
      if (questions.has(t)) questions.delete(t);
      else if (questions.size < 12) questions.add(t);
      else notice("最多选择 12 个问题");
    }
    function act(command) {
      if (disposed) return;
      const [action, arg, sub, group] = command.split(":");
      const n = Number(arg);
      if (action === "stay") {
        dismiss();
        priorFocus?.focus({ preventScroll: true });
        return;
      }
      if (action === "finish") return finish();
      if (!expire.hidden) return;
      if (action === "scenes") return host.chooseScene?.();
      if (action === "find") return view.page === "find" ? back() : go("find");
      const c = current();
      if (action === "back" && view.full) return act("expand");
      if (action === "back") return back();
      if (action === "fullscreen") {
        const operation = document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen?.();
        operation?.then(chrome).catch(() => notice("可使用浏览器全屏模式"));
        return;
      }
      if (action === "slide" || action === "chapter") {
        const slide = action === "chapter" ? n : ((view.slide || 0) + n + 3) % 3;
        return go("home", { slide, region: view.region }, true);
      }
      if (action === "direct") {
        const card = catalog[arg]?.[Number(sub)];
        if (card) return go(arg, destination(arg, card.id, group));
      }
      if (action === "section") return go(arg);
      if (action === "atlas") return go("projects", { map: true, area: arg });
      if (action === "pick") {
        if (arg === "" || view.pick === n) delete view.pick;
        else if (view.pick === undefined) view.pick = n;
        else return go(view.page, { duo: [view.pick, n] });
        return render();
      }
      if (action === "saveCard") {
        const selected = toggleSaved(catalog[view.page][n]);
        const btn = q(`[data-g="saveCard:${n}"]`);
        btn.setAttribute("aria-pressed", String(selected));
        btn.innerHTML = icon(selected ? "bookmark-check" : "bookmark");
        return;
      }
      if (action === "group") {
        return go(
          view.page,
          {
            ...scope(),
            subset: view.subset,
            source: view.source,
            pick: view.pick,
            group: nextGroup(n, filtered()),
          },
          true,
          n,
        );
      }
      if (action === "tab") return go("hospital", { tab: n }, true);
      if (action === "specialty") return go("projects", { dept: arg });
      if (action === "jawGroup") return go(view.page, { dept: "jaw", jawGroup: arg, pick: view.pick }, true);
      if (action === "filter") return go(view.page, { dept: arg, pick: view.pick }, true);
      if (action === "faceMap") return go("projects", { ...scope(), map: true });
      if (action === "spot") return go("projects", { ...scope(), map: true, side: view.side, area: arg }, true);
      if (action === "angle") return go("projects", { ...scope(), map: true, side: n, area: view.area }, true);
      if (action === "directory") {
        // From the directory, restore its scroll position. From the home
        // portrait, replace only the map so that Back returns to the portrait.
        if (history[history.length - 1]?.page === "projects") return back();
        return go("projects", scope(), true);
      }
      if (action === "browse")
        return go("browse", { kind: catalog[view.page] ? view.page : "cases", ...scope() });
      if (action === "detail") return go(view.page, { detail: n, ...scope(), subset: view.subset });
      if (action === "bio" && c?.profile)
        return view.bio ? back() : go(view.page, { ...view, bio: true, mode: "one", scroll: 0 });
      if (action === "nextTopic" && c?.feature) {
        const next = catalog.projects[n];
        if (next?.feature?.doctor === c.feature.doctor)
          return go("projects", destination("projects", n, relatedGroup(c)), true);
        return;
      }
      if (action === "department") return go(arg, { dept: c.department, jawGroup: view.jawGroup });
      if (action === "linked") {
        const jawGroup = relatedGroup(c);
        const targets = linked(c, arg, jawGroup);
        if (targets.length === 1) return go(arg, destination(arg, targets[0].id, jawGroup));
        return go(arg, {
          dept: c.department,
          jawGroup: targets[0]?.jaw_groups?.includes(jawGroup) ? jawGroup : undefined,
          source: c.title,
          subset: targets.map((t) => t.id),
        });
      }
      if (action === "related") return go(arg, destination(arg, Number(sub), relatedGroup(c)));
      if (action === "adjacent") {
        const set = filtered();
        const to = set[(set.indexOf(c) + n + set.length) % set.length];
        return go(view.page, { detail: to.id, ...scope(), subset: view.subset }, true, n);
      }
      if (action === "mode" || action === "media") {
        view.mode = action === "mode" ? arg : "one";
        view.index = action === "mode" ? 0 : n;
        view.zoom = 1;
        view.x = view.y = 0;
        render();
        return;
      }
      if (action === "expand") {
        view.full = !view.full;
        root.classList.toggle("is-expanded", view.full);
        const media = q(".g-media");
        media.classList.toggle("is-full", view.full);
        if (view.full) originals(media);
        const toggle = media.querySelector('[data-g="expand"]');
        toggle.innerHTML = icon(view.full ? "minimize-2" : "expand");
        toggle.setAttribute("aria-label", view.full ? "收起画面" : "放大画面");
        if (view.full)
          media.insertAdjacentHTML(
            "beforeend",
            `<div class="g-full-caption">${h(c.title)} ${badge(c)}</div>`,
          );
        else media.querySelector(".g-full-caption")?.remove();
        q(".g-detail article").inert = view.full;
        nav.inert = header.inert = view.full;
        return;
      }
      if (action === "add") {
        if (questions.has(c.question)) return go("list");
        toggle(c.question);
        if (questions.has(c.question)) {
          const btn = q('[data-g="add"]');
          btn.querySelector("small").textContent = "已加入 · 查看清单";
          btn.querySelector("i").className = "icon-check";
          chrome();
          notice("已加入面诊清单");
        }
        return;
      }
      if (action === "bookmark") {
        if (!bookmarks.has(c) && bookmarks.size >= 12) return notice("最多收藏 12 张卡片");
        const selected = toggleSaved(c),
          btn = q('[data-g="bookmark"]');
        btn.innerHTML = icon(selected ? "bookmark-check" : "bookmark") + (selected ? "已收藏" : "收藏");
        btn.setAttribute("aria-pressed", String(selected));
        notice(selected ? "已收藏到面诊清单" : "已移出面诊清单");
        return;
      }
      if (action === "revisit" || action === "forget") {
        const target = [...bookmarks][n];
        if (!target) return;
        if (action === "revisit")
          return go(target.kind, target.story ? { tab: target.id } : { detail: target.id });
        bookmarks.delete(target);
        render();
        return;
      }
      if (action === "clear") {
        clearSelection();
        render();
        return;
      }
      if (action === "item") {
        toggle(q(`[data-g="item:${n}"] span`).textContent);
        render();
        return;
      }
      if (["home", "list", "model", "mirror", "light", ...routes].includes(action)) {
        if (routes.includes(action)) history.length = 0;
        go(action, {}, routes.includes(action));
      }
    }
    listener(root, "click", (e) => {
      const el = e.target.closest("[data-g]");
      if (el) {
        e.stopPropagation();
        act(el.dataset.g);
      }
    });
    listener(root, "contextmenu", (e) => e.preventDefault());
    listener(
      root,
      "timeupdate",
      (e) => {
        if (expire.hidden && e.target.tagName === "VIDEO" && !e.target.paused && e.target.hasAttribute("src"))
          touch();
      },
      { capture: true },
    );
    listener(
      root,
      "error",
      (e) => {
        const el = e.target;
        if (el.tagName === "IMG") {
          if (el.dataset.original) {
            // Retry a damaged preview once, through the same protected media endpoint.
            el.src = el.dataset.original;
            delete el.dataset.original;
            return;
          }
          el.parentElement.classList.add("unavailable");
          el.hidden = true;
        } else if (el.tagName === "VIDEO" && !el.srcObject && el.hasAttribute("src")) {
          notice("视频暂时无法播放，请尝试其他内容");
        }
      },
      { capture: true },
    );
    listener(
      root,
      "pointerdown",
      (e) => {
        if (expire.hidden) touch();
        startPoint = null;
        if (
          !e.isPrimary ||
          !main.contains(e.target) ||
          e.target.closest(
            "input,video,canvas,.g-tools,.g-rail,.g-filter,.g-split,.zoom,.g-tiles,.g-pair,.g-hero,.g-plane,.g-story,.g-studio",
          )
        )
          return;
        startPoint = { x: e.clientX, y: e.clientY, id: e.pointerId };
      },
      { passive: true },
    );
    listener(root, "pointerup", (e) => {
      if (!startPoint || e.pointerId !== startPoint.id) return;
      const dx = e.clientX - startPoint.x,
        dy = e.clientY - startPoint.y;
      startPoint = null;
      if (Math.abs(dx) < 65 || Math.abs(dy) > Math.abs(dx) * 0.55) return;
      const target = q(`[data-step="${dx < 0 ? 1 : -1}"]`);
      if (target && !view.full) act(target.dataset.g);
    });
    listener(
      root,
      "wheel",
      () => {
        if (expire.hidden) touch();
      },
      { passive: true },
    );
    listener(document, "keydown", (e) => {
      if (!expire.hidden) return;
      touch();
      if (e.isComposing || e.defaultPrevented) return;
      if (e.key === "Escape") {
        if (view.page === "home") finish();
        else act("back");
      }
      if (e.target.matches("input,video") || view.full) return;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        if (e.defaultPrevented) return;
        const dir = e.key === "ArrowRight" ? 1 : -1;
        if (view.page === "home") return act("slide:" + dir);
        q(`[data-step="${dir}"]`)?.click();
      }
    });
    listener(document, "visibilitychange", () => {
      if (document.hidden) finish();
    });
    listener(window, "pagehide", finish);
    const clock = setInterval(tick, 500);
    render();
    return {
      destroy,
      finish,
      navigate(page, detail, jawGroup) {
        if (disposed) return;
        dismiss();
        history.length = 0;
        go(page, guidedEntry(page, detail, jawGroup), true);
      },
    };
  };
})();
