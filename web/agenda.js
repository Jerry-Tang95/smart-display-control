// A read-only projection of the same Beijing-time rules used by the player.
const agenda = (() => {
  "use strict";
  const pad = n => String(n).padStart(2, "0");
  const clock = n => pad(Math.floor(n / 60)) + ":" + pad(n % 60);
  const beijing = () => new Date((status.now + 8 * 3600) * 1000);
  const today = () => beijing().toISOString().slice(0, 10);
  const minute = () => beijing().getUTCHours() * 60 + beijing().getUTCMinutes();
  let selection;
  function mount(root) {
    if (!selection || selection.session !== sessionEpoch) {
      selection = { day: today(), minute: minute(), session: sessionEpoch };
    }
    root.innerHTML = `<div class="agenda-heading">
        <div><h2>全天预览</h2><small>按北京时间查看自动计划，不影响大屏。</small></div>
        <div class="agenda-calendar">
          <button type="button" data-day="-1" aria-label="前一天">${icon("chevron-left")}</button>
          <input type="date" aria-label="预览日期" min="0001-01-01" max="9999-12-31">
          <button type="button" data-day="1" aria-label="后一天">${icon("chevron-right")}</button>
          <button type="button" data-day="today">今天</button>
          <button type="button" data-day="refresh" aria-label="刷新预览">${icon("refresh-cw")}</button>
        </div>
      </div>
      <div class="agenda-message" role="status"></div>
      <div class="agenda-body" hidden>
        <div class="agenda-meter">
          <div class="agenda-bands"></div>
          <input type="range" min="0" max="1439" step="1" aria-label="拖动查看播放时间">
        </div>
        <div class="agenda-axis" aria-hidden="true"><span>00:00</span><span>06:00</span>
          <span>12:00</span><span>18:00</span><span>24:00</span></div>
        <div class="agenda-spot">
          <input type="time" aria-label="预览时刻" required>
          <div aria-live="polite" aria-atomic="true" class="agenda-focus"></div>
        </div>
        <div class="agenda-spans" aria-label="当天自动排期"></div>
      </div>`;
    const q = (selector) => root.querySelector(selector);
    const calendar = q("input[type=date]");
    const timeField = q("input[type=time]");
    const slider = q("input[type=range]");
    const body = q(".agenda-body");
    const message = q(".agenda-message");
    const list = q(".agenda-spans");
    let request = 0, spans = [], selected;
    function selectMinute(value) {
      if (!spans.length) return;
      const i = spans.findIndex(s => s.start <= value && value < s.end);
      if (i < 0) return;
      selection.minute = value;
      timeField.value = clock(value);
      slider.value = value;
      slider.setAttribute("aria-valuetext", clock(value));
      if (selected === i) return;
      selected = i;
      const span = spans[i];
      Array.from(list.children).forEach((el, index) => el.setAttribute("aria-pressed", index === i));
      const also = span.plans.slice(1);
      const winner = span.plans[0];
      const detail = also.map(plan => {
        const why = winner.special !== plan.special ? "特殊活动优先" :
          winner.priority !== plan.priority ? "优先级较低" : "同级，创建较晚";
        return `<li>${esc(plan.name)} <small>· ${why}</small></li>`;
      }).join("");
      q(".agenda-focus").innerHTML = `<strong>${esc(span.scene)}</strong>
        <span>${span.label} · ${clock(span.start)} – ${clock(span.end)}${winner ?
          " · " + esc(winner.name) + " · 优先级 " + winner.priority : ""}</span>
        ${also.length ? `<details><summary>同时命中，未生效的计划 · ${also.length}</summary><ul>${detail}</ul></details>` : ""}`;
    }
    function draw(data) {
      const plans = new Map(data.plans.map(plan => [plan.id, plan]));
      const scenes = new Map(data.scenes.map(scene => [scene.id, scene.name]));
      spans = data.spans.map(s => {
        const matched = s.plans.map(id => plans.get(id));
        const winner = matched[0];
        return { ...s, plans: matched, scene: scenes.get(winner?.scene ?? data.default) || "安全保底",
          kind: !winner ? "base" : winner.special ? "event" : "normal",
          label: !winner ? "默认场景" : winner.special ? "特殊活动" : "常规计划" };
      });
      q(".agenda-bands").innerHTML = spans.map(s => `<span class="${s.kind}" style="flex:${s.end - s.start}"></span>`).join("");
      list.innerHTML = spans.map((s, i) => `<button type="button" data-span="${i}">
        <span class="agenda-hours">${clock(s.start)} – ${clock(s.end)}</span>
        <span class="agenda-tag ${s.kind}">${s.label}</span>
        <span class="agenda-entry">${esc(s.scene)}${s.plans[0] ? `<small>${esc(s.plans[0].name)}</small>` : ""}</span>
        ${s.plans.length > 1 ? `<small class="agenda-other">另 ${s.plans.length - 1} 项</small>` : ""}
      </button>`).join("");
      selected = -1;
      body.hidden = false;
      selectMinute(selection.minute);
    }
    async function load(day) {
      const current = ++request;
      selection.day = calendar.value = day;
      q('[data-day="-1"]').disabled = day === "0001-01-01";
      q('[data-day="1"]').disabled = day === "9999-12-31";
      body.hidden = true;
      message.textContent = "正在读取排期…";
      try {
        const data = await api("agenda?day=" + encodeURIComponent(day));
        if (current !== request || !root.isConnected) return;
        draw(data);
        message.textContent = "";
      } catch (error) {
        if (current === request) message.textContent = error.message;
      }
    }
    root.onclick = (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      const { day, span } = button.dataset;
      if (span !== undefined) return selectMinute(spans[+span].start);
      if (day === "today") {
        selection.minute = minute();
        return load(today());
      }
      if (day === "refresh") return load(selection.day);
      if (day === "-1" || day === "1") {
        const target = new Date(selection.day + "T00:00:00Z");
        target.setUTCDate(target.getUTCDate() + Number(day));
        load(target.toISOString().slice(0, 10));
      }
    };
    calendar.onchange = () => {
      if (calendar.value && calendar.validity.valid) load(calendar.value);
      else calendar.value = selection.day;
    };
    timeField.onchange = () => {
      if (timeField.value) selectMinute(Math.floor(timeField.valueAsNumber / 60000));
      else timeField.value = clock(selection.minute);
    };
    slider.oninput = () => selectMinute(+slider.value);
    load(selection.day);
  }
  return { mount };
})();
