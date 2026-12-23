// Abas do browser integrado (0.7.33): a barra desenha uma aba por página, muda, fecha e abre com «+».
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
      let tabs=[],next=1,active='';
      const view=()=>{const now=tabs.find(t=>t.id===active)||{};
        return {ok:true,url:now.url||'',title:now.title||'',back:false,forward:false,loading:false,error:'',
          tabs:tabs.map(t=>({id:t.id,url:t.url,title:t.title,active:t.id===active,loading:false}))};};
      const add=(url)=>{const id=String(next++);tabs.push({id,url:url||'about:blank',title:url?'Página '+id:''});active=id;};
      window.tabCalls=[];
      window.pywebview={api:{
        get_state:async()=>state(),get_conversation:async()=>({ok:true,messages:[]}),set_preference:async()=>state(),
        open_browser:async(url)=>{if(!tabs.length)add(url);else if(url){const now=tabs.find(t=>t.id===active);now.url=url;now.title='Página '+now.id;}return {ok:true};},
        browser_layout:async()=>({ok:true}),browser_state:async()=>view(),
        browser_tab:async(action,value)=>{
          window.tabCalls.push([action,value]);
          if(action==='new'){if(tabs.length>=8)return {ok:false,error:'Já há 8 abas abertas (o máximo). Fecha uma primeiro.'};add(value);}
          else if(action==='select')active=value;
          else{tabs=tabs.filter(t=>t.id!==value);if(!tabs.length)add('');else if(active===value)active=tabs[tabs.length-1].id;}
          return view();
        },
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.waitForFunction(()=>typeof window.showBrowserForAgent==='function');
    await page.evaluate(()=>window.openBrowserAt('https://um.test/'));
    const labels=()=>page.locator('#browser-tabs .browser-tab-label').allTextContents();
    await page.waitForFunction(()=>document.querySelectorAll('#browser-tabs .browser-tab').length===1);
    assert.deepEqual(await labels(),['Página 1']);
    await page.click('#browser-tab-new');
    await page.waitForFunction(()=>document.querySelectorAll('#browser-tabs .browser-tab').length===2);
    assert.deepEqual(await labels(),['Página 1','Nova aba']);
    assert.equal(await page.inputValue('#browser-url'),'','a aba nova começa com o endereço vazio');
    assert.equal(await page.locator('#browser-tabs .browser-tab.active .browser-tab-label').textContent(),'Nova aba');
    await page.fill('#browser-url','https://dois.test/');
    await page.press('#browser-url','Enter');
    await page.waitForFunction(()=>document.querySelector('#browser-tabs .browser-tab.active .browser-tab-label').textContent==='Página 2');
    await page.click('#browser-tabs .browser-tab[data-tab="1"] .browser-tab-label');
    await page.waitForFunction(()=>document.querySelector('#browser-tabs .browser-tab.active').dataset.tab==='1');
    assert.equal(await page.inputValue('#browser-url'),'https://um.test/','mudar de aba mostra o endereço dela');
    await page.click('#browser-tabs .browser-tab[data-tab="2"] .browser-tab-close');
    await page.waitForFunction(()=>document.querySelectorAll('#browser-tabs .browser-tab').length===1);
    assert.deepEqual(await page.evaluate(()=>window.tabCalls),[['new',''],['select','1'],['close','2']]);
    for(let i=0;i<7;i++){await page.click('#browser-tab-new');await page.waitForFunction((n)=>document.querySelectorAll('#browser-tabs .browser-tab').length===n,i+2);}
    assert.equal(await page.isDisabled('#browser-tab-new'),true,'com 8 abas o «+» fica desligado');
    const head=await page.locator('.browser-head').boundingBox(),panel=await page.locator('#browser-panel').boundingBox();
    assert.ok(head.width<=panel.width+1,'as abas encolhem, não alargam o painel');
    assert.deepEqual(errors,[]);
    console.log('browser-tabs-ui OK');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exit(1);});
