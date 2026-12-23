// Fila de pedidos (0.7.45): com o modelo a trabalhar, Ctrl+Enter ou o botão ⏭ põem o pedido na fila; quando o pedido
// em curso acaba bem, a app envia o seguinte; Parar ou um erro deixam a fila em pausa.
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
      window.calls=[];window.saved=[];
      window.pywebview={api:{
        get_state:async()=>state(),set_preference:async()=>state(),
        get_conversation:async()=>({ok:true,messages:window.saved}),
        chat:(text)=>new Promise(resolve=>{window.calls.push(['chat',text]);
          window.finish=(ok=true)=>{window.saved=[...window.saved,{role:'user',text},{role:'assistant',text:'Feito: '+text,steps:[]}];resolve(ok?{ok:true}:{ok:false,error:'O servidor não respondeu.'});};}),
        chat_interject:async(text)=>{window.calls.push(['interject',text]);return {ok:true,queued:1};},
        cancel_chat:async()=>{window.calls.push(['cancel']);return {ok:true};},
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.waitForFunction(()=>typeof window.startStream==='function' && document.querySelector('#composer'));
    const chats=()=>page.evaluate(()=>window.calls.filter(c=>c[0]==='chat').map(c=>c[1]));
    const queued=()=>page.evaluate(()=>[...document.querySelectorAll('.chat-queue-text')].map(n=>n.textContent));
    assert.equal(await page.isVisible('#btn-queue'),false,'sem pedido a decorrer não há botão de fila');
    assert.equal(await page.isVisible('#chat-queue'),false);
    await page.fill('#composer','primeiro');
    await page.press('#composer','Enter');
    await page.waitForFunction(()=>window.calls.length===1);
    assert.equal(await page.isVisible('#btn-queue'),true);
    // Ctrl+Enter e o botão põem na fila; nada vai ao modelo a meio do trabalho
    await page.fill('#composer','segundo');
    await page.press('#composer','Control+Enter');
    await page.fill('#composer','terceiro');
    await page.click('#btn-queue');
    assert.deepEqual(await queued(),['segundo','terceiro']);
    assert.equal(await page.inputValue('#composer'),'');
    assert.deepEqual(await page.evaluate(()=>window.calls.map(c=>c[0])),['chat'],'pôr na fila não é escrever ao modelo a meio');
    assert.match(await page.textContent('.chat-queue-head'),/Na fila · 2 pedidos/);
    // editar devolve o pedido à caixa; volta-se a pôr na fila
    await page.click('.chat-queue-item:nth-child(3) button:has-text("Editar")');
    assert.equal(await page.inputValue('#composer'),'terceiro');
    assert.deepEqual(await queued(),['segundo']);
    await page.fill('#composer','terceiro, com som');
    await page.press('#composer','Control+Enter');
    await page.locator('.composer').screenshot({path:'tests/chat-queue-ui.png'});
    // o pedido acaba bem: o seguinte segue sozinho, e o rascunho que estava na caixa não é tocado
    await page.fill('#composer','rascunho meu');
    await page.evaluate(()=>window.finish(true));
    await page.waitForFunction(()=>window.calls.filter(c=>c[0]==='chat').length===2);
    assert.deepEqual(await chats(),['primeiro','segundo']);
    assert.deepEqual(await queued(),['terceiro, com som']);
    assert.equal(await page.inputValue('#composer'),'rascunho meu');
    // Parar durante o pedido: a fila fica em pausa, com o que lá estava
    await page.click('#btn-stop');
    await page.evaluate(()=>window.finish(true));
    await page.waitForSelector('#chat-queue-resume');
    assert.match(await page.textContent('.chat-queue-head'),/Fila em pausa · 1 pedido/);
    assert.deepEqual(await chats(),['primeiro','segundo'],'parado: nada segue sozinho');
    await page.click('#chat-queue-resume');
    await page.waitForFunction(()=>window.calls.filter(c=>c[0]==='chat').length===3);
    assert.deepEqual(await chats(),['primeiro','segundo','terceiro, com som']);
    assert.equal(await page.isVisible('#chat-queue'),false,'fila vazia: a caixa da fila desaparece');
    // um pedido que falha também pára a fila
    await page.fill('#composer','quarto');
    await page.press('#composer','Control+Enter');
    await page.evaluate(()=>window.finish(false));
    await page.waitForSelector('#chat-queue-resume');
    assert.deepEqual(await queued(),['quarto']);
    assert.equal((await chats()).length,3);
    // tirar da fila
    await page.click('.chat-queue-item button[aria-label="Tirar da fila"]');
    assert.equal(await page.isVisible('#chat-queue'),false);
    assert.deepEqual(errors,[]);
    console.log('chat-queue-ui: OK');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exit(1);});
