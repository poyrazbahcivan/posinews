import { chromium } from "playwright";
import { existsSync,writeFileSync } from "node:fs";
import assert from "node:assert/strict";
const launchPath=process.env.HOME+"/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome";
const base=process.env.BASE_URL||"http://127.0.0.1:8247";
const browser=await chromium.launch(existsSync(launchPath)?{executablePath:launchPath}:{});
const errors=[],reports=[];
try {
const story=(await (await fetch(base+"/v1/stories?mode=compare")).json())[0];
const routes=["edition","story/"+story.id,"coverage","sources","saved","digest","research","methods","blind","reading","classroom","analyze"];
for(const width of [390,1440]){
const p=await browser.newPage({viewport:{width,height:width===390?844:960}});
p.on("pageerror",e=>errors.push(e.message));
p.on("request",r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith(base+"/"))errors.push(r.url())});
for(const route of routes){
 await p.goto(base+"/#"+route);
 await p.waitForFunction(()=>document.title.endsWith(" | PosiNews") && !!document.querySelector('main h1'));
 await p.waitForTimeout(220);
 await p.evaluate(()=>document.fonts.ready);
 const info=await p.evaluate(()=>({heading:document.querySelector("h1")?.textContent,overflow:document.documentElement.scrollWidth-innerWidth}));
 reports.push({width,route,...info});
 if(info.overflow>0||!info.heading||info.heading==="Page unavailable")errors.push({route,width,info});
 if(route==="edition")await p.screenshot({path:"docs/edition-"+width+".png"});
}
if(width===1440){
 const text="Solar power reaches a rural clinic for the first time";
 const full=await p.evaluate(async t=>(await import("/assets/local.js")).analyzeFull(t),text);
 const remote=await (await fetch(base+"/v1/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text})})).json();
 assert.equal(full.version,remote.version);
 for(let k in remote.tone_p)assert.ok(Math.abs(remote.tone_p[k]-full.probs.tone[k])<.04);
 await p.goto(base+"/#edition?mode=uplifting");
 await p.waitForSelector("[data-filter]");
 await p.click("[data-filter]");await p.selectOption('#filters select[name="sort"]','latest');
 await p.click('#filters button[type="submit"]');await p.waitForTimeout(300);
 assert.match(p.url(),/mode=uplifting/);
 await p.locator('[data-save]').first().click();
 await p.goto(base+"/#saved");
 await p.waitForSelector('[data-save][aria-pressed="true"]');
}
await p.close();
}
writeFileSync('reports/browser.json',JSON.stringify({reports,errors},null,2));
assert.deepEqual(errors,[]);
console.log('Passed 24 route/viewport checks, local browser parity, filter persistence and saved story.');
} finally {await browser.close()}
