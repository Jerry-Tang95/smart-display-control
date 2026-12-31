// Loaded before admin.js. These functions use the existing admin API and permission checks.
const hallAdmin = (() => {
  "use strict";
  const G = window.Guangda;
  const columns = G.defaults.samples;
  const jawGroups = Object.entries(G.jawGroups || {});
  const regularCount = (cards) => cards.filter(c => !c.profile).length;
  const jawLabels = (card) => card.department === "jaw"
    ? jawGroups.filter(([id]) => card.jaw_groups?.includes(id)).map(([, label]) => label).join("、")
    : "";
  function cardScope(card) {
    const dept = G.departments[card.department] || "广大医院";
    const groups = jawLabels(card);
    return groups ? dept + " · " + groups : dept;
  }
  const routes = ["home", ...columns, "studio", "model", "close"];
  const labels = {
    home: "展厅首页",
    model: "3D 展台",
    close: "返回轮播",
    mirror: "微笑互动镜",
    light: "掌心花园",
    list: "面诊清单",
    find: "查找资料",
    browse: "隔空翻页",
  };
  const title = (key) => G.sections[key]?.[0] || labels[key] || "";
  const icons = { home: "house", model: "box", close: "monitor-play" };
  const sampleLink = () =>
    `<a class="he-demo" href="/assets/hall/index.html" target="_blank" rel="noopener" title="新窗口试用内置示例，不会改变大屏">试用内置示例${icon("arrow-up-right")}</a>`;
  const statusLine = (live) => `<span class="he-states">
    <span>${icon("hand")}触屏入口${live?.enabled ? "已启用" : "未启用"}</span>
    <span title="开启镜头前，顾客仍需在播放端确认">${icon(live?.camera ? "camera" : "camera-off")}镜头互动${live?.camera ? "已允许" : "已关闭"}</span>
  </span>`;
  // Fine contour lines behind the console headings. No remote assets or fonts.
  const lines = `<svg class="he-contours" viewBox="0 0 800 180" preserveAspectRatio="none" aria-hidden="true">
      ${Array.from({ length: 32 }, (_, i) =>
        `<path d="M0 ${122 + 4 * i} C260 ${148 - i * 3}, 230 ${42 - i * 5}, 420 ${43 + i * 3}
        S680 ${135 + i * 4}, 825 ${-75 + 6 * i}"/>`).join("")}
    </svg>`;
  const press = (op, text, style = "", disabled = false) =>
    `<button type="button" data-he="${op}" class="${style}" ${disabled ? "disabled" : ""}>${text}</button>`;
  const move = (index, count, prefix = "") => {
    const button = (op, glyph, label, disabled = false) =>
      `<button type="button" data-he="${prefix}${op}:${index}" title="${label}" aria-label="${label}" class="flat ${op === "remove" ? "danger" : ""}" ${disabled ? "disabled" : ""}>${icon(glyph)}</button>`;
    return (
      button("up", "arrow-up", "上移", index === 0) +
      button("down", "arrow-down", "下移", index === count - 1) +
      button("remove", "trash-2", "移除")
    );
  };
  function controls(state, screen) {
    const enabled = state.hall?.enabled;
    const fallback = screen.online && screen.report.cursor === state.cursor && screen.report.fallback;
    const ready = enabled && !fallback && !state.hall.standby && ["默认播放", "定时播放"].includes(state.mode);
    const info = !enabled
      ? "进入“展厅管理”，打开触屏入口并发布。原轮播与计划会保留。"
      : fallback
        ? "大屏正在显示保底画面，恢复播放后可继续导览。"
        : !ready
          ? state.mode === "人工接管"
            ? "接管中，点“恢复自动”可结束接管"
            : "待机、活动或保底播放期间暂停互动"
          : !screen.online
            ? "等待播放端上线"
            : screen.report.hall
              ? "当前正在浏览 · " + title(screen.report.hall)
              : "选择栏目或查找资料，直接在大屏打开。";
    if (!enabled && !admin()) return "";
    const actions = routes
      .map((key, i) =>
        btn(
          icon(G.sections[key]?.[1] || icons[key]) + title(key),
          "exhibit",
          i,
          key === screen.report.hall ? "primary" : "",
        ),
      )
      .join("");
    return `<section class="hall-controls ${enabled ? "he-on" : ""}">
      ${lines}
      <div class="he-command">
        <div class="he-summary">
          <h2>互动导览</h2>
          ${statusLine(state.hall)}
          <p>${info}</p>
        </div>
        <div class="he-tools">
          ${sampleLink()}
          ${admin() ? btn(icon("settings-2") + "展厅管理", "nav", 8, "he-manage") : ""}
          ${ready && screen.online ? btn(icon("search") + "查找资料", "guide", "", "primary") : ""}
        </div>
      </div>
      ${ready && screen.online ? '<div class="he-routes">' + actions + "</div>" : ""}
      </section>`;
  }

  async function guide() {
    const live = await api("guide");
    if (page !== 0 || !status) return;
    const entries = G.build(live);
    const kinds = ["doctors", "projects", "cases", "hospital"];
    const all = kinds.flatMap((kind) => entries[kind]);
    dialog(
      "在大屏展示资料",
      `<div class="he-guide">
      <label>搜索已发布内容<input type="search" placeholder="医生姓名、子分类、项目或案例" autocomplete="off" maxlength="100"></label>
      <div class="fields">
      ${select("kind", "栏目", [["", "全部栏目"], ...kinds.map((k) => [k, title(k)])], "")}
      ${select("dept", "科室", [["", "全部科室"], ...Object.entries(G.departments)], "")}
      <div class="he-guide-jaw" hidden>
        ${select("jaw_group", "子分类", [["", "全部子分类"], ...jawGroups], "")}
      </div>
      </div>
      <small role="status"></small>
      <div class="he-choices"></div>
      <div class="danger" role="alert"></div>
      </div>`,
    );
    const root = modal.querySelector(".he-guide");
    const kind = root.querySelector("[name=kind]");
    const dept = root.querySelector("[name=dept]");
    const group = root.querySelector("[name=jaw_group]");
    const groupField = root.querySelector(".he-guide-jaw");
    const search = root.querySelector("input");
    const choices = root.querySelector(".he-choices");
    const index = all.map(G.searchable);
    function show() {
      group.disabled = groupField.hidden = dept.value !== "jaw";
      if (group.disabled) group.value = "";
      const term = search.value;
      const rows = all
        .map((card, i) => {
          if ((kind.value && kind.value !== card.kind) || (dept.value && dept.value !== card.department)
              || (group.value && !card.jaw_groups?.includes(group.value)))
            return "";
          const scope = cardScope(card);
          if (!G.matches(index[i], term)) return "";
          return `<button type="button" data-guide="${i}">
          ${icon(G.sections[card.kind][1])}<span>
          <small>${title(card.kind)} · ${scope}${card.sample ? " · 内置示例" : ""}</small>
          <b>${esc(card.title)}</b><small>${esc(card.subtitle)}</small></span>${icon("monitor-play")}
        </button>`;
        })
        .filter(Boolean);
      root.querySelector('[role="status"]').textContent = rows.length
        ? `共 ${rows.length} 条 · 点选后直接在大屏打开`
        : "没有匹配资料，可清除搜索词或调整筛选。";
      choices.innerHTML = rows.join("");
      choices.scrollTop = 0;
    }
    root.oninput = (e) => {
      if (e.target === kind && kind.value === "hospital") dept.value = "";
      if (e.target === dept && dept.value && kind.value === "hospital") kind.value = "";
      show();
    };
    choices.onclick = async (e) => {
      const button = e.target.closest("[data-guide]");
      if (!button || choices.inert) return;
      const item = all[+button.dataset.guide];
      choices.inert = true;
      try {
        await control("exhibit", undefined, undefined, {
          target: item.kind,
          detail: item.id,
          revision: live.revision,
          ...(group.value && item.jaw_groups?.includes(group.value) ? { jaw_group: group.value } : {}),
        });
        if (root.isConnected) modal.close();
      } catch (error) {
        root.querySelector('[role="alert"]').textContent = error.message;
      } finally {
        choices.inert = false;
      }
    };
    show();
  }

  async function edit() {
    const root = document.createElement("div");
    root.className = "he-board";
    main.append(root);
    const data = await api("hall");
    if (!root.isConnected) return;
    let config = G.copy(data.draft || data.live);
    const assignRefs = () =>
      config.cards.forEach((card, index) => {
        card.ref ??= index + 1;
        card.related ??= [];
      });
    assignRefs();
    let saving = false;
    const filters = { term: "", kind: "", dept: "" };
    const list = () => config.cards;
    function render() {
      delete root.dataset.dirty;
      const marks = [
        [0, "本机默认院标"],
        ...catalog.media
          .filter((m) => m.enabled && m.kind === "image")
          .map((m) => [m.id, (m.category || "素材") + " / " + m.name]),
      ];
      const samples = columns
        .map((key) => check("sample-" + key, title(key), config.samples.includes(key)))
        .join("");
      const add = columns.map((key) => {
        const count = list().filter((card) => card.kind === key).length;
        const hidden = list().filter((card) => card.kind === key && card.hidden).length;
        const noun = { cases: "案例", projects: "项目", doctors: "医生", hospital: "医院介绍" }[key];
        return press("new:" + key, `${icon(G.sections[key][1])}
          <span>新增${noun}<small>${count} 条院方资料${hidden ? " · 已停用 " + hidden : ""}${config.samples.includes(key) ? " · 含内置示例" : ""}</small></span>${icon("plus")}`);
      }).join("");
      function doctorTools(card, i) {
        if (card.kind !== "doctors") return "";
        const preview = card.hidden ? "" : `<a class="he-doctor-preview" target="_blank" rel="noopener"
          href="/assets/hall/index.html?draft#doctor-${card.ref}">预览</a>`;
        return preview + press("toggle:" + i, card.hidden ? "启用" : "停用", "flat");
      }
      const covers = list()
        .map(
          (card, i) => `<div class="he-entry" data-card="${i}">${thumb(card.media[0].id)}<div>
        <small>${title(card.kind)} · ${cardScope(card)} · ${card.media.length} 份素材</small>
        <h3>${esc(card.title)}${card.hidden ? tag("已停用") : ""}</h3><span>${esc([card.profile?.role, card.subtitle].filter(Boolean).join(" · "))}</span>
        ${card.profile ? `<small>${card.profile.topics.length} 个特色项目 · ${card.profile.credits.length} 条专业资历</small>` : ""}</div>
        <div class="actions">${press("open:" + i, "编辑")}${doctorTools(card, i)}${move(i, list().length)}</div></div>`,
        )
        .join("");
      root.innerHTML =
        bar(
          `<a class="he-preview" href="/assets/hall/index.html?draft" target="_blank" rel="noopener">${icon("external-link")} 预览${data.draft ? "已存草稿" : "当前版本"}</a>` +
            press("save", "保存草稿") +
            press("publish", "发布到播放端", "primary"),
        ) +
        `
       <div class="he-release">
         ${lines}
         <div class="he-command">
           <div class="he-summary">
             <h2>正式展厅</h2>
             ${statusLine(data.live)}
             <p>${!data.live.enabled
               ? "打开下方触屏入口，核对内容后发布。已有轮播与计划保持不变。"
               : (data.live.revision ? "已发布第 " + data.live.revision + " 版" : "当前使用内置示例") +
                 " · " + (data.draft ? "正在编辑草稿，尚未发布" : "保存草稿后可预览，不影响当前播放")}</p>
           </div>
           <div class="he-tools">${sampleLink()}</div>
         </div>
       </div>
       <section class="panel he-config">
         <div class="line"><h2>互动设置</h2>
         ${data.draft ? tag("已存草稿") : tag("当前配置")}</div>
         <form id="he-settings">
           ${check("enabled", "在自动轮播时显示触屏入口", config.enabled)}
           ${check("camera", "允许顾客主动开启摄像头", config.camera)}
           ${field("idle", "无人操作后退出（秒）", config.idle, "number", 'min="30" max="600" step="1"')}
           <div class="he-brand">
             <div>
               ${select("logo", "院标与标准字", marks, config.logo || 0)}
               ${check("original", "深色画面使用原色白底", config.original)}
             </div>
             <div class="he-brand-preview"><div class="he-original"></div><div class="he-reverse"></div></div>
             <small>从素材管理选择已授权的横版标识。透明单色图可自动反白，多色图请选原色白底。发布后用于展厅页眉与内置迎宾画面。</small>
           </div>
         </form>
         <small>镜头默认关闭。启用后，每次使用仍需顾客在大屏确认。仅在本机识别动作，结束体验后关闭镜头并清空面诊清单。</small>
         <div class="he-divider"></div>
         <h3>保留哪些内置内容</h3><div class="actions he-samples">${samples}</div>
         <small>内置案例、医生均为 AI 示意。关闭某栏内置内容前，请先添加该栏的院方资料。院方卡片会排在示例前面。</small>
         <div class="actions he-status">${data.draft ? tag("有未发布的草稿") + press("discard", "撤销草稿", "flat danger") : ""}
          <small class="he-dirty" role="status"></small></div>
         ${data.draft ? '<small class="he-review">发布会一并应用草稿中的所有改动。请先预览，逐项核对肖像授权、职称、学术任职和项目内容。</small>' : ""}
       </section>
       <section class="panel he-content">
         <div class="line"><h2>展示卡片　${list().length} / 130</h2>${btn("素材管理" + icon("chevron-right"), "nav", 1, "flat")}</div>
         <small>普通卡片 ${regularCount(list())} / 100，另有 30 个医生主页专用位置。</small>
         <div class="actions he-add">${add}</div>
         <p>可在医生卡片内上传已授权的形象照。请勿上传患者资料、病历或可识别的患者影像。</p>
         ${list().length ? "<p>当轮播素材对应多张卡片时，大屏优先打开排在最前的一张。</p>" : ""}
          <div class="he-filter" ${list().length ? "" : "hidden"}>
            <input type="search" aria-label="查找展示卡片" id="he-card-query" placeholder="搜索标题、科室或内容" maxlength="80">
            <select id="he-card-kind" aria-label="筛选栏目">${options([["", "全部栏目"], ...columns.map(k => [k, title(k)])], filters.kind)}</select>
            <select id="he-card-dept" aria-label="筛选科室">${options([["", "全部科室"], ...Object.entries(G.departments)], filters.dept)}</select>
            <button type="button" id="he-clear">清除筛选</button>
            <small role="status" id="he-match-count"></small>
          </div>
         <div class="he-list">${covers || "<small>还没有自定义卡片。可先预览内置内容，再添加院方审核过的资料。</small>"}</div>
       </section>`;
      root.querySelector("form").onsubmit = (e) => e.preventDefault();
      function previewMark() {
        const fields = root.querySelector("form").elements;
        const brand = { logo: +fields.logo.value, original: +fields.original.checked };
        G.wordmark(root.querySelector(".he-original"), brand, true);
        G.wordmark(root.querySelector(".he-reverse"), brand);
      }
      previewMark();
      const query = root.querySelector("#he-card-query");
      const kind = root.querySelector("#he-card-kind");
      const dept = root.querySelector("#he-card-dept");
      const entries = root.querySelectorAll(".he-list .he-entry");
      const index = list().map(card => G.searchable(card) + G.searchable([
        card.body, card.profile?.role, card.profile?.position,
        ...(card.profile?.topics || []).map(t => [t.title, t.subtitle].join(" ")),
        ...(card.profile?.credits || []).map(c => [c.org, c.role].join(" ")),
      ].join(" ")));
      query.value = filters.term;
      function filterCards() {
        dept.disabled = kind.value === "hospital";
        if (dept.disabled) dept.value = "";
        Object.assign(filters, { term: query.value, kind: kind.value, dept: dept.value });
        const filtering = !!(query.value.trim() || kind.value || dept.value);
        let matches = 0;
        entries.forEach((entry, i) => {
          const card = list()[i];
          entry.hidden = !!((kind.value && card.kind !== kind.value) ||
            (dept.value && card.department !== dept.value) || !G.matches(index[i], query.value));
          if (!entry.hidden) matches++;
          entry.querySelector('[data-he^="up:"]').disabled = filtering || i === 0;
          entry.querySelector('[data-he^="down:"]').disabled = filtering || i === entries.length - 1;
        });
        root.querySelector("#he-match-count").textContent =
          (matches ? "显示 " + matches + " / " + list().length + " 条" : "没有匹配的卡片") +
          (filtering ? " · 清除筛选后可调整全局顺序" : "");
        root.querySelector("#he-clear").disabled = !filtering;
      }
      query.oninput = kind.onchange = dept.onchange = filterCards;
      root.querySelector("#he-clear").onclick = () => {
        query.value = kind.value = dept.value = "";
        filterCards();
        query.focus();
      };
      filterCards();
      root.oninput = (event) => {
        if (event.target.closest(".he-filter")) return;
        root.dataset.dirty = "true";
        previewMark();
        root.querySelector(".he-dirty").textContent = "设置已变更，请先保存草稿再预览。";
        root.querySelector(".he-preview").hidden = true;
      };
    }
    function readSettings() {
      const form = root.querySelector("form");
      if (!form.reportValidity()) return false;
      config.enabled = +form.elements.enabled.checked;
      config.camera = +form.elements.camera.checked;
      config.logo = +form.elements.logo.value;
      config.original = +form.elements.original.checked;
      config.idle = form.elements.idle.valueAsNumber;
      config.samples = columns.filter((k) => root.querySelector('[name="sample-' + k + '"]').checked);
      return true;
    }
    async function store(action, cards = list()) {
      if (saving || !root.isConnected) return;
      saving = true;
      root.inert = true;
      try {
        const result = await api("hall", {
          edit: data.edit,
          action,
          config: { ...config, cards },
          approved: action === "publish",
        });
        if (!root.isConnected) return;
        data.edit = result.edit;
        config.cards = cards;
        if (action === "draft") data.draft = config;
        else {
          data.draft = null;
          if (action === "publish") data.live = { ...config, revision: result.edit };
          else {
            config = G.copy(data.live);
            assignRefs();
          }
        }
        render();
        toast(
          {
            draft: "已保存到草稿，播放端保持不变",
            discard: "草稿已撤销",
            publish: config.enabled ? "已发布到本地播放端" : "已关闭互动展厅",
          }[action],
        );
      } finally {
        root.inert = false;
        saving = false;
      }
    }
    root.onclick = handle(async (e) => {
      const cmd = e.target.closest("[data-he]")?.dataset.he;
      if (!cmd || saving) return;
      const [op, arg] = cmd.split(":");
      const i = Number(arg);
      if (op === "discard") {
        if (confirm("撤销全部展厅草稿和未保存设置，恢复当前发布版本？")) await store("discard");
        return;
      }
      if (!readSettings()) return;
      if (op === "save") return store("draft");
      if (op === "publish") {
        const message = (data.draft ? "草稿中的所有改动将一并发布。\n" : "") + (config.enabled
          ? "已核对医生身份、肖像与图片授权、职称、学术任职、项目内容及公开展示权限，并确认不含病历或可识别的患者影像。发布后会结束正在进行的互动。确认发布？"
          : "关闭播放端的互动入口并结束正在进行的互动？");
        if (confirm(message)) await store("publish");
        return;
      }
      const cards = G.copy(list());
      const unlink = (ref, department) => cards.forEach((c) => {
        c.related = c.related.filter((id) => id !== ref);
        // An edited project keeps its incoming topic links only within the same department.
        if (c.department !== department) {
          for (const topic of c.profile?.topics || []) if (topic.link === ref) topic.link = 0;
        }
      });
      if (op === "new" || op === "open") {
        if (op === "new" && cards.length >= 130) return toast("最多 130 张展示卡片");
        if (op === "new" && arg !== "doctors" && regularCount(cards) >= 100)
          return toast("普通卡片已满，剩余位置仅可用于医生主页");
        const index = op === "new" ? cards.length : i;
        const nextRef = Math.max(0, ...cards.map((c) => c.ref)) + 1;
        const initial = cards[index] || {
          kind: arg,
          department: "jaw",
          media: [],
          ref: nextRef,
          related: [],
        };
        return cardForm(initial, cards, async (card) => {
          if (!card.profile && regularCount(cards.filter(c => c.ref !== card.ref)) >= 100)
            throw Error("普通卡片已满。若要新增医生主页，请填写职称、职务、特色项目或专业资历。");
          unlink(card.ref, card.department);
          cards[index] = card;
          await store("draft", cards);
        });
      }
      if (op === "toggle") {
        cards[i].hidden = +!cards[i].hidden;
      } else if (op === "remove") {
        if (!confirm("从草稿移除此卡片和相关链接？素材库不受影响。")) return;
        unlink(cards[i].ref);
        cards.splice(i, 1);
      } else reorder(cards, i, op);
      await store("draft", cards);
    });
    render();
  }

  function reorder(items, index, op) {
    const j = index + (op === "up" ? -1 : 1);
    if (items[index] && items[j]) [items[index], items[j]] = [items[j], items[index]];
  }

  const profileRegions = { ...G.regions, face: "全脸", neck: "颈部", body: "身体" };
  const optional = (name, title, value, limit) =>
    `<label>${title}<input name="${name}" maxlength="${limit}" value="${esc(value)}"></label>`;
  function doctorFields(card) {
    const p = card.profile || {};
    const slider = (key, caption, fallback, min = 0, max = 100) =>
      `<label>${caption}<span data-value></span><input type="range" name="photo-${key}"
        min="${min}" max="${max}" value="${p[key] ?? fallback}" data-reset="${fallback}"></label>`;
    return `<div class="he-layout">
        ${check("doctor_enabled", "发布后展示这位医生", !card.hidden)}
        ${check("doctor_layout", "使用新版医生主页", !!card.profile || !card.media.length)}
      </div>
      <fieldset class="he-profile">
        <legend>身份与形象照</legend>
        <div class="fields">${optional("doctor_role", "职称", p.role, 32)}
          ${optional("doctor_position", "院内职务", p.position, 48)}</div>
        <div class="he-portrait">
          <div class="he-photo"><span>请添加形象照</span><img hidden decoding="async" alt="形象照预览"></div>
          <div class="he-sliders">
            <div><b>照片构图</b>${press("resetPhoto", "还原", "flat compact")}</div>
            ${slider("x", "水平焦点", 50)}${slider("y", "垂直焦点", 0)}${slider("scale", "缩放", 100, 70, 150)}
          </div>
        </div>
        <label>从素材库选择形象照<select name="doctor_photo"></select></label>
        <label>上传新形象照并设为封面<input type="file" accept=".jpg,.jpeg,.webp,.png" name="portrait_upload"></label>
        <small>请确认医生身份及肖像授权。选文件后立即上传到素材库，即使关闭窗口也会保留。更换只替换本卡第一张图片，不删除原文件。</small>
        <small class="he-photo-status" role="status"></small>
      </fieldset>`;
  }

  function doctorLists() {
    return `<fieldset class="he-profile">
        <legend>特色项目</legend>
        <small>按顺序在主页展示，建议选 3 个，最多 6 个。可另选同科室项目，保留详细资料入口。</small>
        <div class="he-topics"></div>
        ${press("topic-add", icon("plus") + "添加特色项目")}
      </fieldset>
      <fieldset class="he-profile">
        <legend>专业资历</legend>
        <small>最多 8 条。请核对机构全称、任职与有效期后再发布。</small>
        <div class="he-credits"></div>
        ${press("credit-add", icon("plus") + "添加专业资历")}
      </fieldset>`;
  }

  function profileEditor(form, initial, cards) {
    const fields = form.elements;
    const layout = fields.doctor_layout;
    const sections = [form.querySelector(".fields"), ...form.querySelectorAll(".he-profile"),
      form.querySelector("#he-attached").parentElement];
    const jump = form.querySelector(".he-jump");
    jump.onclick = (e) => {
      const el = e.target.closest("button");
      if (el) sections[+el.dataset.section].scrollIntoView({ block: "start" });
    };
    const projectOptions = () => [[0, "不关联其他项目"], ...cards
      .filter(c => c.kind === "projects" && c.department === fields.department.value)
      .map(c => [c.ref, c.title])];
    function updateLinks() {
      for (const link of form.querySelectorAll('[name="topic-link"]')) {
        link.innerHTML = options(projectOptions(), link.value);
      }
    }
    function updateLayout() {
      for (const section of form.querySelectorAll(".he-profile")) {
        section.disabled = section.hidden = !layout.checked;
      }
      for (const button of jump.children) button.hidden = sections[+button.dataset.section].hidden;
    }
    layout.onchange = updateLayout;
    updateLayout();
    const sliders = form.querySelectorAll(".he-sliders input");
    const photo = form.querySelector(".he-photo img");
    photo.onerror = () => {
      const src = photo.getAttribute("src");
      if (src?.endsWith("?doctor=card")) photo.src = src.split("?")[0];
    };
    function adjust() {
      for (const slider of sliders) slider.previousElementSibling.textContent = slider.value + "%";
      const focus = fields["photo-x"].value + "% " + fields["photo-y"].value + "%";
      photo.style.objectPosition = photo.style.transformOrigin = focus;
      photo.style.transform = "scale(" + fields["photo-scale"].value / 100 + ")";
    }
    for (const slider of sliders) slider.oninput = adjust;
    form.querySelector('[data-he="resetPhoto"]').onclick = () => {
      for (const slider of sliders) slider.value = slider.dataset.reset;
      adjust();
    };
    adjust();
    function entries(key, heading, max, initialRows, template) {
      const container = form.querySelector(".he-" + key + "s");
      const add = form.querySelector(`[data-he="${key}-add"]`);
      function insert(value) {
        container.insertAdjacentHTML("beforeend", `<section>
          <div class="he-row-heading"><b></b><div class="actions"></div></div>${template(value)}
        </section>`);
      }
      function renumber() {
        const count = container.childElementCount;
        add.disabled = count >= max;
        Array.from(container.children).forEach((row, i) => {
          row.querySelector("b").textContent = heading + " " + (i + 1);
          row.querySelector(".actions").innerHTML = move(i, count, key + "-");
        });
      }
      for (const value of initialRows || []) insert(value);
      renumber();
      add.onclick = () => {
        if (add.disabled) return;
        insert({});
        renumber();
        container.lastElementChild.querySelector("input").focus();
      };
      container.onclick = (event) => {
        const cmd = event.target.closest("[data-he]")?.dataset.he;
        if (!cmd) return;
        const [op, index] = cmd.slice(key.length + 1).split(":");
        const row = container.children[+index];
        if (op === "remove") row.remove();
        else if (op === "up") row.previousElementSibling?.before(row);
        else row.nextElementSibling?.after(row);
        renumber();
        if (row.isConnected) row.scrollIntoView({ block: "nearest" });
      };
      return () => Array.from(container.children, row =>
        Object.fromEntries(Array.from(row.querySelectorAll("[name]"), el => {
          const part = el.name.slice(key.length + 1);
          return [part, part === "link" ? +el.value : el.value.trim()];
        })));
    }
    const topics = entries("topic", "项目", 6, initial.profile?.topics, item => `
      <div class="fields">
        ${field("topic-title", "项目名称", item.title, "text", 'maxlength="32"')}
        ${select("topic-region", "部位示意", Object.entries(profileRegions), item.region || "face")}
      </div>
      ${optional("topic-subtitle", "副标题（选填）", item.subtitle, 60)}
      <label>项目介绍<textarea required rows="2" name="topic-body" maxlength="400">${esc(item.body)}</textarea></label>
      ${optional("topic-question", "面诊问题（选填）", item.question, 80)}
      ${select("topic-link", "关联项目（选填）", projectOptions(), item.link || 0)}`);
    const credits = entries("credit", "资历", 8, initial.profile?.credits, item => `
      <div class="fields">
        ${field("credit-org", "机构或资历名称", item.org, "text", 'maxlength="70"')}
        ${optional("credit-role", "任职或说明（选填）", item.role, 32)}
      </div>`);
    function read(singlePortrait) {
      if (!layout.checked) return;
      const profile = {
        role: fields.doctor_role.value.trim(), position: fields.doctor_position.value.trim(),
        x: +fields["photo-x"].value, y: +fields["photo-y"].value, scale: +fields["photo-scale"].value,
        topics: topics(), credits: credits(),
      };
      // A basic image/video gallery remains a gallery until profile details are entered.
      if (singlePortrait || profile.role || profile.position || profile.topics.length || profile.credits.length ||
          profile.x !== 50 || profile.y || profile.scale !== 100 || initial.profile) return profile;
    }
    return { updateLinks, read };
  }

  function cardForm(initial, cards, save) {
    const { kind } = initial;
    const doctor = kind === "doctors";
    const media = G.copy(initial.media);
    const byName = new Intl.Collator("zh-CN", { numeric: true });
    let available, searchIndex, groups;
    const indexMedia = () => {
      available = catalog.media.filter((m) => m.enabled)
        .sort((a, b) => byName.compare(a.name, b.name) || a.id - b.id);
      searchIndex = new Map(available.map(m => [m.id, G.searchable([m.name, m.tags, m.category].join(" "))]));
      groups = [...new Set(available.map((m) => m.category))];
    };
    const groupOptions = () => [["", "全部"], ...groups.map((f, i) => [i + 1, f || "未分类"])];
    indexMedia();
    dialog(
      title(kind) + " · " + (media.length ? "编辑" : "新增"),
      `
      <form id="he-card" class="${doctor ? "he-doctor" : ""}">
        ${doctor ? `<div class="he-jump" role="group" aria-label="医生卡片快速定位">
          ${["基础", "形象", "项目", "资历", "素材"].map((label, i) =>
            `<button type="button" data-section="${i}">${label}</button>`).join("")}</div>` : ""}
        <div class="${kind === "hospital" ? "" : "fields"}">
          ${kind === "hospital" ? "" : select("department", "科室", Object.entries(G.departments), initial.department)}
          ${field("title", doctor ? "医生姓名" : "标题", initial.title, "text", 'maxlength="32"')}
        </div>
        ${kind === "hospital" ? "" : `<fieldset class="he-jaw-groups" hidden disabled>
          <legend>颌面外科子分类</legend>
          <div>${jawGroups.map(([id, label]) => `<label class="check">
            <input type="checkbox" name="jaw_groups" value="${id}" ${initial.jaw_groups?.includes(id) ? "checked" : ""}>${label}
          </label>`).join("")}</div>
          <small>可多选。留空时仍在颌面外科展示。</small>
        </fieldset>`}
        ${field("subtitle", doctor ? "主攻方向" : "副标题", initial.subtitle, "text", 'maxlength="60"')}
        ${doctor ? doctorFields(initial) : ""}
        ${
          kind === "projects"
            ? `<div><h3>看图找项目 · 关联部位</h3><small>可多选。留空时仅在项目目录展示。</small>
          <div class="actions">${Object.entries(G.regions)
            .map(([key, label]) => check("region-" + key, label, initial.regions?.includes(key)))
            .join("")}</div></div>`
            : ""
        }
        <label>${doctor ? "医生介绍" : "内容介绍"}<textarea required name="body" rows="3" maxlength="400">${esc(initial.body)}</textarea></label>
        <label>可加入面诊清单的问题（选填）<input name="question" maxlength="80" value="${esc(initial.question)}"></label>
        ${doctor ? doctorLists() : ""}
        ${
          kind === "hospital"
            ? ""
            : `<details class="he-links"><summary>关联科室资料 · <span></span></summary>
           <small>两张卡片可以互相跳转。仅勾选院方确认有关联的资料。变更科室会清除原有链接。</small>
           <div></div></details>`
        }
        <div>
          <h3>关联图片和视频　<span id="he-count"></span></h3>
          <small>${doctor ? "新版主页用第一张图片作形象照。可在下方补充介绍视频和其他素材。" : "第一份为封面。前两份都是图片时，顾客可并排或滑动对照。"}</small>
          <div id="he-attached"></div>
        </div>
        <div class="he-source">
          <div class="fields">${select("folder", "素材文件夹", groupOptions(), "")}
          <label>筛选素材<input type="search" name="filter" placeholder="输入素材名"></label></div>
          <div id="he-files"></div>
          <div class="actions">${press("folder", "批量加入筛选结果")}<small>按名称排序，跳过重复</small></div>
        </div>
        ${doctor ? '<div class="he-card-save">' : ""}
        <div id="he-alert" role="alert" class="danger"></div>
        <button type="submit" class="primary">保存卡片到草稿</button>
        ${doctor ? "</div>" : ""}
      </form>`,
    );
    const form = modal.querySelector("form");
    modal.addEventListener("close", () => {
      if (!modal.open && form.isConnected) modal.replaceChildren();
    }, { once: true });
    const alert = form.querySelector("#he-alert");
    const editor = doctor ? profileEditor(form, initial, cards) : null;
    const folder = form.elements.folder;
    const query = form.elements.filter;
    const submit = form.querySelector('[type="submit"]');
    const relations = form.querySelector(".he-links");
    const chosenLinks = new Set(
      cards
        .filter((c) => c.related.includes(initial.ref) || initial.related.includes(c.ref))
        .map((c) => c.ref),
    );
    const matches = () =>
      cards.filter((c) => c.department === form.elements.department.value && c.kind !== kind);
    function renderLinks() {
      const options = matches();
      relations.querySelector("div").innerHTML =
        options
          .map((card) =>
            check(
              "linked-" + card.ref,
              [title(card.kind), jawLabels(card), esc(card.title)].filter(Boolean).join(" · "),
              chosenLinks.has(card.ref),
            ),
          )
          .join("") || "<small>请先在同科室添加其他栏目的展示卡片。</small>";
      const measure = () =>
        (relations.querySelector("summary span").textContent =
          "已选 " + relations.querySelectorAll("input:checked").length + " / " + options.length);
      relations.onchange = measure;
      measure();
    }
    if (relations) {
      const groupField = form.querySelector(".he-jaw-groups");
      const updateDepartment = () => {
        groupField.hidden = groupField.disabled = form.elements.department.value !== "jaw";
        if (groupField.disabled) {
          for (const input of groupField.elements) input.checked = false;
        }
        renderLinks();
        editor?.updateLinks();
      };
      form.elements.department.onchange = updateDepartment;
      updateDepartment();
    }
    const selection = () =>
      available
        .filter(
          (m) =>
            (!folder.value || m.category === groups[Number(folder.value) - 1]) &&
            G.matches(searchIndex.get(m.id), query.value),
        );
    const chosen = (m) => media.some((item) => m.id === item.id);
    const showChoices = () => {
      const choices = selection();
      form.querySelector("#he-files").innerHTML =
        choices
          .map((m) =>
            press(
              "pick:" + m.id,
              thumb(m.id) +
                `<span>${esc(m.name)}<small>${m.kind === "video" ? "视频" : "图片"} · ${esc(m.category || "未分类")}</small></span>${icon(chosen(m) ? "check" : "plus")}`,
              "he-pick",
              chosen(m),
            ),
          )
          .join("") || "<small>没有匹配的可用素材。请先在素材管理上传并启用。</small>";
      form.querySelector('[data-he="folder"]').disabled = !choices.some((m) => !chosen(m));
    };
    const show = () => {
      if (doctor) {
        const first = find(available, media[0]?.id);
        const photo = form.querySelector(".he-photo img");
        const current = first?.kind === "image" ? first.id : 0;
        form.elements.doctor_photo.value = String(current);
        photo.hidden = !current;
        photo.previousElementSibling.hidden = !!current;
        if (!current) photo.removeAttribute("src");
        else {
          const original = `/media/${current}`;
          if (photo.getAttribute("src")?.split("?")[0] !== original) photo.src = original + "?doctor=card";
        }
      }
      form.querySelector("#he-count").textContent = media.length + " / 12";
      form.querySelector("#he-attached").innerHTML = media
        .map((m, i) => {
          const name = find(available, m.id)?.name || "素材已不可用，请移除";
          return `<div class="he-entry">${thumb(m.id)}
          <label>${i + 1}. ${esc(name)}
            <input maxlength="24" data-caption="${i}" placeholder="画面标签（选填）" value="${esc(m.caption)}">
          </label><div class="actions">${move(i, media.length)}</div></div>`;
        })
        .join("");
      showChoices();
    };
    if (doctor) {
      const picker = form.elements.doctor_photo;
      const input = form.elements.portrait_upload;
      const message = form.querySelector(".he-photo-status");
      const refreshPicker = () => {
        const images = available.filter(m => m.kind === "image").map(m =>
          [m.id, (m.category || "未分类") + " / " + m.name]);
        picker.innerHTML = '<option disabled value="0">选择已授权的图片</option>' + options(images);
      };
      const replaces = () => find(available, media[0]?.id)?.kind === "image";
      const full = () => !replaces() && media.length >= 12;
      function usePhoto(id) {
        const selected = find(media, id);
        if (!selected && full()) {
          message.textContent = "本卡已有 12 份素材，请先移除一份。";
          show();
          return;
        }
        if (selected) media.splice(media.indexOf(selected), 1);
        if (replaces() && !selected) media.shift();
        media.unshift(selected || { id, caption: "" });
        message.textContent = "已选为形象照，保存卡片后生效。";
        show();
      }
      refreshPicker();
      picker.onchange = () => usePhoto(+picker.value);
      input.onchange = async () => {
        const file = input.files[0];
        if (!file) return;
        input.value = "";
        if (full()) {
          message.textContent = "本卡已有 12 份素材，请先移除一份。";
          return;
        }
        if (!/\.(?:png|webp|jpe?g)$/i.test(file.name) || !file.size || file.size > catalog.limit) {
          message.textContent = "请选择 JPG、PNG 或 WebP 图片，单个文件不超过 " + size(catalog.limit);
          return;
        }
        const epoch = sessionEpoch;
        const active = () => form.isConnected && modal.open && sessionEpoch === epoch;
        const body = new FormData();
        body.append("file", file);
        body.append("category", "医生形象照");
        form.inert = true;
        message.textContent = "正在上传形象照…";
        try {
          const response = await fetch("/api/media", {
            method: "POST", headers: { "X-Display": "1" }, body, signal: G.deadline(120000),
          });
          const result = await response.json();
          if (!active()) return;
          if (!response.ok || !result.id) {
            message.textContent = result.error || "上传失败，请检查图片后重试。";
            return;
          }
          const next = await loadCatalog(8);
          if (!active()) return;
          const group = groups[+folder.value - 1];
          catalog = next;
          indexMedia();
          folder.innerHTML = options(groupOptions(), groups.indexOf(group) + 1);
          refreshPicker();
          if (find(available, result.id)?.kind === "image") usePhoto(result.id);
          else {
            show();
            message.textContent = "这张照片暂不可用，请在素材管理中核对。";
          }
        } catch {
          if (active()) message.textContent = "未能确认上传结果，请先在素材库核对，以免重复上传。";
        } finally {
          form.inert = false;
        }
      };
    }
    folder.onchange = query.oninput = showChoices;
    form.oninput = (e) => {
      if (e.target.hasAttribute("data-caption")) media[+e.target.dataset.caption].caption = e.target.value;
      alert.textContent = "";
    };
    form.onclick = (e) => {
      const cmd = e.target.closest("[data-he]")?.dataset.he;
      if (!cmd) return;
      const [op, arg] = cmd.split(":");
      alert.textContent = "";
      if (op === "remove") media.splice(+arg, 1);
      else if (op === "up" || op === "down") reorder(media, +arg, op);
      else if (op === "folder" || op === "pick") {
        const additions = (op === "folder" ? selection() : [find(available, +arg)]).filter(
          (m) => m && !chosen(m),
        );
        if (media.length + additions.length > 12) {
          alert.textContent = "每张卡片最多 12 份素材，请缩小选择范围。";
          alert.scrollIntoView({ block: "nearest" });
          return;
        }
        for (const m of additions) media.push({ id: m.id, caption: "" });
      } else return;
      show();
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (!media.length) {
        alert.textContent = "请关联至少一份素材。";
        return;
      }
      const firstImage = find(available, media[0].id)?.kind === "image";
      const profile = editor?.read(firstImage && media.length === 1);
      if (profile && !firstImage) {
        alert.textContent = "请为医生主页选择形象照，并确保第一份素材是图片。";
        return;
      }
      if (initial.profile && !profile && !confirm("改为普通图文卡片将移除该医生的职称、职务、构图、特色项目和专业资历。确认保存？")) return;
      const fields = new FormData(form);
      const { department = "", title, subtitle, body, question } = Object.fromEntries(fields);
      submit.disabled = true;
      form.inert = true;
      try {
        const regions = Object.keys(G.regions).filter((key) => form.elements["region-" + key]?.checked);
        const related = relations
          ? matches()
              .filter((c) => form.elements["linked-" + c.ref].checked)
              .map((c) => c.ref)
          : [];
        await save({
          kind,
          department,
          ...(department === "jaw" ? { jaw_groups: fields.getAll("jaw_groups") } : {}),
          title,
          subtitle,
          body,
          question: question.trim(),
          media,
          regions,
          ...(profile ? { profile } : {}),
          ...(doctor && !form.elements.doctor_enabled.checked ? { hidden: 1 } : {}),
          ref: initial.ref,
          related,
        });
        if (form.isConnected) modal.close();
      } catch (error) {
        alert.textContent = error.message;
      } finally {
        submit.disabled = false;
        form.inert = false;
      }
    };
    show();
    modal.scrollTop = 0;
  }
  return { edit, controls, title, routes, guide, sampleLink };
})();
