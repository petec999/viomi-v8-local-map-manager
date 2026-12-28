"""Stationary off-dock capture tests; no HA API or actual SSH."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import native_capture as capture
from tools import native_inspect as inspect
from test_colored_native_preview import fixture,MAC
from test_native_inspect import BOOT
from test_native_pose_observation import Clock

class OffDockTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock()
        self.pair=(BOOT,fixture())
        self.run="fixture-idle"
        self.read_count=0

    def state(self,**changes):
        now=self.clock.wall()
        attrs={"charging":"off","firmware":"3.5.3_0017",
               "has_map":"on","error_code":0,"sampled_at":now}
        attrs.update(changes)
        return {"state":"idle","last_changed":self.run,"attributes":attrs,
                "domain":"viomi_v8_local","registry_ids":[MAC]}

    def read(self,*args):
        self.read_count+=1
        self.clock.sleep(1)
        return self.pair

    def sample(self):
        self.clock.sleep(.5)
        return self.state()

    def collect(self,getter=None):
        with patch.object(capture,"read_ssh",side_effect=self.read):
            return capture.read_off_dock_pair(["fixture"],MAC,getter or self.sample,
                       wall=self.clock.wall,mono=self.clock.mono,sleep=self.clock.sleep)

    def test_idle_two_matching_reads_and_archive_mode(self):
        first,second=self.collect()
        self.assertEqual(self.read_count,2)
        self.assertEqual(first,second)
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/"upper.zip"
            capture.save_archive(output,first,second,"upper",device_mac=MAC,
                                 capture_mode="stationary_off_dock")
            manifest,files=inspect.read_snapshot(output)
            self.assertEqual(manifest["capture_mode"],"stationary_off_dock")
            self.assertEqual(manifest["floor_label_user_supplied"],"upper")
            self.assertFalse(manifest["restore_verified"])
            self.assertEqual(files,self.pair[1])

    def test_refuse_nonidle_or_bad_metadata_before_ssh(self):
        states=[dict(self.state(),state=s) for s in ("cleaning","returning","paused","docked","unavailable")]
        states.extend(self.state(**kv) for kv in (
            {"charging":"on"},{"firmware":"unknown"},{"has_map":"off"},{"error_code":2103},
            {"error_code":False},{"sampled_at":900},{"map_conflict":True}))
        states.append(dict(self.state(device_mac=MAC),registry_ids=[MAC[:-1]+"2"]))
        for state in states:
            with self.subTest(state=state),self.assertRaises(ValueError):
                self.collect(lambda:state)
        self.assertEqual(self.read_count,0)

    def test_wait_rejects_repeated_sample(self):
        def stale():
            self.clock.sleep(.5)
            return self.state(sampled_at=1000)
        with self.assertRaises(ValueError):
            self.collect(stale)
        self.assertEqual(self.read_count,1)

    def test_state_transition_between_reads_refused(self):
        def changed():
            s=self.sample()
            if self.read_count:
                s["last_changed"]="different-idle-episode"
            return s
        with self.assertRaisesRegex(ValueError,"activity changed"):
            self.collect(changed)
        self.assertEqual(self.read_count,1)

    def test_second_read_difference_refused(self):
        def different(*args):
            pair=self.read(*args)
            return pair if self.read_count==1 else ("12345678-1234-1234-1234-123456789abd",pair[1])
        with patch.object(capture,"read_ssh",side_effect=different):
            with self.assertRaises(ValueError):
                capture.read_off_dock_pair(["fixture"],MAC,self.sample,
                    wall=self.clock.wall,mono=self.clock.mono,sleep=self.clock.sleep)

    def test_default_docked_guard_not_weakened(self):
        s=self.state()
        with self.assertRaises(ValueError):
            capture.validate_ha_state(s,MAC,self.clock.wall())
        s["state"]="docked"
        s["attributes"]["charging"]="on"
        capture.validate_ha_state(s,MAC,self.clock.wall())
        with self.assertRaises(ValueError):
            capture.validate_off_dock_state(s,MAC,self.clock.wall())

if __name__=="__main__":
    unittest.main()
