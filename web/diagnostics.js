// Device heartbeat is live. Library checks run only on explicit request.
const devicePanel = (() => {
  "use strict";
  function mount() {
    main.innerHTML = bar("") + `<div class="panel device-live">
      <div class="line"><h2 id="deviceName"></h2><span id="deviceLink"></span></div>
      <small id="deviceGroup"></small>
      <div class="listrow"><div id="deviceThumb"></div><div>
        <h3 id="deviceScene"></h3><small id="heartbeat"></small>
      </div></div>
      <p id="deviceVersion"></p><p id="deviceFault"></p>
    </div>
    <section class="panel device-access">
      <h2>${icon("smartphone")}手机与办公电脑</h2>
      ${catalog.admin_address ? `<p>连接同一获准内网，扫码或输入管理地址，再用员工账号登录。</p>
        <div class="address-row">
          <input aria-label="局域网管理地址" readonly value="${esc(catalog.admin_address)}">
          <button type="button" id="copyAddress">复制地址</button>
          <button type="button" id="showAddress" aria-expanded="false" aria-controls="loginQr">显示二维码</button>
        </div><div id="loginQr" hidden></div>` :
        "<p>当前仅限播放电脑本机访问。需要手机导览时，请由现场负责人确认内网地址和访问范围，再使用局域网模式启动服务。</p>"}
    </section>
    <section class="panel preflight">
      <div class="line"><h2>${icon("list-checks")}播放自检</h2>
        <button type="button" id="checkPlayer" class="primary">开始检查</button></div>
      <p>检查大屏回报、磁盘余量、素材和音乐文件。不会打断播放或打开摄像头。</p>
      <p id="checkNote" role="status"></p>
      <div id="checkResult"></div>
      <small>自检核对文件大小及缩略图是否存在，不能判断画质、声音或现场设备效果。</small>
    </section>`;
    $("#checkPlayer").onclick = run;
    if (catalog.admin_address) {
      const field = $(".address-row input"), qr = $("#loginQr"), toggle = $("#showAddress");
      $("#copyAddress").onclick = async () => {
        try {
          await navigator.clipboard.writeText(field.value);
          toast("管理地址已复制");
        } catch {
          field.focus();
          field.select();
          toast("已选中地址，请长按或按 Ctrl+C 复制");
        }
      };
      toggle.onclick = () => {
        qr.hidden = !qr.hidden;
        toggle.setAttribute("aria-expanded", String(!qr.hidden));
        toggle.textContent = qr.hidden ? "显示二维码" : "收起二维码";
        qr.replaceChildren();
        if (qr.hidden) return;
        const image = new Image();
        image.alt = "扫码打开员工登录页";
        image.onerror = () => {
          if (image.isConnected) qr.textContent = "二维码暂不可用，请使用上方地址。";
        };
        image.src = "/api/admin-code";
        qr.append(image);
      };
    }
  }
  function update() {
    if (!$("#deviceName")) mount();
    const { screen, state } = status;
    const report = screen.report;
    $("#deviceName").textContent = screen.name;
    $("#deviceGroup").textContent = `设备 ID · ${screen.id}　分组 · ${screen.group_id}`;
    $("#deviceLink").innerHTML = online();
    const current = screen.online && !report.fallback && !report.hall ? report.id : 0;
    const thumbBox = $("#deviceThumb");
    if (thumbBox.dataset.id !== String(current)) {
      thumbBox.dataset.id = current;
      thumbBox.innerHTML = thumb(current).replace("<img", '<img class="mini"');
    }
    $("#deviceScene").textContent = !screen.online ? "等待连接" : report.fallback ? "故障保底" :
      hallAdmin.title(report.hall) || report.scene || "等待大屏回报";
    $("#heartbeat").textContent = "最近心跳 " + (screen.seen ? date(screen.seen) : "暂无");
    $("#deviceVersion").textContent = `期望版本 ${state.version} · 执行版本 ${report.version || "—"}`;
    $("#deviceFault").textContent = screen.online
      ? report.error || report.music?.error || (report.version === state.version ? "最近一次播放回报正常" : "等待大屏确认指令")
      : "请检查播放端是否已打开。";
    const result = $("#checkResult");
    if (result.dataset.version && +result.dataset.version !== state.version)
      result.querySelector(".check-stale").hidden = false;
  }
  function refs(values) {
    return values.length ? "<ul>" + values.map(value => "<li>" + esc(value) + "</li>").join("") + "</ul>" :
      "<p>当前没有引用。</p>";
  }
  function showIssue(issue) {
    const type = { media:"素材", music:"音乐", screen:"大屏", disk:"存储" }[issue.area];
    const link = issue.id ? `<button type="button" data-area="${issue.area}" data-item="${issue.id}">查看${type}</button>` : "";
    return `<article class="check-issue">
      <div class="line"><h3>${type} · ${esc(issue.name)}</h3>${link}</div>
      <strong>${esc(issue.detail)}</strong><p>${esc(issue.action)}</p>
      ${issue.refs.length ? `<details><summary>影响 ${issue.refs.length} 处引用</summary>${refs(issue.refs)}</details>` : ""}
    </article>`;
  }
  async function run() {
    const button = $("#checkPlayer"), note = $("#checkNote"), result = $("#checkResult");
    button.disabled = true;
    note.textContent = "正在核对文件和播放清单…";
    result.replaceChildren();
    delete result.dataset.version;
    try {
      const data = await api("diagnostics");
      if (!button.isConnected) return;
      note.textContent = `${date(data.checked)} · 检查结果仅代表该时刻`;
      result.dataset.version = data.version;
      result.innerHTML = `<div class="check-metrics">
        <div><small>文件检查</small><strong>${data.total - data.broken} / ${data.total} 份正常</strong></div>
        <div><small>素材配额已用</small><strong>${size(data.used)} / ${size(data.quota)}</strong></div>
        <div><small>磁盘可用空间</small><strong>${(data.free / 1073741824).toFixed(1)} GB</strong></div>
        </div><p class="check-stale" hidden>播放指令已变化，如需最新结果请重新检查。</p>
        <h3>${data.issues.length ? data.issues.length + " 项需要处理" : "本次未发现异常"}</h3>
        ${data.broken ? '<button type="button" data-action="verifyArchive">检查备份能否补回缺失文件</button>' : ""}
        ${data.issues.map(showIssue).join("")}`;
      result.onclick = handle(async e => {
        const link = e.target.closest("[data-item]");
        if (!link) return;
        const id = +link.dataset.item, music = link.dataset.area === "music";
        await actions.nav(music ? 7 : 1);
        if (page !== (music ? 7 : 1)) return;
        const row = find(music ? catalog.music : catalog.media, id);
        if (!row) return toast("素材已变化，请重新检查");
        const target = document.querySelector(`[data-action="${music ? "renameMusic" : "metadata"}"][data-id="${id}"]`);
        if (target) {
          target.focus({ preventScroll: true });
          target.scrollIntoView({ block: "center" });
        }
      });
      update();
    } catch (error) {
      note.textContent = error.message;
    } finally {
      button.disabled = false;
      button.textContent = "重新检查";
    }
  }
  function usage(kind, id) {
    const box = document.createElement("details");
    box.className = "usage";
    box.innerHTML = "<summary>查看引用位置</summary><div>正在核对…</div>";
    const form = modal.querySelector("form");
    form.insertBefore(box, form.lastElementChild);
    box.ontoggle = async () => {
      if (!box.open) return;
      const container = box.querySelector("div");
      try {
        const data = await api("usage/" + kind + "/" + id);
        if (box.isConnected) container.innerHTML = refs(data.refs);
      } catch (error) {
        container.textContent = error.message;
      }
    };
  }
  function verify() {
    const choice = modal.querySelector("select"), button = $("#verifyArchive");
    const note = $("#archiveResult"), missing = $("#archiveMissing");
    choice.onchange = () => {
      note.textContent = "";
      missing.replaceChildren();
    };
    button.onclick = async () => {
      choice.disabled = button.disabled = true;
      missing.replaceChildren();
      note.textContent = "正在校验，文件较多时请耐心等待…";
      try {
        const result = await api("backup/verify", { name: choice.value });
        note.textContent = `校验通过 · ${result.scenes} 个场景 · ${result.files} 个文件 · ${size(result.bytes)}`;
        const count = result.missing.length;
        if (!count) {
          missing.textContent = "此备份没有可以补回的缺失文件。大小异常或已存在的文件需单独核对。";
          return;
        }
        missing.innerHTML = `<strong>可补回 ${count} 个缺失文件</strong>
          <ul>${result.missing.map(label => "<li>" + esc(label) + "</li>").join("")}</ul>
          <p>只补回与当前记录匹配的原件或缩略图。保留已有文件、场景、账号和配对。</p>
          <button type="button" id="refillMissing">补回缺失文件</button>`;
        missing.querySelector("button").onclick = async () => {
          if (!confirm(`从备份 ${result.name} 补回列出的 ${count} 个缺失文件？`)) return;
          choice.disabled = button.disabled = true;
          missing.replaceChildren();
          note.textContent = "正在重新校验备份并补回文件…";
          try {
            const answer = await api("backup/refill", { name: result.name, selection: result.selection, confirm: true });
            note.textContent = `已补回 ${answer.count} 个文件。请在设备管理中重新检查。`;
            if (page === 4 && $("#checkPlayer")) await run();
          } catch (error) {
            note.textContent = error.message;
          } finally {
            choice.disabled = button.disabled = false;
          }
        };
      } catch (error) {
        note.textContent = error.message;
      } finally {
        choice.disabled = button.disabled = false;
      }
    };
  }
  return { update, usage, verify };
})();
