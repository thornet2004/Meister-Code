// Fila de pedidos (0.7.45): com o modelo a trabalhar, «Pôr na fila» guarda o pedido e a app envia-o quando o anterior
// acabar bem. Um erro ou o botão Parar deixam a fila em pausa (nada se perde). A fila é da conversa e fica guardada
// enquanto a app estiver aberta; nada disto passa pelo Python — cada pedido da fila é um envio normal.
const ChatQueue = {
  MAX: 20,
  items: [],
  paused: false,
  stopped: false,   // o utilizador carregou em Parar durante o pedido em curso

  key() { return "queue:" + draftKey(); },

  load() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(this.key()) || "null");
      this.items = saved && Array.isArray(saved.items) ? saved.items.filter((item) => typeof item === "string" && item.trim()).slice(0, this.MAX) : [];
      this.paused = !!(saved && saved.paused) && this.items.length > 0;
    } catch (error) { this.items = []; this.paused = false; }
    this.render();
  },

  save() {
    try {
      if (this.items.length) sessionStorage.setItem(this.key(), JSON.stringify({ items: this.items, paused: this.paused }));
      else sessionStorage.removeItem(this.key());
    } catch (error) { /* sessionStorage indisponível */ }
  },

  // Tira o texto da caixa e põe-no no fim da fila.
  add() {
    const text = el.composer.value.trim();
    if (!text) return;
    if (pendingAttachments.length) return toast("A fila só leva texto. Envia os anexos quando o modelo acabar.", "warning");
    if (this.items.length >= this.MAX) return toast("A fila está cheia (" + this.MAX + " pedidos).", "warning");
    this.items.push(text);
    el.composer.value = "";
    autosize();
    clearDraft();
    this.save();
    this.render();
    setStatusMessage("Pedido na fila: segue quando o modelo acabar o que está a fazer.");
  },

  remove(index) {
    this.items.splice(index, 1);
    if (!this.items.length) this.paused = false;
    this.save();
    this.render();
  },

  // Devolve um pedido da fila à caixa, para o corrigir.
  edit(index) {
    const [text] = this.items.splice(index, 1);
    el.composer.value = [el.composer.value.trim(), text].filter(Boolean).join("\n");
    autosize();
    saveDraft();
    if (!this.items.length) this.paused = false;
    this.save();
    this.render();
    el.composer.focus();
  },

  // Chamado quando um pedido acaba: envia o seguinte, ou pára a fila se o pedido correu mal ou foi parado.
  afterTurn(ok) {
    const stopped = this.stopped;
    this.stopped = false;
    if (!this.items.length) return;
    if (!ok || stopped) {
      this.paused = true;
      this.save();
      this.render();
      toast(stopped ? "Paraste o pedido: a fila ficou em pausa." : "O pedido falhou: a fila ficou em pausa.", "warning", { label: "Retomar fila", run: () => this.resume() });
      return;
    }
    this.next();
  },

  resume() {
    this.paused = false;
    this.save();
    this.render();
    this.next();
  },

  next() {
    if (chatBusy || this.paused || !this.items.length) return;
    const text = this.items.shift();
    this.save();
    this.render();
    send(text);
  },

  render() {
    const box = document.getElementById("chat-queue");
    if (!box) return;
    box.replaceChildren();
    box.classList.toggle("hidden", !this.items.length);
    if (!this.items.length) return;
    const head = document.createElement("div");
    head.className = "chat-queue-head";
    const title = document.createElement("span");
    title.textContent = (this.paused ? "Fila em pausa" : "Na fila") + " · " + this.items.length + (this.items.length === 1 ? " pedido" : " pedidos");
    head.appendChild(title);
    if (this.paused) {
      const go = document.createElement("button");
      go.className = "btn ghost small";
      go.id = "chat-queue-resume";
      go.textContent = "Retomar";
      go.addEventListener("click", () => this.resume());
      head.appendChild(go);
    }
    box.appendChild(head);
    this.items.forEach((text, index) => {
      const row = document.createElement("div");
      row.className = "chat-queue-item";
      const order = document.createElement("span");
      order.className = "chat-queue-order";
      order.textContent = (index + 1) + ".";
      const body = document.createElement("span");
      body.className = "chat-queue-text";
      body.textContent = text.length > 160 ? text.slice(0, 160) + "…" : text;
      body.title = text;
      const edit = document.createElement("button");
      edit.className = "btn ghost small";
      edit.textContent = "Editar";
      edit.title = "Devolver à caixa de mensagem";
      edit.addEventListener("click", () => this.edit(index));
      const drop = document.createElement("button");
      drop.className = "btn ghost small";
      drop.textContent = "✕";
      drop.title = "Tirar da fila";
      drop.setAttribute("aria-label", "Tirar da fila");
      drop.addEventListener("click", () => this.remove(index));
      row.append(order, body, edit, drop);
      box.appendChild(row);
    });
  },
};
