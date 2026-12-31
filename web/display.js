let state,
  active,
  startingVideo,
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
// The scene and report index always use the original published positions.
// Only the traversal order changes, including while the server is offline.
let order = null, nextOrder = null, loadingIndex = 0;
let loadingMedia, retiring, fadeTimer;
let lastFrame;
const pool = { IMG: [], VIDEO: [] };
const background = new Audio();
const picker = window.Guangda.scenePicker({
  current: () => state,
  submit: (command) => send("scene-picker", command),
  receive,
  refresh: poll,
  exitHall: () => exhibit.close(),
});
const letters = window.Guangda.letterPlayer?.(picker.close);
const lottery = window.Guangda.lotteryPlayer?.(guestChanged);
function syncGuests() {
  const playing = document.hidden ? null : active;
  lottery?.sync(state, playing, exhibit);
  letters?.sync(state, lottery?.open ? null : playing, exhibit);
}
const exhibit = window.Guangda.host(() => {
  picker.close();
  syncGuests();
  guestChanged();
}, picker.toggle);
function guestChanged() {
  if (lottery?.open) picker.close();
  letters?.sync(state, document.hidden || lottery?.open ? null : active, exhibit);
  // Keep the automatic timeline moving under the guest UI. Only its audio is suppressed.
  background.muted = !!exhibit.page || !!lottery?.open;
  if (active?.tagName === "VIDEO")
    active.muted = background.muted || state.muted || active.volume === 0;
  if (startingVideo) videoSettings(startingVideo);
  report();
}
document.querySelector("#touchActions").addEventListener("click", syncGuests);
document.addEventListener("visibilitychange", syncGuests);
window.addEventListener("pagehide", () => {
  lottery?.stop();
  letters?.sync(state, null, exhibit);
});
window.addEventListener("pageshow", syncGuests);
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
    signal: window.Guangda.deadline(4000),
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
    lottery: lottery?.report(),
    cue: exhibit.consumed || undefined,
    fallback: exhibit.fallback,
    id: active?.item.id,
    index,
    order: order || undefined,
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
  el.cursor = state.cursor;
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
  el.ready = el.item = el.failures = null;
  el.style.opacity = 0;
  el.style.transition = "";
  if (pool[el.tagName].length < 3) pool[el.tagName].push(el);
}
function shuffledRound(items, last) {
  const result = items.map((_, i) => i);
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  const first = result.findIndex((i) => items[i].id !== items[last].id);
  if (first > 0) [result[0], result[first]] = [result[first], result[0]];
  // A new round must not replay the previous permutation when alternatives exist.
  if (result.length > 2 && result.every((pos, i) => pos === order[i]))
    [result[1], result[2]] = [result[2], result[1]];
  return result;
}
function followingIndex(current, commit = false) {
  const items = state.scene.items;
  if (!order) return (current + 1) % items.length;
  const slot = order.indexOf(current) + 1;
  if (slot < order.length) return order[slot];
  nextOrder ??= shuffledRound(items, current);
  const first = nextOrder[0];
  if (commit) {
    order = nextOrder;
    nextOrder = null;
  }
  return first;
}
function lastInRound() {
  return index === (order ? order[order.length - 1] : state.scene.items.length - 1);
}
function prepareFollowing() {
  release(next);
  next = null;
  const items = state.scene.items;
  if (items.length > 1 && (state.scene.loop || !lastInRound()))
    next = preload(items[followingIndex(index)]);
}
function advance() {
  if (busy || state.paused) return;
  if (!state.scene.loop && lastInRound()) {
    ended = true;
    syncMusic();
    report();
    return;
  }
  show(followingIndex(index, true));
}
// Some decoders resolve play(), then stop advancing without firing error or
// ended. Count foreground playback time only, never intentional holds or sleep.
function checkVideo() {
  if (document.hidden || busy || state?.paused || ended || active?.tagName !== "VIDEO" ||
      applied !== state.version) {
    lastFrame = null;
    return;
  }
  if (active.ended) return advance();
  const at = now(), mediaTime = active.currentTime;
  if (!lastFrame || lastFrame.mediaTime !== mediaTime || at - lastFrame.sample > 5) {
    lastFrame = { mediaTime, sample: at, since: at };
    return;
  }
  lastFrame.sample = at;
  if (at - lastFrame.since >= 15) skipFailed(index, active.failures);
}
function videoSettings(el) {
  el.volume = (state.volume * state.master) / 10000;
  el.muted = !!exhibit.page || !!lottery?.open || state.muted || el.volume === 0 || (el === startingVideo && state.paused);
}
async function startVideo(el) {
  const run = generation;
  // A decoded first frame does not guarantee that playback can start.
  // Bound each attempt even when a media driver never settles play().
  async function play() {
    let timeout;
    try {
      await Promise.race([
        el.play(),
        new Promise((_, reject) => { timeout = setTimeout(reject, 10000); }),
      ]);
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timeout);
    }
  }
  if (await play()) return true;
  if (run !== generation || el.muted || el.error) return false;
  el.muted = true;
  return play();
}
async function activate(startedVideo = false) {
  if (busy) return;
  if (!active) {
    // Preserve the recovery timer when a command arrives on the fallback screen.
    applied = state.version;
    report();
    return;
  }
  clearTimeout(timer);
  const el = active,
    version = state.version;
  syncMusic();
  if (el.tagName === "VIDEO") {
    if (!startedVideo) videoSettings(el);
    if (state.paused) el.pause();
    else if (!ended && !startedVideo && el.paused) {
      const ok = await startVideo(el);
      if (version !== state.version || el !== active || busy) return;
      if (!ok) return skipFailed(index, el.failures);
    }
    if (el.muted && !exhibit.page && !lottery?.open && !state.muted && el.volume > 0)
      fault = "浏览器限制有声播放，请在播放端点击启用音频";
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
function skipFailed(target, failed = new Set()) {
  failed.add(target);
  const list = state.scene.items;
  const slot = order ? order.indexOf(target) : target;
  // A failed tail must not start a second pass through a single-run scene.
  if (!state.scene.loop && slot === list.length - 1 && active?.cursor === state.cursor && !failed.has(index)) {
    busy = false;
    ended = true;
    fault = "已跳过故障素材";
    return activate();
  }
  // Keep the permutation fixed during recovery. A new shuffle could skip
  // the only playable file or count the same broken file twice.
  let nextSlot = (slot + 1) % list.length;
  if (failed.size < list.length) {
    while (failed.has(order ? order[nextSlot] : nextSlot)) nextSlot = (nextSlot + 1) % list.length;
  }
  return show(order ? order[nextSlot] : nextSlot, failed);
}
async function show(target, failed = new Set()) {
  const run = ++generation,
    list = state.scene.items;
  // play() can already produce sound before its promise settles. Supersede
  // that request immediately, leaving release() to its own generation.
  if (startingVideo) {
    startingVideo.muted = true;
    startingVideo.pause();
    startingVideo = null;
  }
  loadingMedia?.cancel?.();
  loadingMedia = null;
  lastFrame = null;
  // Hold the old frame, but never let its sound overlap the next decoder.
  if (active?.tagName === "VIDEO") active.pause();
  clearTimeout(timer);
  busy = true;
  loadingIndex = target;
  if (!list.length || failed.size >= list.length) {
    release(next);
    next = null;
    release(active);
    active = null;
    exhibit.playing(null);
    syncMusic();
    fault = "无可用素材，已启用保底画面";
    ended = false;
    exhibit.setFallback(true);
    syncGuests();
    applied = state.version;
    busy = false;
    report();
    timer = setTimeout(() => show(order?.[0] ?? 0), 15000);
    return;
  }
  const item = list[target];
  // Volume, guide and music commands rehydrate the scene JSON, but do not
  // invalidate an already buffered successor on the same playback cursor.
  let el = next?.cursor === state.cursor && next.item.id === item.id ? next : preload(item);
  el.item = item;
  if (next !== el) release(next);
  next = null;
  loadingMedia = el;
  let loaded = await el.ready;
  if (!loaded && run === generation) {
    release(el);
    loadingMedia = el = preload(item);
    loaded = await el.ready;
  }
  if (loadingMedia === el) loadingMedia = null;
  const startNow = loaded && el.tagName === "VIDEO" && !state.paused;
  if (startNow && run === generation) {
    // Commit the new frame only after play succeeds. Keep the last usable
    // frame and carry the same failed set across load and decoder failures.
    startingVideo = el;
    videoSettings(el);
    loaded = await startVideo(el);
    if (startingVideo === el) startingVideo = null;
  }
  if (run !== generation) return release(el);
  if (!loaded) {
    release(el);
    return skipFailed(target, failed);
  }
  const old = active;
  clearTimeout(fadeTimer);
  release(retiring);
  retiring = null;
  el.style.objectFit = state.scene.fit;
  document.body.append(el);
  el.getBoundingClientRect();
  const fade = state.scene.fade && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.style.transition = fade ? "opacity .35s" : "";
  el.style.opacity = 1;
  if (old) {
    old.pause?.();
    old.onended = old.onerror = null;
    if (fade) {
      retiring = old;
      fadeTimer = setTimeout(() => {
        release(retiring);
        retiring = null;
      }, 390);
    }
    else release(old);
  }
  active = el;
  active.cursor = state.cursor;
  active.failures = failed;
  exhibit.setFallback(false);
  exhibit.playing(el.item);
  syncGuests();
  index = target;
  elapsed = started = 0;
  ended = busy = false;
  fault = failed.size ? "已跳过故障素材" : "";
  el.onended = advance;
  el.onerror = () => {
    if (el === active && !busy) skipFailed(index, failed);
  };
  prepareFollowing();
  await activate(startNow);
}
function receive(value) {
  if (state && value.version <= state.version) return;
  const change = value.cursor !== state?.cursor;
  const reordered = !!value.shuffle !== !!order;
  if (change || reordered) {
    order = value.shuffle || null;
    nextOrder = value.next_order || null;
    const anchor = busy ? loadingIndex : index;
    if (!change && order && (busy || active) && order[0] !== anchor) {
      // The screen may have advanced while the operator's request was in flight.
      order = [anchor, ...order.filter((i) => i !== anchor)];
    }
  }
  if (value.paused !== state?.paused) lastFrame = null;
  state = value;
  if ((busy || change) && (change || state.paused || !state.music?.enabled)) {
    musicAttempt++;
    background.pause();
    musicPlaying = false;
  }
  // Finish closing the exhibit before deciding whether to reveal the player controls.
  const priorCue = exhibit.consumed;
  exhibit.sync(value);
  if (exhibit.consumed !== priorCue) {
    lottery?.close();
    if (value.cue?.target === "close") letters?.close();
  }
  picker.sync(value, change);
  syncGuests();
  if (change) show(value.index);
  else if (startingVideo) videoSettings(startingVideo);
  else if (!busy) {
    if (reordered && active) prepareFollowing();
    activate();
  }
}
let polling = false, lastPoll = 0, events;
async function poll() {
  if (polling) return;
  polling = true;
  lastPoll = now();
  try {
    const response = await fetch("/api/screen", {
      signal: window.Guangda.deadline(4000),
    });
    if (response.ok) receive(await response.json());
  } catch {
    // Keep the current timeline alive while the local service restarts.
  } finally {
    polling = false;
  }
}
function connect() {
  if (typeof EventSource !== "function") return;
  try {
    events = new EventSource("/api/events");
    events.onmessage = (event) => receive(JSON.parse(event.data));
    events.onerror = () => {
      if (events.readyState !== EventSource.CLOSED) return; // Native reconnect.
      events = null;
      setTimeout(connect, 10000);
    };
  } catch {
    events = null;
  }
}
async function start(code) {
  if (code) {
    history.replaceState(null, "", "/display");
    try {
      const result = await send("pair", { code });
      if (result.status >= 500) throw Error();
    } catch {
      // The fragment is gone; retain it only in this retry until pairing completes.
      return setTimeout(() => start(code), 3000);
    }
  }
  connect();
  poll();
  setInterval(() => {
    if (now() - lastPoll >= (events?.readyState === 1 ? 9.9 : 0.9)) poll();
  }, 1000);
  window.addEventListener("online", poll);
  document.addEventListener("visibilitychange", () => {
    lastFrame = null;
    if (!document.hidden) poll();
  });
  setInterval(checkVideo, 2000);
  setInterval(report, 2000);
}
document.addEventListener("click", (event) => {
  if (event.target.closest("#hall, #touchActions, #sceneEntry, #scenePicker, #letterSky, #letterDialog, .gd-float, .gd-flowers")) return;
  if (!document.fullscreenElement)
    document.documentElement.requestFullscreen?.().catch(() => {});
  if (active) {
    fault = "";
    activate();
    if (document.querySelector("#scenePicker").hidden) letters?.playbackClick();
    picker.playbackClick();
  }
});
start(location.hash.slice(1));
