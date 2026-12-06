#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Viomi format reference: Piotr Machowski / halfbakery; see NOTICE.md and licenses/.
# Modified restriction audit: bounded records and preservation of unknown metadata.
"""Read only the restricted-area section of an exported Viomi V8 cloud map.
Absent section is NOT interpreted as zero walls. Opaque record fields are retained.
No network, no device writes, no restoration claims.
"""
import argparse, hashlib, json, math, struct, zlib
from pathlib import Path
LIMIT = 32 * 1024 * 1024
MAX_RECORDS = 10000

def inspect(raw):
    if len(raw)>LIMIT:raise ValueError('Compressed map exceeds limit')
    z=zlib.decompressobj()
    b=z.decompress(raw,LIMIT+1)
    if len(b)>LIMIT or not z.eof or z.unused_data or len(b)<8:
        raise ValueError('Invalid compressed map')
    flags, mid=struct.unpack_from('<II',b)
    result={'map_id':mid,'flags':hex(flags),'sha256':hashlib.sha256(raw).hexdigest(),
            'restricted_section':'absent','count':None,'records':None,'restore_verified':False}
    if flags & ~0x78ff:raise ValueError('Unknown section flags')
    if not flags & 2:raise ValueError('No map image')
    pos=4
    def take(n):
        nonlocal pos
        if n<0 or pos+n>len(b):raise ValueError('Truncated map section')
        p=b[pos:pos+n];pos+=n;return p
    def u32():return struct.unpack('<I',take(4))[0]
    def header():
        if u32()!=mid:raise ValueError('Section ID mismatch')
    if flags&1:header();take(40)
    header();take(8);h,w=struct.unpack('<II',take(8));take(20)
    if not (0<h<=16384 and 0<w<=16384 and h*w<=LIMIT):raise ValueError('Invalid map dimensions')
    pixels=take(h*w)
    normalized=bytes(x-50 if 60<=x<=109 else x for x in pixels)
    result['geometry_sha256']=hashlib.sha256(struct.pack('<II',h,w)+normalized).hexdigest()
    if flags&4:
        header();take(4);n=u32();take(n*9)
    if flags&8:header();take(12)
    if not flags&16:return result
    header();prefix=u32();n=u32()
    if n>MAX_RECORDS or n>(len(b)-pos)//92:raise ValueError('Truncated restriction records')
    records=[]
    for _ in range(n):
        record=take(92)
        opaque_head=struct.unpack_from('<III',record)
        coords=struct.unpack_from('<8f',record,12)
        if not all(math.isfinite(x) and abs(x)<=100 for x in coords):raise ValueError('Invalid restriction coordinates')
        points=[list(coords[i:i+2]) for i in range(0,8,2)]
        is_line=points[0]==points[1] and points[2]==points[3] and points[0]!=points[2]
        records.append({'header_words':opaque_head,'points':points,'geometry':'line' if is_line else 'area_or_other','opaque_tail_hex':record[44:].hex(),'record_sha256':hashlib.sha256(record).hexdigest()})
    result.update(restricted_section='present',count=n,records=records,section_prefix=prefix,within_stock_buffer_limit=n<=20)
    return result

def selftest():
    p=lambda *a:struct.pack('<'+'I'*len(a),*a)
    mid=123
    image=p(mid,0,0,2,2)+bytes(20)+bytes([0,10,60,255])
    line=p(2,0,4)+struct.pack('<8f',1,2,1,2,3,4,3,4)+bytes(48)
    rect=p(1,0,4)+struct.pack('<8f',1,4,1,2,3,2,3,4)+bytes(48)
    def frame(records=None,extra=0):
        flags=2|extra|(16 if records is not None else 0)
        return p(flags)+(p(mid)+bytes(40) if extra&1 else b'')+image+(p(mid,0,1)+bytes(9) if extra&4 else b'')+(p(mid)+bytes(12) if extra&8 else b'')+(p(mid,0,len(records))+b''.join(records) if records is not None else b'')
    test=lambda b:inspect(zlib.compress(b))
    assert test(frame())['count'] is None
    assert test(frame([]))['count']==0
    assert test(frame([line]))['records'][0]['geometry']=='line'
    assert test(frame([rect]))['records'][0]['geometry']=='area_or_other'
    assert test(frame([line,rect],13))['count']==2
    assert test(frame([line]*20))['within_stock_buffer_limit']
    assert not test(frame([line]*21))['within_stock_buffer_limit']
    assert test(frame([line]))['geometry_sha256']==test(frame([rect]))['geometry_sha256']
    for b in (frame([line])[:-1],p(18)+image+p(mid+1,0,1)+line,frame([p(2,0,4)+struct.pack('<8f',float('nan'),2,1,2,3,4,3,4)+bytes(48)]),p(0x10002)+image):
        try:test(b)
        except ValueError:pass
        else:raise AssertionError('Malformed map accepted')
    for raw in (b'bad',zlib.compress(frame([]))[:-1],zlib.compress(frame([]))+b'x'):
        try:inspect(raw)
        except (ValueError,zlib.error):pass
        else:raise AssertionError('Malformed compression accepted')
    print('PASS: 15 readback cases')

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('file',nargs='?',type=Path);a.add_argument('--self-test',action='store_true');args=a.parse_args()
    if args.self_test:selftest()
    if args.file:
        with args.file.open('rb') as f:raw=f.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('Compressed map too large')
        print(json.dumps(inspect(raw),indent=2,allow_nan=False))
    elif not args.self_test:a.error('provide an exported map')
