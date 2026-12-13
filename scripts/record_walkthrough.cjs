// Generate a captioned walkthrough from actual UI captures and source excerpts.
// Requires Playwright and Edge; no microphone, credentials or external uploads.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('fs');
(async()=>{
  const browser = await chromium.launch({channel:'msedge',headless:true});
  const page = await browser.newPage({viewport:{width:1280,height:900}});
  // Replay a saved REAL provider run to avoid paying for the same analysis
  // during every recording. Captions explicitly disclose this replay.
  const brief=JSON.parse(fs.readFileSync('samples/ambiguous/brief.json','utf8'));
  const markdown=fs.readFileSync('samples/ambiguous/brief.md','utf8');
  const history=JSON.parse(fs.readFileSync('samples/ambiguous/questions.json','utf8'));
  if(brief.run_notes.mode!=='live' || !brief.sources.length || brief.sources.some(s=>s.id.startsWith('demo:'))) throw Error('Walkthrough requires real evidence');
  await page.route('**/api/runs',route=>route.fulfill({json:{run_id:'recorded-real-run',status:'paused',pause:{kind:'clarification',questions:history[0].questions}}}));
  await page.route('**/api/runs/recorded-real-run/resume',route=>route.fulfill({json:{run_id:'recorded-real-run',status:'complete',brief,markdown}}));
  const scenes=[];
  const capture=async(title,caption)=>scenes.push({title,caption,image:'data:image/png;base64,'+(await page.screenshot()).toString('base64')});
  await page.goto(process.env.SCOUT_URL || 'http://127.0.0.1:8765');
  await capture('01 / Real job postings, traceable market evidence','Python + LangGraph + LangChain. This walkthrough replays a saved real Himalayas/Groq run. Source links, employer names and salary evidence come from actual postings.');
  await page.locator('[name=role]').fill('Engineer');
  await page.locator('[name=location]').fill('Texas');
  await page.locator('[name=country]').selectOption('us');
  await page.locator('[name=currency]').selectOption('USD');
  await page.getByRole('button',{name:'Build market brief'}).click();
  await page.locator('#pause').waitFor({state:'visible'});
  await page.locator('#pause').scrollIntoViewIfNeeded();
  await capture('02 / Pause when the request is ambiguous','Engineer does not identify a discipline. Texas needs a city or an explicit statewide scope. The graph pauses before any search.');
  await page.locator('#questions [name=role]').fill('Software Engineer');
  await page.locator('#questions [name=location]').fill('Austin, Texas');
  await page.getByRole('button',{name:'Continue this run'}).click();
  await page.locator('#result').waitFor({state:'visible'});
  await page.locator('#result').scrollIntoViewIfNeeded();
  await capture('03 / Resume and produce the real-data brief','The original run resumed with Command(resume=answers) on the same thread. This saved brief uses real postings, with no generated employers or replacement salaries.');
  async function codeScene(title,caption,file,start,end){
    const code=fs.readFileSync(file,'utf8').split('\n').slice(start,end).join('\n');
    await page.setContent('<body style="margin:0;padding:48px;background:#132a2f;color:#e5eee8;font:21px/1.6 monospace"><h2></h2><pre style="white-space:pre-wrap;font-size:18px"></pre></body>');
    await page.locator('h2').textContent();
    await page.locator('h2').evaluate((el,v)=>el.textContent=v,file);
    await page.locator('pre').evaluate((el,v)=>el.textContent=v,code);
    await capture(title,caption);
  }
  await codeScene('04 / Explicit graph and conditional routes','Intake chooses clarify or plan. After relevance analysis, a conditional edge either writes the brief or broadens the search. Three attempts total means at most two retries.','scout/graph.py',131,160);
  await codeScene('05 / The model chooses real jobs API tool calls','bind_tools exposes search_jobs to the LLM. The executor validates title variants and page bounds, then returns tool results. Keys never enter prompts or client-side code.','scout/llm.py',41,64);
  await codeScene('06 / Evidence before arithmetic','Small batches fit provider token limits. Skill claims need verbatim quotes; invalid IDs and incomplete batches are rejected. Failed batches split into smaller requests.','scout/graph.py',98,127);
  await codeScene('07 / Honest limits and reproducible verification','Salary statistics use comparable annualized midpoints, not guessed pay. Job postings measure demand, not talent supply. Tests cover 251 postings, rate limits and repeated clarification.','scout/analysis.py',45,68);
  fs.mkdirSync('output',{recursive:true});
  await page.setContent('<body style="margin:0;background:black"><canvas id="video" width="1280" height="1080"></canvas></body>');
  await page.exposeFunction('saveVideo', data=>fs.writeFileSync('output/walkthrough.webm',Buffer.from(data,'base64')));
  await page.evaluate(async scenes=>{
    const canvas=document.getElementById('video'),ctx=canvas.getContext('2d');
    const recorder=new MediaRecorder(canvas.captureStream(10),{mimeType:'video/webm;codecs=vp9',videoBitsPerSecond:1800000});
    const chunks=[];recorder.ondataavailable=e=>chunks.push(e.data);
    const finished=new Promise(resolve=>recorder.onstop=resolve);
    recorder.start(1000);
    const began=performance.now();
    // Keep frames flowing during static source/UI scenes so WebM duration and
    // seeking remain accurate instead of ending at the last sparse keyframe.
    const ticker=setInterval(()=>{
      ctx.fillStyle='#0e3436';ctx.fillRect(0,1072,1280,8);
      ctx.fillStyle='#70c9a9';ctx.fillRect(0,1072,Math.min(1280,(performance.now()-began)/140000*1280),8);
    },100);
    for(const scene of scenes){
      const img=new Image();img.src=scene.image;await img.decode();
      ctx.fillStyle='#f4f3ee';ctx.fillRect(0,0,1280,1080);ctx.drawImage(img,0,0,1280,900);
      ctx.fillStyle='#0e3436';ctx.fillRect(0,900,1280,180);ctx.fillStyle='#fff';ctx.font='bold 26px Arial';ctx.fillText(scene.title,32,942);
      ctx.font='22px Arial';let line='',y=982;for(const word of scene.caption.split(' ')){if(ctx.measureText(line+word).width>1200){ctx.fillText(line,32,y);line='';y+=30}line+=word+' '}ctx.fillText(line,32,y);
      await new Promise(resolve=>setTimeout(resolve,20000));
    }
    clearInterval(ticker);recorder.stop();await finished;
    const reader=new FileReader();const done=new Promise(resolve=>reader.onload=resolve);reader.readAsDataURL(new Blob(chunks,{type:'video/webm'}));await done;await window.saveVideo(reader.result.split(',')[1]);
  },scenes);
  await browser.close();
  console.log('Saved output/walkthrough.webm: seven 20-second scenes; captioned, no audio.');
})().catch(e=>{console.error(e.message);process.exit(1)});
