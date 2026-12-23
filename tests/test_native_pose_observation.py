"""Synthetic matched-pose observation tests; no robot, network or HA."""
import io
from pathlib import Path
import tarfile
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from tools import observe_native_pose as obs
from tools import native_capture as capture
from test_colored_native_preview import archive, MAC
from test_native_inspect import BOOT

class Clock:
    def __init__(self):
        self.wall_time=1000.0
        self.monotonic_time=0.0
    def wall(self):
        return self.wall_time
    def mono(self):
        return self.monotonic_time
    def sleep(self,delay):
        self.wall_time+=delay
        self.monotonic_time+=delay

class PoseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.path=self.root/"reference.zip"
        archive(self.path)
        self.ref=obs.load_reference(self.path,MAC)
        self.clock=Clock()
        self.calls=0

    def state(self, **overrides):
        now=self.clock.wall()
        attrs={"firmware":"3.5.3_0017","has_map":"on",
               "charging":"off","error_code":0,"sampled_at":now,
               "position_source":"get_curpos","position_sampled_at":now,
               "position_x":2.5,"position_y":3.5,"map_id":None}
        attrs.update(overrides)
        return {"state":"cleaning","domain":"viomi_v8_local","registry_ids":[MAC],"last_changed":"2026-12-06T12:00:00+00:00","attributes":attrs}

    def test_foreign_pose_rejected_even_with_matching_legacy_mac(self):
        state = dict(self.state(device_mac=MAC),registry_ids=[MAC[:-1]+"2"])
        with self.assertRaisesRegex(ValueError, "registry"):
            obs.active_state(state,MAC,self.clock.wall())

    def hash_response(self,change=None,extra=None):
        _,files=obs.native_inspect.read_snapshot(self.path)
        selected={name:files[name] for name in self.ref["hashes"]}
        if change:change(selected)
        buffer=io.BytesIO()
        with tarfile.open(fileobj=buffer,mode="w",format=tarfile.USTAR_FORMAT) as z:
            for name,data in selected.items():
                member=tarfile.TarInfo(name);member.size=len(data)
                z.addfile(member,io.BytesIO(data))
            if extra is not None:z.addfile(extra)
        return BOOT.encode()+b"\n"+buffer.getvalue()+obs.HASH_TRAILER+BOOT.encode()+b"\n"

    def hash_read(self,*args):
        self.clock.sleep(1)
        return self.ref["persisted_map_fingerprint"]

    def get_state(self):
        self.calls+=1
        self.clock.sleep(.5)
        return self.state()

    def observe(self, getter=None):
        with patch.object(obs,"read_hashes",side_effect=self.hash_read) as hashes:
            result=obs.observe(["fixture"],self.ref,getter or self.get_state,
                              wall=self.clock.wall,mono=self.clock.mono,sleep=self.clock.sleep)
            self.assertEqual(hashes.call_count,2)
            return result

    def test_hash_script_is_bounded_and_fixed_inventory(self):
        script=obs.hash_script(self.ref)
        self.assertIn(b"tar -cf - log/customer_map_list_path.plan log/carto_slam.data",script)
        self.assertNotIn(b"sha256sum",script)
        self.assertIn(b"log/scheme_data.info*",script)
        self.assertNotIn(b"/etc/shadow",script)
        self.assertLessEqual(len(script),4096)
        subprocess.run(["sh","-n"],input=script,check=True)
        self.assertEqual(obs.parse_hashes(self.hash_response(),self.ref),
                         self.ref["persisted_map_fingerprint"])
        first=next(iter(self.ref["hashes"]))
        def changed(files):
            files[first]=bytes([files[first][0]^1])+files[first][1:]
        with self.assertRaisesRegex(ValueError,"differs"):
            obs.parse_hashes(self.hash_response(changed),self.ref)
        for raw in (self.hash_response().replace(BOOT.encode(),b"other",1),
                    self.hash_response()+b"extra\n",
                    self.hash_response()[:-1],
                    self.hash_response(lambda f:f.pop(first)),
                    self.hash_response(lambda f:f.update({"log/unknown":b"bad"}))):
            with self.assertRaises(ValueError):
                obs.parse_hashes(raw,self.ref)
        duplicate=tarfile.TarInfo(first)
        with self.assertRaises(ValueError):
            obs.parse_hashes(self.hash_response(extra=duplicate),self.ref)
        with self.assertRaisesRegex(ValueError,"rebooted"):
            obs.parse_hashes(self.hash_response().replace(BOOT.encode(),
                b"12345678-1234-1234-1234-123456789abd"),self.ref)
        with patch.object(capture,"run_ssh_readonly",return_value=self.hash_response()) as read:
            self.assertEqual(obs.read_hashes(["fixture"],self.ref),
                             self.ref["persisted_map_fingerprint"])
            self.assertEqual(read.call_args.kwargs["timeout"],12)
            self.assertLessEqual(read.call_args.kwargs["max_stream"],capture.MAX_STREAM)

    def test_reference_is_device_bound(self):
        with self.assertRaisesRegex(ValueError,"another device"):
            obs.load_reference(self.path,"02:00:00:00:00:02")

    def test_new_pose_bracket_and_private_projection(self):
        result=self.observe()
        self.assertTrue(result["persisted_map_matches_archive"])
        self.assertGreaterEqual(result["pose"]["sampled_at"],result["first_hash_finished_at"])
        self.assertLessEqual(result["pose"]["sampled_at"],result["second_hash_finished_at"])
        self.assertEqual(result["reference_projection"]["column"],2)
        self.assertEqual(result["reference_projection"]["row"],4)
        self.assertEqual(result["reference_projection"]["cell_reference_class"],"positive")
        for flag in ("active_map_verified","pose_frame_verified","calibrated_navigation_image","physical_landmark_verified"):
            self.assertFalse(result[flag])
        self.assertTrue(result["candidate_observation_only"])
        svg=obs.render_observation_svg(self.ref,result)
        root=ET.fromstring(svg)
        ns="{http://www.w3.org/2000/svg}"
        self.assertIn("NOT LIVE",root.find(ns+"title").text)
        self.assertEqual(root.find(ns+"circle").attrib["cx"],"2.500000")
        self.assertEqual(root.find(ns+"circle").attrib["cy"],"4.500000")
        self.assertIn(b"data:image/png;base64,",svg)
        with self.assertRaises(ValueError):
            obs.render_observation_svg(self.ref,dict(result,pose_frame_verified=True))
        path=self.root/"pose.json"
        obs.write_private_report(path,result)
        self.assertEqual(path.stat().st_mode & 0o077,0)
        with self.assertRaises(ValueError):
            obs.write_private_report(path,result)

    def test_reject_stale_or_missing_pose_and_run_change(self):
        def stale():
            self.clock.sleep(.5)
            return self.state(position_sampled_at=999)
        with self.assertRaisesRegex(ValueError,"No new get_curpos"):
            self.observe(stale)
        self.clock=Clock()
        def changed():
            self.calls+=1
            self.clock.sleep(.5)
            result=self.state()
            if self.calls>1:
                result["last_changed"]="different"
            return result
        with self.assertRaisesRegex(ValueError,"activity changed"):
            self.observe(changed)

    def test_no_hash_when_robot_not_ready(self):
        with patch.object(obs,"read_hashes") as h:
            with self.assertRaises(ValueError):
                obs.observe(["fixture"],self.ref,lambda:dict(self.state(),state="docked"),
                            wall=self.clock.wall,mono=self.clock.mono,sleep=self.clock.sleep)
            h.assert_not_called()

    def test_conflicting_miio_id_and_second_hash(self):
        with self.assertRaisesRegex(ValueError,"MiIO map ID differs"):
            self.observe(lambda:self.state(map_id="999"))
        self.clock=Clock()
        def changed_hash(*args):
            self.clock.sleep(1)
            return "b"*64 if self.clock.mono()>2 else self.ref["persisted_map_fingerprint"]
        with patch.object(obs,"read_hashes",side_effect=changed_hash):
            with self.assertRaisesRegex(ValueError,"identity changed"):
                obs.observe(["fixture"],self.ref,self.get_state,
                            wall=self.clock.wall,mono=self.clock.mono,sleep=self.clock.sleep)

    def test_reject_out_of_frame_and_stale_core(self):
        with self.assertRaises(ValueError):
            obs.projected_candidate(self.ref,{"x_m":99,"y_m":3})
        self.assertIsNone(obs.fresh_pose(self.state(position_x=True)["attributes"],999,1000))
        self.assertIsNone(obs.fresh_pose(self.state(position_source="path")["attributes"],999,1000))
        with self.assertRaisesRegex(ValueError,"Stale HA core"):
            obs.active_state(self.state(sampled_at=900),MAC,1000)

    def test_transport_refactor_bounded_output(self):
        output=capture.run_ssh_readonly(["sh"],b"printf 'ok\\n'\n",max_stream=8,timeout=2)
        self.assertEqual(output,b"ok\n")
        with self.assertRaisesRegex(ValueError,"size limit"):
            capture.run_ssh_readonly(["sh"],b"printf '123456789'\n",max_stream=8,timeout=2)

if __name__=="__main__":
    unittest.main()
