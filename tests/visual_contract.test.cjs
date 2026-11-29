const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
let chromium;
try { ({chromium}=require('playwright')); }
catch (error) {
 if (error.code === 'MODULE_NOT_FOUND') { console.log('SKIP visual browser checks: playwright is not installed'); process.exit(0); }
 throw error;
}
const root=path.resolve(__dirname,'..');
test('UI controls follow all appearance profiles in light and dark',async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || "/usr/bin/chromium",args:['--no-sandbox']});
 try {
 const page=await browser.newPage();
 const css=['ai','shell','daily_workbench','theme_visuals'].map(n=>fs.readFileSync(path.join(root,'css',n+'.css'),'utf8')).join('\n');
 await page.setContent(`<style>${css}</style><body class="wv-standalone"><div class="panel"><button class="primary">保存</button><input value="模板"><div class="daily-card">今日工作</div></div></body>`);
 for(const theme of ['light','dark']) {
  const radii=[],cards=[];
  for(const profile of ['refined','minimal','classic']) {
   await page.evaluate(([theme,profile])=>{document.body.dataset.theme=theme;document.body.dataset.visualStyle=profile},[theme,profile]);
   const result=await page.evaluate(()=>{const c=getComputedStyle(document.querySelector('input')),p=getComputedStyle(document.querySelector('.daily-card'));return {radius:c.borderRadius,card:p.borderRadius,bg:c.backgroundColor,text:c.color}});
   assert.notEqual(result.bg,result.text); cards.push(result.card);radii.push(result.radius);
  }
  assert.equal(new Set(radii).size,3); assert.equal(new Set(cards).size,3);
 }
 } finally {await browser.close()}
});
