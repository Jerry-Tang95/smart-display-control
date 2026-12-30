// Guest interaction is local to this screen. Only consented, published text is fetched.
window.Guangda.letterPlayer = function (closePicker) {
  const part = name => document.getElementById("letter" + name);
  const dialog = part("Dialog"), paper = part("Paper"), wall = part("Wall");
  if (!dialog?.showModal || !window.Guangda.letterSky || !window.Guangda.letterEffects) return;
  const message = part("Message"), consent = part("Consent"), form = part("Form");
  const sky = window.Guangda.letterSky(read);
  let config, available = false, poster, selection, view, revealed = false;
  let hideTimer, idleTimer, pollTimer, request, sending, requestId;
  const effects = window.Guangda.letterEffects(part, turn);
  let lastRead, failures = 0;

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
  function close() {
    clearTimeout(idleTimer);
    effects.stop();
    resetForm();
    selection = view = null;
    wall.replaceChildren();
    for (const name of ["Kind", "Title", "Text", "Author", "Result"]) part(name).textContent = "";
    dialog.close();
    reveal(false);
  }
  function dismiss() {
    if (view === "Leaving") return;
    if (view !== "Reading" && view !== "List" && view !== "Done") return close();
    view = "Leaving";
    clearTimeout(idleTimer);
    effects.leave(close);
  }
  function idle() {
    if (!dialog.open || !["Form", "Reading", "List"].includes(view)) return;
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      if (view === "Form" && message.value.trim()) {
        show("Idle");
        idleTimer = setTimeout(close, 15000);
      } else close();
    }, 60000);
  }
  const actions = {
    Reading: ["Back", "All", "Reply", "Next"],
    List: ["Back", "Reply"],
    Form: ["Cancel", "Send"],
    Done: ["Finish"],
    Idle: ["Exit", "Continue"],
  };
  function show(name, animate = true) {
    clearTimeout(idleTimer);
    effects.stop();
    if (name !== "Reading") selection = null;
    view = name;
    for (const panel of Object.keys(actions)) {
      part(panel).hidden = panel !== name;
      if (panel === name && panel !== "List") part(panel).scrollTop = 0;
    }
    for (const button of part("Actions").children)
      button.hidden = !actions[name].includes(button.id.slice("letter".length));
    if (name === "Reading") part("Next").hidden = config.items.length < 2;
    if (name !== "List") wall.replaceChildren();
    const fresh = !dialog.open;
    if (fresh) {
      closePicker();
      dialog.dataset.letterSkin = config.skin;
      dialog.showModal();
      reveal(false);
    }
    paper.focus({ preventScroll: true });
    if (animate) effects.enter(fresh);
    idle();
  }
  function display(item) {
    selection = lastRead = item.id;
    const [kind, title, text, author] = item.data;
    part("Kind").textContent = kind;
    part("Title").textContent = title;
    part("Text").textContent = text;
    part("Author").textContent = author;
    part("Reading").scrollTop = 0;
  }
  function read(item, source) {
    if (!available || !config?.enabled || !item) return;
    const start = effects.origin(source), fresh = !dialog.open;
    show("Reading", false);
    display(item);
    effects.open(start, fresh);
  }
  function adjacent(id, dir) {
    const items = config.items, index = items.findIndex(item => item.id === id);
    return items[(index + dir + items.length) % items.length];
  }
  function turn(dir, offset = 0) {
    if (view !== "Reading" || !selection || config.items.length < 2) return;
    effects.stop();
    effects.flip(dir, offset);
    display(adjacent(selection, dir));
    idle();
  }
  function list(refresh = false) {
    if (!refresh) show("List");
    const scroller = part("List"), scroll = scroller.scrollTop;
    wall.replaceChildren();
    const fragment = document.createDocumentFragment();
    for (const [i, item] of config.items.entries()) {
      const button = document.createElement("button");
      button.dataset.id = item.id;
      const sample = document.createElement("span");
      sample.className = "letter-sample";
      const kind = document.createElement("small");
      kind.textContent = item.data[0];
      const title = document.createElement("strong");
      if (kind.textContent === "顾客留言") {
        // This feed contains only consented, approved public messages.
        const chars = Array.from(item.data[2].replace(/\s+/g, " "));
        title.textContent = chars.slice(0, 12).join("") + (chars.length > 12 ? "…" : "");
      } else title.textContent = item.data[1];
      button.append(sample, kind, title);
      button.onclick = () => read(item, sample);
      fragment.append(button);
      if (!refresh && i < 12) effects.stagger(button, i);
    }
    wall.append(fragment);
    scroller.scrollTop = scroll;
  }
  function compose() {
    show("Form");
    message.focus({ preventScroll: true });
  }
  form.oninput = event => {
    if (event.isComposing) return;
    // Count code points like the server. Truncate at the caret to keep the suffix.
    const excess = Array.from(message.value).length - 120;
    if (excess > 0) {
      const end = message.selectionEnd;
      const kept = Array.from(message.value.slice(0, end)).slice(0, -excess).join("");
      message.setRangeText("", kept.length, end, "end");
    }
    // The same form is one submission, even if consent changes after a lost receipt.
    part("Error").hidden = true;
    part("Count").textContent = Array.from(message.value).length + " / 120";
    part("Send").disabled = !message.value.trim();
  };
  message.addEventListener("compositionend", event => form.oninput(event));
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
        part("Error").textContent = response.status === 409
          ? "原留言已收到，本次修改未提交。如需更改公开意愿，请联系工作人员。"
          : result.error || "暂时无法提交，请稍后重试";
        part("Error").hidden = false;
        return;
      }
      part("Result").textContent = consent.checked ? "留言已收到，工作人员审核通过后才会匿名展示。" : "留言已收到，仅供医院查看。";
      // Do not suggest successful delivery until the server acknowledges the request.
      view = "Delivering";
      clearTimeout(idleTimer);
      effects.stop();
      resetForm();
      effects.deliver(() => {
        show("Done");
        effects.confirm();
        idleTimer = setTimeout(close, 5000);
      });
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
  for (const name of ["Back", "Close", "Finish", "Cancel", "Exit"]) part(name).onclick = dismiss;
  part("Read").onclick = () => {
    if (config?.items.length) read(adjacent(lastRead, 1), part("Read"));
  };
  part("Next").onclick = () => turn(1);
  part("All").onclick = () => list();
  part("Reply").onclick = part("Write").onclick = part("Continue").onclick = compose;
  // A wall button can be detached by read() before its click reaches the player.
  dialog.addEventListener("click", event => event.stopPropagation());
  dialog.oncancel = event => { event.preventDefault(); dismiss(); };
  part("Shade").onpointerdown = event => {
    if (event.isPrimary && !event.button && !paper.inert && ["Reading", "List", "Done"].includes(view))
      dismiss();
  };
  for (const event of ["pointerdown", "input", "keydown", "scroll"])
    dialog.addEventListener(event, idle, true);

  const settle = () => {
    if (view === "Reading" || view === "List") effects.stop();
  };
  window.addEventListener("resize", settle);
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", settle);

  function update(value) {
    if (value.version === config?.version) return;
    const previous = config;
    config = value;
    if (!value.enabled || view === "Leaving") return close();
    if (previous?.tapMode !== value.tapMode) reveal(false);
    dialog.dataset.letterSkin = value.skin;
    if (view === "Reading") {
      const item = value.items.find(entry => entry.id === selection);
      if (!item) return close();
      const prior = previous.items.find(entry => entry.id === selection);
      // Unrelated approvals should not interrupt a swipe or an envelope opening.
      if (item.data.some((field, i) => field !== prior?.data[i])) {
        effects.stop();
        display(item);
      }
      paper.querySelector(".old")?.remove();
      part("Next").hidden = value.items.length < 2;
    } else if (view === "List") {
      if (!value.items.length) return close();
      list(true);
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
