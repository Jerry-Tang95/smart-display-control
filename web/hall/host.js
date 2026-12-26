// The paired player owns the timeline. Guest navigation never sends control commands.
window.Guangda.host = function (onChange, chooseScene) {
  const root = document.querySelector("#hall");
  const entry = document.querySelector("#touchEntry");
  const extra = document.querySelector("#moreEntry");
  const welcome = document.querySelector("#welcomeMark");
  const demo = {
    "广大医院 · 光影之间 · 演示": ["cases"],
    "走进广大 · 演示": ["hospital"],
    "颌面外科 · 立体展台 · 演示": ["model"],
    "医生团队 · 虚拟导览 · 演示": ["doctors"],
  };
  let session,
    state,
    request,
    consumed = 0,
    fallback = false,
    retryTimer,
    activeItem,
    destination;
  const host = {
    page: "", pending: false, error: "", sync, playing, decorate, setFallback, close,
    get fallback() { return fallback; },
    get consumed() { return consumed; },
  };
  const demoNames = Object.keys(demo);
  const portraits = new Map();
  function isWelcome(item) {
    return state?.hall?.welcome && item?.kind === "image" && demoNames[item.id - 1] === item.name;
  }
  // Only the initial posters have an alternate layout. The authorised playlist
  // image still drives timing, transitions and load errors, including on resize.
  function decorate(el) {
    const item = el.item;
    el.style.removeProperty("--portrait");
    delete el.dataset.welcome;
    if (!isWelcome(item)) return;
    if (!portraits.has(item.id)) {
      const poster = new Image();
      poster.src = window.Guangda.base + "portrait/" + (item.id - 1) + ".jpg";
      portraits.set(
        item.id,
        poster
          .decode()
          .then(() => poster.src)
          .catch(() => null),
      );
    }
    portraits.get(item.id).then((src) => {
      // A failed portrait must leave the original poster intact.
      if (!src || el.item !== item) return;
      el.style.setProperty("--portrait", `url("${src}")`);
      el.dataset.welcome = "";
    });
  }
  const available = () =>
    !fallback && state?.hall?.enabled && !state.hall.standby && ["默认播放", "定时播放"].includes(state.mode);
  function setFallback(value) {
    if (fallback === value) return;
    fallback = value;
    if (fallback) close();
    else {
      entry.hidden = !available();
      playing(activeItem);
    }
  }
  function setAudio(video) {
    if (!video) return;
    video.volume = (state.master * state.volume) / 10000;
    video.muted = state.muted || video.volume === 0;
    video.onvolumechange = () => {
      const limit = (state.master * state.volume) / 10000;
      if (video.volume > limit) video.volume = limit;
    };
  }

  function playing(item) {
    activeItem = item;
    const trailer =
      state?.hall?.welcome && item?.id === 5 && item.kind === "video" && item.name === "展厅巡览 · 演示";
    welcome.hidden = !isWelcome(item) && !trailer;
    destination = state?.hall?.shortcuts?.[item?.id] || (isWelcome(item) ? demo[item.name] : null);
    extra.hidden = !available() || !!session || host.pending || !destination;
    if (extra.hidden) return;
    const [page, id] = destination;
    const label = { cases: "案例", projects: "项目", doctors: "医生", hospital: "医院" };
    extra.lastChild.textContent =
      " " +
      (page === "model"
        ? "3D 立体展台"
        : id === undefined
          ? window.Guangda.sections[page][0]
          : label[page] + "详情");
  }
  function close() {
    request?.abort();
    request = null;
    clearTimeout(retryTimer);
    session?.destroy();
    session = null;
    host.page = "";
    host.pending = false;
    host.error = "";
    entry.hidden = !available();
    entry.disabled = false;
    entry.lastChild.textContent = " 轻触探索";
    playing(activeItem);
    onChange();
  }
  async function open(page, detail, jawGroup) {
    if (!available()) return;
    if (session) return session.navigate(page, detail, jawGroup);
    close();
    const controller = new AbortController();
    request = controller;
    host.pending = true;
    extra.hidden = true;
    entry.disabled = true;
    entry.lastChild.textContent = " 正在打开";
    try {
      const response = await fetch("/api/exhibit", {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
      });
      if (!response.ok) throw Error();
      const config = await response.json();
      if (request !== controller) return;
      if (config.revision !== state.hall.revision || !available()) throw Error();
      entry.hidden = true;
      session = window.Guangda.mount(
        root,
        config,
        {
          detail,
          jawGroup,
          setAudio,
          chooseScene,
          report: (current) => {
            if (host.page === current) return;
            host.page = current;
            onChange();
          },
          exit: close,
        },
        page,
      );
      host.pending = false;
      onChange();
    } catch {
      if (request !== controller) return;
      close();
      host.error = "互动展厅暂不可用，轻触重试";
      entry.lastChild.textContent = " " + host.error;
      onChange();
      retryTimer = setTimeout(close, 5000);
    }
  }
  function sync(value) {
    const prior = state;
    state = value;
    const branding = state.hall?.enabled ? state.hall : {};
    window.Guangda.wordmark(welcome, branding);
    window.Guangda.wordmark(document.querySelector("#safe strong"), branding);
    document.querySelector("#safe").classList.toggle("guangda", !!state.hall?.enabled);
    if (
      !available() ||
      prior?.hall?.revision !== value.hall.revision ||
      prior?.cursor !== value.cursor ||
      prior?.paused !== value.paused
    )
      close();
    else {
      entry.hidden = !!session;
      playing(activeItem);
    }
    if (
      session &&
      (prior.muted !== value.muted || prior.master !== value.master || prior.volume !== value.volume)
    )
      setAudio(root.querySelector(".g-media video"));
    const cue = value.cue;
    if (!cue || cue.serial <= consumed) return;
    consumed = cue.serial;
    // A reload can race the acknowledgement. Remember only the command stamp,
    // never the card, visitor selections or camera data.
    try {
      const stamp = cue.serial + "/" + cue.until;
      if (sessionStorage.getItem("hall.lastCue") === stamp) return;
      sessionStorage.setItem("hall.lastCue", stamp);
    } catch {
      // The server also retires acknowledged cues when storage is disabled.
    }
    if (!available()) return;
    if (cue.target === "close") close();
    else open(cue.target, cue.detail, cue.jaw_group);
  }
  function launch(page, detail) {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {});
    open(page, detail);
  }
  entry.onclick = () => launch("home");
  extra.onclick = () => {
    if (destination) launch(...destination);
  };
  window.addEventListener("pagehide", close);
  return host;
};
