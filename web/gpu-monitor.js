"use strict";
// Barra de GPUs da rig: resumo vivo no topo + painel com detalhe e controlos (ventoinhas, potência).
// SÓ para administradores — a visibilidade é decidida por renderRig (updateGpuAccess). Script clássico.

let gpuTimer = null;
let gpuBusy = false;

function gpuPanelOpen() {
  const p = $("#gpu-modal");
  return p && !p.classList.contains("hidden");
}

function gpuSummary(gpus) {
  if (!gpus || !gpus.length) return "🌡️ GPUs";
  const temps = gpus.map((g) => g.temp).filter((t) => typeof t === "number");
  const mems = gpus.map((g) => g.mem_temp).filter((t) => typeof t === "number");
  const t = temps.length ? Math.max(...temps) : null;
  const m = mems.length ? Math.max(...mems) : null;
  return `🌡️${t != null ? t + "°" : "–"} 🧠${m != null ? m + "°" : "–"}`;
}

function renderGpuRows(data) {
  const box = $("#gpu-rows");
  if (!box) return;
  const gpus = data.gpus || [];
  box.innerHTML = gpus
    .map((g) => {
      const memPct = g.mem_total ? Math.round((g.mem_usada / g.mem_total) * 100) : 0;
      const usedGb = Math.round(((g.mem_usada || 0) / 1024) * 10) / 10;
      const totGb = Math.round((g.mem_total || 0) / 1024);
      const hot = typeof g.temp === "number" && g.temp >= 83;
      const memHot = typeof g.mem_temp === "number" && g.mem_temp >= 95;
      const memTxt = g.mem_temp != null ? g.mem_temp + "°" : "–";
      return `<div class="gpu-row">
        <span class="gpu-id">GPU ${g.index}</span>
        <span class="gpu-temp ${hot ? "hot" : ""}" title="Temperatura do núcleo">${g.temp != null ? g.temp + "°C" : "–"}</span>
        <span class="gpu-memtemp ${memHot ? "hot" : ""}" title="Temperatura da memória (GDDR6X)">🧠 ${memTxt}</span>
        <span class="gpu-fan">🌀 ${g.fan != null ? g.fan + "%" : "–"}</span>
        <span class="gpu-mem"><span class="gpu-bar"><span style="width:${memPct}%"></span></span><span class="gpu-memtxt">${usedGb}/${totGb} GB</span></span>
        <span class="gpu-pow">${g.potencia != null ? Math.round(g.potencia) : "–"}/${g.limite != null ? Math.round(g.limite) : "–"} W</span>
      </div>`;
    })
    .join("");
}

async function refreshGpus() {
  const res = await call("rig_gpus");
  const btn = $("#btn-gpu-monitor");
  const strip = $("#gpu-statusbar");   // resumo sempre visível na barra de estado
  const err = $("#gpu-error");
  if (!res.ok) {
    if (btn) btn.textContent = "🌡️ GPUs";
    if (strip) { strip.textContent = "🌡️ GPUs ⚠️"; strip.classList.remove("hot"); }
    if (gpuPanelOpen() && err) err.textContent = res.error || "Sem ligação ao serviço de GPUs da rig.";
    return;
  }
  if (btn) btn.textContent = gpuSummary(res.gpus);
  if (strip) {
    strip.textContent = gpuSummary(res.gpus);
    const hot = (res.gpus || []).some((g) => (typeof g.temp === "number" && g.temp >= 83) || (typeof g.mem_temp === "number" && g.mem_temp >= 95));
    strip.classList.toggle("hot", hot);
  }
  if (!gpuPanelOpen()) return;
  if (err) err.textContent = "";
  renderGpuRows(res);
  // sincroniza os controlos com os padrões atuais, sem atropelar o que o utilizador está a mexer
  const fanVal = $("#gpu-fan-value");
  if (fanVal && !fanVal.dataset.dirty && document.activeElement !== fanVal) {
    if (res.fan === "auto") {
      const a = $("#gpu-fan-auto");
      if (a) a.checked = true;
    } else if (res.fan != null) {
      const f = $("#gpu-fan-fixed");
      if (f) f.checked = true;
      fanVal.value = res.fan;
      const n = $("#gpu-fan-num");
      if (n) n.textContent = res.fan + "%";
    }
  }
  const powVal = $("#gpu-power-value");
  if (powVal && !powVal.dataset.dirty && document.activeElement !== powVal) {
    if (res.power_min != null) powVal.min = res.power_min;
    if (res.power_max != null) powVal.max = res.power_max;
    if (res.power != null) {
      powVal.value = res.power;
      const n = $("#gpu-power-num");
      if (n) n.textContent = res.power + " W";
    }
  }
}

function startGpuPoll() {
  if (gpuTimer) return;
  refreshGpus();
  gpuTimer = setInterval(refreshGpus, 5000);
}
function stopGpuPoll() {
  if (gpuTimer) {
    clearInterval(gpuTimer);
    gpuTimer = null;
  }
}

window.openGpuMonitor = function () {
  const panel = $("#gpu-modal");
  if (!panel) return;
  panel.classList.remove("hidden");
  startGpuPoll();
  refreshGpus();
};
function closeGpuMonitor() {
  const panel = $("#gpu-modal");
  if (panel) panel.classList.add("hidden");
}
window.closeGpuMonitor = closeGpuMonitor;

// Chamado por renderRig: mostra a barra só a admin e liga/desliga o sondar.
window.updateGpuAccess = function (show) {
  rigUploadReady = !!show;   // o envio de ficheiros para a rig usa o mesmo gate (admin + rig ligada)
  const btn = $("#btn-gpu-monitor");
  if (btn) btn.classList.toggle("hidden", !show);
  const strip = $("#gpu-statusbar");
  if (strip) strip.classList.toggle("hidden", !show);
  if (show) {
    startGpuPoll();
  } else {
    stopGpuPoll();
    closeGpuMonitor();
  }
};

async function applyFan() {
  if (gpuBusy) return;
  gpuBusy = true;
  try {
    const auto = $("#gpu-fan-auto") && $("#gpu-fan-auto").checked;
    const spec = auto ? "auto" : parseInt($("#gpu-fan-value").value, 10);
    const res = await call("rig_set_fan", spec);
    const err = $("#gpu-error");
    if (err) err.textContent = res.ok ? "" : res.error || "Não consegui mudar as ventoinhas.";
    const fanVal = $("#gpu-fan-value");
    if (fanVal) fanVal.dataset.dirty = "";
    setTimeout(refreshGpus, 1500);
  } finally {
    gpuBusy = false;
  }
}

async function applyPower() {
  if (gpuBusy) return;
  gpuBusy = true;
  try {
    const watts = parseInt($("#gpu-power-value").value, 10);
    const res = await call("rig_set_power", watts);
    const err = $("#gpu-error");
    if (err) err.textContent = res.ok ? "" : res.error || "Não consegui mudar a potência.";
    const powVal = $("#gpu-power-value");
    if (powVal) powVal.dataset.dirty = "";
    setTimeout(refreshGpus, 1500);
  } finally {
    gpuBusy = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const btn = $("#btn-gpu-monitor");
  if (btn) btn.onclick = () => window.openGpuMonitor();
  const strip = $("#gpu-statusbar");
  if (strip) strip.onclick = () => window.openGpuMonitor();
  const close = $("#gpu-close");
  if (close) close.onclick = closeGpuMonitor;
  const overlay = $("#gpu-modal");
  if (overlay) overlay.onclick = (e) => { if (e.target === overlay) closeGpuMonitor(); };
  const fanVal = $("#gpu-fan-value");
  if (fanVal)
    fanVal.oninput = () => {
      fanVal.dataset.dirty = "1";
      const f = $("#gpu-fan-fixed");
      if (f) f.checked = true;
      const n = $("#gpu-fan-num");
      if (n) n.textContent = fanVal.value + "%";
    };
  const powVal = $("#gpu-power-value");
  if (powVal)
    powVal.oninput = () => {
      powVal.dataset.dirty = "1";
      const n = $("#gpu-power-num");
      if (n) n.textContent = powVal.value + " W";
    };
  const fa = $("#gpu-fan-apply");
  if (fa) fa.onclick = applyFan;
  const pa = $("#gpu-power-apply");
  if (pa) pa.onclick = applyPower;
  const rb = $("#gpu-reboot");
  if (rb)
    rb.onclick = async () => {
      if (!window.confirm("Reiniciar a rig agora? O chat, o código e a geração de imagem ficam indisponíveis cerca de 1-2 minutos.")) return;
      const st = $("#gpu-reboot-status");
      rb.disabled = true;
      if (st) st.textContent = "A reiniciar…";
      const res = await call("rig_reboot");
      if (st) st.textContent = res.ok ? "Reinício enviado — a rig volta dentro de 1-2 min." : res.error || "Não consegui reiniciar.";
      setTimeout(() => { rb.disabled = false; }, 8000);
    };
});
