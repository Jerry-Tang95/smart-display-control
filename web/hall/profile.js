// Structured profiles share the existing exhibit session, gallery and question list.
// Location drawings are fixed artwork. They never depict a treatment or a guest.
(() => {
  "use strict";
  const G = window.Guangda;
  const { h, b, pill, circle, icon } = G.ui;
  const locations = {
    brow: [124, 57, "M108 60 Q122 54 137 56"],
    eyes: [125, 82, "M113 85 Q125 90 134 84"],
    nose: [143, 94, "M137 79 L151 101 L142 106"],
    cheek: [119, 90, "M89 87 Q111 84 124 91 Q125 96 118 99"],
    skin: [102, 101, "M93 94l2 0 M110 103h1 M95 109h1"],
    jaw: [85, 134, "M71 113 Q73 134 85 137 Q105 144 125 148"],
    chin: [136, 143, "M142 133 Q148 150 134 150 L119 147"],
    face: [111, 97, "M110 50Q153 77 131 129 Q85 134 85 86 Q90 59 110 50Z"],
    neck: [94, 158, "M103 148 Q93 154 71 156 M107 160 Q92 165 76 167"],
    body: [122, 126, "M128 103 Q114 125 129 146"],
  };

  // Reuse the same vector paths on the wall, detail pages and search tiles.
  const symbols = `<svg aria-hidden="true" width="0" height="0" style="position:absolute">
      <defs>

        <radialGradient id="gp-light"><stop stop-color="#ffdc92" stop-opacity=".52"/><stop offset="1" stop-color="#ffe0a0" stop-opacity="0"/></radialGradient>
        <linearGradient id="gp-trace" x2=".72" y2="1"><stop stop-color="#b8e3d8" stop-opacity=".15"/><stop offset=".5" stop-color="#d7ede2" stop-opacity=".96"/><stop offset="1" stop-color="#bbded2" stop-opacity=".3"/></linearGradient>

      <g id="gp-rim" fill="none" stroke="#b2e9dc" stroke-width=".85" opacity=".24">
        <circle cx="100" cy="100" r="94"/><circle cx="100" cy="100" r="87" stroke-dasharray="1 7"/>
        <path d="M2 100h12m172 0h12M100 2v12m0 172v12"/>
      </g>
      <g id="gp-head" fill="none" stroke="url(#gp-trace)" stroke-width="2.35" stroke-linecap="round" stroke-linejoin="round">
        <path d="M34 161 C53 146 53 129 44 112 C28 84 36 44 65 30 C88 18 122 27 135 48 Q139 55 139 68 Q139 71 137 74 C135 82 147 92 152 100 Q154 105 144 106 Q140 107 142 113 L146 117 Q147 120 140 121 Q147 124 143 127 Q139 130 142 133 C148 146 142 153 131 150 Q106 145 85 137 Q74 133 72 116"/>
        <path d="M108 145 C103 164 110 171 126 181 M72 115 C69 109 61 109 61 96 C60 86 73 83 79 93 M68 96 Q72 91 74 100 L71 104 M135 75 Q128 68 114 72 M133 82 Q125 84 117 79 M129 83 L128 86 M142 106 Q137 107 134 105 M140 121 L134 120" stroke-width="1.8"/>
        <path d="M49 114 Q32 78 65 61 Q96 47 108 37 M65 71 Q83 59 92 52 M92 123 Q104 133 124 136 M92 88 Q107 83 120 88" stroke-width="1.2" opacity=".55"/>
      </g>
        <g id="gp-body" stroke="url(#gp-trace)" fill="none" stroke-width="2.5" stroke-linecap="round">
          <path d="M85 35 Q88 54 73 58 Q48 61 44 79 L37 141 M115 35 Q112 54 127 58 Q152 61 156 79 L163 141"/>
          <path d="M67 82 Q66 99 73 113 Q79 127 71 141 L63 162 M133 82 Q134 99 127 113 Q121 127 129 141 L137 162"/>
          <path d="M72 68 L94 73 M106 73 L128 68 M100 136v3 M73 142 Q100 169 127 142 M66 92L54 138 M134 92 L146 138" stroke-width="1.6"/>
        </g>
      </defs>
    </svg>`;

  function diagram(region) {
    const [x, y, spot] = Object.hasOwn(locations, region) ? locations[region] : locations.face;
    return `<svg viewBox="0 0 200 200" aria-hidden="true" class="gp-art">
      <use href="#gp-rim"/><use href="#gp-${region === "body" ? "body" : "head"}"/>
      <circle cx="${x}" cy="${y}" r="37" fill="url(#gp-light)"/>
      <path d="${spot}" fill="none" stroke="#ffdc93" stroke-width="4" stroke-linecap="round"/>
      <circle cx="${x}" cy="${y}" r="12" fill="none" stroke="#ffe0a2" stroke-width="1.5"/>
      <circle cx="${x}" cy="${y}" r="4.7" fill="#ffedbf"/>
    </svg>`;
  }

  const rings = `<svg aria-hidden="true" class="p-orbit" viewBox="0 0 800 800" fill="none">
      <defs><linearGradient id="gp-line-gold" x1=".1" y1=".1" x2=".95" y2=".9"><stop stop-color="#ffdea1" stop-opacity=".78"/><stop offset=".63" stop-color="#9ccfc0" stop-opacity=".09"/><stop offset="1" stop-color="#f9dda3" stop-opacity=".5"/></linearGradient></defs>
      <g stroke="url(#gp-line-gold)"><circle cx="400" cy="400" r="342"/><circle cx="400" cy="400" r="358" opacity=".48" stroke-dasharray="1 6" stroke-width="3"/>
      ${Array.from({length:15},(_,i)=>`<path opacity="${.11+i*.006}" d="M${32+i*4} 760 Q${782+i*3} ${647-i*9} ${731+i*4} ${129+i*14}"/>`).join("")}</g>
      <path fill="#fbde9e" d="M126.4 180 Q127 194 140 194.8 Q127 196 126.4 210 Q125 196 112 194.8 Q125 194 126.4 180"/>
      </svg>`;

  function portrait(media, cls, alt, lazy = false) {
    const { x, y, scale } = media.portrait;
    const focus = `${Number(x ?? 50)}% ${Number(y ?? 0)}%`;
    return `<span class="g-photo gp-portrait ${cls}">
      <img alt="${h(alt)}" draggable="false" ${lazy ? 'loading="lazy" decoding="async"' : ""}
        style="object-position:${focus};transform-origin:${focus};transform:scale(${Number(scale ?? 100) / 100})"
        src="/media/${Number(media.id)}"></span>`;
  }

  function bookmark(saved) {
    return b("bookmark", icon(saved ? "bookmark-check" : "bookmark") + (saved ? "已收藏" : "收藏"),
      "p-save", `aria-pressed="${saved}"`);
  }

  const projectsFor = (catalog, ref) => catalog.projects.filter((p) => p.feature?.doctor === ref);
  function doctor(card, catalog, saved, adjacent) {
    const { role, position, credits, transparent } = card.profile;
    const projects = projectsFor(catalog, card.ref);
    const tiles = projects.map((p) => b("related:projects:" + p.id,
      `${diagram(p.feature.region)}<strong>${h(p.title)}</strong>
       <small>${h(p.subtitle)}</small>${icon("arrow-up-right")}`, "p-topic")).join("");
    const awards = credits.map((item) =>
      `<li>${icon("award")}<span>${h(item.org)}</span><b>${h(item.role)}</b></li>`).join("");
    const bio = pill("bio", card.media.length > 1 ? "简介图集" : "医生介绍", "book-open-text", "gold");
    return `<section class="p-page p-person" aria-label="医生资料">
      <div class="p-portrait ${transparent ? "" : "gp-framed"}">
        ${rings}
        ${portrait(card.media[0], "p-sitter", card.title + "形象照")}
        <div class="p-caps" aria-hidden="true">GUANGDA　 /　 MEDICAL TEAM</div>
        <div class="gp-actions">
          ${adjacent ? circle("adjacent:-1", "arrow-left", "上一位医生", 'data-step="-1"') : ""}
          ${bio}
          ${adjacent ? circle("adjacent:1", "arrow-right", "下一位医生", 'data-step="1"') : ""}
        </div>
      </div>
      <div class="p-id">
        <div class="p-bar">
          <div class="p-kicker">${G.departments[card.department]}<span></span>${h(card.subtitle)}</div>
          ${bookmark(saved)}
        </div>
        <div class="p-heading">
          <h1 class="${card.title.length > 3 ? "gp-long" : ""}">${h(card.title)}</h1>
          ${role || position ? `<div class="p-post"><b>${h(role)}</b><span>${h(position)}</span></div>` : ""}
        </div>
      </div>
      ${tiles ? `<section class="p-special">
        <h2>特色项目</h2><div class="p-choices">${tiles}</div>
      </section>` : `<section class="p-special"><h2>个人简介</h2><p>${h(card.body)}</p></section>`}
      ${awards ? `<section class="p-academic">
        <h2>专业资历</h2><ul>${awards}</ul>
      </section>` : ""}
    </section>`;
  }

  function project(card, catalog, saved, added) {
    const { doctor, region, link } = card.feature;
    const staff = catalog.doctors.find((d) => d.ref === doctor);
    const related = link && catalog.projects.find((p) => p.ref === link && !p.feature);
    const topics = projectsFor(catalog, doctor);
    const index = topics.indexOf(card);
    const next = topics[(index + 1) % topics.length];
    const label = G.regions[region] || { face: "面部", neck: "颈部", body: "身体" }[region];
    return `<section class="p-page p-project" aria-label="特色项目">
      <div class="p-anatomy">${diagram(region)}<small>${h(label)}示意　·　仅作部位导览</small></div>
      <article class="p-intro">
        <div class="p-bar"><div class="p-kicker">${G.departments[card.department]}<span></span>特色项目　${index + 1} / ${topics.length}</div>${bookmark(saved)}</div>
        <h1>${h(card.title)}</h1>
        ${card.subtitle ? `<h3>${h(card.subtitle)}</h3>` : ""}
        <p>${h(card.body)}</p>
        ${card.question ? b("add", `<span>${h(card.question)}<small>${added ? "已加入 · 查看清单" : "加入面诊清单"}</small></span>${icon(added ? "check" : "plus")}`, "g-question") : ""}
        <small>项目是否适合、可能的风险与替代方案，请在面诊时与医生确认。</small>
        <div class="p-links">
          ${staff ? pill("related:doctors:" + staff.id, h(staff.title) + " · 医生主页", "stethoscope", "gold") : ""}
          ${related ? pill("related:projects:" + related.id, "关联项目", "layers", "glass") : ""}
          ${card.department === "jaw" ? pill("model", "3D 观察", "box", "glass") : ""}
          ${topics.length > 1 ? b("nextTopic:" + next.id, "下一项目" + icon("arrow-right"), "g-link", 'data-step="1"') : ""}
        </div>
      </article>
    </section>`;
  }
  G.profile = { doctor, project, diagram, symbols, portrait };
})();
