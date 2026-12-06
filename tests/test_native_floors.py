"""Synthetic named-floor catalog tests; no device or HA required."""
from pathlib import Path
import tempfile
import unittest
from tools import native_floor_library as library
from tools import native_capture as capture
from test_colored_native_preview import fixture,MAC
from test_native_inspect import p,BOOT,MID,SCHEME,GRID,CATALOG

floors=library.floors
preview=library.preview

def make_archive(path,mid=MID,variant=False,mac=MAC):
    files=fixture()
    if mid!=MID:
        files[CATALOG]=files[CATALOG].replace(p("I",MID),p("I",mid))
        files["log/scheme_data.info"+str(mid)]=files.pop(SCHEME)
    if variant:
        for key in (GRID,"log/scheme_data.info"+str(mid)):
            files[key]=files[key].replace(b"\x7f"*7,b"\x7e"+b"\x7f"*6,1)
    first=(BOOT,files)
    capture.save_archive(path,first,first,"source",device_mac=mac)

class FloorLibraryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.source=self.root/"source.zip"
        make_archive(self.source)

    def test_import_two_distinct_named_floors(self):
        self.assertEqual(floors.list_slots(self.root,MAC),[])
        before=self.source.read_bytes()
        first=library.save(self.root,MAC,"ground",self.source,"rooms")
        other=self.root/"upper.zip"
        make_archive(other,mid=MID+1,variant=True)
        library.save(self.root,MAC,"upper",other)
        self.assertEqual(floors.list_slots(self.root,MAC),["ground","upper"])
        g,c,l=floors.read_saved(self.root,MAC,"ground")
        u,_,_=floors.read_saved(self.root,MAC,"upper")
        self.assertEqual(g["format"],preview.ROOM_FORMAT)
        self.assertIsNotNone(l)
        self.assertNotEqual(g["grid_sha256"],u["grid_sha256"])
        self.assertEqual(g["floor_label"],"ground")
        self.assertEqual(u["floor_label"],"upper")
        self.assertTrue(g["snapshot_only"])
        self.assertFalse(g["active_map_verified"])
        self.assertEqual(library.verify(self.root,MAC,"ground"),g)
        self.assertEqual(library.verify(self.root,MAC,"upper"),u)
        self.assertEqual(self.source.read_bytes(),before)
        folder=floors.slot_path(self.root,MAC,"ground")
        self.assertEqual((folder/"archive.zip").read_bytes(),before)
        self.assertEqual(first["archive_sha256"],floors.file_hash(folder/"archive.zip"))
        self.assertEqual((folder/"archive.zip").stat().st_mode&0o077,0)
        self.assertFalse(preview.device_path(self.root,MAC).exists())

    def test_collision_and_no_overwrite(self):
        library.save(self.root,MAC,"ground",self.source)
        folder=floors.slot_path(self.root,MAC,"ground")
        before=(folder/"archive.zip").read_bytes()
        with self.assertRaisesRegex(ValueError,"already exists"):
            library.save(self.root,MAC,"ground",self.source)
        with self.assertRaisesRegex(ValueError,"map ID already"):
            library.save(self.root,MAC,"upper",self.source)
        other=self.root/"same-grid.zip"
        make_archive(other,mid=MID+1)
        with self.assertRaisesRegex(ValueError,"Identical native grid"):
            library.save(self.root,MAC,"upper",other)
        other2=self.root/"same-id.zip"
        make_archive(other2,variant=True)
        with self.assertRaisesRegex(ValueError,"map ID already"):
            library.save(self.root,MAC,"upper",other2)
        self.assertEqual(floors.list_slots(self.root,MAC),["ground"])
        self.assertEqual((folder/"archive.zip").read_bytes(),before)
        self.assertFalse(any(p.name.startswith(".floor-import-") for p in folder.parent.iterdir()))

    def test_reject_foreign_paths_and_tampered_archive(self):
        for bad in ("../escape","a/b","(none)","UPPER",""):
            with self.assertRaises(ValueError):
                library.save(self.root,MAC,bad,self.source)
        other="02:00:00:00:00:02"
        with self.assertRaises(ValueError):
            library.save(self.root,other,"ground",self.source)
        library.save(self.root,MAC,"ground",self.source)
        self.assertEqual(floors.list_slots(self.root,other),[])
        folder=floors.slot_path(self.root,MAC,"ground")
        archive=folder/"archive.zip"
        archive.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"archive hash mismatch"):
            library.verify(self.root,MAC,"ground")
        archive.unlink()
        archive.symlink_to(self.source)
        with self.assertRaises(OSError):
            floors.read_saved(self.root,MAC,"ground")

    def test_latest_refresh_is_independent_and_view_generation(self):
        m,c=library.publisher.prepare(self.source,MAC)
        preview.publish(self.root,m,c,MAC)
        before=preview.current_revision(self.root,MAC)
        library.save(self.root,MAC,"ground",self.source)
        self.assertEqual(preview.current_revision(self.root,MAC),before)
        v=floors.FloorView()
        calls=[]
        remove=v.listen(lambda:calls.append((v.selected,v.generation)))
        v.choose("ground")
        v.choose("ground")
        v.choose(floors.NONE)
        self.assertEqual(calls,[("ground",1),(floors.NONE,2)])
        remove()
        v.choose("upper")
        self.assertEqual(len(calls),2)
        self.assertEqual(preview.current_revision(self.root,MAC),before)

    def test_invalid_catalog_and_slot_index(self):
        library.save(self.root,MAC,"ground",self.source)
        folder=floors.slot_path(self.root,MAC,"ground")
        (folder/"slot.json").write_text('{"format":"unknown"}')
        with self.assertRaises(ValueError):
            floors.read_saved(self.root,MAC,"ground")
        (folder.parent/"bad").symlink_to(folder)
        with self.assertRaises(ValueError):
            floors.list_slots(self.root,MAC)

if __name__=="__main__":
    unittest.main()
