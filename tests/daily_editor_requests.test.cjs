const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../js/shell/daily_editor_requests.js'),'utf8').replace('export function','function');
for (const value of [true,false,new Error('读取失败')]) {
 test('cross-window template confirms real editor result '+String(value),async()=>{
  const listeners={},calls=[],statuses=[],paths=[];
  const runtime={addEventListener:(name,fn)=>listeners[name]=fn,call:async(...args)=>calls.push(args)};
  const context={runtime,openDocument:async path=>{paths.push(path);if(value instanceof Error)throw value;return value},setStatus:s=>statuses.push(s)};
  vm.createContext(context);vm.runInContext(source+';installDailyEditorRequests({runtime,openDocument,setStatus})',context);
  listeners['daily:templateEditRequested']({detail:{path:'C:/data/template.md',requestId:'request'}});
  await new Promise(r=>setImmediate(r));
  assert.deepEqual(paths,['C:/data/template.md']);
  assert.equal(calls.length,1);assert.equal(calls[0][0],'daily_template_editor_complete');
  assert.equal(calls[0][2],value===true);
  assert.equal(statuses.some(s=>s.startsWith('已在主编辑器')),value===true);
 });
}
