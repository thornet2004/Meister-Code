// Abas do browser integrado (0.7.33, pedido do user: «ele ou eu abrir abas era útil»).
// Bloco fechado, sem nomes globais: ouve o estado que o painel do browser já pede de meio em meio segundo
// (evento «browser-state») e desenha uma aba por página aberta, com fechar, e o botão «+».
(() => {
  const strip = document.getElementById("browser-tabs"), add = document.getElementById("browser-tab-new");
  if (!strip || !add) return;
  let drawn = "", busy = false;

  async function act(action, value) {
    if (busy) return;
    busy = true;
    try {
      const result = await call("browser_tab", action, value || "");
      if (!result.ok) { showError(result.error); return; }
      render(result.tabs || []);
      if (typeof window.showBrowserForAgent === "function") await window.showBrowserForAgent();  // mostra a vista e acerta as medidas
      const active = (result.tabs || []).find((tab) => tab.active);
      const field = document.getElementById("browser-url");
      if (field && active) field.value = active.url && active.url !== "about:blank" ? active.url : "";
      if (action === "new" && field) field.focus();
    } finally { busy = false; }
  }

  function render(tabs) {
    const key = JSON.stringify(tabs.map((tab) => [tab.id, tab.title, tab.url, tab.active, tab.loading]));
    if (key === drawn) return;
    drawn = key;
    strip.replaceChildren(...tabs.map((tab) => {
      const item = document.createElement("div");
      item.className = "browser-tab" + (tab.active ? " active" : "");
      item.setAttribute("role", "tab");
      item.setAttribute("aria-selected", tab.active ? "true" : "false");
      item.dataset.tab = tab.id;
      const blank = !tab.url || tab.url === "about:blank";
      const label = document.createElement("button");
      label.type = "button";
      label.className = "browser-tab-label";
      label.textContent = (tab.loading ? "⏳ " : "") + (tab.title || (blank ? "Nova aba" : tab.url.replace(/^https?:\/\//, "")));
      label.title = blank ? "Nova aba" : tab.url;
      label.onclick = () => { if (!tab.active) act("select", tab.id); };
      const close = document.createElement("button");
      close.type = "button";
      close.className = "browser-tab-close";
      close.textContent = "×";
      close.title = "Fechar aba";
      close.setAttribute("aria-label", "Fechar aba " + (tab.title || tab.id));
      close.onclick = (event) => { event.stopPropagation(); act("close", tab.id); };
      item.append(label, close);
      return item;
    }));
    add.disabled = tabs.length >= 8;
    add.title = add.disabled ? "Máximo de 8 abas" : "Nova aba";
  }

  add.onclick = () => act("new", "");
  document.addEventListener("browser-state", (event) => render((event.detail && event.detail.tabs) || []));
})();
