// Guest interaction is local to this screen. Only consented, published text is fetched.
window.Guangda.letterPlayer = function (closePicker) {
  const part = name => document.getElementById("letter" + name);
  const dialog = part("Dialog"), paper = part("Paper"), wall = part("Wall");
  if (!dialog?.showModal || !window.Guangda.letterSky) return;
  const message = part("Message"), consent = part("Consent"), form = part("Form");
  const sky = window.Guangda.letterSky(read);
  let config, available = false, poster, selection, view, revealed = false;
  let hideTimer, idleTimer, pollTimer, request, sending, requestId;
  let flight, animation = [], failures = 0;

  function render() {
    const enabled = available && config?.enabled && !dialog.open;
    const buttons = enabled && (!config.tapMode || revealed);
    part("Read").hidden = !buttons || !config.items.length;
    part("Write").hidden = !buttons;
    if (enabled && config.falling && config.items.length)
      sky.show(config.items, config.skin, poster);
    else sky.stop();
  }
  function reveal(show) {
    clearTimeout(hideTimer);
    revealed = show;
    if (show) hideTimer = setTimeout(() => reveal(false), 5000);
    render();
  }
  function playbackClick() {
    if (available && config?.enabled && config.tapMode && !dialog.open)
      reveal(!revealed);
  }
  function resetForm() {
    sending?.abort();
    sending = requestId = null;
    form.reset();
    message.value = "";
    consent.checked = false;
    message.disabled = consent.disabled = false;
    part("Send").disabled = true;
    part("Count").textContent = "0 / 120";
    part("Error").hidden = true;
    part("Error").textContent = "";
  }
  function stopAnimation() {
    animation.forEach(clearTimeout);
    animation = [];
    flight?.remove();
    flight = null;
    paper.hidden = false;
    paper.classList.remove("emerge");
  }
  function close() {
    clearTimeout(idleTimer);
    stopAnimation();
    resetForm();
    selection = view = null;
    wall.replaceChildren();
    for (const name of ["Kind", "Title", "Text", "Author", "Result"]) part(name).textContent = "";
    dialog.close();
    reveal(false);
  }
  function idle() {
    if (!dialog.open || view === "Idle" || view === "Done") return;
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      if (view === "Form" && message.value.trim()) {
        show("Idle");
        idleTimer = setTimeout(close, 15000);
      } else close();
    }, 60000);
  }
  function show(name) {
    clearTimeout(idleTimer);
    stopAnimation();
    if (name !== "Reading") selection = null;
    view = name;
    for (const panel of ["Reading", "List", "Form", "Idle", "Done"])
      part(panel).hidden = panel !== name;
    part("Actions").hidden = name !== "Reading" && name !== "List";
    part("All").hidden = part("Next").hidden = name !== "Reading";
    if (name === "Reading") part("Next").hidden = config.items.length < 2;
    if (name !== "List") wall.replaceChildren();
    if (!dialog.open) {
      closePicker();
      dialog.dataset.letterSkin = config.skin;
      dialog.showModal();
      reveal(false);
    }
    paper.scrollTop = 0;
    idle();
  }
  function animate(start) {
    flight = document.createElement("div");
    flight.id = "letterFlight";
    flight.dataset.letterSkin = config.skin;
    flight.setAttribute("aria-hidden", "true");
    for (const layer of ["inside", "face", "flap"]) {
      const span = document.createElement("span");
      span.className = layer;
      flight.append(span);
    }
    flight.style.setProperty("--start-left", start.x + "px");
    flight.style.setProperty("--start-top", start.y + "px");
    flight.style.setProperty("--start-width", start.width + "px");
    flight.style.setProperty("--angle", start.angle + "rad");
    paper.hidden = true;
    dialog.prepend(flight);
    flight.getBoundingClientRect();
    flight.classList.add("arrive");
    animation = [
      setTimeout(() => flight.classList.add("open"), 660),
      setTimeout(() => {
        flight.classList.add("out");
        paper.hidden = false;
        paper.classList.add("emerge");
      }, 1260),
      setTimeout(stopAnimation, 1840),
    ];
  }
  function read(item, source) {
    if (!available || !config?.enabled || !item || flight) return;
    let start;
    if (source && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const rect = source.getBoundingClientRect();
      const matrix = new DOMMatrix(getComputedStyle(source).transform);
      start = { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2,
        width: source.offsetWidth * Math.hypot(matrix.a, matrix.b), angle: Math.atan2(matrix.b, matrix.a) };
    }
    selection = item.id;
    const [kind, title, text, author] = item.data;
    part("Kind").textContent = kind;
    part("Title").textContent = title;
    part("Text").textContent = text;
    part("Author").textContent = author;
    show("Reading");
    part("Text").scrollTop = 0;
    if (start) animate(start);
  }
  function list() {
    show("List");
    const scroll = wall.scrollTop;
    wall.replaceChildren();
    for (const item of config.items) {
      const button = document.createElement("button");
      button.dataset.id = item.id;
      const sample = document.createElement("span");
      sample.className = "letter-sample";
      const kind = document.createElement("small");
      kind.textContent = item.data[0];
      button.append(sample, kind, item.data[1]);
      button.onclick = () => read(item, sample);
      wall.append(button);
    }
    wall.scrollTop = scroll;
  }
  function compose() {
    show("Form");
    message.focus();
  }
  form.oninput = () => {
    requestId = null;
    part("Error").hidden = true;
    part("Count").textContent = Array.from(message.value).length + " / 120";
    part("Send").disabled = !message.value.trim();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    const text = message.value.trim();
    if (!text || sending || view !== "Form") return;
    const controller = sending = new AbortController();
    // Keep the same ID if the request was accepted but the reply was lost.
    requestId ??= Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    part("Send").disabled = message.disabled = consent.disabled = true;
    part("Error").hidden = true;
    try {
      const response = await fetch("/api/letters/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Display": "1" },
        body: JSON.stringify({ text, consent: consent.checked, requestId }),
        signal: window.Guangda.deadline(4000, controller.signal),
      });
      const result = await response.json();
      if (sending !== controller) return;
      if (!response.ok || !result.ok) {
        part("Error").textContent = result.error || "暂时无法提交，请稍后重试";
        part("Error").hidden = false;
        return;
      }
      part("Result").textContent = consent.checked ? "留言已收到，工作人员审核通过后才会匿名展示。" : "留言已收到，仅供医院查看。";
      resetForm();
      show("Done");
      idleTimer = setTimeout(close, 5000);
    } catch {
      if (sending !== controller) return;
      part("Error").textContent = "暂时无法确认提交结果，请保留内容并重试。";
      part("Error").hidden = false;
    } finally {
      if (sending === controller) {
        sending = null;
        part("Send").disabled = message.disabled = consent.disabled = false;
      }
    }
  };
  for (const name of ["Back", "Close", "Finish", "Cancel", "Exit"]) part(name).onclick = close;
  part("Read").onclick = () => read(config?.items[0]);
  part("Next").onclick = () => {
    const index = config.items.findIndex(item => item.id === selection);
    read(config.items[(index + 1) % config.items.length]);
  };
  part("All").onclick = list;
  part("Reply").onclick = part("Write").onclick = part("Continue").onclick = compose;
  // A wall button can be detached by read() before its click reaches the player.
  dialog.addEventListener("click", event => event.stopPropagation());
  dialog.oncancel = event => { event.preventDefault(); close(); };
  for (const event of ["pointerdown", "input", "keydown", "scroll"])
    dialog.addEventListener(event, idle, true);

  function update(value) {
    if (value.version === config?.version) return;
    const previous = config;
    config = value;
    if (!value.enabled) return close();
    if (previous?.tapMode !== value.tapMode) reveal(false);
    dialog.dataset.letterSkin = value.skin;
    if (view === "Reading") {
      const item = value.items.find(entry => entry.id === selection);
      if (!item) return close();
      const prior = previous.items.find(entry => entry.id === selection);
      if (item.data.some((field, i) => field !== prior?.data[i])) {
        stopAnimation();
        read(item);
      }
      part("Next").hidden = value.items.length < 2;
    } else if (view === "List") {
      if (!value.items.length) return close();
      list();
    }
    render();
  }
  async function poll() {
    const controller = request = new AbortController();
    try {
      const response = await fetch("/api/letters/display?since=" + (config?.version ?? 0), {
        signal: window.Guangda.deadline(4000, controller.signal),
        cache: "no-store",
      });
      if (request !== controller) return;
      if ([401, 403].includes(response.status)) {
        config = null;
        return close();
      }
      if (!response.ok) throw Error();
      const value = await response.json();
      if (request !== controller) return;
      if (!Number.isInteger(value.version) ||
          (config?.version !== value.version && !Array.isArray(value.items))) throw Error();
      update(value);
      failures = 0;
    } catch {
      // Avoid displaying withdrawn content indefinitely during an outage.
      // Retry independently of the player's automatic timeline.
      if (request === controller && ++failures >= 3 && config) {
        config = null;
        close();
      }
    } finally {
      if (request === controller) {
        request = null;
        pollTimer = setTimeout(poll, 2000);
      }
    }
  }
  function sync(state, active, host) {
    const next = !!(active && active.cursor === state?.cursor && !host.page && !host.pending &&
      !host.fallback && !state.hall?.standby && ["默认播放", "定时播放"].includes(state.mode));
    // The portrait alternative may still be decoding when the first frame is shown.
    poster = active?.item?.kind === "image" && !document.getElementById("welcomeMark").hidden
      ? active.item.id - 1 : -1;
    if (available === next) return render();
    available = next;
    failures = 0;
    if (next) poll();
    else {
      clearTimeout(pollTimer);
      request?.abort();
      config = request = null;
      close();
    }
  }
  return { sync, playbackClick, close };
};
