import sys, zipfile, struct, hashlib, zlib

def verify(path):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  b=z.read('classes.dex')
 u=lambda f,o:struct.unpack_from('<'+f,b,o)
 assert b[:8]==b'dex\n035\0' and u('I',32)[0]==len(b)
 assert b[12:32]==hashlib.sha1(b[32:]).digest() and u('I',8)[0]==zlib.adler32(b[12:])&0xffffffff
 _,_,_,_,_,mapoff,ss,so,ts,to,ps,po,fs,fo,ms,mo,cs,co,ds,do=u('20I',32)
 def leb(o):
  x=0;s=0
  while True:
   v=b[o];o+=1;x|=(v&127)<<s;s+=7
   if v<128:return x,o
 def string(i):
  _,o=leb(u('I',so+4*i)[0]);return b[o:b.index(0,o)].decode()
 def typ(i):return string(u('I',to+4*i)[0])
 def method(i):
  c,p,n=u('HHI',mo+8*i);return typ(c),string(n),p
 def args(p):
  _,_,a=u('III',po+12*p);return [] if not a else [typ(x) for x in u('H'*u('I',a)[0],a+4)]
 widths={0x0a:1,0x0c:1,0x0d:1,0x0e:1,0x0f:1,0x11:1,0x14:3,0x1a:2,0x1f:2,0x22:2,0x23:2,0x27:1,0x29:2,0x38:2,0x3d:2,0x54:2,0x5b:2,0x6e:3,0x6f:3,0x70:3,0x71:3,0x72:3,0x74:3}
 count=0; found=False
 for i in range(cs):
  c,flags,sup,it,src,anno,off,sv=u('8I',co+i*32);cn=typ(c); found|=cn=='Lapp/wexus/mobile/MainActivity;'
  nums=[]
  for _ in range(4):v,off=leb(off);nums.append(v)
  for _ in range(sum(nums[:2])):
   _,off=leb(off);_,off=leb(off)
  for n in nums[2:]:
   idx=0
   for _ in range(n):
    d,off=leb(off);idx+=d;flags,off=leb(off);code,off=leb(off);name=method(idx)[1];r,ins,outs,tries,debug,size=u('HHHHII',code)
    assert ins==len(args(method(idx)[2]))+1,(cn,name,ins)
    assert ins<=r and outs<=r,(cn,name,r,ins,outs)
    words=u('H'*size,code+16);j=0;maxout=0;starts=set();branches=[]
    while j<len(words):
     starts.add(j);w=words[j];op=w&255;width=widths[op];assert j+width<=len(words)
     if op in (0x6e,0x6f,0x70,0x71,0x72):
      argc=w>>12; k=words[j+2]; rr=[k&15,(k>>4)&15,(k>>8)&15,(k>>12)&15,(w>>8)&15][:argc]
      assert argc<=5 and argc==len(args(method(words[j+1])[2]))+(op!=0x71)
      assert all(x<r for x in rr),(cn,name,rr,r)
      maxout=max(maxout,argc)
     elif op==0x74:
      argc=w>>8;assert words[j+2]+argc<=r;maxout=max(maxout,argc)
     elif op in (0x54,0x5b,0x23):assert ((w>>8)&15)<r and (w>>12)<r
     elif op not in (0x0e,0x29):assert (w>>8)<r,(cn,name,j,w,r)
     if op in (0x38,0x3d,0x29):branches.append(j+struct.unpack('<h',struct.pack('<H',words[j+1]))[0])
     j+=width
    assert all(t in starts for t in branches)
    assert maxout==outs,(cn,name,outs,maxout)
    count+=1
 assert found
 print(f'PASS {path}: {cs} classes, {count} methods; DEX hash, code bounds, register indexes, invocation counts, branch targets')
if __name__=='__main__':verify(sys.argv[1])
