"""Minimal compiled Android XML and resource table for scoped TLS trust.
The resource is equivalent to res/xml/network_security_config.xml in aapt2.
"""
import struct as S
p=lambda f,*v:S.pack('<'+f,*v)
U=lambda x:p('I',x)
NO=0xffffffff
RES_ID=0x7f010000
RES_PATH='res/xml/network_security_config.xml'
def pool(strings):
 offsets=[];data=bytearray()
 for s in strings:
  b=s.encode('utf-8');assert len(s)<128 and len(b)<128
  offsets.append(len(data));data+=bytes([len(s),len(b)])+b+b'\0'
 data+=b'\0'*((-len(data))%4);start=28+4*len(strings)
 return p('HHIIIIII',1,28,start+len(data),len(strings),0,0x100,start,0)+b''.join(map(U,offsets))+data

def network_xml():
 # Scope the owner-installed CA trust to the storage IP. Elsewhere, system defaults apply.
 strings=['network-security-config','base-config','cleartextTrafficPermitted','false','domain-config','domain','192.168.50.1','trust-anchors','certificates','src','system','user'];i={s:n for n,s in enumerate(strings)}
 def node(t,b):return p('HHIII',t,16,16+len(b),1,NO)+b
 def attr(name,value,typ=3):
  raw=i[value];d=raw if typ==3 else 0
  return p('IIIHBBI',NO,i[name],raw,8,0,typ,d)
 def start(n,attrs=()):return node(0x102,p('II6H',NO,i[n],20,20,len(attrs),0,0,0)+b''.join(attrs))
 def end(n):return node(0x103,p('II',NO,i[n]))
 def text(s):return node(0x104,p('IHBBI',i[s],8,0,3,i[s]))
 x=pool(strings)+start('network-security-config')+start('base-config',[attr('cleartextTrafficPermitted','false',0x12)])+end('base-config')
 x+=start('domain-config',[attr('cleartextTrafficPermitted','false',0x12)])+start('domain')+text('192.168.50.1')+end('domain')+start('trust-anchors')
 for anchor in ('system','user'):x+=start('certificates',[attr('src',anchor)])+end('certificates')
 x+=end('trust-anchors')+end('domain-config')+end('network-security-config')
 return p('HHI',3,8,8+len(x))+x

def resource_table():
 global_pool=pool([RES_PATH]);types=pool(['xml']);keys=pool(['network_security_config'])
 spec=p('HHIBBHI',0x202,16,20,1,0,0,1)+U(0x40000000)
 # ResTable_config: current default qualifier, all zeros except its size.
 config=U(64)+b'\0'*60;hs=20+len(config);entries_start=hs+4
 entry=p('HHI',8,2,0)+p('HBBI',8,0,3,0)
 typ=p('HHIBBHII',0x201,hs,entries_start+len(entry),1,0,0,1,entries_start)+config+U(0)+entry
 name='app.wexus.mobile'.encode('utf-16le').ljust(256,b'\0');header=288
 children=types+keys+spec+typ
 package=p('HHII',0x200,header,header+len(children),0x7f)+name+p('IIIII',header,1,header+len(types),1,0)+children
 assert len(package)==header+len(children)
 return p('HHII',2,12,12+len(global_pool)+len(package),1)+global_pool+package
if __name__=='__main__':
 import pathlib
 pathlib.Path('network_security_config.bin').write_bytes(network_xml());pathlib.Path('resources.arsc').write_bytes(resource_table())
