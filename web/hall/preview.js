// Standalone sample. A signed-in administrator can also review a private draft.
(async () => {
  const G = window.Guangda;
  const draft = location.protocol !== "file:" && location.search === "?draft";
  const root = document.querySelector("#hall");
  let config = G.defaults;
  if (draft) {
    try {
      const response = await fetch("/api/hall?preview=1", { cache: "no-store" });
      if (!response.ok) throw Error();
      config = (await response.json()).preview;
      if (!config?.cards) throw Error();
    } catch {
      root.textContent = "请先登录管理后台，再预览展厅草稿。";
      return;
    }
  }
  const target = draft && /^#doctor-(\d+)$/.exec(location.hash);
  if (target) {
    const doctor = G.build(config).doctors.find((c) => !c.sample && c.ref === Number(target[1]));
    if (!doctor) {
      root.textContent = "该医生已停用或移除。请回到后台核对最新草稿。";
      return;
    }
    G.mount(root, config, { draft, detail: doctor.id }, "doctors");
    return;
  }
  const entry = !draft && location.hash === "#studio" ? "studio" : "home";
  G.mount(root, config, { draft }, entry);
})();
