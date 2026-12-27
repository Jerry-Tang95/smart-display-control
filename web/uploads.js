// A queue lives only in its current dialog. Retries reuse the same receipt key
// and ask the server first, so a lost response need not resend a large video.
function upload(directory = false, audio = false) {
  const current = $("#category")?.value.slice(7) || "";
  const extensions = audio ? [".mp3", ".wav", ".m4a", ".ogg"] : [".jpg", ".jpeg", ".webp", ".png", ".mp4"];
  const foldersSupported = "webkitdirectory" in document.createElement("input");
  dialog(
    audio ? "上传音乐" : directory ? "上传文件夹" : "上传素材",
    "<p>仅上传经审核的公开内容，禁止上传患者信息。单个文件上限 " + size(catalog.limit) + "。</p>" +
    (audio ? '<p class="muted">可批量上传 MP3、WAV、M4A 或 OGG 音频。</p>' : folderInput(directory ? "" : current)) +
    (directory ? '<p class="muted">' + (foldersSupported ?
      "按根文件夹归组，包含子文件夹内的图片和视频。" : "此浏览器不支持选择文件夹，请输入文件夹名称并多选文件。") + "</p>" : "") +
    `<input id="files" aria-label="选择上传文件" type="file" multiple ${directory && foldersSupported ? "webkitdirectory" : ""}
      accept="${extensions.join(",")}">
    <div class="upload-meter" hidden>
      <strong id="uploadStatus" role="status"></strong>
      <progress id="uploadProgress" aria-label="本批上传进度"></progress>
      <div class="actions">
        <button type="button" id="pauseUploads">暂停队列</button>
        <button type="button" id="retryUploads" hidden>仅重试未完成项</button>
      </div>
      <small id="uploadHint"></small>
    </div><div id="uploads"></div>`,
  );
  const target = modal.querySelector("[name=category]");
  const input = $("#files"), output = $("#uploads"), bar = $("#uploadProgress");
  const statusLine = $("#uploadStatus"), hint = $("#uploadHint");
  const toggle = $("#pauseUploads"), retry = $("#retryUploads");
  const origin = page, epoch = sessionEpoch, serial = navigation, limit = catalog.limit;
  let jobs = [], category = "", paused = false, busy = false, closed = false;
  const alive = () => !closed && input.isConnected && epoch === sessionEpoch;
  modal.addEventListener("close", () => { closed = true; }, { once: true });
  const key = () => window.crypto?.getRandomValues ?
    Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, "0")).join("") : null;

  function summarize() {
    const done = jobs.filter(job => job.done).length;
    const failed = jobs.filter(job => job.error).length;
    const remaining = jobs.length - done - failed;
    statusLine.textContent = `已完成 ${done} / ${jobs.length} 份` +
      (failed ? ` · 未完成 ${failed} 份` : "") + (paused && remaining ? " · 已暂停" : "");
    bar.max = jobs.length;
    bar.value = done;
    toggle.hidden = !remaining;
    toggle.textContent = paused ? "继续上传" : "暂停队列";
    retry.hidden = busy || remaining > 0 || !jobs.some(job => job.retryable);
    input.disabled = busy || !!remaining;
    if (target) target.disabled = input.disabled;
    hint.textContent = remaining ? "关闭窗口将停止后续上传，已完成的文件保留。" :
      failed ? "已完成的文件不会再次上传。请核对下方提示。" : "上传结束，可继续选择文件。";
  }

  function send(job, progress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", audio ? "/api/music" : "/api/media");
      xhr.setRequestHeader("X-Display", "1");
      if (job.key) xhr.setRequestHeader("X-Upload-Id", job.key);
      xhr.timeout = 600000;
      xhr.responseType = "json";
      xhr.upload.onprogress = e => {
        if (e.lengthComputable && e.total) progress.value = e.loaded / e.total;
      };
      const uncertain = () => reject(Object.assign(Error(
        job.key ? "连接中断，重试时将先核对上传结果" : "结果未知，请在素材库核对"
      ), { uncertain: true }));
      xhr.onload = () => {
        if (xhr.status === 200 && xhr.response?.id) return resolve();
        if (xhr.status >= 500 || xhr.status === 200) return uncertain();
        reject(Error(xhr.response?.error || "上传失败"));
      };
      xhr.ontimeout = xhr.onabort = xhr.onerror = uncertain;
      const form = new FormData();
      form.append("file", job.file, job.file.name);
      form.append("category", category);
      xhr.send(form);
    });
  }

  async function refreshLibrary() {
    if (!status || serial !== navigation || page !== origin || epoch !== sessionEpoch) return;
    const next = await loadCatalog(origin);
    if (!status || serial !== navigation || page !== origin || epoch !== sessionEpoch) return;
    catalog = next;
    if (page === 1) media(category);
    if (audio && page === 7) musicLibrary();
    if (audio && page === 0) dashboard();
  }

  async function run() {
    if (busy || !alive()) return;
    busy = true;
    paused = false;
    summarize();
    let changed = false;
    try {
      for (const job of jobs) {
        if (paused || !alive()) break;
        if (job.done || job.error) continue;
        const { file, row } = job;
        row.textContent = file.name;
        const progress = document.createElement("progress");
        progress.setAttribute("aria-label", "上传 " + file.name);
        row.append(progress);
        try {
          if (!file.size || file.size > limit) throw Error("文件为空或超过单文件限制");
          if (Date.now() - job.started >= 24 * 3600000) throw Error("重试已过期，请先核对素材库");
          let saved;
          if (job.key && job.attempts) saved = (await api("uploads/receipt", { key: job.key })).saved;
          if (!alive() && !saved) break;
          job.attempts++;
          if (!saved) await send(job, progress);
          changed = job.done = true;
          row.textContent = file.name + " · 上传完成" + (saved ? "（已核对）" : "");
        } catch (error) {
          job.error = error.message;
          job.retryable = !!job.key && !!job.attempts && Date.now() - job.started < 24 * 3600000;
          row.textContent = file.name + " · " + error.message;
          row.classList.add("upload-error");
          if (error.uncertain) paused = true;
        }
        summarize();
      }
      if (changed) {
        try {
          await refreshLibrary();
        } catch {
          toast("上传已完成，列表刷新失败，请稍后重新打开查看");
        }
      }
    } finally {
      busy = false;
      summarize();
    }
  }
  toggle.onclick = () => {
    if (busy) {
      paused = !paused;
      toggle.textContent = paused ? "取消暂停" : "暂停队列";
      hint.textContent = paused ? "当前文件完成后暂停。" : "队列继续上传。";
    } else run();
  };
  retry.onclick = () => {
    if (busy) return;
    for (const job of jobs) {
      if (!job.retryable) continue;
      job.error = "";
      job.retryable = false;
      job.row.classList.remove("upload-error");
    }
    run();
  };
  input.onchange = () => {
    if (busy) return;
    const selected = Array.from(input.files);
    input.value = "";
    const files = selected.filter(file => extensions.some(ext => file.name.toLowerCase().endsWith(ext)));
    const skipped = selected.length - files.length;
    bar.parentElement.hidden = true;
    if (!files.length) {
      output.textContent = audio ? "没有可上传的音乐文件" : "没有可上传的图片或 MP4 视频";
      return;
    }
    if (directory && foldersSupported && !target.value.trim())
      target.value = files[0].webkitRelativePath.split("/")[0];
    category = target?.value.trim() || "";
    if (category.length > 60) {
      output.textContent = "文件夹名称最多 60 个字符，请修改后重新选择";
      return;
    }
    output.textContent = skipped ? "已跳过 " + skipped + " 个不支持的文件" : "";
    const list = document.createDocumentFragment();
    jobs = files.map(file => {
      const row = document.createElement("div");
      row.className = "listrow";
      row.textContent = file.name + " · 等待上传";
      list.append(row);
      return { file, key: key(), started: Date.now(), row, attempts: 0 };
    });
    output.append(list);
    output.scrollTop = 0;
    bar.parentElement.hidden = false;
    run();
  };
}
