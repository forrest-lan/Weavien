// Development-only: npm install --no-save esbuild. End users need no Node.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const esbuild=require(process.env.WEAVIEN_ESBUILD_PATH || 'esbuild');
const root=path.resolve(__dirname,'..'),out=path.join(root,'public/bridge');
const script=text=>'<script>'+text.replace(/<\/script/gi,'<\\/script')+'</script>';
async function page(input,output){
 let html=fs.readFileSync(path.join(root,input),'utf8');
 const scripts=[...html.matchAll(/<script type="module" src="([^"]+)"><\/script>/g)];
 if(scripts.length!==1)throw Error('Expected one module entry: '+input);
 const built=await esbuild.build({entryPoints:[path.resolve(root,scripts[0][1])],bundle:true,write:false,
  format:'iife',platform:'browser',target:'es2020',minify:true,legalComments:'inline',metafile:true,
  define:{'import.meta.url':JSON.stringify('https://weavien.invalid/')},
  plugins:[{name:'inline-mermaid-adapter',setup(build){
   build.onLoad({filter:/[/\\]mermaid\.js$/},args=>{
    const text=fs.readFileSync(args.path,'utf8');
    const original='import("../../public/vendor/mermaid/assets/mermaid.core-nQedeAL4.js")';
    if(!text.includes(original))throw Error('Mermaid adapter changed; inspect before rebuilding');
    return {contents:text.replace(original,'Promise.resolve({default:globalThis.mermaid})'),loader:'js',resolveDir:path.dirname(args.path)};
   });
  }}],logLevel:'warning'});
 if(Object.values(built.metafile.outputs).some(o=>o.imports.length))throw Error('External JS imports remain');
 html=html.replace(/<link rel="stylesheet" href="([^"]+)">/g,(_all,href)=>'<style>'+fs.readFileSync(path.resolve(root,href),'utf8')+'</style>');
 html=html.replace(/<link rel="icon"[^>]+>/g,'');
 let code='globalThis.__WEAVIEN_DIRECT_BRIDGE__=true;';
 if(input==='index.html'){
  code+=fs.readFileSync(path.join(out,'vendor/mermaid-11.12.2.min.js'),'utf8');
  code+=';mermaid.initialize({startOnLoad:false,securityLevel:"strict"});';
 }
 code+=';'+built.outputFiles[0].text;
 const name=output==='main.html'?'main':'templates';
 fs.writeFileSync(path.join(out,name+'.js.gz'),zlib.gzipSync(code,{level:9}));
 const bootstrap=`globalThis.__WEAVIEN_DIRECT_BRIDGE__=true;
(async()=>{
 if(typeof globalThis.pywebview?.api?.read_ui_bundle!=='function') await new Promise((resolve,reject)=>{
  const ready=()=>{if(typeof globalThis.pywebview?.api?.read_ui_bundle!=='function')return;clearTimeout(timer);window.removeEventListener('pywebviewready',ready);resolve();};
  const timer=setTimeout(()=>{window.removeEventListener('pywebviewready',ready);reject(Error('宿主桥接未就绪'));},15000);
  window.addEventListener('pywebviewready',ready);ready();
 });
 const result=await pywebview.api.read_ui_bundle(${JSON.stringify(name)});
 if(!result?.ok)throw Error(result?.error||'界面资源读取失败');
 if(typeof DecompressionStream!=='function')throw Error('请更新 Edge WebView2 Runtime；当前版本不支持本地资源解压');
 const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
 const text=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
 (0,eval)(text);
})().catch(error=>{console.error(error);const note=document.createElement('pre');note.textContent='桥接验证启动失败：'+error.message;document.body.append(note);});`;
 html=html.replace(scripts[0][0],()=>script(bootstrap));
 if(Buffer.byteLength(html)>1000000)throw Error('Bootstrap exceeds conservative WebView2 HTML limit');
 fs.writeFileSync(path.join(out,output),html);
 console.log(output,Buffer.byteLength(html),'bytes');
}
(async()=>{fs.mkdirSync(out,{recursive:true});await page('index.html','main.html');await page('template-editor.html','templates.html');})().catch(e=>{console.error(e);process.exit(1)});
