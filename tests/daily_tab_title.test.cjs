const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const main=fs.readFileSync(path.join(__dirname,'../js/main.js'),'utf8');
const source=main.slice(main.indexOf('function basename(path)'),main.indexOf('function syncFileState'));
const state={};vm.createContext(state);vm.runInContext(source,state);
for(const file of ['C:/notes/daytaily/2026-11/2026-11-15.md','C:/Users/A/Weavien/templates/daily/records/2026-11-15.md','C:\\Users\\A\\Weavien\\templates\\daily\\records\\2026-11-15.md']){
 test('daily title follows source projection, preserving path '+file,()=>{
  const snapshot={path:file,filename:'2026-11-15.md',filenameCandidate:'默认每日工作模板'};
  const before=JSON.stringify(snapshot);assert.equal(state.documentDisplayName(snapshot),'默认每日工作模板');assert.equal(JSON.stringify(snapshot),before);
  assert.equal(state.documentDisplayName({...snapshot,filenameCandidate:'今天的工作'}),'今天的工作');
 });
}
test('daily empty heading falls back to its date filename',()=>{
 assert.equal(state.documentDisplayName({path:'C:/data/templates/daily/records/2026-11-15.md',filename:'2026-11-15.md'}),'2026-11-15.md');
});
test('saved ordinary Markdown keeps filename or explicit metadata title',()=>{
 assert.equal(state.documentDisplayName({path:'C:/notes/2026-11-15.md',filename:'2026-11-15.md',filenameCandidate:'正文标题'}),'2026-11-15.md');
 assert.equal(state.documentDisplayName({path:'C:/notes/a.md',title:'元数据标题',filenameCandidate:'正文标题'}),'元数据标题');
});
test('new unsaved Markdown retains existing title suggestion',()=>{
 assert.equal(state.documentDisplayName({filenameCandidate:'写作草稿'}),'写作草稿');
});
