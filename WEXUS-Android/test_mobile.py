from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import json,base64,urllib.parse
ROOT=Path(__file__).parent
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--allow-file-access-from-files','--disable-web-security'])
 ctx=b.new_context(viewport={'width':393,'height':785})
 files={'note.txt':b'hello WEXUS','docs':None,'docs/test.bin':bytes(range(256))}
 reqs=[]
 def route(r):
  u=urllib.parse.urlparse(r.request.url);q={k:v[0] for k,v in urllib.parse.parse_qs(u.query,keep_blank_values=True).items()};path=q.get('path','');m=r.request.method;ep=u.path.rsplit('/',1)[-1];reqs.append((m,ep,q));headers={'Access-Control-Allow-Origin':'*'}
  def response(status=200,body=b'',content_type='application/octet-stream'):
   r.fulfill(status=status,body=body,headers=headers,content_type=content_type)
  def j(v):response(body=json.dumps(v),content_type='application/json')
  if ep=='volumes':j([{'id':'internal','name':'Radxa'},{'id':'usb1','name':'SSD'}])
  elif ep=='storage':j({'id':q['volume'],'total':1000000000,'free':500000000})
  elif ep=='files' and m=='GET':
   prefix=path+'/' if path else '';j([{'name':k[len(prefix):],'dir':v is None,'size':len(v or b''),'modified':'2026-12-12T10:00:00Z'} for k,v in files.items() if k.startswith(prefix) and k!=path and '/' not in k[len(prefix):]])
  elif ep=='directories':files[path]=None;response(201)
  elif ep=='files' and m=='DELETE':del files[path];response(204)
  elif ep=='move':data=json.loads(r.request.post_data);old=data['from'];new=data['to'];files[new]=files.pop(old);response(204)
  elif ep=='content' and m=='GET':response(body=files[path])
  elif ep=='content' and m=='PUT':files[path]=r.request.post_data_buffer;response(201)
  else:response(404)
 ctx.route('http://192.168.50.1/**',route)
 ctx.route('http://127.0.0.1:8765/**',lambda r:r.fulfill(path=ROOT/'assets'/r.request.url.rsplit('/',1)[-1]))
 ctx.add_init_script('''window.saved=[]; window.WexusStorage={begin(name,zip){this.data={name,zip,entries:[],chunks:[]}},entry(name){this.data.entries.push(name)},closeEntry(){},write(data){this.data.chunks.push(data)},finish(){window.saved.push(this.data)},abort(){this.data=null}};''')
 page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda msg:print('CONSOLE',msg.text) if msg.type=='error' else None)
 page.goto('http://127.0.0.1:8765/index.html');expect(page.get_by_text('ПОДКЛЮЧЕНО',exact=True).first).to_be_visible(timeout=10000)
 page.get_by_role('button',name='Файлы',exact=True).first.click();expect(page.get_by_text('note.txt',exact=True)).to_be_visible()
 # actual frontend download via modal
 page.get_by_text('note.txt',exact=True).click();page.get_by_role('button',name='Скачать на смартфон').click();page.wait_for_function('saved.length===1');assert base64.b64decode(page.evaluate('saved[0].chunks[0]'))==b'hello WEXUS'
 # native picker replaced with test chooser; actual XHR upload
 with page.expect_file_chooser() as fc:page.get_by_role('button',name='Загрузить файлы').click()
 fc.value.set_files({'name':'test-upload.txt','mimeType':'text/plain','buffer':b'uploaded'});expect(page.get_by_text('test-upload.txt',exact=True)).to_be_visible(timeout=10000);assert files['test-upload.txt']==b'uploaded'
 # create and rename with adapter to exercise same REST routes
 page.evaluate("go.main.App.CreateDirectory('internal','folder')");assert 'folder' in files
 page.evaluate("go.main.App.MovePath('internal','test-upload.txt','renamed.txt')");assert files['renamed.txt']==b'uploaded'
 page.evaluate("go.main.App.DownloadDirectory('internal','docs')");assert page.evaluate('saved[1].entries')==['docs/','docs/test.bin'];assert base64.b64decode(page.evaluate('saved[1].chunks[0]'))==bytes(range(256))
 page.evaluate("go.main.App.DeletePath('internal','docs',true)");assert 'docs' not in files and 'docs/test.bin' not in files
 # all tabs and phone viewport
 for width,height in [(320,640),(360,720),(393,785),(430,900)]:
  page.set_viewport_size({'width':width,'height':height})
  for tab in ['Главная','Файлы','Передачи','Устройство']:
   page.locator('.nav').get_by_role('button',name=tab).click();page.wait_for_timeout(80)
   boxes=page.evaluate('''()=>{let a=document.querySelector('.content').getBoundingClientRect(),b=document.querySelector('.sidebar').getBoundingClientRect();return [a.bottom,b.top,b.bottom,innerHeight,document.documentElement.scrollWidth,innerWidth]}''');assert boxes[0]<=boxes[1]+1 and boxes[2]<=boxes[3]+1 and boxes[4]<=boxes[5]+1,(width,tab,boxes)
 assert not errors,errors
 print('PASS: connect, list, storage, upload bytes, download bytes, directory ZIP entries, create, rename, recursive delete, four tabs x four sizes;',len(reqs),'requests')
 b.close()
