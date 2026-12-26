let state,
  active,
  next,
  started,
  elapsed = 0,
  timer,
  generation = 0;
let applied = 0,
  index = 0,
  fault = "",
  ended = false,
  busy = false;
const pool = { IMG: [], VIDEO: [] };
const background = new Audio();
const exhibit = window.Guangda.host(() => {
  // Keep the automatic timeline moving under the guest UI. Only its audio is suppressed.
  background.muted = !!exhibit.page;
  if (active?.tagName === "VIDEO")
    active.muted = !!exhibit.page || state.muted || active.volume === 0;
  report();
});
let trackId = null, musicError = "", musicAttempt = 0;
let musicPlaying = false;
const now = () => performance.now() / 1000;
const duration = () =>
  active?.tagName === "VIDEO" ? active.duration : active?.item.seconds || 0;
function position() {
  if (!active) return 0;
  if (active.tagName === "VIDEO") return active.currentTime;
  return Math.min(duration(), elapsed + (started ? now() - started : 0));
}
async function send(path, data) {
  return fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Display": "1" },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(4000),
  });
}
// Only one in-flight acknowledgement. Rapid taps may change the section several
// times before SQLite commits. Sample the latest state again when the call ends.
let reporting = false, reportAgain = false;
function report() {
  if (!applied || applied !== state.version || exhibit.pending) return;
  if (reporting) {
    reportAgain = true;
    return;
  }
  reporting = true;
  send("report", {
    version: applied,
    hall: exhibit.page,
    id: active?.item.id,
    index,
    position: position(),
    duration: duration(),
    ended,
    error: exhibit.error || fault,
    muted: active?.muted ?? state.muted,
    music: {
      id: trackId,
      playing: musicPlaying && !background.muted && !background.paused && !background.ended && background.volume > 0,
      error: musicError,
    },
  }).catch(() => {}).finally(() => {
    reporting = false;
    if (reportAgain) {
      reportAgain = false;
      report();
    }
  });
}
function syncMusic() {
  const config = state.music;
  const selected = active && config?.enabled
    ? config.override || active.item.music_id || state.scene.music_id || null
    : null;
  if (selected !== trackId) {
    musicAttempt++;
    background.pause();
    background.removeAttribute("src");
    background.load();
    trackId = selected;
    musicPlaying = false;
    musicError = "";
    if (trackId) background.src = "/music/" + trackId;
  }
  if (!trackId) return;
  background.loop = config.loop;
  background.volume = (config.volume * state.master) / 10000;
  if (state.paused || ended || !background.volume) {
    musicAttempt++;
    background.pause();
    musicPlaying = false;
    musicError = "";
    return;
  }
  if (!background.paused || (background.ended && !config.loop)) return;
  const attempt = ++musicAttempt;
  background.play().then(() => {
    if (attempt !== musicAttempt) return;
    musicError = "";
    musicPlaying = !background.paused && !background.ended;
    report();
  }).catch(error => {
    if (attempt !== musicAttempt || error.name === "AbortError") return;
    musicPlaying = false;
    musicError = error.name === "NotAllowedError"
      ? "背景音乐需要在播放端点击一次以启用声音"
      : "背景音乐无法播放，请检查文件或重新选择";
    report();
  });
}
background.onended = report;
background.onerror = () => {
  if (!trackId) return;
  musicPlaying = false;
  musicError = "背景音乐加载失败，请检查文件";
  report();
};
function preload(item) {
  const tag = item.kind === "video" ? "VIDEO" : "IMG";
  const el = pool[tag].pop() || document.createElement(tag);
  el.item = item;
  exhibit.decorate(el);
  el.preload = "auto";
  el.playsInline = true;
  el.muted = true;
  el.ready = new Promise((resolve) => {
    const timeout = setTimeout(() => finish(false), 10000);
    function finish(ok) {
      clearTimeout(timeout);
      el.onerror = el.onloadeddata = el.onload = null;
      el.cancel = null;
      resolve(ok);
    }
    el.cancel = el.onerror = () => finish(false);
    el[el.tagName === "VIDEO" ? "onloadeddata" : "onload"] = () => finish(true);
    el.src = "/media/" + item.id + "?cursor=" + state.cursor;
  });
  return el;
}
function release(el) {
  if (!el) return;
  el.cancel?.();
  el.onended = el.onerror = null;
  el.pause?.();
  el.remove();
  el.removeAttribute("src");
  el.load?.();
  el.ready = el.item = null;
  el.style.opacity = 0;
  el.style.transition = "";
  if (pool[el.tagName].length < 3) pool[el.tagName].push(el);
}
function advance() {
  if (busy || state.paused) return;
  if (!state.scene.loop && index === state.scene.items.length - 1) {
    ended = true;
    syncMusic();
    report();
    return;
  }
  show((index + 1) % state.scene.items.length);
}
async function activate() {
  clearTimeout(timer);
  if (!active || busy) return;
  const el = active,
    version = state.version;
  syncMusic();
  if (el.tagName === "VIDEO") {
    el.volume = (state.volume * state.master) / 10000;
    el.muted = !!exhibit.page || state.muted || el.volume === 0;
    if (state.paused) el.pause();
    else if (!ended) {
      try {
        await el.play();
      } catch {
        if (version !== state.version || el !== active) return;
        el.muted = true;
        try {
          await el.play();
          fault = "浏览器限制有声播放，请在播放端点击启用音频";
        } catch {
          return show(index, 1);
        }
      }
    }
  } else {
    elapsed = position();
    started = state.paused || ended ? 0 : now();
    if (started)
      timer = setTimeout(advance, Math.max(0, duration() - elapsed) * 1000);
  }
  if (version !== state.version || el !== active || busy) return;
  applied = version;
  report();
}
async function show(target, failures = 0) {
  const run = ++generation,
    list = state.scene.items;
  clearTimeout(timer);
  busy = true;
  if (!list.length || failures >= list.length) {
    release(next);
    next = null;
    release(active);
    active = null;
    exhibit.playing(null);
    syncMusic();
    fault = "无可用素材，已启用保底画面";
    applied = state.version;
    busy = false;
    report();
    timer = setTimeout(() => show(0), 15000);
    return;
  }
  const item = list[target];
  let el = next?.item === item ? next : preload(item);
  if (next !== el) release(next);
  next = null;
  let loaded = await el.ready;
  if (!loaded && run === generation) {
    release(el);
    el = preload(item);
    loaded = await el.ready;
  }
  if (run !== generation) return release(el);
  if (!loaded) {
    release(el);
    return show((target + 1) % list.length, failures + 1);
  }
  const old = active;
  el.style.objectFit = state.scene.fit;
  document.body.append(el);
  el.getBoundingClientRect();
  el.style.transition = state.scene.fade ? "opacity .35s" : "";
  el.style.opacity = 1;
  if (old) {
    old.pause?.();
    old.onended = old.onerror = null;
    if (state.scene.fade) setTimeout(() => release(old), 390);
    else release(old);
  }
  active = el;
  exhibit.playing(el.item);
  index = target;
  elapsed = started = 0;
  ended = busy = false;
  fault = failures ? "已跳过故障素材" : "";
  el.onended = advance;
  el.onerror = () => {
    if (el === active && !busy) show((index + 1) % list.length, 1);
  };
  const following = list[(target + 1) % list.length];
  if (list.length > 1 && (state.scene.loop || target < list.length - 1))
    next = preload(following);
  await activate();
}
function receive(value) {
  if (state && value.version <= state.version) return;
  const change = value.cursor !== state?.cursor;
  state = value;
  exhibit.sync(value);
  if (change) show(value.index);
  else if (!busy) activate();
}
async function poll() {
  try {
    const response = await fetch("/api/screen", {
      signal: AbortSignal.timeout(4000),
    });
    if (response.ok) receive(await response.json());
  } catch {}
}
async function start() {
  const code = location.hash.slice(1);
  if (code) {
    history.replaceState(null, "", "/display");
    await send("pair", { code });
  }
  const events = new EventSource("/api/events");
  events.onmessage = (event) => receive(JSON.parse(event.data));
  poll();
  setInterval(poll, 10000);
  setInterval(report, 2000);
}
document.addEventListener("click", (event) => {
  if (event.target.closest("#hall, #touchActions")) return;
  if (!document.fullscreenElement)
    document.documentElement.requestFullscreen().catch(() => {});
  if (active) {
    fault = "";
    activate();
  }
});
start().catch(() => setTimeout(start, 3000));
