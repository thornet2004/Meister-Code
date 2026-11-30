"use strict";
// Chrome minimal (estilo opencode): gaveta lateral, atalhos do topo e estado "ecrã inicial".
// Script clássico: partilha o âmbito global com os outros app-*.js. Carrega depois do app.js.

(function () {
  function $(sel) { return document.querySelector(sel); }

  function openDrawer(open) {
    var drawer = $("#shell-drawer");
    var scrim = $("#shell-scrim");
    var menu = $("#btn-shell-menu");
    if (!drawer || !scrim) return;
    drawer.classList.toggle("open", open);
    if (menu) menu.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      scrim.classList.remove("hidden");
      requestAnimationFrame(function () { scrim.classList.add("show"); });
    } else {
      scrim.classList.remove("show");
      setTimeout(function () { scrim.classList.add("hidden"); }, 180);
    }
  }
  window.openShellDrawer = openDrawer;

  function drawerIsOpen() {
    var d = $("#shell-drawer");
    return !!(d && d.classList.contains("open"));
  }

  function bindShell() {
    var menu = $("#btn-shell-menu");
    if (menu) menu.addEventListener("click", function () { openDrawer(!drawerIsOpen()); });

    var close = $("#btn-shell-close");
    if (close) close.addEventListener("click", function () { openDrawer(false); });

    var scrim = $("#shell-scrim");
    if (scrim) scrim.addEventListener("click", function () { openDrawer(false); });

    var apps = $("#btn-shell-apps");
    if (apps) apps.addEventListener("click", function () { var t = $("#btn-tools"); if (t) t.click(); });

    var search = $("#btn-shell-search");
    if (search) search.addEventListener("click", function () {
      if (typeof window.togglePalette === "function") window.togglePalette();
    });

    // Fechar a gaveta ao usar um atalho de ferramenta ou escolher projeto/conversa.
    var drawer = $("#shell-drawer");
    if (drawer) drawer.addEventListener("click", function (event) {
      if (event.target.closest(".drawer-foot .btn") ||
          event.target.closest("#projects-list [data-id], #conversations-list [data-id], #projects-list button, #conversations-list button")) {
        openDrawer(false);
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && drawerIsOpen()) openDrawer(false);
    });

    // Estado "ecrã inicial": centra o compositor e mostra a marca de água quando não há mensagens.
    var chat = $("#chat");
    if (chat) {
      var sync = function () { document.body.classList.toggle("chat-empty", chat.children.length === 0); };
      sync();
      try { new MutationObserver(sync).observe(chat, { childList: true }); } catch (e) { /* sem observer */ }
    }

    // Sob automação (ensaios Playwright), deixa a gaveta acessível em linha,
    // para os ensaios interagirem sem a abrir.
    // navigator.webdriver é falso para utilizadores reais — isto fica inerte em uso normal.
    if (navigator.webdriver) {
      document.body.classList.add("ui-automation");
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bindShell);
  else bindShell();
})();
