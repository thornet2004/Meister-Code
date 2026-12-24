"use strict";
// Aviso de arranque: ferramentas e integrações MCP novas no catálogo.
// Pergunta se queres instalar. Tudo dentro de uma IIFE: só expõe window.CatalogNews.
(() => {
  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const mb = (bytes) => bytes >= 1048576 ? Math.round(bytes / 1048576) + " MB" : bytes > 0 ? "< 1 MB" : "";

  async function check() {
    let news;
    try {
      const result = await call("get_catalog_news");
      if (!result || !result.ok) return;          // silencioso: não estorva o arranque
      news = result;
    } catch (error) { return; }
    const tools = news.tools || [];
    const presets = news.presets || [];
    if (!tools.length && !presets.length) return;
    // Já foste avisado: marca como vistas para não repetir, qualquer que seja a escolha.
    try { call("mark_catalog_seen", tools.map((t) => t.key), presets.map((p) => p.kind)); } catch (error) { /* não crítico */ }

    let body = "<p>A app tem novidades no catálogo:</p>";
    if (tools.length) {
      body += "<p><strong>Ferramentas por instalar</strong></p><ul class='catalog-news-list'>" + tools.map((t) =>
        `<li>${esc(t.name)}${t.version ? " · " + esc(t.version) : ""}${t.download_bytes ? " · " + mb(t.download_bytes) : ""}` +
        (t.description ? `<br><span class="hint">${esc(t.description)}</span>` : "") + "</li>").join("") + "</ul>";
    }
    if (presets.length) {
      body += "<p><strong>Integrações MCP novas</strong></p><ul class='catalog-news-list'>" + presets.map((p) =>
        `<li>${esc(p.name)}${p.description ? `<br><span class="hint">${esc(p.description)}</span>` : ""}</li>`).join("") + "</ul>";
      body += `<p class="hint">As integrações ativam-se em Configurações → servidores MCP.` +
        (tools.length ? ` <button type="button" id="catalog-news-settings" class="btn ghost">Abrir integrações</button>` : "") + "</p>";
    }

    showModal({
      title: "Ferramentas novas disponíveis",
      bodyHTML: body,
      okLabel: tools.length ? "Instalar ferramentas" : "Abrir integrações",
      onOk: async () => {
        if (tools.length) {
          const result = await call("start_tool_updates", tools.map((t) => t.key));
          if (!result.ok) { showError(result.error); return false; }
          if (typeof setStatusMessage === "function") setStatusMessage("A instalar ferramentas novas…");
          const trigger = document.querySelector("#tools-update");   // abre o painel de progresso (atualiza e acompanha)
          if (trigger) trigger.click();
        } else if (typeof openSettings === "function") {
          openSettings();
        }
      },
    });
    const settingsBtn = document.querySelector("#catalog-news-settings");
    if (settingsBtn) settingsBtn.onclick = () => { if (typeof hideModal === "function") hideModal(); if (typeof openSettings === "function") openSettings(); };
  }

  window.CatalogNews = { check };
})();
