"""Browser test of the actual bundled Vue UI with simulated server and Android bridge.
Run from repo root: python3 tests/test_login_ui.py (Playwright + Chromium).
This does not test Android or TLS transport.
"""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
mock = r'''window.testRequests=[]; window.expireNow=false; window.rejectSession=false;
const token='a'.repeat(43), h='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad';
window.WexusHash={pick(){return ''},status(){return JSON.stringify({state:'ready',name:'abc.txt',size:3,sha256:h,duration:1})},copy(){}};
window.fetch=async (u,o={})=>{const ep=new URL(u).pathname;testRequests.push(ep);let r,status=200;
const expiration=()=>new Date(Date.now()+(window.expireNow?3000:3600000)).toISOString();
if(ep.endsWith('/auth/login')){if(JSON.parse(o.body).password!=='qwerty123'){status=401;r={}}else r={token,tls:'TLS 1.3',expiresAt:expiration()}}
else if(o.headers?.Authorization!=='Bearer '+token||window.rejectSession){status=401;r={}}
else if(ep.endsWith('/auth/session'))r={authenticated:true,tls:'TLS 1.3',expiresAt:expiration()};
else if(ep.endsWith('/volumes'))r=[{id:'USB1',name:'USB1'}];
else if(ep.endsWith('/storage'))r={total:1000,free:500};
else if(ep.endsWith('/files'))r=[{name:'abc.txt',dir:false,size:3,modified:'2026-12-17T00:00:00Z'}];
else if(ep.endsWith('/hash'))r={sha256:h,size:3};
else if(ep.endsWith('/auth/logout'))return new Response(null,{status:204});
else {status=404;r={}};
return new Response(JSON.stringify(r),{status,headers:{'Content-Type':'application/json'}})};'''
with sync_playwright() as pw:
    opts={'headless':True,'args':['--no-sandbox']}
    if os.environ.get('CHROMIUM_PATH'): opts['executable_path']=os.environ['CHROMIUM_PATH']
    browser=pw.chromium.launch(**opts)
    page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.evaluate("()=>{"+mock+"}");page.set_content((root/'assets/bundled.html').read_text(encoding='utf-8'))
    page.locator('#login-title').wait_for();assert page.locator('.sidebar').count()==0
    assert page.evaluate('testRequests.length')==0
    page.locator('#device-password').fill('wrong');page.get_by_role('button',name='Войти',exact=True).click()
    page.get_by_role('alert').get_by_text('Неверный пароль устройства.').wait_for();assert page.locator('.sidebar').count()==0
    page.locator('#device-password').fill('qwerty123');page.get_by_role('button',name='Войти',exact=True).click();page.locator('.sidebar').wait_for();assert page.locator('#login-title').count()==0
    page.locator('.nav').get_by_text('Файлы',exact=True).click();page.get_by_text('abc.txt',exact=True).wait_for()
    page.get_by_role('button',name='Проверить SHA-256',exact=True).first.click();page.get_by_role('button',name='Выбрать файл на смартфоне').click();page.get_by_text('abc.txt',exact=True).wait_for()
    assert page.get_by_text('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',exact=True).is_visible()
    page.locator('.nav').get_by_text('Устройство',exact=True).click();page.get_by_role('button',name='Авторизация и защита').click();page.get_by_role('button',name='Выйти',exact=True).click();page.locator('#login-title').wait_for();assert page.locator('.sidebar').count()==0
    page.evaluate('window.expireNow=true');page.locator('#device-password').fill('qwerty123');page.get_by_role('button',name='Войти',exact=True).click();page.locator('.sidebar').wait_for();page.locator('#login-title').wait_for(timeout=7000);assert page.locator('.sidebar').count()==0
    assert not errors,errors
    browser.close()
print('PASS: actual Vue UI initial gate, wrong/correct password, manual SHA-256, logout, expiry (mock API).')
