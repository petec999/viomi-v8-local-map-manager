"""End-to-end colored archive publication and compatibility tests."""
from collections import Counter
import struct
import tempfile
from pathlib import Path
import unittest
import zipfile
import zlib
from tools import native_capture as capture
from tools import publish_native_preview as publisher
from test_native_inspect import p,obj,name,BOOT,MID,SCHEME,GRID,CATALOG

preview=publisher.preview
MAC="02:00:00:00:00:01"

def fixture(gap=False):
    w,h=12,8
    raw=bytearray(w*h)
    for y in range(1,7):
        raw[y*w+1:y*w+8]=b"\x7f"*7
    for y in range(2,5):
        raw[y*w+10:y*w+12]=b"\x7f"*2
    tail=(p("fBffBHfi4fIfBfIfBifif",.5,1,.1,.2,0,2,.3,1,.1,.2,.3,.4,3,.5,1,.6,4,.7,0,5,.8,6,.9)
          +p("I2f",2,.25,.5)+p("BffB",1,.3,.4,0))
    finished=obj("COccupancyGridMap2D",5,p("B2I5f",8,w,h,0,w,0,h,1)+raw+tail)
    def pose(x,y):
        return obj("CRobotPose2D",0,obj("CPose2D",1,p("3d",x,y,0.0)))
    rooms=[]; areas=[]
    packed=[(4,y,2) for y in range(2 if gap else 1,7)]
    records=b"".join(p("hhb",*r) for r in packed)
    for i,x in enumerate((2.5,6.5)):
        rid=10+i; y=3.5
        rooms.append(obj("CCleanRoom",0,p("2B",rid,0)+name(b"Fixture")+p("B2f",0,x,y)))
        areas.append(obj("CAreaGeneration",1,p("2I",i,rid)+pose(x,y)
                         +p("I",1)+pose(4.5,3.5)+p("5I",0,0,0,0,0)
                         +p("I",len(packed))+records))
    plan=obj("CCustomerPlan",0,p("BI",1,MID)+name(b"Ground")+p("HB2I",0,0,0,len(rooms))+b"".join(rooms)+p("B",0))
    listing=obj("CCustomerMapList",0,b"\0"+plan+p("I",1)+plan)
    scheme=obj("CSchemeData",1,p("2I",0,0)+finished+pose(0,0)+pose(0,0)+p("2I",0,len(areas))+b"".join(areas)+p("3I",0,0,0))
    return {CATALOG:listing,GRID:finished,SCHEME:scheme,
            "log/resume_data.info":b"opaque fixture","config/memory_map_specail.ini":b""}

def archive(path, files=None):
    first=(BOOT,fixture() if files is None else files)
    capture.save_archive(path,first,first,"ground",device_mac=MAC)

def png_chunks(raw):
    chunks={}; off=8
    while off<len(raw):
        n=struct.unpack_from(">I",raw,off)[0]
        chunks[raw[off+4:off+8]]=raw[off+8:off+8+n]
        off+=n+12
    return chunks

class ColoredPreviewTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.archive=self.root/"source.zip"
        archive(self.archive)

    def test_end_to_end_colored_archive(self):
        original=self.archive.read_bytes()
        m,c,l=publisher.prepare_rooms(self.archive,MAC)
        self.assertEqual(m["format"],preview.ROOM_FORMAT)
        self.assertEqual(Counter(l)[1],18)
        self.assertEqual(Counter(l)[2],18)
        self.assertEqual(m["unassigned_free_cells"],6)
        self.assertEqual(m["boundary_free_cells"],6)
        self.assertFalse(m["room_masks_verified"])
        dest=preview.publish(self.root,m,c,MAC,labels=l)
        self.assertEqual(preview.read_bundle(self.root,MAC,include_labels=True),(m,c,l))
        with self.assertRaisesRegex(ValueError,"include_labels"):
            preview.read_bundle(self.root,MAC)
        attrs=preview.snapshot_attributes(m)
        self.assertEqual(attrs["candidate_rooms"],[
            {"room_id":10,"area_m2":18.0,"color":"#0072b2"},
            {"room_id":11,"area_m2":18.0,"color":"#e69f00"}])
        self.assertEqual(attrs["unassigned_area_m2"],6.0)
        self.assertFalse(attrs["active_map_verified"])
        self.assertFalse(attrs["calibrated_navigation_image"])
        self.assertNotIn("device_mac",attrs)
        chunks=png_chunks(preview.render_png(m,c,l))
        self.assertEqual(struct.unpack(">IIBBBBB",chunks[b"IHDR"]),(12,8,8,2,0,0,0))
        data=zlib.decompress(chunks[b"IDAT"])
        w=12
        def pixel(x,y):
            off=(8-1-y)*(1+w*3)+1+x*3
            return data[off:off+3]
        gray=bytes([preview.REFERENCE_LUT[127]])*3
        self.assertNotEqual(pixel(2,3),gray)
        self.assertNotEqual(pixel(2,3),pixel(6,3))
        self.assertEqual(pixel(10,3),gray)
        self.assertEqual(pixel(4,3),gray)
        self.assertEqual(self.archive.read_bytes(),original)
        self.assertEqual(dest.stat().st_mode & 0o077,0)

    def test_v2_v3_and_revision_change(self):
        m,c,l=publisher.prepare_rooms(self.archive,MAC)
        old,raw=publisher.prepare(self.archive,MAC)
        preview.publish(self.root,old,raw,MAC)
        self.assertEqual(preview.read_bundle(self.root,MAC),(old,raw))
        with self.assertRaises(ValueError):
            preview.publish(self.root,m,c,MAC,labels=l)
        preview.publish(self.root,m,c,MAC,replace=True,labels=l)
        self.assertNotEqual(preview.snapshot_attributes(old)["preview_revision"],
                            preview.snapshot_attributes(m)["preview_revision"])
        preview.publish(self.root,old,raw,MAC,replace=True)
        self.assertEqual(preview.read_bundle(self.root,MAC,include_labels=True),(old,raw,None))

    def test_reject_tamper_claims_and_ambiguous_interiors(self):
        m,c,l=publisher.prepare_rooms(self.archive,MAC)
        for kwargs in ({"room_masks_verified":True},{"candidate_interiors_only":False},
                       {"unassigned_free_cells":1000},{"labels_sha256":"a"*64},
                       {"rooms":[dict(m["rooms"][0],cells=999),m["rooms"][1]]}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                preview.publish(self.root,dict(m,**kwargs),c,MAC,labels=l)
        with self.assertRaises(ValueError):
            preview.publish(self.root,m,c,MAC,labels=None)
        bad=bytearray(l);bad[0]=1;bad[3*12+2]=0
        with self.assertRaisesRegex(ValueError,"ineligible"):
            preview.publish(self.root,dict(m,labels_sha256=preview.sha(bad)),c,MAC,labels=bytes(bad))
        other=self.root/"gap.zip";archive(other,fixture(gap=True))
        with self.assertRaisesRegex(ValueError,"share one connected"):
            publisher.prepare_rooms(other,MAC)

    def test_weak_noise_crop_and_full_source_preserved(self):
        m,_=publisher.prepare(self.archive,MAC)
        cells=bytearray(100*80)
        # Separate strong areas retained; remote weak log-odds ignored.
        for y in range(20,30):
            cells[y*100+10:y*100+30]=b"\x7f"*20
        cells[25*100+79]=240 # -16, strong occupied cell
        cells[0]=1;cells[-1]=255 # weak +/-1
        cells=bytes(cells)
        frame=dict(m,width=100,height=80,bounds_and_resolution=[0,100,0,80,1],
                   grid_sha256=preview.sha(cells))
        self.assertEqual(preview.content_crop(frame,cells),[6,46,84,64])
        self.assertEqual(preview.sha(cells),frame["grid_sha256"])
        weak=bytes([1])+bytes(7999)
        frame["grid_sha256"]=preview.sha(weak)
        self.assertEqual(preview.content_crop(frame,weak),[0,77,3,80])

if __name__=="__main__":
    unittest.main()
