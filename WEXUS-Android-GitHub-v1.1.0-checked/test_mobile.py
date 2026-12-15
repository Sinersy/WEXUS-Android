"""Chromium UI integration test with mock API and native bridge. Not an Android runtime test."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import json,base64,urllib.parse,hashlib,time,os
ROOT=Path(__file__).parent
with sync_playwright() as p:
 # Use Playwright-managed Chromium by default; override for a locally installed browser.
 executable=os.environ.get('WEXUS_CHROMIUM_PATH')
 b=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
 ctx=b.new_context(viewport={'width':393,'height':785})
 files={'note.txt':b'hello WEXUS','docs':None,'docs/test.bin':bytes(range(256))}
 reqs=[];token='a'*43; expires='2099-01-01T00:00:00Z'; mismatch=False
 def route(r):
  u=urllib.parse.urlparse(r.request.url);q={k:v[0] for k,v in urllib.parse.parse_qs(u.query,keep_blank_values=True).items()};path=q.get('path','');m=r.request.method;ep=u.path.removeprefix('/api/v1/');reqs.append((m,ep,q))
  def response(status=200,body=b'',content_type='application/octet-stream'):
   r.fulfill(status=status,body=body,content_type=content_type)
  def j(v,status=200):response(status,json.dumps(v),content_type='application/json')
  if u.path=='/__wexus_app/index.html':r.fulfill(body=(ROOT/'assets'/'bundled.html').read_text().replace('https://192.168.50.1','http://127.0.0.1:8765'),content_type='text/html');return
  if ep=='auth/login':
   if json.loads(r.request.post_data)['password']=='correct-password':j({'token':token,'tls':'TLS 1.3','expiresAt':expires})
   else:response(401)
   return
  if r.request.headers.get('authorization')!='Bearer '+token:response(401);return
  if ep=='auth/session':j({'authenticated':True,'tls':'TLS 1.3','expiresAt':expires})
  elif ep=='auth/logout':response(204)
  elif ep=='volumes':j([{'id':'internal','name':'Radxa'},{'id':'usb1','name':'SSD'}])
  elif ep=='storage':j({'id':q['volume'],'total':1000000000,'free':500000000})
  elif ep=='hash':
   v=files.get(path)
   if v is None:response(404)
   else:j({'sha256':'0'*64 if mismatch else hashlib.sha256(v).hexdigest(),'size':len(v)})
  elif ep=='files' and m=='GET':
   prefix=path+'/' if path else '';j([{'name':k[len(prefix):],'dir':v is None,'size':len(v or b''),'modified':'2026-12-12T10:00:00Z'} for k,v in files.items() if k.startswith(prefix) and k!=path and '/' not in k[len(prefix):]])
  elif ep=='directories':files[path]=None;response(201)
  elif ep=='files' and m=='DELETE':del files[path];response(204)
  elif ep=='move':data=json.loads(r.request.post_data);old=data['from'];new=data['to'];files[new]=files.pop(old);response(204)
  elif ep=='content' and m=='GET':response(body=files[path])
  elif ep=='content' and m=='PUT':files[path]=r.request.post_data_buffer;response(201)
  else:response(404)
 ctx.route('http://127.0.0.1:8765/**',route)
 # This mock bridge uses independently computed known-fixture digests; Node tests exercise arbitrary bytes.
 known={base64.b64encode(x).decode():base64.b64encode(hashlib.sha256(x).digest()).decode() for x in [b'hello WEXUS',b'uploaded',bytes(range(256))]}
 ctx.add_init_script('''window.saved=[]; const known='''+json.dumps(known)+''';function digest(chunks){const bytes=chunks.map(x=>atob(x)).join('');const h=known[btoa(bytes)];if(!h)throw Error('Unknown fixture');return h}window.WexusStorage={hashStart(){this.h=[]},hashChunk(x){this.h.push(x)},hashEnd(){return digest(this.h)},begin(name,zip){this.data={name,zip,entries:[],chunks:[]}},entry(name){this.data.entries.push(name)},closeEntry(){},write(data){this.data.chunks.push(data)},pendingHash(){return digest(this.data.chunks)},finish(){window.saved.push(this.data);this.data=null},abort(){this.data=null}};''')
 page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda msg:print('CONSOLE',msg.text) if msg.type=='error' else None)
 page.goto('http://127.0.0.1:8765/__wexus_app/index.html');expect(page.get_by_text('НЕ В СЕТИ',exact=True).first).to_be_visible(timeout=10000)
 page.locator('.nav').get_by_role('button',name='Устройство').click();page.get_by_role('button',name='Авторизация и защита').click();expect(page.get_by_text('Авторизация и защита',exact=True)).to_be_visible();page.get_by_placeholder('Пароль устройства').fill('bad');page.get_by_role('button',name='Войти',exact=True).click();expect(page.get_by_text('Error: HTTP 401',exact=True)).to_be_visible()
 page.get_by_placeholder('Пароль устройства').fill('correct-password');page.get_by_role('button',name='Войти',exact=True).click();expect(page.get_by_text('Защищённая сессия',exact=True)).to_be_visible(timeout=10000);expect(page.get_by_text('Сертификат принят платформой · TLS 1.3',exact=True)).to_be_visible()
 page.locator('.nav').get_by_role('button',name='Файлы',exact=True).click();expect(page.get_by_text('note.txt',exact=True)).to_be_visible()
 page.get_by_text('note.txt',exact=True).click();page.get_by_role('button',name='Скачать на смартфон').click();page.wait_for_function('saved.length===1');assert base64.b64decode(page.evaluate('saved[0].chunks[0]'))==b'hello WEXUS'
 page.locator('.nav').get_by_role('button',name='Передачи',exact=True).click();page.get_by_role('button',name='SHA-256: совпадает').click();expect(page.get_by_text('Целостность подтверждена',exact=True)).to_be_visible();expect(page.get_by_text(hashlib.sha256(b'hello WEXUS').hexdigest(),exact=True).first).to_be_visible()
 page.locator('.nav').get_by_role('button',name='Файлы',exact=True).click()
 with page.expect_file_chooser() as fc:page.get_by_role('button',name='Загрузить файлы').click()
 fc.value.set_files({'name':'test-upload.txt','mimeType':'text/plain','buffer':b'uploaded'});expect(page.get_by_text('test-upload.txt',exact=True)).to_be_visible(timeout=10000);assert files['test-upload.txt']==b'uploaded'
 page.evaluate("go.main.App.CreateDirectory('internal','folder')");assert 'folder' in files
 page.evaluate("go.main.App.MovePath('internal','test-upload.txt','renamed.txt')");assert files['renamed.txt']==b'uploaded'
 page.evaluate("go.main.App.DownloadDirectory('internal','docs')");assert page.evaluate('saved[1].entries')==['docs/','docs/test.bin'];assert base64.b64decode(page.evaluate('saved[1].chunks[0]'))==bytes(range(256))
 page.evaluate("go.main.App.DeletePath('internal','docs',true)");assert 'docs' not in files and 'docs/test.bin' not in files
 for width,height in [(320,640),(360,720),(393,785),(430,900)]:
  page.set_viewport_size({'width':width,'height':height})
  for tab in ['Главная','Файлы','Передачи','Устройство']:
   page.locator('.nav').get_by_role('button',name=tab).click();page.wait_for_timeout(80)
   boxes=page.evaluate('''()=>{let a=document.querySelector('.content').getBoundingClientRect(),b=document.querySelector('.sidebar').getBoundingClientRect();return [a.bottom,b.top,b.bottom,innerHeight,document.documentElement.scrollWidth,innerWidth]}''');assert boxes[0]<=boxes[1]+1 and boxes[2]<=boxes[3]+1 and boxes[4]<=boxes[5]+1,(width,tab,boxes)
 assert not errors,errors
 print('PASS: protected login UI, negative password, file list, download, SHA details, upload, CRUD, navigation at 4 viewport sizes;',len(reqs),'requests')
 b.close()
