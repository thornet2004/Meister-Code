"use strict";
// Scroll da conversa (pedido do user, 07/12/2026): enquanto o agente escreve, a conversa só acompanha o fim se o
// utilizador lá estiver; se subiu para ler, fica onde está. Um botão ao centro, por cima da caixa de mensagem, leva
// ao fim (como no Claude Code). O estado vive em #chat[data-follow] ("on"/"off"), que o app-conversation.js consulta
// antes de puxar a conversa para baixo. Bloco fechado: não cria nomes globais.
(()=>{
 const chat=document.querySelector('#chat'),panel=chat&&chat.closest('.chat-panel');
 if(!chat||!panel)return;
 const NEAR=60;  // px do fim que ainda contam como «estou no fim»
 const button=document.createElement('button');
 button.id='chat-to-end';button.type='button';button.className='chat-to-end hidden';button.textContent='↓';
 button.title='Ir para o fim da conversa';button.setAttribute('aria-label','Ir para o fim da conversa');
 panel.append(button);
 chat.dataset.follow='on';
 const atEnd=()=>chat.scrollHeight-chat.scrollTop-chat.clientHeight<NEAR;
 const place=()=>{button.style.top=(chat.offsetTop+chat.clientHeight-46)+'px';};
 const show=()=>{place();button.classList.toggle('hidden',chat.dataset.follow!=='off'||chat.children.length===0||chat.scrollHeight<=chat.clientHeight);};
 const toEnd=()=>{chat.scrollTop=chat.scrollHeight;};
 // Só um gesto do utilizador (roda, toque, teclas, arrastar a barra) tira a conversa do fim. Um scroll sem gesto recente
 // vem do código da app ou de o conteúdo ter crescido depois de desenhado, e não conta como «subiu para ler».
 let gesture=0,holding=false;
 const mark=()=>{gesture=Date.now();};
 chat.addEventListener('wheel',mark,{passive:true});chat.addEventListener('touchmove',mark,{passive:true});
 chat.addEventListener('pointerdown',()=>{holding=true;mark();});window.addEventListener('pointerup',()=>{holding=false;mark();});
 document.addEventListener('keydown',e=>{if(['PageUp','PageDown','ArrowUp','ArrowDown','Home','End',' '].includes(e.key))mark();},true);
 chat.addEventListener('scroll',()=>{
  if(atEnd())chat.dataset.follow='on';
  else if(holding||Date.now()-gesture<1200)chat.dataset.follow='off';
  else if(chat.dataset.follow!=='off'){settle();return;}
  show();
 },{passive:true});
 button.onclick=()=>{chat.dataset.follow='on';toEnd();show();chat.focus&&document.querySelector('#composer')?.focus();};
 // A seguir o fim, o que crescer depois de desenhado (imagens, código realçado, fórmulas, janela redimensionada) não
 // pode deixar a conversa a meio; fora do fim, nada mexe na posição de leitura.
 let queued=false;
 const settle=()=>{if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;if(chat.dataset.follow!=='off')toEnd();show();});};
 try{new MutationObserver(settle).observe(chat,{childList:true,subtree:true,characterData:true});}catch(e){/* sem observer */}
 try{new ResizeObserver(settle).observe(chat);}catch(e){/* sem observer */}
 chat.addEventListener('load',settle,true);  // imagens e vídeos que acabam de carregar
 window.addEventListener('resize',settle);
 show();
})();
