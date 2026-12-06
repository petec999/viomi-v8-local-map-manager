#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Adapted from the project v0.16 native evidence bundle; see NOTICE.md.
"""Read-only inspector for copied Viomi V8 3.5.3_0017 native map files.
List/plan/scheme grammar reconstructed from stock 0017 ARM serialization routines.
MRPT framing and CPose2D encoding follow upstream MRPT 1.5.7. Vendor runtime
samples were unavailable when the grammar was reconstructed. This portable
version still requires independent hardware qualification; not a restore tool.
Never writes or connects to a robot. Use a PRIVATE local copy of its map files.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import tempfile

LIMIT = 8 * 1024 * 1024
MAX_COUNT = 10000
MAX_CELLS = 8 * 1024 * 1024
MAX_OBJECTS = 50000


class Reader:
    def __init__(self, data):
        if len(data) > LIMIT:
            raise ValueError('input too large')
        self.data = data
        self.pos = 0
        self.objects = 0

    def take(self, n):
        if not 0 <= n <= len(self.data) - self.pos:
            raise ValueError(f'truncated object at {self.pos:#x}, need {n}')
        start = self.pos
        self.pos += n
        return self.data[start:self.pos]

    def num(self, fmt):
        return struct.unpack('<' + fmt, self.take(struct.calcsize('<' + fmt)))

    def u8(self): return self.num('B')[0]
    def u16(self): return self.num('H')[0]
    def u32(self): return self.num('I')[0]

    def count(self, byte=False):
        n = self.u8() if byte else self.u32()
        if n > MAX_COUNT or n > len(self.data) - self.pos:
            raise ValueError(f'invalid count {n} at {self.pos:#x}')
        return n

    def name(self):
        # Do not assume UTF-8 is valid; retain raw bytes for comparison.
        b = self.take(self.u8())
        return {'text': b.decode('utf-8', errors='replace'), 'hex': b.hex()}

    def header(self, expected, versions):
        self.objects += 1
        if self.objects > MAX_OBJECTS:
            raise ValueError("too many serialized objects")
        start = self.pos
        n = self.u8()
        if not n & 0x80 or not n & 0x7f:
            raise ValueError(f'not a supported MRPT object at {start:#x}')
        name = self.take(n & 0x7f).decode('ascii')
        version = self.u8()
        if name != expected or version not in versions:
            raise ValueError(f'unexpected class/version {name!r}/{version} at {start:#x}; expected {expected}')
        return version

    def end(self):
        if self.u8() != 0x88:
            raise ValueError(f'wrong MRPT end marker at {self.pos-1:#x}')

    def finish(self):
        if self.pos != len(self.data):
            raise ValueError(f'{len(self.data)-self.pos} trailing bytes')


def finite(values):
    if not all(math.isfinite(x) for x in values):
        raise ValueError('nonfinite coordinates')
    return list(values)


def pose(r):
    r.header('CRobotPose2D', (0,))
    v = r.header('CPose2D', (0, 1))
    xyz = finite(r.num('3f' if v == 0 else '3d'))
    r.end(); r.end()
    return xyz


def wall(r):
    r.header('CCleanVirwall', (0,))
    a, b = r.num('2I')
    points = [pose(r) for _ in range(r.count())]
    r.end()
    return {'field_4': a, 'field_8': b, 'points': points}


def room(r):
    r.header('CCleanRoom', (0,))
    a, b = r.num('2B')
    name = r.name()
    c = r.u8()
    xy = finite(r.num('2f'))
    r.end()
    return {'field_4': a, 'field_5': b, 'name_bytes': name,
            'field_20': c, 'two_floats': xy}


def clean_plan(r):
    r.header('CRoomCleanPlan', (0,))
    pid = r.u32()
    name = r.name()
    field = r.u32()
    walls = [wall(r) for _ in range(r.count())]
    rooms = [room(r) for _ in range(r.count())]
    r.end()
    return {'plan_id': pid, 'name': name, 'field_24': field,
            'walls': walls, 'rooms': rooms}


def customer_plan(r):
    r.header('CCustomerPlan', (0,))
    field4 = r.u8()
    mid = r.u32()
    name = r.name()
    field28 = r.u16(); field30 = r.u8()
    current_pid = r.u32()
    rooms = [room(r) for _ in range(r.count())]
    plans = [clean_plan(r) for _ in range(r.count(byte=True))]
    r.end()
    return {'map_id': mid, 'name': name, 'field_4': field4,
            'field_28': field28, 'field_30': field30,
            'current_plan_id': current_pid, 'rooms': rooms, 'plans': plans}


def map_list(data):
    r = Reader(data)
    r.header('CCustomerMapList', (0,))
    flag = r.u8()
    current = customer_plan(r)
    maps = [customer_plan(r) for _ in range(r.count())]
    r.end(); r.finish()
    ids = [p['map_id'] for p in maps]
    warnings = []
    if len(set(ids)) != len(ids): warnings.append('duplicate map IDs')
    if current['map_id'] and current['map_id'] not in ids:
        warnings.append('current map ID missing from map list')
    for p in [current] + maps:
        pids = [x['plan_id'] for x in p['plans']]
        if len(pids) != len(set(pids)):
            warnings.append(f'duplicate plan IDs for map {p["map_id"]}')
        if p['current_plan_id'] and p['current_plan_id'] not in pids:
            warnings.append(f'current plan missing for map {p["map_id"]}')
    return {'version': 0, 'flag_4': flag, 'current': current, 'maps': maps,
            'map_ids': ids, 'warnings': warnings, 'all_bytes_consumed': True}


def grid_prefix(r):
    # COccupancyGridMap2D::writeToStream at 0x163fc in libmrpt-maps.so.
    v = r.header('COccupancyGridMap2D', (5,))
    bits = r.u8()
    w, h = r.num('2I')
    fields = finite(r.num('5f'))
    if bits != 8 or not (0 < w <= 16384 and 0 < h <= 16384 and w*h <= MAX_CELLS):
        raise ValueError('unexpected grid bit depth or dimensions')
    # Positive resolution and nonempty extent are basic grid invariants.
    # Raw scalar ordering follows the reconstructed writer. Do not enforce an
    # exact floating-point extent/size relation without vendor runtime samples.
    if fields[4] <= 0 or fields[0] >= fields[1] or fields[2] >= fields[3]:
        raise ValueError('invalid grid bounds or resolution')
    cells = r.take(w*h)
    from collections import Counter
    return {'version': v, 'bits_per_cell': bits, 'width': w, 'height': h,
            'bounds_and_resolution_raw': fields,
            'cell_bytes': len(cells), 'cells_sha256': hashlib.sha256(cells).hexdigest(),
            'cell_histogram': dict(sorted(Counter(cells).items())),
            'grid_prefix_end_offset': r.pos,
            'complete_grid_object_validated': False}


# Vendor libmrpt-maps.so SHA256 30f1c9fdea3e11fc02e0819a9dee3734acb88aabb539f8151a0232d7d472de1f.
# writeToStream v5, calls 0x164b0..0x1659c (after grid WriteBuffer).
# Bool and vector<float> framing follows MRPT 1.5.7; native samples pending.
GRID_SUFFIX_BEFORE_VECTOR = "fBffBHfi4fIfBfIfBifif"
GRID_SUFFIX_AFTER_VECTOR = "BffB"

def check_finite(values):
    if any(isinstance(v,float) and not math.isfinite(v) for v in values):
        raise ValueError('nonfinite serialized float')
    return list(values)

def boolean(r):
    v = r.u8()
    if v not in (0,1): raise ValueError('invalid serialized boolean')
    return bool(v)

def scalar_fields(r, fmt):
    # Process each primitive separately so bool bytes can be checked.
    out=[]
    for match in re.finditer(r'(\d*)([BfHihbId])',fmt):
        n=int(match[1] or '1');typ=match[2]
        if typ=='B': out.extend(boolean(r) for _ in range(n))
        else: out.extend(check_finite(r.num(str(n)+typ)))
    return out

def sized_count(r, size=1, limit=MAX_COUNT):
    n=r.u32()
    if n>limit or n*size>len(r.data)-r.pos:
        raise ValueError(f'invalid sized count {n} at {r.pos:#x}')
    return n

def grid(r):
    item=grid_prefix(r)
    item['settings_before_vector']=scalar_fields(r,GRID_SUFFIX_BEFORE_VECTOR)
    n=sized_count(r,4,MAX_CELLS)
    # Limit memory: hash the vector and validate float values without a huge tuple.
    raw=r.take(4*n)
    if any(not math.isfinite(v[0]) for v in struct.iter_unpack('<f',raw)):
        raise ValueError('nonfinite grid settings vector')
    item['settings_vector_count']=n
    item['settings_vector_sha256']=hashlib.sha256(raw).hexdigest()
    item['settings_after_vector']=scalar_fields(r,GRID_SUFFIX_AFTER_VECTOR)
    r.end()
    item['object_end_offset']=r.pos
    item['complete_grid_object_validated']=True
    item['validation_basis']='reconstructed stock 0017 grammar; portable hardware qualification pending'
    return item

def grid_file(data):
    r=Reader(data);result=grid(r);r.finish();return result

def grid_cells(data):
    info = grid_file(data)
    end = info['grid_prefix_end_offset']
    return info, data[end-info['cell_bytes']:end]


def relocalization_file(data):
    r=Reader(data);result=pose(r);r.finish();return result

def candidate_door(r):
    # CCandidateDoor v0, everest-server 0x523a28..0x523b24.
    r.header('CCandidateDoor',(0,))
    flags=[boolean(r) for _ in range(7)]
    values=list(r.num('5i'));raw=list(r.num('2B'))
    points=[pose(r),pose(r)]
    r.end()
    return {'flags':flags,'five_ints':values,'two_bytes':raw,'poses':points}

def native_wall(r):
    # CVirtualWall v0 0x630e28. Distinct from CCleanVirwall in cleaning plans.
    r.header('CVirtualWall',(0,))
    flag=boolean(r);fields=list(r.num('2I'))
    points=[pose(r) for _ in range(r.count())]
    r.end()
    return {'flag':flag,'two_uints':fields,'points':points}

def array_digest(r,size,limit):
    n=sized_count(r,size,limit)
    raw=r.take(n*size)
    return {'count':n,'sha256':hashlib.sha256(raw).hexdigest()}

def area(r, include_cells=False):
    # CAreaGeneration v1: writer 0x518a80; reader 0x51bb60.
    # Unknown field semantics remain numbered/raw. Large arrays are summarized.
    r.header('CAreaGeneration',(1,))
    fields=list(r.num('2I'));origin=pose(r)
    lists=[[pose(r) for _ in range(r.count())] for _ in range(3)]
    doors=[candidate_door(r) for _ in range(r.count())]
    int_lists=[array_digest(r,4,MAX_CELLS) for _ in range(2)]
    # The cell writer emits int16, int16, int8 per entry, not an aligned C struct.
    n=sized_count(r,5,MAX_CELLS)
    raw=r.take(n*5)
    cells={'count':n,'sha256':hashlib.sha256(raw).hexdigest()}
    if include_cells:
        cells['raw']=raw
    r.end()
    return {'two_uints':fields,'pose':origin,'pose_lists':lists,'doors':doors,
            'integer_arrays':int_lists,'packed_cells':cells}

def scheme_file(data, *, include_area_cells=False):
    # CSchemeData v1: 0x606368 writer, 0x6088ac reader. Both show
    # grid, two poses, then five counted containers. Reject unknown versions.
    r=Reader(data);r.header('CSchemeData',(1,));fields=list(r.num('2I'))
    occupancy=grid(r)
    poses=[pose(r),pose(r)]
    path=[pose(r) for _ in range(r.count())]
    areas=[area(r, include_area_cells) for _ in range(r.count())]
    walls=[native_wall(r) for _ in range(r.count())]
    doors=[candidate_door(r) for _ in range(r.count())]
    extra_poses=[pose(r) for _ in range(r.count())]
    r.end();r.finish()
    return {'version':1,'scheme_fields_4_8':fields,'grid':occupancy,
            'two_poses':poses,'pose_list':path,'areas':areas,'walls':walls,
            'doors':doors,'extra_pose_list':extra_poses,'all_bytes_consumed':True,
            'validation_basis':'reconstructed stock 0017 grammar; portable hardware qualification pending'}


def read_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('only regular, copied local files are supported')
    with path.open('rb') as f: data = f.read(LIMIT+1)
    if len(data) > LIMIT: raise ValueError('file exceeds limit')
    return data


def inventory(folder):
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError('provide a local directory containing copied native map files')
    out = {'directory': str(folder), 'files': {}, 'warnings': [],
           'restore_verified': False, 'robot_accessed': False}
    selected = {'customer_map_list_path.plan', 'carto_slam.data', 'unfinished_carto_slam.data',
                'history_map_config.ini', 'memory_map_specail.ini', 'current_map.gridmap', 'backup.gridmap', 'reloca_pose.data'}
    for p in sorted(folder.iterdir()):
        if p.name not in selected and not re.fullmatch(r'scheme_data\.info-?\d{0,10}', p.name):
            continue
        try:
            d = read_file(p)
            item = {'size': len(d), 'sha256': hashlib.sha256(d).hexdigest()}
            out['files'][p.name] = item
            if p.name == 'customer_map_list_path.plan':
                item['map_list'] = map_list(d)
            elif p.name.startswith('scheme_data.info'):
                item['scheme']=scheme_file(d)
            elif p.name == 'reloca_pose.data':
                item['relocalization_pose']=relocalization_file(d)
            elif p.name in ('carto_slam.data','unfinished_carto_slam.data'):
                item['grid']=grid_file(d)
            else:
                item['format_unvalidated']=True
        except (ValueError, UnicodeError, OSError, struct.error) as e:
            out['files'].setdefault(p.name,{})['parse_error'] = str(e)
    for n in ('customer_map_list_path.plan','carto_slam.data'):
        if n not in out['files']: out['warnings'].append('missing '+n)
    ml = out['files'].get('customer_map_list_path.plan',{}).get('map_list')
    if ml:
        out['warnings'].extend(ml['warnings'])
        for mid in ml['map_ids']:
            if mid and 'scheme_data.info'+str(mid) not in out['files']:
                out['warnings'].append(f'missing scheme for map ID {mid}')
        for n in out['files']:
            m = re.fullmatch(r'scheme_data\.info(\d+)', n)
            if m and int(m[1]) not in ml['map_ids']:
                out['warnings'].append(f'scheme not listed: {n}')
    for n, item in out['files'].items():
        if 'parse_error' in item: out['warnings'].append('unparsed '+n)
    out['candidate_set_check_passed'] = bool(ml) and not out['warnings']
    out['complete_native_backup_verified'] = False
    return out


def self_test():
    # Independent byte fixture based on the disassembled serializers; no vendor
    # runtime files. Validate nested objects, IDs, count and exact EOF checks.
    P = lambda fmt,*v: struct.pack('<'+fmt,*v)
    def obj(n,v,p):
        n=n.encode(); return bytes([0x80|len(n)])+n+bytes([v])+p+b'\x88'
    def name(n): return bytes([len(n)])+n
    xy = obj('CPose2D',1,P('3d',1.25,2.5,0.1))
    pt = obj('CRobotPose2D',0,xy)
    wr = obj('CCleanVirwall',0,P('3I',7,8,2)+pt+pt)
    rm = obj('CCleanRoom',0,P('2B',10,1)+name(b'Room')+P('B2f',0,1.2,3.4))
    pl = obj('CRoomCleanPlan',0,P('I',9)+name(b'Plan')+P('2I',0,1)+wr+P('I',1)+rm)
    mid=12345
    cp = obj('CCustomerPlan',0,P('BI',1,mid)+name(b'Ground')+P('HB2I',0,0,9,1)+rm+P('B',1)+pl)
    ml = obj('CCustomerMapList',0,b'\0'+cp+P('I',1)+cp)
    result=map_list(ml)
    assert result['map_ids']==[mid] and result['current']['current_plan_id']==9
    assert result['maps'][0]['plans'][0]['walls'][0]['points'][0]==[1.25,2.5,0.1]
    assert not result['warnings']
    for broken in (ml[:-1],ml+b'\0',b'\0'+ml[1:]):
        try: map_list(broken)
        except ValueError: pass
        else: raise AssertionError('malformed map list accepted')
    tail=P('fBffBHfi4fIfBfIfBifif', .5,1,.1,.2,0,2,.3,1,.1,.2,.3,.4,3,.5,1,.6,4,.7,0,5,.8,6,.9)+P('I2f',2,.25,.5)+P('BffB',1,.3,.4,0)
    grid=obj('COccupancyGridMap2D',5,P('B2I5f',8,2,2,-1,1,-1,1,1)+b'\0\x01\x80\xff'+tail)
    assert grid_prefix(Reader(grid))['cell_bytes']==4
    door=obj('CCandidateDoor',0,P('7B5i2B',0,1,0,1,0,1,0,1,2,3,4,5,6,7)+pt+pt)
    area_obj=obj('CAreaGeneration',1,P('2I',3,4)+pt+P('I',1)+pt+P('2I',0,0)+P('I',1)+door+P('Ii',1,3)+P('I',0)+P('Ihhb',1,2,3,-4))
    native=obj('CVirtualWall',0,P('B3I',1,1,2,2)+pt+pt)
    scheme=obj('CSchemeData',1,P('2I',0,0)+grid+pt+pt+P('I',1)+pt+P('I',1)+area_obj+P('I',1)+native+P('I',1)+door+P('I',1)+pt)
    assert grid_file(grid)['settings_vector_count']==2
    ss=scheme_file(scheme)
    assert ss['areas'][0]['packed_cells']['count']==1 and len(ss['doors'])==1
    assert relocalization_file(pt)==[1.25,2.5,0.1]
    for func,raw in ((grid_file,grid),(scheme_file,scheme),(relocalization_file,pt)):
        for broken in (raw[:-1],raw+b'\0'):
            try: func(broken)
            except ValueError: pass
            else: raise AssertionError('malformed native file accepted')
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        (root/'customer_map_list_path.plan').write_bytes(ml)
        (root/'carto_slam.data').write_bytes(grid)
        assert inventory(root)['warnings']
        (root/('scheme_data.info'+str(mid))).write_bytes(scheme)
        v=inventory(root)
        assert v['candidate_set_check_passed'] and not v['complete_native_backup_verified']
        (root/'scheme_data.info123').write_bytes(scheme)
        assert not inventory(root)['candidate_set_check_passed']
    print('PASS: nested MRPT list, plan, room and pose fixtures; full v5 grid, v1 scheme, areas, doors, walls, pose; ID consistency; malformed inputs')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,nargs='?')
    p.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.self_test: self_test()
    if a.folder: print(json.dumps(inventory(a.folder),indent=2,ensure_ascii=False,allow_nan=False))
    elif not a.self_test: p.error('provide private copied native map directory')

if __name__=='__main__': main()
