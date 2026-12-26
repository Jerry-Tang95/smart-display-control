// Keep the locally supplied PNG untouched. The light version is a presentation style.
(() => {
  "use strict";
  const G = window.Guangda;
  const local = G.base + "wordmark.png";
  const label = "广大医院·口腔颌面外科";
  G.wordmark = function (mount, config = {}, onPaper = false) {
    if (!mount) return;
    const original = onPaper || !!config.original;
    const uploaded = config.logo && location.protocol !== "file:";
    const src = uploaded ? "/media/" + config.logo : local;
    const key = [src, original, onPaper].join("|");
    if (mount.dataset.mark === key && mount.querySelector(".gd-wordmark")) return;
    mount.dataset.mark = key;
    const slot = document.createElement("span");
    slot.className = "gd-wordmark";
    slot.textContent = "广大医院";
    mount.replaceChildren(slot);
    const img = new Image();
    img.alt = uploaded ? "广大医院" : label;
    img.draggable = false;
    img.onload = () => {
      slot.classList.add(original ? "gd-original" : "gd-ivory");
      if (original && !onPaper) slot.classList.add("gd-plate");
      const mark = document.createElement("span");
      mark.style.backgroundImage = `url("${img.src}")`;
      slot.setAttribute("role", "img");
      slot.setAttribute("aria-label", img.alt);
      slot.replaceChildren(mark);
    };
    img.onerror = () => {
      if (img.src === local) return;
      img.alt = label;
      img.src = local;
    };
    img.src = src;
  };
})();
