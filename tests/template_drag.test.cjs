const {test}=require('node:test');
const assert=require('node:assert/strict');
async function setup(){
 const {enableTemplateDragging}=await import('../js/shell/ai_dialog.js');
 const styles={},events={},windowEvents={};let captured=null;
 const manager={style:{setProperty:(k,v)=>styles[k]=v},getBoundingClientRect:()=>({left:100,right:700,top:80,bottom:580})};
 const handle={classList:{add(){},remove(){}},addEventListener:(k,v)=>events[k]=v,
  setPointerCapture:id=>captured=id,hasPointerCapture:id=>captured===id,releasePointerCapture:()=>captured=null};
 const viewport={innerWidth:1000,innerHeight:800,addEventListener:(k,v)=>windowEvents[k]=v};
 enableTemplateDragging(manager,handle,viewport);
 const event=(x,y,extra={})=>({button:0,pointerId:1,clientX:x,clientY:y,target:{closest:()=>false},preventDefault(){},...extra});
 return {styles,events,windowEvents,event,get captured(){return captured}};
}
test('drag follows header, keeps a reachable header grip, and stops after pointer release',async()=>{
 const h=await setup();h.events.pointerdown(h.event(200,100));assert.equal(h.captured,1);
 h.events.pointermove(h.event(240,130));assert.equal(h.styles['--wv-template-x'],'40px');assert.equal(h.styles['--wv-template-y'],'30px');
 h.events.pointermove(h.event(9999,9999));assert.equal(h.styles['--wv-template-x'],'836px');assert.equal(h.styles['--wv-template-y'],'672px');
 h.events.pointerup(h.event(9999,9999));assert.equal(h.captured,null);
 h.events.pointermove(h.event(-9999,-9999));assert.equal(h.styles['--wv-template-x'],'836px');
});
test('buttons and secondary pointers do not initiate or hijack dragging',async()=>{
 const h=await setup();h.events.pointerdown(h.event(0,0,{target:{closest:()=>true}}));assert.equal(h.captured,null);
 h.events.pointerdown(h.event(0,0,{button:2}));assert.equal(h.captured,null);
 h.events.pointerdown(h.event(200,100));h.events.pointermove(h.event(500,500,{pointerId:2}));assert.equal(h.styles['--wv-template-x'],undefined);
 h.events.pointercancel(h.event(0,0));assert.equal(h.captured,null);
});
test('left/top bounds and viewport resize or double-click reset keep header reachable',async()=>{
 const h=await setup();h.events.pointerdown(h.event(200,100));h.events.pointermove(h.event(-9999,-9999));
 assert.equal(h.styles['--wv-template-x'],'-636px');assert.equal(h.styles['--wv-template-y'],'-72px');
 h.windowEvents.resize();assert.equal(h.captured,null);assert.equal(h.styles['--wv-template-x'],'0px');
 h.events.pointerdown(h.event(200,100));h.events.pointermove(h.event(220,120));h.events.dblclick(h.event(0,0));assert.equal(h.styles['--wv-template-y'],'0px');
});
