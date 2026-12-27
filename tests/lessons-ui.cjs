// Lições guardadas pelo modelo (0.7.41): as duas opções novas do agente seguem para set_agent_settings e a lista
// de lições abre, mostra o que há e apaga.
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
      window.agent={enabled:true,scope:'project',approval:'writes',confirm_dangerous:true,final_review:true,plan_first:true,learn:false};
      window.lessons=[{id:'b2',situacao:'Jogo em pygame sem janela',licao:'Chamar set_mode antes de convert().'},{id:'a1',situacao:'<b>Texto com HTML</b>',licao:'Não é interpretado.'}];
      window.failures=[{id:2,quando:'2026-12-26 10:00',modelo:'m',estado:'limited',motivo:'<i>limite</i>',tarefa:'Montar o jogo',na_rig:true}];
      const state=()=>({ok:true,providers:[],projects:[],conversations:[],selections:{},preferences:{agent:window.agent}});
      window.calls=[];
      window.pywebview={api:{
        get_state:async()=>state(),set_preference:async()=>state(),get_conversation:async()=>({ok:true,messages:[]}),
        set_agent_settings:async(data)=>{window.calls.push(data);window.agent=data;return state();},
        get_failures:async()=>({ok:true,failures:window.failures}),
        clear_failures:async()=>{window.failures=[];return {ok:true,failures:[]};},
        get_lessons:async()=>({ok:true,lessons:window.lessons}),
        forget_lesson:async(id)=>{window.lessons=window.lessons.filter(row=>row.id!==id);return {ok:true,lessons:window.lessons};},
      }};
    });
    await page.goto(pathToFileURL(path.resolve('web/index.html')).href);
    await page.waitForFunction(()=>document.querySelector('#ag-plan'));
    await page.evaluate(()=>document.querySelector('#settings-modal').classList.remove('hidden'));
    await page.waitForFunction(()=>document.querySelector('#ag-plan').checked===true);
    assert.equal(await page.isChecked('#ag-learn'),false,'a opção vem do estado guardado');
    await page.check('#ag-learn');
    await page.waitForFunction(()=>window.calls.length===1);
    await page.uncheck('#ag-plan');
    await page.waitForFunction(()=>window.calls.length===2);
    const sent=await page.evaluate(()=>window.calls[1]);
    assert.equal(sent.learn,true);assert.equal(sent.plan_first,false);assert.equal(sent.final_review,true);assert.equal(sent.prove,true);
    await page.click('#ag-lessons summary');
    await page.waitForFunction(()=>document.querySelectorAll('#ag-lessons-list li').length===2);
    assert.equal(await page.textContent('#ag-lessons-count'),'2');
    assert.match(await page.textContent('#ag-lessons-list li:first-child'),/pygame sem janela → Chamar set_mode/);
    assert.equal(await page.locator('#ag-lessons-list b').count(),0,'o texto das lições não é interpretado como HTML');
    await page.screenshot({path:process.env.SHOT || 'licoes-ui.png'});
    await page.click('#ag-lessons-list li:first-child button');
    await page.waitForFunction(()=>document.querySelectorAll('#ag-lessons-list li').length===1);
    assert.equal(await page.textContent('#ag-lessons-count'),'1');
    await page.click('#ag-lessons-list li:first-child button');
    await page.waitForFunction(()=>/Ainda não há lições/.test(document.querySelector('#ag-lessons-list').textContent));
    await page.click('#ag-failures summary');
    await page.waitForFunction(()=>/Montar o jogo — <i>limite<\/i> \(na rig\)/.test(document.querySelector('#ag-failures-list').textContent));
    assert.equal(await page.textContent('#ag-failures-count'),'1');
    await page.click('#ag-failures-clear');
    assert.equal(await page.textContent('#ag-failures-count'),'1','o primeiro clique só pergunta');
    await page.click('#ag-failures-clear');
    await page.waitForFunction(()=>/Ainda não há nenhum/.test(document.querySelector('#ag-failures-list').textContent));
    assert.equal(await page.isVisible('#ag-failures-clear'),false,'sem falhas não há o que apagar');
    assert.deepEqual(errors,[]);
    console.log('lessons-ui: OK');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exit(1);});
