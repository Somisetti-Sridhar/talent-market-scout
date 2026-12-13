// Optional browser verification. Set PLAYWRIGHT_MODULE to an installed playwright package.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('fs');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  const page = await browser.newPage({viewport: {width: 1280, height: 960}});
  page.setDefaultTimeout(240000);
  const replay = process.env.SCOUT_SAMPLE_REPLAY === '1';
  if (replay) {
    const brief = JSON.parse(fs.readFileSync('samples/ambiguous/brief.json','utf8'));
    const markdown = fs.readFileSync('samples/ambiguous/brief.md','utf8');
    const history = JSON.parse(fs.readFileSync('samples/ambiguous/questions.json','utf8'));
    if (brief.run_notes.mode !== 'live' || !brief.sources.length) throw Error('Replay requires real provider evidence');
    await page.route('**/api/runs',route=>route.fulfill({json:{run_id:'verified-real-sample',status:'paused',pause:{kind:'clarification',questions:history[0].questions}}}));
    await page.route('**/api/runs/verified-real-sample/resume',route=>route.fulfill({json:{run_id:'verified-real-sample',status:'complete',brief,markdown}}));
  }
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(process.env.SCOUT_URL || 'http://127.0.0.1:8765');
  await page.locator('[name=role]').fill('Engineer');
  await page.locator('[name=location]').fill('Texas');
  await page.locator('[name=country]').selectOption('us');
  await page.locator('[name=currency]').selectOption('USD');
  await page.getByRole('button', {name:'Build market brief'}).click();
  await page.locator('#pause').waitFor({state:'visible'});
  await page.locator('#questions [name=role]').fill('Software Engineer');
  await page.locator('#questions [name=location]').fill('Austin, Texas');
  await page.getByRole('button', {name:'Continue this run'}).click();
  await page.locator('#result').waitFor({state:'visible'});
  const briefText = await page.locator('#brief').textContent();
  if (briefText.includes('SYNTHETIC DEMO') || briefText.includes('Synthetic Employer')) throw Error('Synthetic data reached the UI');
  if (!briefText.includes('Himalayas')) throw Error('Missing real source attribution');
  if (await page.locator('[name=demo]').count()) throw Error('Synthetic mode is still exposed');
  if (!(await page.locator('#sourceLinks a').count())) throw Error('Missing original job links');
  if (await page.locator('#downloads a').count() !== 2) throw Error('Missing downloads');
  fs.mkdirSync('output', {recursive:true});
  await page.screenshot({path:'output/ui-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw Error('Mobile overflow');
  await page.screenshot({path:'output/ui-mobile.png',fullPage:true});
  await browser.close();
  if (errors.length) throw Error(errors.join('\n'));
  console.log((replay ? 'Archived real-data replay' : 'Live real-data')+' browser journey passed: clarification, resume, source links, downloads, desktop and mobile.');
})().catch(e => {console.error(e.message);process.exit(1)});
