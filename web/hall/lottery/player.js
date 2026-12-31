// Device-only adapter. The running playlist stays mounted under the dialog.
window.Guangda.lotteryPlayer = function (changed) {
  "use strict";
  const G = window.Guangda;
  let state, session, offer, controller, pollTimer, round, operation, firstSeen;
  let allowed = false, failures = 0, returnedTicket = "";
  const entry = G.packetEntry(launch);
  document.body.append(entry.node);

  function display() {
    const config = offer?.config;
    const periodic = config?.visibility === "periodic" && (config.access === "self" || !offer.ticket) &&
      (performance.now() - firstSeen) % 30000 > 13000;
    const waiting = config?.visibility === "grant" && !offer.ticket;
    entry.display(allowed && !session && !waiting && !periodic && config);
  }
  function stop() {
    allowed = false;
    clearTimeout(pollTimer);
    controller?.abort();
    controller = offer = null;
    session?.close();
    display();
  }
  function sync(next, active, host) {
    state = next;
    if (!active || host.fallback || host.pending || host.page || state.hall?.standby ||
        !["默认播放", "定时播放"].includes(state.mode)) {
      if (allowed) stop();
      return;
    }
    if (allowed) {
      session?.sound();
      return;
    }
    if (active.cursor !== state.cursor) return;
    allowed = true;
    failures = 0;
    poll();
  }
  async function poll() {
    if (!allowed || controller) return;
    clearTimeout(pollTimer);
    const token = controller = new AbortController();
    let change = false;
    try {
      const res = await fetch("/api/lottery/display", {signal: G.deadline(3400, token.signal), cache: "no-store"});
      if (!res.ok && res.status !== 401) throw Error();
      const data = res.ok ? await res.json() : {};
      if (controller !== token) return;
      // An older poll can arrive after the guest returned to playback.
      if (returnedTicket && data.ticket === returnedTicket) data.ticket = "";
      failures = 0;
      if (data.id !== offer?.id) firstSeen = performance.now();
      change = !!offer !== !!data.enabled || (offer && offer.revision !== data.revision);
      offer = data.enabled ? data : null;
      // A final result belongs to the visitor even though the *next* draw
      // has just become unavailable. An explicit stop still has priority.
      if (session && !(session.pending && data.depleted === round.id)) {
        if (!offer || offer.id !== round.id || (!session.pending &&
            (round.config.style !== offer.config.style || round.config.edition !== offer.config.edition)))
          session.close();
        else session.update(offer);
      }
    } catch {
      if (controller !== token) return;
      if (++failures >= 2) {
        offer = null;
        if (!session?.pending) session?.close();
      }
    } finally {
      if (controller === token) {
        controller = null;
        display();
        if (change && !session) changed();
        pollTimer = setTimeout(poll, offer ? 1250 : 2200);
      }
    }
  }
  async function submit(style, ticket) {
    const request = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, "0")).join("");
    const body = JSON.stringify({id: round.id, revision: offer?.revision ?? round.revision, style, ticket, request});
    const token = operation = new AbortController();
    // A lost response may follow a committed draw. Always reuse the same
    // request and never retry a rejected choice with a replacement ticket.
    for (let i = 0; i < 2 && !token.signal.aborted; i++) {
      let res, data;
      try {
        res = await fetch("/api/lottery/draw", {
          method: "POST", body, headers: {"Content-Type": "application/json", "X-Display": "1"},
          signal: G.deadline(4000, token.signal),
        });
        data = await res.json();
      } catch { continue; }
      if (res.ok) {
        // A fast reveal can finish before the next poll. Do not briefly
        // offer the previous ticket to the next person in the queue.
        if (offer?.ticket === ticket) offer = null;
        return data;
      }
      if (res.status < 500) throw Error(data.error || "请联系工作人员核对本轮记录");
    }
    throw Error("结果暂未送达，请工作人员查本轮记录");
  }
  function launch(origin) {
    if (!allowed || !offer || session || entry.node.hidden || document.querySelector("#letterDialog[open]")) return;
    round = offer;
    session = G.packetSession({
      offer, origin, volume: () => state.muted || state.paused ? 0 : state.master * state.volume / 10000,
      change: changed, submit,
      exit(unused) {
        operation?.abort();
        if (unused && round.config.access !== "self") {
          returnedTicket = unused;
          if (offer?.ticket === unused) offer = null;
          fetch("/api/lottery/release", {
            method: "POST", keepalive: true,
            body: JSON.stringify({id: round.id, ticket: unused}),
            headers: {"Content-Type": "application/json", "X-Display": "1"},
          }).catch(() => {}); // The grant also has an independent server expiry.
        }
        session = operation = round = null;
        changed();
        if (allowed) {
          display();
          poll();
        }
      },
    });
    display();
    session.start();
  }
  function report() {
    const active = session?.pending ? round : offer || round;
    if (!active || (!session && (!entry.node.getClientRects().length || entry.node.hidden))) return;
    return {id: active.id, revision: active.revision, stage: session ? session.stage() : "entry"};
  }
  return { sync, stop, report, close: () => session?.close(), get open() { return !!session; } };
};
