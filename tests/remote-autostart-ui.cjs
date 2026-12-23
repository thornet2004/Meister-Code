// Painel «Acesso remoto» (0.7.49): a caixa «Ligar sozinho quando a app abre» mostra o que está guardado, guarda a escolha e volta atrás se falhar.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1200,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.calls=[];window.remote={running:true,port:8765,urls:['http://192.0.2.10:8765/'],code:'ABCD2345',devices:[],locked:0,autostart:true,keep_awake:true,awake:true,startup:{available:false,on:false}};window.awakeCalls=[];window.startupCalls=[];
   window.pywebview={api:{get_state:async()=>({ok:true,providers:[],projects:[],conversations:[]}),get_conversation:async()=>({ok:true,messages:[]}),
    get_command_jobs:async()=>({ok:true,jobs:[]}),get_execution_limits:async()=>({ok:true,limits:{}}),
    get_remote_control:async()=>({ok:true,...window.remote}),
    set_remote_keep_awake:async(on)=>{window.awakeCalls.push(on);window.remote={...window.remote,keep_awake:on,awake:on&&window.remote.running};return {ok:true,...window.remote};},
    set_windows_startup:async(on)=>{window.startupCalls.push(on);window.remote={...window.remote,startup:{available:true,on}};return {ok:true,...window.remote};},
    diagnose_remote_control:async()=>window.failCheck?{ok:false,error:'Não deu para verificar.'}:({ok:true,checks:[{level:'ok',text:'O acesso remoto está ligado na porta 8765.'},{level:'bad',text:'Rede Pública: a firewall do Windows não tem nenhuma regra a permitir esta app.'},{level:'warn',text:'O Windows trata esta rede como Pública.'}]}),
    set_remote_autostart:async(on)=>{window.calls.push(on);if(window.fail)return {ok:false,error:'Não foi possível guardar.'};window.remote={...window.remote,autostart:on};return {ok:true,...window.remote};}}};
  });
  await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
  // a app abriu já com o acesso ligado (foi o arranque que o ligou): o interruptor rápido mostra-o sem ninguém tocar
  await page.waitForFunction(()=>document.querySelector('#remote-toggle').checked&&document.querySelector('#remote-quick-info').textContent.includes('ABCD2345'));
  await page.evaluate(()=>window.openRemoteControl());
  await page.waitForFunction(()=>document.querySelector('#remote-status').textContent==='Ligado na porta 8765.');
  assert.equal(await page.isChecked('#remote-autostart'),true);
  // «não suspender» vem marcado; desmarcar guarda e diz o que mudou
  assert.equal(await page.isChecked('#remote-awake'),true);
  await page.uncheck('#remote-awake');await page.waitForFunction(()=>window.awakeCalls.length===1);
  await page.waitForFunction(()=>document.body.textContent.includes('O PC volta a poder suspender'));
  await page.check('#remote-awake');await page.waitForFunction(()=>window.awakeCalls.length===2);
  assert.deepEqual(await page.evaluate(()=>window.awakeCalls),[false,true]);
  // em desenvolvimento não há «abrir com o Windows»; na app instalada a caixa aparece e guarda
  assert.equal(await page.isVisible('#remote-startup-row'),false);
  await page.evaluate(()=>{window.remote={...window.remote,startup:{available:true,on:false}};window.remoteControlChanged();});
  await page.waitForSelector('#remote-startup-row:not(.hidden)');
  await page.check('#remote-startup');await page.waitForFunction(()=>window.startupCalls.length===1);
  assert.equal(await page.isChecked('#remote-startup'),true);
  // «Verificar ligação»: cada verificação numa linha, com a sua marca; o texto entra como texto
  assert.equal(await page.isVisible('#remote-checks'),false);
  await page.getByRole('button',{name:'Verificar ligação',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('#remote-checks li.check-bad').length===1);
  assert.deepEqual(await page.$$eval('#remote-checks li',items=>items.map(item=>item.className+'|'+item.textContent.slice(0,1))),['check-ok|✔','check-bad|✖','check-warn|⚠']);
  await page.locator('#remote-modal .modal').screenshot({path:'tests/remote-autostart-ui.png'});
  await page.evaluate(()=>{window.failCheck=true;});
  await page.getByRole('button',{name:'Verificar ligação',exact:true}).click();
  await page.waitForFunction(()=>document.body.textContent.includes('Não deu para verificar.'));
  assert.equal(await page.isVisible('#remote-checks'),false);
  assert.equal(await page.isEnabled('#remote-diagnose'),true);
  await page.uncheck('#remote-autostart');await page.waitForFunction(()=>window.calls.length===1);
  assert.equal(await page.isChecked('#remote-autostart'),false);
  assert.equal(await page.isChecked('#remote-toggle'),true,'desmarcar a caixa não desliga o que está ligado');
  // a caixa vê-se também com o acesso desligado (é aí que se decide)
  await page.evaluate(()=>{window.remote={...window.remote,running:false,urls:[],code:''};window.remoteControlChanged();});
  await page.waitForFunction(()=>document.querySelector('#remote-status').textContent==='Desligado.');
  assert.equal(await page.isVisible('#remote-autostart'),true);
  // guardar falhou: a caixa volta ao que estava e o erro aparece
  await page.evaluate(()=>{window.fail=true;});
  await page.check('#remote-autostart').catch(()=>{});
  await page.waitForFunction(()=>document.body.textContent.includes('Não foi possível guardar.'));
  assert.equal(await page.isChecked('#remote-autostart'),false);
  assert.deepEqual(await page.evaluate(()=>window.calls),[false,true]);assert.deepEqual(await page.evaluate(()=>window.startupCalls),[true]);
  assert.deepEqual(errors,[]);console.log('remote-autostart-ui: OK');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
