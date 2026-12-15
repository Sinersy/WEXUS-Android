import struct as S, hashlib as H, zlib, zipfile, pathlib, datetime, os
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa,padding
ROOT=pathlib.Path(__file__).parent
p=lambda fmt,*v:S.pack('<'+fmt,*v)
u32=lambda n:p('I',n)
def leb(n):
 b=bytearray()
 while n>=128:b.append((n&127)|128);n>>=7
 b.append(n);return bytes(b)
def align(b,n=4):b.extend(b'\0'*((-len(b))%n))
from dex_mobile import dex
from android_resources import network_xml,resource_table,RES_ID,RES_PATH
def manifest():
 names=[('label',0x01010001),('name',0x01010003),('exported',0x01010010),('minSdkVersion',0x0101020c),('versionCode',0x0101021b),('versionName',0x0101021c),('targetSdkVersion',0x01010270),('usesCleartextTraffic',0x010104ec),('allowBackup',0x01010280),('networkSecurityConfig',0x01010527)]
 strings=[n for n,_ in names]+['android','http://schemas.android.com/apk/res/android','manifest','package','app.wexus.mobile','uses-sdk','application','WEXUS','activity','app.wexus.mobile.MainActivity','intent-filter','action','android.intent.action.MAIN','category','android.intent.category.LAUNCHER','1.1.0 recovery','uses-permission','android.permission.INTERNET'];idx={s:i for i,s in enumerate(strings)}; no=0xffffffff; ns=idx['http://schemas.android.com/apk/res/android']
 vals=bytearray();offs=[]
 for s in strings:
  offs.append(len(vals));v=s.encode();vals+=bytes([len(s),len(v)])+v+b'\0'
 align(vals); pool=p('HHIIIIII',1,28,28+4*len(strings)+len(vals),len(strings),0,0x100,28+4*len(strings),0)+b''.join(u32(o) for o in offs)+vals
 rm=p('HHI',0x180,8,8+4*len(names))+b''.join(u32(v) for n,v in names)
 def node(t,body):return p('HHIII',t,16,16+len(body),1,no)+body
 def attr(name,value,typ=3,android=True):
  raw=idx[value] if typ==3 else no;data=raw if typ==3 else value;return p('IIIHBBI',ns if android else no,idx[name],raw,8,0,typ,data)
 def start(name,attrs=[]):return node(0x102,p('II6H',no,idx[name],20,20,len(attrs),0,0,0)+b''.join(attrs))
 def end(name):return node(0x103,p('II',no,idx[name]))
 data=pool+rm+node(0x100,p('II',idx['android'],ns))
 data+=start('manifest',[attr('package','app.wexus.mobile',android=False),attr('versionCode',5,16),attr('versionName','1.1.0 recovery')])+start('uses-sdk',[attr('minSdkVersion',29,16),attr('targetSdkVersion',35,16)])+end('uses-sdk')+start('uses-permission',[attr('name','android.permission.INTERNET')])+end('uses-permission')+start('application',[attr('label','WEXUS'),attr('usesCleartextTraffic',0,18),attr('allowBackup',0,18),attr('networkSecurityConfig',RES_ID,1)])+start('activity',[attr('name','app.wexus.mobile.MainActivity'),attr('exported',0xffffffff,18)])+start('intent-filter')+start('action',[attr('name','android.intent.action.MAIN')])+end('action')+start('category',[attr('name','android.intent.category.LAUNCHER')])+end('category')+end('intent-filter')+end('activity')+end('application')+end('manifest')+node(0x101,p('II',idx['android'],ns))
 return p('HHI',3,8,8+len(data))+data
# APK v2 signature format, digest over 1 MiB chunks of three ZIP sections.
def lp(b):return u32(len(b))+b
def digest(sections):
 chunks=[]
 for section in sections:
  for i in range(0,len(section),1048576):
   v=section[i:i+1048576];chunks.append(H.sha256(b'\xa5'+u32(len(v))+v).digest())
 return H.sha256(b'\x5a'+u32(len(chunks))+b''.join(chunks)).digest()
def sign(raw):
 e=raw.rfind(b'PK\x05\x06');cd=S.unpack_from('<I',raw,e+16)[0];before=raw[:cd];central=raw[cd:e];end=bytearray(raw[e:]);d=digest([before,central,end]);alg=0x0103
 keypath=ROOT/'signing-key.pem';key=serialization.load_pem_private_key(keypath.read_bytes(),password=None) if keypath.exists() else rsa.generate_private_key(public_exponent=65537,key_size=2048);name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'WEXUS Android development')]);now=datetime.datetime.now(datetime.timezone.utc);certpath=ROOT/'signing-cert.der';cert=certpath.read_bytes() if certpath.exists() else x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=3650)).sign(key,hashes.SHA256()).public_bytes(serialization.Encoding.DER)
 keypath.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));certpath.write_bytes(cert)
 pub=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
 signed=lp(lp(u32(alg)+lp(d)))+lp(lp(cert))+lp(b'');sig=key.sign(signed,padding.PKCS1v15(),hashes.SHA256());key.public_key().verify(sig,signed,padding.PKCS1v15(),hashes.SHA256());signer=lp(signed)+lp(lp(u32(alg)+lp(sig)))+lp(pub);value=lp(lp(signer));pair=p('Q',4+len(value))+u32(0x7109871a)+value;size=len(pair)+24;block=p('Q',size)+pair+p('Q',size)+b'APK Sig Block 42';S.pack_into('<I',end,16,cd+len(block));return before+block+central+end
if __name__=='__main__':
 import io
 import bundle  # rebuild the inlined HTML from editable assets
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr('AndroidManifest.xml',manifest());z.writestr('classes.dex',dex());
  z.write(ROOT/'assets/bundled.html','assets/bundled.html')
  z.writestr(RES_PATH,network_xml())
  name='resources.arsc';info=zipfile.ZipInfo(name);info.compress_type=zipfile.ZIP_STORED
  # Android 11+ requires a stored, 4-byte aligned resources.arsc.
  pad=(-(buf.tell()+30+len(name.encode())))%4
  if pad:info.extra=p('HH',0xd935,pad)+b'\0'*pad
  z.writestr(info,resource_table())
 apk=sign(buf.getvalue());out=ROOT/'WEXUS-Android.apk';out.write_bytes(apk);print(out,len(apk))
