const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../js/protocol/document_protocol.js'),'utf8').replace(/^import .*;\n/,'').replace('export class ','class ');
test('direct client connects and invokes protocol without calling fetch',async()=>{
 const calls=[];const bridge={protocol_invoke:async(method,args)=>{calls.push([method,args]);return {ok:true,snapshot:{text:'中文'}};}};
 const state={__WEAVIEN_DIRECT_BRIDGE__:true,waitForHostApi:async()=>bridge,fetch:()=>{throw Error('HTTP forbidden')}};
 vm.createContext(state);vm.runInContext(source+'\nthis.connect=()=>DocumentProtocolClient.connect();',state);
 const client=await state.connect();const result=await client.snapshot();
 assert.equal(result.snapshot.text,'中文');assert.equal(calls[0][0],'document_snapshot');assert.equal(calls[0][1].length,0);
});
