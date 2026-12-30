function renderLetters() {
  const skins = ["橄榄金印", "桃粉心笺", "青瓷丝带", "航空来信"];
  const kinds = ["医院寄语", "员工祝福", "顾客留言"];
  const states = ["全部", "待审核", "已发布", "草稿", "已撤下", "未通过", "仅院内查看"];
  const root = document.createElement("section");
  root.className = "letters-admin";
  let state = catalog, filter = "全部", saving = false, polling = false;

  root.innerHTML = bar(`
    <div class="actions letter-toggles">
      ${check("enabled", "启用寄语", state.enabled)}
      ${check("tapMode", "点击显示", state.tapMode)}
      ${check("falling", "轮播时飘落信封", state.falling)}
    </div>
    <button class="primary" data-letter="add">${icon("plus")}新增寄语</button>`) + `
    <p class="muted letter-help"></p>
    <p class="letter-warning" role="alert"></p>
    <section class="panel">
      <div class="line">
        <h2>信封样式</h2><span class="muted gap"></span>
        <button class="primary" data-letter="apply">应用到轮播</button>
      </div>
      <div class="letter-skins" role="radiogroup" aria-label="信封样式">
        ${skins.map((name, i) => `
          <label data-letter-skin="${i}">
            <input type="radio" name="skin" value="${i}">
            <span class="letter-sample"></span>${name}
          </label>`).join("")}
      </div>
    </section>
    <section class="panel">
      <div class="actions letter-filters">
        ${states.map(name => `<button data-filter="${name}"></button>`).join("")}
        <select aria-label="寄语类型">
          <option value="">全部类型</option>${options(kinds.map(kind => [kind, kind]))}
        </select>
      </div>
      <table aria-label="寄语列表">
        <thead><tr><th>类型</th><th>寄语内容</th><th>状态</th><th>操作</th></tr></thead>
        <tbody></tbody>
      </table>
    </section>`;
  main.append(root);
  const type = root.querySelector("select");
  const controls = root.querySelectorAll("input[type=checkbox]");
  const apply = root.querySelector('[data-letter="apply"]');
  const selected = () => +root.querySelector('input[name="skin"]:checked').value;
  const warning = root.querySelector(".letter-warning");

  function row(item) {
    const [kind, title, text, author] = item.data;
    const button = (key, name) => `<button data-letter="${key}">${name}</button>`;
    const actions = [];
    if (kind !== "顾客留言") actions.push(button("edit", "编辑"));
    if (item.status === "待审核") actions.push(button("review", "审核"));
    else if (item.status === "已发布") actions.push(button("remove", "撤下"));
    else if (["草稿", "已撤下"].includes(item.status)) actions.push(button("publish", "发布"));
    else actions.push(button("view", "查看"));
    return `<tr data-record="${item.id}">
      <td>${esc(kind)}</td>
      <td><small>${esc(title)}　·　${esc(author)}　·　${date(item.created)}</small>
        <p>${item.status === "仅院内查看" ? "顾客选择不公开，点击「查看」阅读原文。" : esc(text)}</p>
      </td>
      <td data-state="${esc(item.status)}">${tag(item.status)}</td>
      <td><div class="actions">${actions.join("")}</div></td>
    </tr>`;
  }

  function drawList() {
    const rows = state.records.filter(item => !type.value || type.value === item.data[0]);
    for (const button of root.querySelectorAll("[data-filter]")) {
      const name = button.dataset.filter;
      const count = name === "全部" ? rows.length : rows.filter(item => item.status === name).length;
      button.textContent = name + " " + count;
      button.setAttribute("aria-pressed", name === filter);
    }
    root.querySelector("tbody").innerHTML = rows
      .filter(item => filter === "全部" || item.status === filter)
      .map(row).join("") || '<tr><td colspan="4" class="muted">此筛选条件下暂无寄语</td></tr>';
  }

  function display(next) {
    if (!root.isConnected) return;
    // A pending style choice is local until the administrator applies it.
    if (!root.querySelector('input[name="skin"]:checked') || state.skin !== next.skin)
      root.querySelectorAll('input[name="skin"]')[next.skin].checked = true;
    state = next;
    root.querySelector(".line .muted").textContent = "当前使用「" + skins[state.skin] + "」";
    apply.disabled = selected() === state.skin;
    for (const input of controls) {
      input.checked = state[input.name];
      input.disabled = !state.enabled && input.name !== "enabled";
    }
    root.querySelector(".letter-help").textContent = !state.enabled
      ? "寄语已关闭，轮播不显示信封和寄语入口。已保存的内容及设置会保留。"
      : "开启「点击显示」后，轮播默认隐藏「寄语」和「写留言」。轻触画面空白处显示，再点一次或等待 5 秒后隐藏。";
    drawList();
  }

  // A new visitor message need not invalidate a review already in progress.
  // Never apply a decision to a changed record or overwrite another editor's settings.
  async function save(change, item) {
    if (saving) return;
    saving = root.inert = true;
    try {
      for (let attempt = 0; ; attempt++) {
        if (item && JSON.stringify(find(state.records, item.id)) !== JSON.stringify(item))
          throw Error("这封信已被其他管理员更新，请关闭后重新核对。");
        try {
          const next = await api("letters", { ...change, version: state.version });
          if (!root.isConnected) return;
          // A decision should leave the reviewer in the same filtered queue.
          if (change.status && item?.status !== "待审核") {
            type.value = "";
            filter = change.status;
          }
          display(next);
          return;
        } catch (error) {
          if (error.status !== 409 || attempt || !root.isConnected) throw error;
          const latest = await api("letters");
          if (!root.isConnected) return;
          const conflict = change.action === "settings" &&
            ["enabled", "falling", "tapMode", "skin"].some(key => state[key] !== latest[key]);
          display(latest);
          if (conflict) throw Error("寄语设置已更新，请核对后重新操作。");
        }
      }
    } finally {
      saving = root.inert = false;
    }
  }

  async function update(key, value) {
    const {enabled, falling, tapMode, skin} = state;
    try {
      await save({action: "settings", enabled, falling, tapMode, skin, [key]: value});
      if (root.isConnected) toast(key === "skin" ? "信封样式已应用到轮播" : "寄语设置已保存");
    } catch (error) {
      display(state);
      toast(error.message);
    }
  }

  function openLetter(mode, item) {
    const editing = mode === "edit" || mode === "add";
    // Keep the same key for this form even after an uncertain network result.
    const requestId = mode === "add" ? Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("") : undefined;
    const published = item?.status === "已发布";
    const [kind, title, text, author] = item?.data || ["医院寄语", "给今天到院的你", "", "广大医院"];
    const headings = {add: "新增寄语", edit: "编辑寄语", review: "审核顾客留言",
      remove: "撤下寄语", publish: "发布寄语", view: "顾客留言"};
    const tips = {
      review: "顾客已同意匿名展示。请核对原文，涉及个人信息、病情或疗效的留言不予公开。",
      remove: "撤下后，这封信将从轮播中移除。",
      publish: "发布后，启用寄语时顾客可在轮播中读到这封信。",
      view: item?.status === "仅院内查看" ? "顾客选择仅院内查看，不能公开展示。" : "此留言未通过审核。",
    };
    const preview = `<div class="letter-paper">
      <strong>${esc(title)}</strong><p>${esc(text)}</p><div>${esc(author)}</div>
    </div>`;
    const fields = editing ? `
      ${select("kind", "类型", kinds.slice(0, 2).map(k => [k, k]), kind)}
      ${field("title", "标题", title, "text", 'data-limit="20"')}
      <label>正文<textarea name="text" rows="4" data-limit="120" required>${esc(text)}</textarea></label>
      ${field("author", "落款", author, "text", 'data-limit="16"')}
      <details><summary>预览寄语</summary>${preview}</details>`
      : preview + `<p class="muted">${tips[mode]}</p>`;
    const submit = (value, label, cls = "") => `<button value="${value}" class="${cls}">${label}</button>`;
    const buttons = [];
    if (editing && !published) buttons.push(submit("草稿", "保存草稿"));
    if (mode === "review") buttons.push(submit("未通过", "不通过"));
    if (mode === "remove") buttons.push(submit("已撤下", "确认撤下", "primary"));
    else if (mode !== "view") {
      const label = editing ? (published ? "保存并更新" : "发布到轮播")
        : mode === "review" ? "通过并发布" : "确认发布";
      buttons.push(submit("已发布", label, "primary"));
    }
    dialog(headings[mode], `<form class="letter-editor">
      ${fields}<p class="letter-warning" role="alert"></p>
      <div class="actions">${btn(mode === "view" ? "关闭" : "取消", "close")}${buttons.join("")}</div>
    </form>`);
    const form = modal.querySelector("form");
    const inputs = form.elements;
    if (editing) {
      function updatePreview(event) {
        if (event.isComposing) return;
        // Native maxlength counts UTF-16 units. Match the server's code points
        // and keep any text following the caret intact when pasting in the middle.
        const input = event.target;
        const limit = +input.dataset.limit;
        if (limit && input.value.length > limit) {
          const excess = Array.from(input.value).length - limit;
          if (excess > 0) {
            const end = input.selectionEnd;
            const kept = Array.from(input.value.slice(0, end)).slice(0, -excess).join("");
            input.setRangeText("", kept.length, end, "end");
          }
        }
        if (event.target === inputs.kind && ["广大医院", "接待台员工"].includes(inputs.author.value))
          inputs.author.value = inputs.kind.value === "医院寄语" ? "广大医院" : "接待台员工";
        const paper = form.querySelector(".letter-paper");
        paper.querySelector("strong").textContent = inputs.title.value.trim();
        paper.querySelector("p").textContent = inputs.text.value.trim();
        paper.querySelector("div").textContent = inputs.author.value.trim();
      }
      form.oninput = updatePreview;
      form.addEventListener("compositionend", updatePreview);
    }
    modal.addEventListener("close", () => {
      if (form.isConnected) modal.replaceChildren();
    }, {once: true});
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (saving || !event.submitter?.value) return;
      const close = modal.querySelector('[data-action="close"]');
      const blockCancel = e => e.preventDefault();
      modal.addEventListener("cancel", blockCancel);
      form.inert = close.disabled = true;
      try {
        const change = {action: editing ? "save" : "status", id: item?.id, status: event.submitter.value, requestId};
        if (editing) change.data = ["kind", "title", "text", "author"].map(key => inputs[key].value.trim());
        await save(change, item);
        if (!form.isConnected) return;
        modal.close();
        toast(change.status === "草稿" ? "已保存寄语草稿" : "寄语" + change.status);
      } catch (error) {
        form.querySelector(".letter-warning").textContent = error.message;
      } finally {
        modal.removeEventListener("cancel", blockCancel);
        form.inert = close.disabled = false;
      }
    };
  }

  root.onchange = event => {
    const input = event.target;
    if (input === type) drawList();
    else if (input.name === "skin") apply.disabled = selected() === state.skin;
    else if (input.type === "checkbox") update(input.name, input.checked);
  };
  root.onclick = event => {
    const button = event.target.closest("button");
    if (!button || saving) return;
    const {letter, filter: choice} = button.dataset;
    if (choice) {
      filter = choice;
      drawList();
    } else if (letter === "apply") update("skin", selected());
    else if (letter === "add") openLetter("add");
    else if (letter) openLetter(letter, find(state.records, +button.closest("tr").dataset.record));
  };

  display(state);
  return async () => {
    if (saving || polling) return;
    polling = true;
    try {
      const next = await api("letters?since=" + state.version);
      if (next.records && next.version > state.version && !saving) display(next);
      warning.textContent = "";
    } catch (error) {
      if (error.status === 403 && root.isConnected) return login();
      warning.textContent = "寄语刷新失败，列表可能不是最新内容。连接恢复后会自动重试。";
    } finally {
      polling = false;
    }
  };
}
