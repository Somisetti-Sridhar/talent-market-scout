const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs=require('fs');
(async()=>{
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const page=await browser.newPage();
  await page.setContent('<video muted></video><canvas width="2560" height="1080"></canvas>');
  const video=fs.readFileSync('output/walkthrough.webm').toString('base64');
  const result=await page.evaluate(async data=>{
    const v=document.querySelector('video'),c=document.querySelector('canvas'),ctx=c.getContext('2d');
    v.src='data:video/webm;base64,'+data;
    await new Promise((resolve,reject)=>{v.onloadeddata=resolve;v.onerror=reject});
    const seek=async t=>{v.currentTime=t;await new Promise(resolve=>v.onseeked=resolve)};
    await seek(1e6);
    const duration=v.duration;
    for(let i=0;i<7;i++){await seek(10+i*20);ctx.drawImage(v,(i%4)*640,Math.floor(i/4)*540,640,540)}
    return {duration,width:v.videoWidth,height:v.videoHeight,montage:c.toDataURL('image/png').split(',')[1]};
  },video);
  fs.writeFileSync('output/walkthrough-review.png',Buffer.from(result.montage,'base64'));
  console.log(JSON.stringify({duration:result.duration,width:result.width,height:result.height}));
  await browser.close();
})().catch(e=>{console.error(e.message);process.exit(1)});
