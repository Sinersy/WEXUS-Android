# Minimal DEX emitter for the Android platform glue; no external SDK required.
import struct as S, hashlib as H, zlib
from collections import defaultdict
p=lambda f,*v:S.pack('<'+f,*v)
def leb(n):
 b=bytearray()
 while n>=128:b.append((n&127)|128);n>>=7
 b.append(n);return bytes(b)
def align(b):b.extend(b'\0'*((-len(b))%4))
A='Landroid/app/Activity;'; M='Lapp/wexus/mobile/MainActivity;'; CH='Lapp/wexus/mobile/Picker;'; ST='Lapp/wexus/mobile/Storage;'; B='Landroid/os/Bundle;'; W='Landroid/webkit/WebView;'; T='Landroid/webkit/WebSettings;'; C='Landroid/content/Context;'; V='Landroid/view/View;'; J='Ljava/lang/String;'; O='Landroid/view/Window;'; F='Landroid/widget/FrameLayout;'; G='Landroid/view/ViewGroup;'; WI='Landroid/view/WindowInsets;'; L='Landroid/view/View$OnApplyWindowInsetsListener;'; WC='Landroid/webkit/WebChromeClient;'; FP='Landroid/webkit/WebChromeClient$FileChooserParams;'; CB='Landroid/webkit/ValueCallback;'; IT='Landroid/content/Intent;'; U='Landroid/net/Uri;'; UA='[Landroid/net/Uri;'; OBJ='Ljava/lang/Object;'; CR='Landroid/content/ContentResolver;'; CV='Landroid/content/ContentValues;'; INT='Ljava/lang/Integer;'; OUT='Ljava/io/OutputStream;'; ZIP='Ljava/util/zip/ZipOutputStream;'; ZE='Ljava/util/zip/ZipEntry;'; BA='[B'; ANN='Landroid/webkit/JavascriptInterface;'; BASE64='Landroid/util/Base64;'; EX='Ljava/lang/IllegalStateException;'
NAV='Lapp/wexus/mobile/Navigation;'; WVC='Landroid/webkit/WebViewClient;'; WR='Landroid/webkit/WebResourceRequest;'; AM='Landroid/content/res/AssetManager;'; IN='Ljava/io/InputStream;'; SC='Ljava/util/Scanner;'; RESP='Landroid/webkit/WebResourceResponse;'; TX='Landroid/widget/TextView;'; TH='Ljava/lang/Throwable;'; LOG='Landroid/util/Log;'
classes={M:(A,[L]),CH:(WC,[]),ST:(OBJ,[]),NAV:(WVC,[])}
fields=[(M,'callback',CB),(CH,'activity',M),(ST,'resolver',CR),(ST,'uri',U),(ST,'out',OUT),(ST,'digest','Ljava/security/MessageDigest;'),(NAV,'assets',AM)]
methods=set(); strings=set(); defs=[]
def key(c,n,r,a=()): k=(c,n,r,tuple(a));methods.add(k);return k
# symbolic code; register allocations explicit, no wide values.
class Code:
 def __init__(self):self.ops=[];self.handler=None
 def add(self,*a):self.ops.append(a);return self
 def call(self,c,n,r,a,regs,op=0x6e):return self.add('call',op,key(c,n,r,a),regs)
 def direct(self,c,n,r,a,regs):return self.call(c,n,r,a,regs,0x70)
 def sup(self,c,n,r,a,regs):return self.call(c,n,r,a,regs,0x6f)
 def static(self,c,n,r,a,regs):return self.call(c,n,r,a,regs,0x71)
 def interface(self,c,n,r,a,regs):return self.call(c,n,r,a,regs,0x72)
 def range_call(self,c,n,r,a,start,count):return self.add('range',key(c,n,r,a),start,count)
 def result(self,r,obj=True):return self.add('word', (0x0c if obj else 0x0a)|(r<<8))
 def num(self,r,n):return self.add('num',r,n)
 def string(self,r,s):strings.add(s);return self.add('string',r,s)
 def new(self,r,t):return self.add('new',r,t)
 def cast(self,r,t):return self.add('cast',r,t)
 def field(self,op,r,o,c,n,t):return self.add('field',op,r,o,(c,n,t))
 def get(self,r,o,c,n,t):return self.field(0x54,r,o,c,n,t)
 def put(self,r,o,c,n,t):return self.field(0x5b,r,o,c,n,t)
 def ifz(self,r,label):return self.add('ifz',r,label)
 def iflez(self,r,label):return self.add('iflez',r,label)
 def jump(self,label):return self.add('jump',label)
 def new_array(self,r,size,t):return self.add('new_array',r,size,t)
 def label(self,n):return self.add('label',n)
 def ret(self,r=None,obj=False):return self.add('word',0x0e if r is None else (0x11 if obj else 0x0f)|(r<<8))
 def throw(self,r):return self.add('word',0x27|(r<<8))
 def assemble(self,mi,ti,si,fi):
  w=[];labels={};fix=[]
  for op,*v in self.ops:
   if op=='word':w+=v
   elif op=='call':
    opcode,k,regs=v; rr=regs+[0]*(5-len(regs));assert len(regs)<=5 and max(rr)<16;w += [opcode|(len(regs)<<12)|(rr[4]<<8),mi[k],rr[0]|rr[1]<<4|rr[2]<<8|rr[3]<<12]
   elif op=='range':
    k,start,count=v;w += [0x74|(count<<8),mi[k],start]
   elif op=='num':
    r,n=v;w += [0x14|(r<<8),n&65535,(n>>16)&65535]
   elif op=='string':r,s=v;w += [0x1a|(r<<8),si[s]]
   elif op in ('new','cast'):r,t=v;w += [(0x22 if op=='new' else 0x1f)|(r<<8),ti[t]]
   elif op=='field':opcode,r,o,k=v;w += [opcode|(r<<8)|(o<<12),fi[k]]
   elif op in ('ifz','iflez'):r,l=v;fix.append((len(w),l));w += [(0x38 if op=='ifz' else 0x3d)|(r<<8),0]
   elif op=='jump':fix.append((len(w),v[0]));w += [0x29,0]
   elif op=='new_array':r,n,t=v;w += [0x23|(r<<8)|(n<<12),ti[t]]
   elif op=='label':labels[v[0]]=len(w)
   else:raise ValueError(op)
  for off,l in fix:w[off+1]=(labels[l]-off)&65535
  self.labels=labels;return w

def define(c,n,r,a,regs,ins,code,flags=1,annotation=False):defs.append((key(c,n,r,a),regs,ins,code,flags,annotation))
# MainActivity constructor and layout
c=Code().direct(A,'<init>','V',[],[0]).ret();define(M,'<init>','V',[],1,1,c,0x10001)
c=Code().sup(A,'onCreate','V',[B],[8,9]).label('try').num(2,1).call(A,'requestWindowFeature','Z',['I'],[8,2]).call(A,'getWindow',O,(),[8]).result(1).num(2,0xff0b1014).call(O,'setStatusBarColor','V',['I'],[1,2]).call(O,'setNavigationBarColor','V',['I'],[1,2]).num(2,16).call(O,'setSoftInputMode','V',['I'],[1,2]).new(3,F).direct(F,'<init>','V',[C],[3,8]).num(2,0xff0b1014).call(V,'setBackgroundColor','V',['I'],[3,2]).call(V,'setOnApplyWindowInsetsListener','V',[L],[3,8]).new(0,W).direct(W,'<init>','V',[C],[0,8]).call(W,'getSettings',T,[],[0]).result(1).num(2,1)
for n in ('setJavaScriptEnabled','setDomStorageEnabled','setAllowContentAccess'):c.call(T,n,'V',['Z'],[1,2])
c.num(2,0).call(T,'setAllowFileAccess','V',['Z'],[1,2]).call(T,'setAllowUniversalAccessFromFileURLs','V',['Z'],[1,2]).call(T,'setAllowFileAccessFromFileURLs','V',['Z'],[1,2]).call(C,'getAssets',AM,[],[8]).result(2).new(1,NAV).direct(NAV,'<init>','V',[AM],[1,2]).call(W,'setWebViewClient','V',[WVC],[0,1]).new(1,CH).direct(CH,'<init>','V',[M],[1,8]).call(W,'setWebChromeClient','V',[WC],[0,1]).new(1,ST).direct(ST,'<init>','V',[C],[1,8]).string(2,'WexusStorage').call(W,'addJavascriptInterface','V',[OBJ,J],[0,1,2]).num(2,0xff0b1014).call(V,'setBackgroundColor','V',['I'],[0,2]).call(G,'addView','V',[V],[3,0]).call(A,'setContentView','V',[V],[8,3]).call(V,'requestApplyInsets','V',[],[3])
# Load local HTML through a narrowly scoped same-origin interception.
c.string(2,'https://192.168.50.1/__wexus_app/index.html').call(W,'loadUrl','V',[J],[0,2]).label('endtry').ret()
# Catch startup errors (not verifier failures); log and display the stack trace.
c.label('handler').add('word',0x000d).static(LOG,'getStackTraceString',J,[TH],[0]).result(1).new(3,TX).direct(TX,'<init>','V',[C],[3,8]).num(2,0xff0b1014).call(V,'setBackgroundColor','V',['I'],[3,2]).num(2,0xffedf5f5).call(TX,'setTextColor','V',['I'],[3,2]).call(TX,'setText','V',['Ljava/lang/CharSequence;'],[3,1]).num(2,32).call(V,'setPadding','V',['I']*4,[3,2,2,2,2]).call(A,'setContentView','V',[V],[8,3]).ret()
c.handler=('try','endtry','handler');define(M,'onCreate','V',[B],10,2,c,4)
c=Code().direct(WVC,'<init>','V',[],[0]).put(1,0,NAV,'assets',AM).ret();define(NAV,'<init>','V',[AM],2,2,c,0x10001)
# Override the legacy overload; Android's request overload delegates to it.
c=Code().string(0,'https://192.168.50.1/__wexus_app/index.html').call(J,'equals','Z',[OBJ],[0,7]).result(0,False).ifz(0,'other').get(0,5,NAV,'assets',AM).string(1,'bundled.html').call(AM,'open',IN,[J],[0,1]).result(3).new(0,RESP).string(1,'text/html').string(2,'UTF-8').direct(RESP,'<init>','V',[J,J,IN],[0,1,2,3]).ret(0,True).label('other').num(0,0).ret(0,True);define(NAV,'shouldInterceptRequest',RESP,[W,J],8,3,c)
for typ in (J,WR):
 c=Code().num(0,1).ret(0);define(NAV,'shouldOverrideUrlLoading','Z',[W,typ],4,3,c)

c=Code()
for n,r in [('Left',0),('Top',1),('Right',2),('Bottom',3)]:c.call(WI,'getSystemWindowInset'+n,'I',[],[6]).result(r,False)
c.call(V,'setPadding','V',['I']*4,[5,0,1,2,3]).call(WI,'consumeSystemWindowInsets',WI,[],[6]).result(0).ret(0,True);define(M,'onApplyWindowInsets',WI,[V,WI],7,3,c)
# onActivityResult, callback is reset before delivery.
c=Code().sup(A,'onActivityResult','V',['I','I',IT],[3,4,5,6]).get(0,3,M,'callback',CB).ifz(0,'end').num(1,0).put(1,3,M,'callback',CB).static(FP,'parseResult',UA,['I',IT],[5,6]).result(1).interface(CB,'onReceiveValue','V',[OBJ],[0,1]).label('end').ret();define(M,'onActivityResult','V',['I','I',IT],7,4,c,4)
# File picker
c=Code().direct(WC,'<init>','V',[],[0]).put(1,0,CH,'activity',M).ret();define(CH,'<init>','V',[M],2,2,c,0x10001)
c=Code().get(0,3,CH,'activity',M).get(1,0,M,'callback',CB).ifz(1,'new').num(2,0).interface(CB,'onReceiveValue','V',[OBJ],[1,2]).label('new').put(5,0,M,'callback',CB).call(FP,'createIntent',IT,[],[6]).result(1).num(2,900).call(A,'startActivityForResult','V',[IT,'I'],[0,1,2]).num(0,1).ret(0);define(CH,'onShowFileChooser','Z',[W,CB,FP],7,4,c)
# Storage bridge. MediaStore downloads, pending until success; no broad storage permission.
c=Code().direct(OBJ,'<init>','V',[],[1]).call(C,'getContentResolver',CR,[],[2]).result(0).put(0,1,ST,'resolver',CR).ret();define(ST,'<init>','V',[C],3,2,c,0x10001)
def putstr(c,cv,k,v,kr=2,vr=3):return c.string(kr,k).string(vr,v).call(CV,'put','V',[J,J],[cv,kr,vr])
def putint(c,cv,k,n,kr=2,vr=3):return c.string(kr,k).num(vr,n).static(INT,'valueOf',INT,['I'],[vr]).result(vr).call(CV,'put','V',[J,INT],[cv,kr,vr])
# p0=5,p1=6,p2=7. v0 resolver,v1 cv,v2 key/uri,v3 tmp,v4 output
c=Code().get(0,5,ST,'resolver',CR).new(1,CV).direct(CV,'<init>','V',[],[1]).string(2,'_display_name').call(CV,'put','V',[J,J],[1,2,6]);putstr(c,1,'mime_type','application/octet-stream');putstr(c,1,'relative_path','Download/WEXUS');putint(c,1,'is_pending',1);c.string(2,'content://media/external/downloads').static(U,'parse',U,[J],[2]).result(2).call(CR,'insert',U,[U,CV],[0,2,1]).result(2).ifz(2,'fail').put(2,5,ST,'uri',U).call(CR,'openOutputStream',OUT,[U],[0,2]).result(4).ifz(4,'fail').put(4,5,ST,'out',OUT).ifz(7,'end').new(3,ZIP).direct(ZIP,'<init>','V',[OUT],[3,4]).put(3,5,ST,'out',OUT).label('end').ret().label('fail').new(0,EX).string(1,'Cannot create download').direct(EX,'<init>','V',[J],[0,1]).throw(0);define(ST,'begin','V',[J,'Z'],8,3,c,annotation=True)
c=Code().get(0,2,ST,'out',OUT).num(1,2).static(BASE64,'decode',BA,[J,'I'],[3,1]).result(1).call(OUT,'write','V',[BA],[0,1]).ret();define(ST,'write','V',[J],4,2,c,annotation=True)
c=Code().get(0,2,ST,'out',OUT).cast(0,ZIP).new(1,ZE).direct(ZE,'<init>','V',[J],[1,3]).call(ZIP,'putNextEntry','V',[ZE],[0,1]).ret();define(ST,'entry','V',[J],4,2,c,annotation=True)
c=Code().get(0,1,ST,'out',OUT).cast(0,ZIP).call(ZIP,'closeEntry','V',[],[0]).ret();define(ST,'closeEntry','V',[],2,1,c,annotation=True)
# close then mark as complete; check update count
c=Code().get(0,5,ST,'out',OUT).ifz(0,'closed').call(OUT,'close','V',[],[0]).num(0,0).put(0,5,ST,'out',OUT).label('closed').new(1,CV).direct(CV,'<init>','V',[],[1]);putint(c,1,'is_pending',0);c.get(2,5,ST,'resolver',CR).get(3,5,ST,'uri',U).num(4,0).call(CR,'update','I',[U,CV,J,'[Ljava/lang/String;'],[2,3,1,4,4]).result(2,False).ifz(2,'fail').put(4,5,ST,'uri',U).ret().label('fail').new(0,EX).string(1,'Cannot publish download').direct(EX,'<init>','V',[J],[0,1]).throw(0);define(ST,'finish','V',[],6,1,c,annotation=True)
c=Code().get(0,4,ST,'out',OUT).ifz(0,'delete').num(1,0).put(1,4,ST,'out',OUT).call(OUT,'close','V',[],[0]).label('delete').get(0,4,ST,'uri',U).ifz(0,'end').get(1,4,ST,'resolver',CR).num(2,0).call(CR,'delete','I',[U,J,'[Ljava/lang/String;'],[1,0,2,2]).put(2,4,ST,'uri',U).label('end').ret();define(ST,'abort','V',[],5,1,c,annotation=True)


# Independent SHA-256: original selected file is read through the JS File API in chunks;
# Android hashes those chunks using java.security.MessageDigest. For downloads,
# pendingHash closes the output and reopens the actual MediaStore object for reading.
MD='Ljava/security/MessageDigest;'
c=Code().string(0,'SHA-256').static(MD,'getInstance',MD,[J],[0]).result(0).put(0,1,ST,'digest',MD).ret();define(ST,'hashStart','V',[],2,1,c,annotation=True)
c=Code().get(0,2,ST,'digest',MD).num(1,2).static(BASE64,'decode',BA,[J,'I'],[3,1]).result(1).call(MD,'update','V',[BA],[0,1]).ret();define(ST,'hashChunk','V',[J],4,2,c,annotation=True)
c=Code().get(0,3,ST,'digest',MD).call(MD,'digest',BA,[],[0]).result(0).num(1,0).put(1,3,ST,'digest',MD).num(1,2).static(BASE64,'encodeToString',J,[BA,'I'],[0,1]).result(0).ret(0,True);define(ST,'hashEnd',J,[],4,1,c,annotation=True)
# p0=v7; v0 digest, v1 stream, v2 resolver/uri, v3 byte[], v4 read count, v5 zero, v6 exception.
c=Code().get(0,7,ST,'out',OUT).ifz(0,'closed').call(OUT,'close','V',[],[0]).num(0,0).put(0,7,ST,'out',OUT).label('closed')
c.get(0,7,ST,'resolver',CR).get(2,7,ST,'uri',U).call(CR,'openInputStream',IN,[U],[0,2]).result(1).ifz(1,'fail')
c.label('try').string(0,'SHA-256').static(MD,'getInstance',MD,[J],[0]).result(0).num(4,65536).new_array(3,4,BA).num(5,0).label('loop').call(IN,'read','I',[BA],[1,3]).result(4,False).iflez(4,'eof').call(MD,'update','V',[BA,'I','I'],[0,3,5,4]).jump('loop').label('eof').label('endtry').call(IN,'close','V',[],[1]).call(MD,'digest',BA,[],[0]).result(0).num(5,2).static(BASE64,'encodeToString',J,[BA,'I'],[0,5]).result(0).ret(0,True)
c.label('handler').add('word',0x060d).call(IN,'close','V',[],[1]).throw(6).label('fail').new(0,EX).string(1,'Cannot read saved file').direct(EX,'<init>','V',[J],[0,1]).throw(0)
c.handler=('try','endtry','handler');define(ST,'pendingHash',J,[],8,1,c,annotation=True)

def dex():
 def short(t):return 'L' if t[0] in 'L[' else t
 def shorty(r,a):return short(r)+''.join(map(short,a))
 types=set([ANN]+list(classes)+[t for c,n,r,a in methods for t in (c,r,*a)]+[t for c,n,f in fields for t in (c,f)]+[x for superclass,interfaces in classes.values() for x in [superclass,*interfaces]])
 protos=set((r,a) for c,n,r,a in methods);ss=sorted(types|strings|{n for c,n,r,a in methods}|{n for c,n,t in fields}|{shorty(r,a) for r,a in protos});si={s:i for i,s in enumerate(ss)};types=sorted(types,key=si.get);ti={s:i for i,s in enumerate(types)}
 protos=sorted(protos,key=lambda q:(ti[q[0]],tuple(ti[t] for t in q[1])));pi={q:i for i,q in enumerate(protos)};ms=sorted(methods,key=lambda q:(ti[q[0]],si[q[1]],pi[(q[2],q[3])])) ;mi={q:i for i,q in enumerate(ms)};fs=sorted(fields,key=lambda q:(ti[q[0]],si[q[1]],ti[q[2]]));fi={q:i for i,q in enumerate(fs)};cs=sorted(classes,key=ti.get)
 offstr=112;offtype=offstr+4*len(ss);offproto=offtype+4*len(types);offfield=offproto+12*len(protos);offmeth=offfield+8*len(fs);offclass=offmeth+8*len(ms);dataoff=offclass+32*len(cs);b=bytearray(dataoff);sections=[]
 def sec(t,n,o):
  if n:sections.append((t,n,o))
 for t,n,o in [(0,1,0),(1,len(ss),offstr),(2,len(types),offtype),(3,len(protos),offproto),(4,len(fs),offfield),(5,len(ms),offmeth),(6,len(cs),offclass)]:sec(t,n,o)
 align(b);start=len(b);lists={}
 for a in [a for r,a in protos]+[tuple(x[1]) for x in classes.values()]:
  if a and a not in lists:align(b);lists[a]=len(b);b+=p('I',len(a))+b''.join(p('H',ti[t]) for t in a);align(b)
 sec(0x1001,len(lists),start);start=len(b)
 for i,s in enumerate(ss):S.pack_into('<I',b,offstr+4*i,len(b));b+=leb(len(s))+s.encode()+b'\0'
 sec(0x2002,len(ss),start)
 for i,t in enumerate(types):S.pack_into('<I',b,offtype+4*i,si[t])
 for i,(r,a) in enumerate(protos):S.pack_into('<III',b,offproto+12*i,si[shorty(r,a)],ti[r],lists.get(a,0))
 for i,(c,n,t) in enumerate(fs):S.pack_into('<HHI',b,offfield+8*i,ti[c],ti[t],si[n])
 for i,(c,n,r,a) in enumerate(ms):S.pack_into('<HHI',b,offmeth+8*i,ti[c],pi[(r,a)],si[n])
 align(b);start=len(b);cos={}
 for k,regs,ins,code,flags,annot in defs:
  align(b);cos[k]=len(b);words=code.assemble(mi,ti,si,fi)
  outs=max([len(op[3]) if op[0]=='call' else op[3] for op in code.ops if op[0] in ('call','range')],default=0)
  assert 0<=ins<=regs and 0<=outs<=regs, (k,regs,ins,outs)
  for op in code.ops:
   if op[0]=='call':
    _,opcode,method,args=op
    assert all(0<=reg<regs for reg in args), (k,op)
    assert len(args)==len(method[3])+(opcode!=0x71), (k,op)
   elif op[0]=='range':
    _,method,startreg,count=op
    assert startreg+count<=regs and count==1+len(method[3]), (k,op)
  b+=p('HHHHII',regs,ins,outs,int(bool(code.handler)),0,len(words))+p('H'*len(words),*words)
  if code.handler:
   if len(words)%2:b+=p('H',0)
   starttry,endtry,handler=(code.labels[x] for x in code.handler)
   b+=p('IHH',starttry,endtry-starttry,1)+bytes([1,0])+leb(handler)
 sec(0x2001,len(defs),start)
 # runtime-visible method annotation shared by all bridge methods
 annotation_off=len(b);b+=bytes([1])+leb(ti[ANN])+leb(0);sec(0x2004,1,annotation_off)
 align(b);aset=len(b);b+=p('II',1,annotation_off);sec(0x1003,1,aset)
 align(b);adir=len(b);anns=sorted(mi[k] for k,_,_,_,_,ann in defs if ann);b+=p('IIII',0,0,len(anns),0)+b''.join(p('II',m,aset) for m in anns);sec(0x2006,1,adir)
 start=len(b)
 for i,c in enumerate(cs):
  f=[fi[k] for k in fs if k[0]==c];d=sorted((mi[k],flags,cos[k]) for k,_,_,_,flags,_ in defs if k[0]==c and k[1]=='<init>');v=sorted((mi[k],flags,cos[k]) for k,_,_,_,flags,_ in defs if k[0]==c and k[1]!='<init>');cd=len(b);b+=leb(0)+leb(len(f))+leb(len(d))+leb(len(v));prev=0
  for idx in f:b+=leb(idx-prev)+leb(1);prev=idx
  for group in (d,v):
   prev=0
   for idx,flags,co in group:b+=leb(idx-prev)+leb(flags)+leb(co);prev=idx
  superclass,inter=classes[c];S.pack_into('<8I',b,offclass+32*i,ti[c],1,ti[superclass],lists.get(tuple(inter),0),0xffffffff,adir if c==ST else 0,cd,0)
 sec(0x2000,len(cs),start);align(b);mapoff=len(b);sec(0x1000,1,mapoff);sections.sort(key=lambda x:x[2]);b+=p('I',len(sections))+b''.join(p('HHII',t,0,n,o) for t,n,o in sections)
 b[:8]=b'dex\n035\0';S.pack_into('<20I',b,32,len(b),112,0x12345678,0,0,mapoff,len(ss),offstr,len(types),offtype,len(protos),offproto,len(fs),offfield,len(ms),offmeth,len(cs),offclass,len(b)-dataoff,dataoff);b[12:32]=H.sha1(b[32:]).digest();S.pack_into('<I',b,8,zlib.adler32(b[12:])&0xffffffff);return bytes(b)
