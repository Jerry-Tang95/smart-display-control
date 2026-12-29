// One directory for touch and keyboard, built only from the current mount's catalog.
window.Guangda.finder = function (main, view, catalog, recent, open) {
  "use strict";
  const G = window.Guangda;
  const { h, icon, photo } = G.ui;
  const kinds = G.defaults.samples;
  const entries = kinds.flatMap((kind) => catalog[kind]);
  const searchText = new Map(entries.map((card) => [card, G.searchable(card)]));
  const choices = (field, title, labels) =>
    `<div class="gf-options" role="group" aria-label="${title}">
      ${Object.entries(labels).map(([key, label]) =>
        `<button type="button" data-field="${field}" data-choice="${key}">${label}</button>`
      ).join("")}
    </div>`;
  main.innerHTML = `<section class="gf-directory" aria-label="展厅资料目录">
    <div class="gf-toolbar">
      <h1>查找资料</h1>
      <label class="gf-search">${icon("search")}
        <input type="search" placeholder="输入项目、医生或关键词" aria-label="搜索展厅资料"
          maxlength="64" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="search">
      </label>
      <button type="button" data-find="reset">${icon("rotate-ccw")}重置</button>
    </div>
    <div class="gf-options-box">
      ${choices("kind", "按栏目筛选", { "": "全部栏目", ...Object.fromEntries(kinds.map(k => [k, G.sections[k][0]])) })}
      ${choices("dept", "按科室筛选", { "": "全部科室", ...G.departments })}
      ${choices("groupFilter", "按颌面子分类筛选", { "": "全部分类", ...G.jawGroups })}
    </div>
    <div class="gf-summary">
      <span role="status"></span>
      <div>
        <button type="button" data-find="recent">${icon("history")}本轮浏览 · ${recent.length}</button>
        <button type="button" data-find="clear">清除记录</button>
      </div>
    </div>
    <div class="gf-results" aria-label="查找结果"></div>
  </section>`;
  const root = main.firstElementChild;
  const q = (selector) => root.querySelector(selector);
  const input = q("input");
  const results = q(".gf-results");
  const recentButton = q('[data-find="recent"]');
  input.value = view.term || "";
  let shown;
  function draw() {
    if (!recent.length) view.recent = false;
    const group = view.groupFilter;
    q('[data-field="groupFilter"]').parentElement.hidden = view.dept !== "jaw";
    q('[data-field="dept"]').parentElement.hidden = view.kind === "hospital";
    root.querySelectorAll("[data-field]").forEach((button) => {
      button.setAttribute("aria-pressed", (view[button.dataset.field] || "") === button.dataset.choice);
    });
    recentButton.hidden = !recent.length;
    recentButton.setAttribute("aria-pressed", !!view.recent);
    q('[data-find="clear"]').hidden = !view.recent;
    shown = (view.recent ? recent : entries).filter((card) =>
      (!view.kind || view.kind === card.kind) && (!view.dept || view.dept === card.department)
      && (!group || card.jaw_groups?.includes(group)) && G.matches(searchText.get(card), input.value));
    q('[role="status"]').textContent = (view.recent ? "本轮浏览" : "共") + " " + shown.length + " 条";
    results.innerHTML = shown.length ? shown.map((card, i) => {
      const kind = G.sections[card.kind][0];
      const dept = G.departments[card.department];
      const source = card.sample ? (card.kind === "doctors" ? "AI 虚拟人物" :
        card.kind === "hospital" ? "AI 意境图" : "AI 示意") : "院方资料";
      return `<button type="button" class="gf-result" data-result="${i}">
        ${photo(card.media[0], "", "", true)}
        <span class="gf-copy"><small>${[kind, dept, source].filter(Boolean).join(" · ")}</small>
          <strong>${h(card.title)}</strong><span>${h([card.profile?.role, card.specialist, card.subtitle].filter(Boolean).join(" · "))}</span></span>
        ${icon("chevron-right")}
      </button>`;
    }).join("") : `<div class="gf-empty"><p>没有匹配资料</p>
       <button type="button" data-find="reset" class="g-pill gold">清除筛选，查看全部</button></div>`;
    results.scrollTop = 0;
  }
  function select(index) {
    if (!shown[index]) return;
    view.focused = shown[index];
    open(shown[index]);
  }
  input.oninput = () => {
    view.term = input.value;
    draw();
  };
  input.onkeydown = (event) => {
    if (event.isComposing) return;
    if (event.key === "Escape" && input.value) {
      event.preventDefault();
      input.value = "";
      input.oninput();
    } else if (event.key === "Enter" && shown.length === 1) {
      event.preventDefault();
      select(0);
    }
  };
  root.onclick = (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    const { field, choice, result, find } = button.dataset;
    if (result !== undefined) return select(+result);
    if (field) {
      view[field] = choice;
      if (view.kind === "hospital") view.dept = "";
      if (view.dept !== "jaw") view.groupFilter = "";
    } else if (find === "recent") view.recent = !view.recent;
    else if (find === "clear") recent.length = 0;
    else if (find === "reset") {
      view.kind = view.dept = view.groupFilter = view.term = input.value = "";
      view.recent = false;
    } else return;
    draw();
  };
  draw();
  const matching = shown.indexOf(view.focused);
  if (matching >= 0) {
    const previous = results.children[matching];
    previous.classList.add("gf-return");
    previous.focus({ preventScroll: true });
  }
};
