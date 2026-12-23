// Escrever ao modelo enquanto ele trabalha (0.7.39): com um pedido a decorrer a caixa continua ativa, a mensagem
// segue por chat_interject sem parar o pedido, e o que o modelo já não leu volta para a caixa.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');

(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.addInitScript(()=>{
      const state=()=>({ok:true,providers:[],projects:[],conversations:[],selections:{},preferences:{}});
      window.calls=[];window.saved=[];window.refuse=false;window.unread=[];
      window.pywebview={api:{
        get_state:async()=>state(),set_preference:async()=>state(),
        get_conversation:async()=>({ok:true,messages:window.saved}),
        chat:(text)=>new Promise(resolve=>{window.calls.push(['chat',text]);
          window.finish=()=>{window.saved=[{role:'user',text},{role:'assistant',text:'Feito.',steps:[]}];resolve({ok:true,unread:window.unread});};}),
        chat_interject:async(text)=>{window.calls.push(['interject',text]);return window.refuse?{ok:false,error:'O modelo já não está a trabalhar: envia a mensagem normalmente.'}:{ok:true,queued:1};},
        cancel_chat:async()=>{window.calls.push(['cancel']);return {ok:true};},
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.waitForFunction(()=>typeof window.startStream==='function' && document.querySelector('#composer'));
    const normal=await page.getAttribute('#composer','placeholder');
    await page.fill('#composer','faz um jogo');
    await page.press('#composer','Enter');
    await page.waitForFunction(()=>window.calls.length===1);
    // a trabalhar: a caixa e o botão de enviar continuam ativos, ao lado do Parar
    assert.equal(await page.isDisabled('#composer'),false,'a caixa fica ativa com o modelo a trabalhar');
    assert.equal(await page.isVisible('#btn-send'),true);
    assert.equal(await page.isDisabled('#btn-send'),false);
    assert.equal(await page.isVisible('#btn-stop'),true);
    assert.match(await page.getAttribute('#composer','placeholder'),/enquanto ele trabalha/);
    await page.evaluate(()=>{window.startStream();window.appendStream('A pensar no jogo');});
    await page.fill('#composer','afinal quero o fundo azul');
    await page.press('#composer','Enter');
    await page.waitForFunction(()=>window.calls.length===2);
    assert.deepEqual(await page.evaluate(()=>window.calls),[['chat','faz um jogo'],['interject','afinal quero o fundo azul']]);
    assert.equal(await page.inputValue('#composer'),'','a caixa esvazia depois de entregar');
    await page.waitForSelector('.msg.interjected');
    const order=await page.evaluate(()=>[...document.querySelectorAll('#chat > .msg')].map(m=>m.classList.contains('interjected')?'meio':m.classList.contains('streaming-msg')?'resposta':m.classList.contains('user')?'tu':m.id||'outro'));
    assert.deepEqual(order.filter(x=>x!=='typing'),['tu','meio','resposta'],'a resposta em curso continua por baixo da mensagem nova: '+order);
    assert.match(await page.textContent('.msg.interjected .bubble'),/afinal quero o fundo azul/);
    assert.match(await page.evaluate(()=>el.status.textContent),/Mensagem entregue/);
    // pelo botão, e recusada (o pedido acabou entretanto): o texto volta à caixa
    await page.evaluate(()=>{window.refuse=true;});
    await page.fill('#composer','e põe música');
    await page.click('#btn-send');
    await page.waitForFunction(()=>window.calls.length===3);
    await page.waitForFunction(()=>document.querySelector('#composer').value==='e põe música');
    assert.equal(await page.locator('.msg.interjected').count(),1,'uma mensagem recusada não aparece como entregue');
    // vazio não envia nada
    await page.fill('#composer','   ');
    await page.press('#composer','Enter');
    assert.equal(await page.evaluate(()=>window.calls.length),3);
    // o pedido acaba com uma mensagem por ler: volta para a caixa, à frente do que lá estava
    await page.fill('#composer','rascunho');
    await page.evaluate(()=>{window.unread=['não lida'];window.finish();});
    await page.waitForFunction(()=>document.querySelector('#composer').value==='não lida\nrascunho');
    assert.equal(await page.isVisible('#btn-stop'),false);
    assert.equal(await page.getAttribute('#composer','placeholder'),normal);
    assert.equal(await page.locator('.msg.interjected').count(),0,'depois de acabar mostra-se a conversa guardada');
    assert.deepEqual(errors,[]);
    console.log('chat-interject-ui: OK');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exit(1);});
