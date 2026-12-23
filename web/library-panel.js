"use strict";
// Painel «Biblioteca»: projectos de referência que o agente consulta em qualquer conversa (biblioteca_procurar / biblioteca_ler).
(()=>{
 const el=(tag,value='',cls='')=>{const n=document.createElement(tag);n.textContent=value;n.className=cls;return n;};
 const launch=el('button','Biblioteca','btn ghost small');launch.id='btn-library';launch.title='Projectos de referência que o agente consulta em qualquer conversa';document.querySelector('#btn-agent-workspace').after(launch);
 const overlay=el('div','','modal-overlay hidden');overlay.id='library-modal';overlay.setAttribute('role','dialog');overlay.setAttribute('aria-modal','true');overlay.setAttribute('aria-label','Biblioteca de projectos');
 const modal=el('div','','modal wide'),head=el('div','','modal-head'),body=el('div','','modal-body'),status=el('p','','hint');status.id='library-status';
 head.append(el('h3','Biblioteca de projectos'));modal.append(head,body);overlay.append(modal);document.body.append(overlay);
 async function callApi(name,...args){const r=await call(name,...args);if(!r.ok)throw Error(r.error);return r;}
 function button(parent,label,action,cls){const b=el('button',label,cls||'btn ghost small');b.type='button';b.onclick=async()=>{b.disabled=true;try{await action();}catch(e){status.textContent=e.message;}finally{b.disabled=false;}};parent.append(b);return b;}
 const close=()=>{overlay.classList.add('hidden');launch.focus();};button(head,'Fechar',close);overlay.onclick=e=>{if(e.target===overlay)close();};document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!overlay.classList.contains('hidden'))close();});
 body.append(status,el('p','Pastas de projectos (teus ou feitos por outros modelos) que o agente pode consultar em qualquer conversa, para seguir as tuas soluções e o teu estilo. Não é treino: o modelo procura e lê o que precisa na altura. É tudo local e só de leitura; ficheiros .env e de credenciais ficam de fora.','hint'));
 // acrescentar
 const name=el('input');name.id='lib-name';name.placeholder='Nome (opcional; por omissão o da pasta)';name.maxLength=80;name.setAttribute('aria-label','Nome do projecto');
 const note=el('input');note.id='lib-note';note.placeholder='Nota para o agente (ex.: loja em PHP feita pelo ChatGPT)';note.maxLength=300;note.setAttribute('aria-label','Nota para o agente');
 body.append(name,note);
 button(body,'Escolher pasta e acrescentar…',async()=>{
  const picked=await callApi('choose_project_folder');if(!picked.path)return;
  status.textContent='A indexar '+picked.path+'…';
  const r=await callApi('add_library_project',picked.path,name.value,note.value);
  name.value='';note.value='';status.textContent='Acrescentado: '+r.project.name+' ('+r.project.indexed+' ficheiros indexados).';await refresh();
 },'btn');
 const list=el('div');list.id='lib-list';body.append(list);
 // conversas guardadas de outros programas
 body.append(el('h4','Conversas de outros programas'),el('p','Importa as conversas antigas do Codex e do Claude Code guardadas neste PC: ficam em texto (pedidos, respostas e código escrito) e passam a ser pesquisáveis como um projecto. As conversas de origem só são lidas. Chaves e palavras-passe com formato conhecido são tapadas, mas pode escapar alguma que tenhas colado numa conversa.','hint'));
 const sources=el('div');sources.id='lib-sources';body.append(sources);
 const megas=n=>n>=1048576?(n/1048576).toFixed(0)+' MB':Math.max(1,Math.round(n/1024))+' KB';
 async function loadSources(){
  const r=await callApi('discover_conversations');sources.replaceChildren();
  for(const s of r.sources){
   if(!s.count){sources.append(el('p',s.label+': nenhuma conversa encontrada neste PC.','hint'));continue;}
   button(sources,'Importar '+s.label+' ('+s.count+', '+megas(s.size)+')',async()=>{
    status.textContent='A importar '+s.label+'… pode demorar alguns minutos.';
    const done=await callApi('import_conversations',s.kind),rep=done.report;
    status.textContent=s.label+': '+rep.converted+' convertidas, '+rep.unchanged+' sem alterações, '+rep.empty+' vazias'+(rep.failed.length?', '+rep.failed.length+' com erro':'')+'; '+done.project.indexed+' ficheiros indexados.';await refresh();
   }).dataset.sourceKind=s.kind;
  }
 }
 // experimentar a procura
 body.append(el('h4','Experimentar a procura'));
 const query=el('input');query.id='lib-query';query.placeholder='Palavras a procurar nos projectos da biblioteca';query.setAttribute('aria-label','Procurar na biblioteca');body.append(query);
 const results=el('div');results.id='lib-results';
 async function search(){
  if(!query.value.trim()){results.replaceChildren();return;}
  const r=await callApi('search_library',query.value,8);results.replaceChildren();
  if(!r.results.length){results.append(el('p','Nada encontrado.','hint'));return;}
  for(const hit of r.results){const card=el('article','','mcp-card');card.append(el('strong',hit.projecto+' — '+hit.path+':'+hit.line),el('pre',hit.excerpt,'step-body'));results.append(card);}
 }
 button(body,'Procurar',search);query.onkeydown=e=>{if(e.key==='Enter')search().catch(e=>status.textContent=e.message);};body.append(results);
 const when=t=>t?new Date(t*1000).toLocaleString('pt-PT'):'nunca';
 async function refresh(){
  const r=await callApi('get_library');list.replaceChildren();
  if(!r.projects.length){list.append(el('p','A biblioteca está vazia. Acrescenta a pasta de um projecto.','hint'));return;}
  for(const p of r.projects){const card=el('article','','mcp-card');card.dataset.libraryId=p.id;
   card.append(el('strong',p.name),el('p',p.generated?'Conversas importadas (texto guardado na pasta de dados da app)':p.path,'hint'));
   if(p.note)card.append(el('p',p.note,'hint'));
   card.append(el('p',p.exists?(p.indexed+' ficheiros indexados · índice de '+when(p.refreshed_at)+(p.truncated?' · alguns ficheiros ficaram de fora (grandes ou acima do limite)':'')):'A pasta já não existe neste PC.','hint'));
   if(p.exists)button(card,'Atualizar índice',async()=>{status.textContent='A indexar '+p.name+'…';const u=await callApi('refresh_library_project',p.id);status.textContent=u.project.name+': '+u.project.indexed+' ficheiros indexados.';await refresh();});
   button(card,'Remover da biblioteca',async()=>{await callApi('remove_library_project',p.id);status.textContent='Removido da biblioteca: '+p.name+(p.generated?'. As conversas de origem não foram tocadas.':'. A pasta do projecto não foi tocada.');await refresh();});
   list.append(card);}
 }
 launch.onclick=async()=>{overlay.classList.remove('hidden');results.replaceChildren();status.textContent='A carregar…';try{await refresh();await loadSources();status.textContent='';}catch(e){status.textContent=e.message;}};
})();
