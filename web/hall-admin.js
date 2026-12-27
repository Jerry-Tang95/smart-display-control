// Loaded before admin.js. These functions use the existing admin API and permission checks.
const hallAdmin = (() => {
  "use strict";
  const G = window.Guangda;
  const columns = G.defaults.samples;
  const jawGroups = Object.entries(G.jawGroups || {});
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
        const noun = { cases: "案例", projects: "项目", doctors: "医生", hospital: "医院介绍" }[key];
        return press("new:" + key, `${icon(G.sections[key][1])}
          <span>新增${noun}<small>${count} 条院方资料${config.samples.includes(key) ? " · 含内置示例" : ""}</small></span>${icon("plus")}`);
      }).join("");
      const covers = list()
        .map(
          (card, i) => `<div class="he-entry" data-card="${i}">${thumb(card.media[0].id)}<div>
        <small>${title(card.kind)} · ${cardScope(card)} · ${card.media.length} 份素材</small>
        <h3>${esc(card.title)}</h3><span>${esc(card.subtitle)}</span></div>
        <div class="actions">${press("open:" + i, "编辑")}${move(i, list().length)}</div></div>`,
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
       </section>
       <section class="panel he-content">
         <div class="line"><h2>展示卡片　${list().length} / 100</h2>${btn("素材管理" + icon("chevron-right"), "nav", 1, "flat")}</div>
         <div class="actions he-add">${add}</div>
         <p>请先上传已授权图片或视频。请勿上传患者资料、病历或可识别的患者影像。</p>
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
      const index = list().map(card => G.searchable(card) + G.searchable(card.body || ""));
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
        const message = config.enabled
          ? "已核对医生身份、图片授权、内容真实性及公开展示权限，并确认不含病历或可识别的患者影像。发布后会结束正在进行的互动。确认发布？"
          : "关闭播放端的互动入口并结束正在进行的互动？";
        if (confirm(message)) await store("publish");
        return;
      }
      const cards = G.copy(list());
      const unlink = (ref) => cards.forEach((c) => (c.related = c.related.filter((id) => id !== ref)));
      if (op === "new" || op === "open") {
        if (op === "new" && cards.length >= 100) return toast("最多 100 张展示卡片");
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
          unlink(card.ref);
          cards[index] = card;
          await store("draft", cards);
        });
      }
      if (op === "remove") {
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

  function cardForm(initial, cards, save) {
    const { kind } = initial;
    const doctor = kind === "doctors";
    const media = G.copy(initial.media);
    const byName = new Intl.Collator("zh-CN", { numeric: true });
    const available = catalog.media.filter((m) => m.enabled)
      .sort((a, b) => byName.compare(a.name, b.name) || a.id - b.id);
    const searchIndex = new Map(available.map(m => [m.id, G.searchable([m.name, m.tags, m.category].join(" "))]));
    const groups = [...new Set(available.map((m) => m.category))];
    dialog(
      title(kind) + " · " + (media.length ? "编辑" : "新增"),
      `
      <form id="he-card">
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
        ${field("subtitle", doctor ? "经院方核对的职称与方向" : "副标题", initial.subtitle, "text", 'maxlength="60"')}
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
        ${
          kind === "hospital"
            ? ""
            : `<details class="he-links"><summary>关联科室资料 · <span></span></summary>
           <small>两张卡片可以互相跳转。仅勾选院方确认有关联的资料。变更科室会清除原有链接。</small>
           <div></div></details>`
        }
        <div>
          <h3>关联图片和视频　<span id="he-count"></span></h3>
          <small>第一份为封面。前两份都是图片时，顾客可并排或滑动对照。</small>
          <div id="he-attached"></div>
        </div>
        <div class="he-source">
          <div class="fields">${select("folder", "素材文件夹", [["", "全部"], ...groups.map((f, i) => [i + 1, f || "未分类"])], "")}
          <label>筛选素材<input type="search" name="filter" placeholder="输入素材名"></label></div>
          <div id="he-files"></div>
          <div class="actions">${press("folder", "批量加入筛选结果")}<small>按名称排序，跳过重复</small></div>
        </div>
        <div id="he-alert" role="alert" class="danger"></div>
        <button type="submit" class="primary">保存卡片到草稿</button>
      </form>`,
    );
    const form = modal.querySelector("form");
    const alert = form.querySelector("#he-alert");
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
      else {
        const additions = (op === "folder" ? selection() : [find(available, +arg)]).filter(
          (m) => m && !chosen(m),
        );
        if (media.length + additions.length > 12) {
          alert.textContent = "每张卡片最多 12 份素材，请缩小选择范围。";
          alert.scrollIntoView({ block: "nearest" });
          return;
        }
        for (const m of additions) media.push({ id: m.id, caption: "" });
      }
      show();
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (!media.length) {
        alert.textContent = "请关联至少一份素材。";
        return;
      }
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
  }
  return { edit, controls, title, routes, guide, sampleLink };
})();
