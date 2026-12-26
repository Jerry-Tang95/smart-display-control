// The paired player owns the timeline. Guest navigation never sends control commands.
window.Guangda.host = function (onChange) {
  const root = document.querySelector("#hall");
  const entry = document.querySelector("#touchEntry");
  const extra = document.querySelector("#moreEntry");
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
    retryTimer,
    activeItem,
    destination;
  const host = { page: "", pending: false, error: "", sync, playing };
  const available = () =>
    state?.hall?.enabled && !state.hall.standby && ["默认播放", "定时播放"].includes(state.mode);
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
    destination =
      state?.hall?.shortcuts?.[item?.id] ||
      (item?.id <= 4 && Object.hasOwn(demo, item.name) ? demo[item.name] : null);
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
    entry.lastChild.textContent = " 轻触探索 · 广大医院";
    playing(activeItem);
    onChange();
  }
  async function open(page, detail) {
    if (!available()) return;
    if (session && detail === undefined) return session.navigate(page);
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
          setAudio,
          report: (current) => {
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
    if (!cue || cue.serial <= consumed || !available()) return;
    consumed = cue.serial;
    if (cue.target === "close") close();
    else open(cue.target);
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
