const assert=require('node:assert/strict');
const fs=require('fs');
const vm=require('vm');
global.window=global;
const files=new Map([['note.txt',Buffer.from('hello WEXUS')],['docs',null],['docs/test.bin',Buffer.from([0,1,2,255])]]),requests=[],saved=[];
let selectedFile={name:'upload.txt',size:3,data:Buffer.from('abc')};
function route(method,raw,body){const u=new URL(raw);assert.equal(u.origin,'http://192.168.50.1');const ep=u.pathname.split('/').pop(),path=u.searchParams.get('path')||'';requests.push([method,ep,path]);let status=200,result;
if(ep==='volumes')result=[{id:'internal',name:'Radxa'},{id:'usb1',name:'SSD'}];
else if(ep==='storage')result={id:u.searchParams.get('volume'),total:1000,free:400};
else if(ep==='files'&&method==='GET'){const prefix=path?path+'/':'';result=[...files].filter(([k])=>k.startsWith(prefix)&&k!==path&&!k.slice(prefix.length).includes('/')).map(([k,v])=>({name:k.slice(prefix.length),dir:v===null,size:v?.length||0}));}
else if(ep==='directories'){files.set(path,null);status=201;}
else if(ep==='move'){const {from,to}=JSON.parse(body);files.set(to,files.get(from));files.delete(from);status=204;}
else if(ep==='files'&&method==='DELETE'){files.delete(path);status=204;}
else if(ep==='content'&&method==='PUT'){files.set(path,body.data);status=201;}
else if(ep==='content'&&method==='GET'&&files.has(path))result=files.get(path);
else status=404;
if(status===204)return new Response(null,{status});if(Buffer.isBuffer(result))return new Response(result,{status,headers:{'Content-Length':String(result.length)}});return new Response(result===undefined?null:JSON.stringify(result),{status,headers:{'Content-Type':'application/json'}});}
global.fetch=async (u,o={})=>route(o.method||'GET',u,o.body);
global.XMLHttpRequest=class{constructor(){this.upload={}}open(m,u){this.m=m;this.u=u}send(f){const r=route(this.m,this.u,f);this.status=r.status;this.upload.onprogress?.({loaded:f.size});this.onload()}};
global.document={body:{appendChild(){}},createElement(){return {style:{},files:[selectedFile],events:{},addEventListener(e,fn){this.events[e]=fn},click(){this.events.change()},remove(){}}}};
global.WexusStorage={begin(name,zip){this.data={name,zip,entries:[],chunks:[]}},entry(name){this.data.entries.push(name)},closeEntry(){},write(data){this.data.chunks.push(Buffer.from(data,'base64'))},finish(){saved.push(this.data)},abort(){this.data=null}};
vm.runInThisContext(fs.readFileSync(__dirname+'/assets/android-api.js','utf8'));const a=go.main.App,progress=[];runtime.EventsOn('transfer-progress',p=>progress.push(p));
(async()=>{assert((await a.TestConnection()).connected);assert.equal((await a.GetVolumes()).length,2);assert.equal((await a.GetStorage('internal')).free,400);assert.equal((await a.GetFiles('internal','')).length,2);assert.equal(await a.UploadFile('internal',''),'upload.txt');assert.equal(files.get('upload.txt').toString(),'abc');await a.CreateDirectory('internal','new');assert(files.has('new'));await a.MovePath('internal','upload.txt','renamed.txt');assert.equal(files.get('renamed.txt').toString(),'abc');assert.equal(await a.DownloadFile('internal','note.txt'),'note.txt');assert.equal(Buffer.concat(saved[0].chunks).toString(),'hello WEXUS');await a.DownloadDirectory('internal','docs');assert.deepEqual(saved[1].entries,['docs/','docs/test.bin']);assert.deepEqual(Buffer.concat(saved[1].chunks),Buffer.from([0,1,2,255]));await a.DeletePath('internal','docs',true);assert(!files.has('docs')&&!files.has('docs/test.bin'));await assert.rejects(a.DownloadFile('internal','missing'));assert.equal(WexusStorage.data,null);await assert.rejects(a.DeletePath('internal','',true));assert(progress.some(x=>x.done&&x.direction==='upload'));assert(progress.some(x=>x.done&&x.direction==='download'));console.log('PASS: real adapter with mock HTTP responses and Android storage bridge; '+requests.length+' requests; upload/download content, ZIP entries, rename, delete, error handling.');})().catch(e=>{console.error(e);process.exit(1)});
