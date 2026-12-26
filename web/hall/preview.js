// Standalone sample. A signed-in administrator can also review a private draft.
(async () => {
  const G = window.Guangda;
  const draft = location.protocol !== "file:" && location.search === "?draft";
  const root = document.querySelector("#hall");
  let config = G.defaults;
  if (draft) {
    try {
      const response = await fetch("/api/hall", { cache: "no-store" });
      if (!response.ok) throw Error();
      const result = await response.json();
      config = result.draft || result.live;
    } catch {
      root.textContent = "请先登录管理后台，再预览展厅草稿。";
      return;
    }
  }
  const entry = !draft && location.hash === "#studio" ? "studio" : "home";
  G.mount(root, config, { draft }, entry);
})();
