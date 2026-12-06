"""Synthetic native MRPT and ZIP fixtures. No device, HA or network access."""
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from tools import native_capture as capture
from tools import native_inspect as inspect
from tools import native_mrpt as mrpt

BOOT = "12345678-1234-1234-1234-123456789abc"
MID = 12345
SCHEME = "log/scheme_data.info" + str(MID)
GRID = "log/carto_slam.data"
CATALOG = "log/customer_map_list_path.plan"

def p(fmt, *values):
    return struct.pack("<" + fmt, *values)

def obj(name, version, body):
    name = name.encode("ascii")
    return bytes([0x80 | len(name)]) + name + bytes([version]) + body + b"\x88"

def name(raw):
    return bytes([len(raw)]) + raw

def grid(cells):
    tail = (p("fBffBHfi4fIfBfIfBifif", .5,1,.1,.2,0,2,.3,1,.1,.2,.3,.4,3,.5,1,.6,4,.7,0,5,.8,6,.9)
            + p("I2f",2,.25,.5) + p("BffB",1,.3,.4,0))
    return obj("COccupancyGridMap2D",5,p("B2I5f",8,3,2,-1,2,-1,1,1)+cells+tail)

def fixtures():
    point = obj("CRobotPose2D",0,obj("CPose2D",1,p("3d",1.25,2.5,0.1)))
    room = obj("CCleanRoom",0,p("2B",10,1)+name(b"Fixture")+p("B2f",0,1.2,3.4))
    plan = obj("CCustomerPlan",0,p("BI",1,MID)+name(b"Ground")+p("HB2I",0,0,0,1)+room+p("B",0))
    listing = obj("CCustomerMapList",0,b"\0"+plan+p("I",1)+plan)
    cells = b"\x00\x01\x7f\x80\xfe\xff"
    finished = grid(cells)
    scheme = obj("CSchemeData",1,p("2I",0,0)+finished+point+point+p("5I",0,0,0,0,0))
    files = {CATALOG:listing,GRID:finished,SCHEME:scheme,
             "log/resume_data.info":b"opaque fixture",
             "config/memory_map_specail.ini":b""}
    return files, cells

def archive(path, files):
    first = (BOOT, files)
    capture.save_archive(path, first, first, "ground")

def rewrite(source, output, change):
    with zipfile.ZipFile(source) as z:
        items = {n:z.read(n) for n in z.namelist()}
    change(items)
    with zipfile.ZipFile(output, "w") as z:
        for n,v in items.items():
            z.writestr(n,v)

class NativeInspection(unittest.TestCase):
    def test_existing_reconstructed_grammar(self):
        mrpt.self_test()

    def test_catalog_scheme_grid_consistency(self):
        files, cells = fixtures()
        report, raw = inspect.inspect_files(files)
        self.assertTrue(report["consistent_map_set"])
        self.assertEqual(report["map_id"],MID)
        self.assertEqual(report["room_count"],1)
        self.assertEqual(report["finished_grid"]["width"],3)
        self.assertEqual(raw,cells)
        self.assertIn("log/resume_data.info",report["opaque_files"])
        self.assertFalse(report["restore_verified"])
        self.assertFalse(report["complete_native_backup_verified"])
        self.assertFalse(report["calibrated_navigation_image"])

    def test_disagreeing_grid_or_catalog_is_not_eligible(self):
        files,_ = fixtures()
        files[GRID] = grid(b"\x01"*6)
        report,_ = inspect.inspect_files(files)
        self.assertFalse(report["consistent_map_set"])
        self.assertIn("Scheme and finished SLAM grid differ",report["review_flags"])
        files,_ = fixtures()
        files["log/scheme_data.info999"] = files[SCHEME]
        with self.assertRaises(ValueError):
            inspect.inspect_files(files)
        del files["log/scheme_data.info999"]
        files[CATALOG] += b"\x00"
        with self.assertRaises(ValueError):
            inspect.inspect_files(files)

    def test_object_count_guard(self):
        files,_ = fixtures()
        with patch.object(mrpt,"MAX_OBJECTS",1),self.assertRaises(ValueError):
            mrpt.map_list(files[CATALOG])

    def test_zip_reader_round_trip_and_integrity(self):
        files,_ = fixtures()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"original.zip"
            archive(source,files)
            m,out=inspect.read_snapshot(source)
            self.assertEqual(out,files)
            self.assertEqual(m["matching_read_passes"],2)
            corrupt=root/"corrupt.zip"
            rewrite(source,corrupt,lambda x:x.update({"files/"+GRID:b"x"*len(files[GRID])}))
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                inspect.read_snapshot(corrupt)
            extra=root/"extra.zip"
            rewrite(source,extra,lambda x:x.update({"../unknown":b"bad"}))
            with self.assertRaises(ValueError):
                inspect.read_snapshot(extra)

    def test_zip_rejects_duplicate_manifest_keys_and_wrong_claims(self):
        files,_=fixtures()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"original.zip"
            archive(source,files)
            duplicate=root/"duplicate.zip"
            rewrite(source,duplicate,lambda x:x.update({"manifest.json":b'{"format":"x","format":"y"}'}))
            with self.assertRaisesRegex(ValueError,"Duplicate manifest key"):
                inspect.read_snapshot(duplicate)
            claimed=root/"claimed.zip"
            def claim(x):
                m=json.loads(x["manifest.json"])
                m["restore_verified"]=True
                x["manifest.json"]=json.dumps(m).encode()
            rewrite(source,claimed,claim)
            with self.assertRaisesRegex(ValueError,"Unexpected capture format or claims"):
                inspect.read_snapshot(claimed)

    def test_raw_png_bytes_and_private_atomic_output(self):
        files,cells=fixtures()
        report,raw=inspect.inspect_files(files)
        data=inspect.raw_grid_png(report["finished_grid"],raw)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        off=8; chunks={}
        while off<len(data):
            size=struct.unpack_from(">I",data,off)[0]
            tag=data[off+4:off+8]
            payload=data[off+8:off+8+size]
            crc=struct.unpack_from(">I",data,off+8+size)[0]
            self.assertEqual(crc,zlib.crc32(tag+payload))
            chunks[tag]=payload
            off+=size+12
        self.assertEqual(struct.unpack(">IIBBBBB",chunks[b"IHDR"]),(3,2,8,0,0,0,0))
        self.assertEqual(zlib.decompress(chunks[b"IDAT"]),b"\0"+cells[:3]+b"\0"+cells[3:])
        self.assertIn(b"not calibrated",chunks[b"tEXt"])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"raw.png"
            inspect.save_png(path,data)
            self.assertEqual(path.read_bytes(),data)
            self.assertEqual(path.stat().st_mode & 0o077,0)
            with self.assertRaises(ValueError):
                inspect.save_png(path,data)
        with self.assertRaises(ValueError):
            inspect.raw_grid_png(report["finished_grid"],b"x"*len(raw))

if __name__=="__main__":
    unittest.main()
