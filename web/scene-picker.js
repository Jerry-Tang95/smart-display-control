// One floating selector for the paired player's timeline and the live exhibit.
window.Guangda.scenePicker = function ({ current, submit, receive, refresh, exitHall }) {
  const root = document.querySelector("#scenePicker");
  const entry = document.querySelector("#sceneEntry");
  const hall = document.querySelector("#hall");
  const options = root.querySelector(".scene-options");
  const list = root.querySelector(".scene-list");
  const previous = root.querySelector(".scene-prev");
  const next = root.querySelector(".scene-next");
  const form = root.querySelector("form");
  const message = root.querySelector(".scene-message");
  let hideTimer, entryTimer, request, selection, unlocked, sending = false;

  function showEntry() {
    if (!current() || !root.hidden || !hall.hidden) return;
    clearTimeout(entryTimer);
    entry.hidden = false;
    entryTimer = setTimeout(() => { entry.hidden = true; }, 5000);
  }
  function playbackClick() {
    // A background tap can dismiss a menu, but only an explicit button can open one.
    if (!root.hidden) return close();
    showEntry();
  }
  function close() {
    clearTimeout(hideTimer);
    request?.abort();
    request = null;
    selection = null;
    root.hidden = true;
    hall.classList.remove("choosing-scene");
    options.hidden = true;
    form.hidden = true;
    message.hidden = true;
    form.reset();
    list.replaceChildren();
  }
  function sync(state, changedScene) {
    close();
    if (changedScene && state.scene.items.length) showEntry();
  }
  function idle() {
    clearTimeout(hideTimer);
    if (!root.hidden) hideTimer = setTimeout(close, form.hidden ? 5000 : 30000);
  }
  function notice(text) {
    message.textContent = text;
    message.hidden = false;
    idle();
  }
  function arrows() {
    previous.disabled = list.scrollLeft <= 1;
    next.disabled = list.scrollLeft + list.clientWidth >= list.scrollWidth - 1;
  }
  function position() {
    hall.classList.toggle("choosing-scene", !hall.hidden && !options.hidden);
    if (!hall.hidden) {
      const header = hall.querySelector(".g-top");
      root.style.setProperty("--below-header", header.getBoundingClientRect().bottom + "px");
    }
    if (options.hidden) return;
    previous.hidden = next.hidden = true;
    list.scrollLeft = 0;
    list.classList.remove("paged");
    if (list.scrollWidth > list.clientWidth + 1) {
      previous.hidden = next.hidden = false;
      const gap = parseFloat(getComputedStyle(list).columnGap);
      const width = list.getBoundingClientRect().width;
      const size = parseFloat(getComputedStyle(list.firstElementChild).fontSize);
      const longest = Array.from(list.children).reduce(
        (max, button) => Math.max(max, button.lastElementChild.scrollWidth), 0);
      const target = Math.max(size * 6.6, Math.min(size * 13, longest + size * 1.6));
      const count = Math.max(1, Math.floor((width + gap) / (target + gap)));
      list.style.setProperty("--item-width", (width + gap) / count - gap + "px");
      list.classList.add("paged");
      list.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
      arrows();
    }
  }
  function move(direction) {
    const distance = list.clientWidth + parseFloat(getComputedStyle(list).columnGap);
    list.scrollBy({ left: direction * distance, behavior: "instant" });
    idle();
  }
  function addChoice(name, command, active) {
    const button = document.createElement("button");
    button.type = "button";
    button.title = name;
    button.setAttribute("aria-label", name);
    const label = document.createElement("span");
    // Similar scene names often differ only by a trailing number. Keep it on touchscreens too.
    const chars = Array.from(name);
    if (chars.length > 5) {
      const suffix = name.match(/\d{2,4}$/)?.[0] || chars.slice(-2).join("");
      const prefix = document.createElement("span");
      prefix.textContent = name.slice(0, -suffix.length);
      label.className = "scene-name";
      label.append(prefix, suffix);
    } else label.textContent = name;
    if (active || command.action === "auto") {
      const icon = document.createElement("i");
      icon.className = active ? "icon-audio-lines" : "icon-rotate-ccw";
      icon.setAttribute("aria-hidden", "true");
      button.append(icon);
    }
    if (active) button.setAttribute("aria-current", "true");
    button.append(label);
    button.onclick = () => {
      if (sending) return;
      if (active) {
        close();
        if (!hall.hidden) exitHall();
        return;
      }
      selection = command;
      form.querySelector("strong").textContent = command.action === "auto" ? name : name + " · 接管 15 分钟";
      if (unlocked) apply();
      else verify();
    };
    list.append(button);
  }
  async function toggle() {
    if (!root.hidden) return close();
    if (!current() || sending) return;
    entry.hidden = true;
    root.hidden = false;
    root.classList.toggle("in-hall", !hall.hidden);
    position();
    const controller = new AbortController();
    request = controller;
    idle();
    try {
      const response = await fetch("/api/scene-picker", {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
      });
      const data = await response.json();
      if (request !== controller) return;
      if (!response.ok) return notice(data.error || "场景暂不可用");
      const state = current();
      if (data.version !== state.version) {
        refresh();
        return notice("播放状态已更新，请重新选择");
      }
      unlocked = data.unlocked;
      if (state.manual) addChoice("恢复自动", { action: "auto", version: data.version }, false);
      for (const scene of data.scenes) {
        const active = scene.id === state.scene.id && scene.revision === state.scene.revision;
        addChoice(scene.name, {
          action: "switch", version: data.version, id: scene.id, revision: scene.revision,
        }, active);
      }
      if (!list.childElementCount) return notice("暂无可选场景");
      options.hidden = false;
      position();
      idle();
    } catch {
      if (request === controller) notice("场景列表暂时无法加载，请重试");
    }
  }
  function verify() {
    options.hidden = true;
    position();
    form.hidden = false;
    form.elements.name.focus({ preventScroll: true });
    idle();
  }
  async function apply(credentials = {}) {
    if (!selection || sending) return;
    sending = true;
    const pending = selection;
    message.hidden = true;
    try {
      const response = await submit({ ...pending, ...credentials });
      const result = await response.json();
      if (response.ok) {
        close();
        receive(result);
        return;
      }
      if (pending !== selection) return;
      if (response.status === 401 && form.hidden) return verify();
      if (response.status === 409) {
        options.hidden = form.hidden = true;
        position();
        form.reset();
        refresh();
      }
      notice(result.error || "切换失败，请稍后重试");
    } catch {
      if (selection === pending) notice("暂时无法确认切换，请核对当前播放画面");
      refresh();
    } finally {
      sending = false;
    }
  }
  form.onsubmit = (event) => {
    event.preventDefault();
    const credentials = Object.fromEntries(new FormData(form));
    form.elements.password.value = "";
    apply(credentials);
  };
  entry.onclick = toggle;
  previous.onclick = () => move(-1);
  next.onclick = () => move(1);
  root.querySelectorAll(".scene-close").forEach((button) => { button.onclick = close; });
  // Selecting the active item removes its button before the click reaches the player.
  root.addEventListener("click", (event) => event.stopPropagation());
  root.addEventListener("pointerdown", () => clearTimeout(hideTimer));
  root.addEventListener("input", idle);
  root.addEventListener("pointermove", idle);
  list.addEventListener("scroll", () => { arrows(); idle(); }, { passive: true });
  document.addEventListener("pointerup", idle);
  document.addEventListener("pointercancel", idle);
  document.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse" && hall.hidden) showEntry();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!root.hidden && event.target.closest("#hall, #touchActions") && !event.target.closest(".g-scenes"))
      close();
  }, true);
  document.addEventListener("keydown", (event) => {
    if (root.hidden) return;
    idle();
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopImmediatePropagation();
      close();
    } else if (event.target.closest("#scenePicker") && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
      event.stopImmediatePropagation();
    }
  }, true);
  window.addEventListener("resize", () => { if (!root.hidden) position(); });
  window.addEventListener("pagehide", close);
  document.addEventListener("visibilitychange", () => { if (document.hidden) close(); });
  return { playbackClick, toggle, close, sync };
};
