// Painel Git com remotos (0.7.48): escolher o remoto, ver o que há por enviar e por puxar, e os três botões.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1200,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.gitCalls=[];window.git={root:'C:/projecto',branch:'main',branches:['main'],changes:[],history:'abc1234 Primeiro',worktrees:'',remotes:[],upstream:'',ahead:0,behind:0};
   window.pywebview={api:{get_state:async()=>({ok:true,providers:[],projects:[],conversations:[]}),get_conversation:async()=>({ok:true,messages:[]}),
    get_command_jobs:async()=>({ok:true,jobs:[]}),get_execution_limits:async()=>({ok:true,limits:{}}),
    get_git_workspace:async()=>({ok:true,git:window.git}),
    git_workspace_action:async(operation,options)=>{window.gitCalls.push([operation,options]);
     if(operation==='push'&&window.refusePush)return {ok:false,error:'Envio cancelado: nada saiu deste PC.'};
     if(operation==='push')window.git={...window.git,ahead:0,upstream:options.remote+'/main'};
     return {ok:true,result:{text:operation==='push'?'To servidor\n   abc..def  main -> main':''}};}}};
  });
  await page.goto(pathToFileURL(path.resolve('web/index.html')).href);await page.waitForSelector('#btn-workspace-operations',{state:'attached'});await page.evaluate(()=>document.querySelector('#btn-workspace-operations').click());  // o botão só se vê com o agente ligado
  await page.getByText('Git: alterações, branches e worktrees',{exact:true}).click();await page.getByRole('button',{name:'Atualizar Git',exact:true}).click();
  // sem remotos: os botões ficam apagados e a app diz porquê
  await page.waitForFunction(()=>document.querySelector('#git-remote-info').textContent.startsWith('Sem remotos configurados'));
  for(const name of ['Consultar remoto','Puxar (pull)','Enviar (push)…'])assert(await page.getByRole('button',{name,exact:true}).isDisabled(),name);
  assert.equal(await page.isVisible('#git-remote'),false);
  // com dois remotos e um ramo que segue o «privado»: esse fica escolhido, e vê-se o que há por enviar
  await page.evaluate(()=>{window.git={...window.git,remotes:[{name:'origin',url:'https://example.invalid/x/publico.git'},{name:'privado',url:'https://example.invalid/x/privado.git'}],upstream:'privado/main',ahead:2,behind:1};});
  await page.getByRole('button',{name:'Atualizar Git',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#git-remote-info').textContent.includes('2 commit(s) por enviar · 1 por puxar'));
  assert.equal(await page.inputValue('#git-remote'),'privado');
  assert.deepEqual(await page.$$eval('#git-remote option',o=>o.map(n=>n.textContent)),['origin · https://example.invalid/x/publico.git','privado · https://example.invalid/x/privado.git']);
  await page.getByRole('button',{name:'Consultar remoto',exact:true}).click();await page.waitForFunction(()=>window.gitCalls.length===1);
  await page.getByRole('button',{name:'Puxar (pull)',exact:true}).click();await page.waitForFunction(()=>window.gitCalls.length===2);
  await page.selectOption('#git-remote','origin');
  await page.locator('#workspace-operations-modal details[open]').first().screenshot({path:'tests/git-remotes-ui.png'});
  await page.getByRole('button',{name:'Enviar (push)…',exact:true}).click();await page.waitForFunction(()=>window.gitCalls.length===3);
  assert.deepEqual(await page.evaluate(()=>window.gitCalls),[['fetch',{remote:'privado'}],['pull',{remote:'privado'}],['push',{remote:'origin'}]]);
  await page.waitForFunction(()=>document.querySelector('#git-remote-info').textContent.includes('Segue origin/main · 0 commit(s) por enviar'));
  assert.equal(await page.inputValue('#git-remote'),'origin','a escolha do remoto mantém-se depois de atualizar');
  // envio recusado no cartão: a mensagem aparece e nada muda
  await page.evaluate(()=>{window.refusePush=true;});
  await page.getByRole('button',{name:'Enviar (push)…',exact:true}).click();
  await page.waitForFunction(()=>document.body.textContent.includes('Envio cancelado: nada saiu deste PC.'));
  assert.deepEqual(errors,[]);console.log('git-remotes-ui: OK');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
