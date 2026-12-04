"use strict";
// Barra de progresso do carregamento dos modelos da rig: aparece quando se troca de modelo
// (modo troca) ou depois de um reinício, e desaparece quando o modelo fica pronto.

let rigLoadTimer = null;
let rigWasLoading = false;
let rigReadyShown = ""; // modelo que já confirmámos como «pronto na rig» (evita repetir o aviso)

async function rigLoadPoll() {
  let next = 4000;
  try {
    const res = await call("rig_load_status");
    const cur = res && res.a_carregar;
    // Indicador «rig livre / em uso» na barra de estado. Todos veem se está ocupada (vão esperar a vez);
    // quem está a usar, e em que modelo, só chega a chaves admin. Sem rig ligada ou porteiro antigo: escondido.
    const tag = $("#rig-use");
    const use = res && res.uso;
    if (tag && use) {
      const others = use.a_gerar - use.meus;
      const names = (use.quem || []).map((q) => q.nome).filter((n, i, all) => all.indexOf(n) === i).join(", ");
      tag.textContent = !use.a_gerar ? "Rig livre" : !others ? "Rig a responder-te" : names ? "Rig em uso: " + names : "Rig ocupada";
      const lines = (use.quem || []).map((q) => `${q.nome} · ${q.modelo} · há ${q.segundos} s`);
      if (!use.a_gerar && use.ultimo) lines.push(`Último: ${use.ultimo.nome} · ${use.ultimo.modelo} · há ${use.ultimo.ha} s`);
      if (use.a_gerar && others && !names) lines.push("Outra pessoa está a usar a rig; o teu pedido espera a vez.");
      tag.title = lines.join("\n");
      tag.classList.toggle("busy", !!use.a_gerar);
      tag.classList.remove("hidden");
      if (use.a_gerar) next = 2000;
    } else if (tag) tag.classList.add("hidden");
    const box = $("#rig-loading");
    if (box) {
      const loaded = Array.isArray(res && res.carregados) ? res.carregados : [];
      const sel = (res && res.modelo) || "";
      const setBox = (texto, pct) => {
        const t = $("#rig-loading-text");
        if (t) t.textContent = texto;
        const f = $("#rig-loading-fill");
        if (f) f.style.width = pct + "%";
        box.classList.remove("hidden");
      };
      if (cur && cur.nome) {
        const est = cur.estimativa || 180;
        const pct = Math.min(97, Math.max(1, Math.round((cur.segundos / est) * 100)));
        setBox("⏳ A carregar o modelo " + cur.nome + "… " + pct + "%", pct);
        rigWasLoading = true;
        next = 1500;
      } else if (rigWasLoading) {
        // Acabámos de ver uma carga terminar.
        rigWasLoading = false;
        rigReadyShown = sel;
        setBox("✓ Modelo pronto na rig" + (sel ? ": " + sel : ""), 100);
        setTimeout(() => box.classList.add("hidden"), 2000);
      } else if (sel && loaded.indexOf(sel) !== -1 && rigReadyShown !== sel) {
        // O modelo escolhido já está carregado na rig (ex.: ao arrancar a app): confirma uma vez e esconde.
        rigReadyShown = sel;
        setBox("✓ Modelo pronto na rig: " + sel, 100);
        setTimeout(() => box.classList.add("hidden"), 2500);
      } else if (!sel) {
        // Modo online / rig desligada: nada a mostrar.
        box.classList.add("hidden");
        rigReadyShown = "";
      }
    }
  } catch (e) {
    /* ignora: a rig pode estar desligada ou a reiniciar */
  }
  rigLoadTimer = setTimeout(rigLoadPoll, next);
}

document.addEventListener("DOMContentLoaded", () => {
  // Ao arrancar: se a rig já tem um modelo carregado, a app passa a usar esse (o seletor acompanha); só quando não há
  // nenhum carregado é que manda carregar o escolhido, para não esperar pela primeira pergunta.
  call("rig_preload")
    .then((res) => {
      if (res && res.adotado && typeof refreshState === "function") return refreshState();
    })
    .catch(() => {});
  rigLoadPoll();
});
