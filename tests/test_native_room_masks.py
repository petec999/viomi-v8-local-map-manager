"""Synthetic interior-mask tests; no private data or device connection."""
import unittest
import struct
import xml.etree.ElementTree as ET
from tools import native_room_masks as masks

class NativeRoomMasksTests(unittest.TestCase):
    def fixture(self):
        w,h=12,8
        cells=bytearray(w*h)
        # Three regions with two seeds. The third region deliberately remains unassigned.
        for y in range(1,7):
            for x in range(1,8):
                cells[y*w+x]=127
        for y in range(2,5):
            for x in range(10,12):
                cells[y*w+x]=127
        # Native barrier spans the entire free-space height.
        records=b"".join(struct.pack("<hhb",4,y,2) for y in range(1,7))
        scheme={"areas":[{"packed_cells":{"count":6,"raw":records}}]}
        grid={"width":w,"height":h,"bounds_and_resolution_raw":[0,w,0,h,1],
              "cells_sha256":masks.overlay.preview.sha(cells)}
        rooms=[{"room_id":10,"anchor_pixel":[2,h-1-3],"candidate_pixels":[[4,3]]},
               {"room_id":11,"anchor_pixel":[6,h-1-3],"candidate_pixels":[[4,4]]}]
        report={"map_id":123,"width":w,"height":h,"rooms":rooms,
                "all_points_corroborated":True,"room_masks_verified":False}
        return report,scheme,grid,bytes(cells)

    def test_separate_interiors_and_unassigned_region(self):
        report,scheme,grid,cells=self.fixture()
        result,labels=masks.candidate_interiors(report,scheme,grid,cells)
        self.assertEqual([r["cells"] for r in result["rooms"]],[18,18])
        self.assertEqual(result["unassigned_free_cells"],6)
        self.assertEqual(result["boundary_free_cells"],6)
        self.assertEqual(result["candidate_free_cells"],48)
        self.assertEqual(result["assigned_cells"],36)
        self.assertTrue(result["candidate_interiors_only"])
        self.assertFalse(result["room_masks_verified"])
        self.assertFalse(result["calibrated_navigation_image"])
        self.assertEqual(labels[3*12+4],0)
        self.assertEqual(labels[3*12+10],0)
        self.assertEqual(labels[3*12+2],1)
        self.assertEqual(labels[3*12+6],2)
        svg=masks.render_svg(result,labels,report,grid,cells)
        self.assertEqual(len(ET.fromstring(svg).findall("{http://www.w3.org/2000/svg}path")),4)
        self.assertIn(b"not verified native masks",svg)

    def test_open_gap_or_shared_anchor_component_refused(self):
        report,scheme,grid,cells=self.fixture()
        raw=scheme["areas"][0]["packed_cells"]["raw"]
        scheme["areas"][0]["packed_cells"]={"count":5,"raw":raw[5:]}
        with self.assertRaisesRegex(ValueError,"share one connected"):
            masks.candidate_interiors(report,scheme,grid,cells)

    def test_unstable_threshold_refused(self):
        report,scheme,grid,cells=self.fixture()
        cells=bytearray(cells)
        for y in range(1,7):
            cells[y*12+1]=20
        grid["cells_sha256"]=masks.overlay.preview.sha(cells)
        with self.assertRaisesRegex(ValueError,"unstable"):
            masks.candidate_interiors(report,scheme,grid,bytes(cells))

    def test_no_row_wrap_and_signed_cells(self):
        # positive cells at opposite ends of adjacent rows are not neighbors
        cells=bytes([0,127,127,0,255,128])
        labels,counts,eligible,barriers=masks.flood(cells,bytearray(6),2,3,[1,2],0)
        self.assertEqual(counts,[1,1])
        self.assertEqual(eligible,2)
        self.assertEqual(labels[4:],b"\0\0")

    def test_refuse_tamper_and_invalid_anchor(self):
        report,scheme,grid,cells=self.fixture()
        with self.assertRaisesRegex(ValueError,"source bytes"):
            masks.candidate_interiors(report,scheme,grid,bytes(len(cells)))
        report["rooms"][0]["anchor_pixel"]=[4,4]
        with self.assertRaisesRegex(ValueError,"anchor"):
            masks.candidate_interiors(report,scheme,grid,cells)

if __name__=="__main__":
    unittest.main()
