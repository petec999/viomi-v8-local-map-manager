"""Read-only refresh worker and publication concurrency tests (synthetic only)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from tools import refresh_native_preview as worker
from test_colored_native_preview import fixture, MAC
from test_native_inspect import BOOT

preview=worker.preview

class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.work=self.root/"scratch"
        self.work.mkdir(mode=0o700)
        self.args=SimpleNamespace(config_dir=self.root,mac=MAC,entity="vacuum.fixture",
                                  ha_url=None,render="rooms",replace=True)
        self.first=(BOOT,fixture())
        self.ssh=["synthetic"]
        self.check=patch.object(worker.capture,"check_ha").start()
        self.addCleanup(patch.stopall)
        self.read=patch.object(worker.capture,"read_ssh",return_value=self.first).start()

    def cycle(self):
        result=worker.cycle(self.args,self.ssh,self.work)
        status=preview.read_refresh_status(self.root,MAC)
        self.assertEqual(status["result"],result)
        self.assertFalse(any(self.work.iterdir()))
        return result,status

    def test_success_and_repeat_preserve_archive_flags(self):
        result,status=self.cycle()
        self.assertEqual(result,"published")
        self.assertEqual(self.check.call_count,4)
        self.assertEqual(self.read.call_count,2)
        m,c,l=preview.read_bundle(self.root,MAC,include_labels=True)
        self.assertEqual(m["format"],preview.ROOM_FORMAT)
        self.assertEqual(m["floor_label"],"unverified_floor")
        self.assertTrue(m["snapshot_only"])
        self.assertFalse(m["active_map_verified"])
        self.assertFalse(m["calibrated_navigation_image"])
        self.assertEqual(status["published_revision"],preview.current_revision(self.root,MAC))
        self.assertTrue(preview.refresh_attributes(status,m)["refresh_matches_preview"])
        self.assertEqual(self.cycle()[0],"published")

    def test_not_ready_never_contacts_robot_or_overwrites(self):
        self.assertEqual(self.cycle()[0],"published")
        before=preview.device_path(self.root,MAC).read_bytes()
        self.read.reset_mock()
        self.check.side_effect=ValueError("private fake detail")
        result,status=self.cycle()
        self.assertEqual(result,"not_ready")
        self.read.assert_not_called()
        self.assertIsNone(status["published_revision"])
        self.assertEqual(before,preview.device_path(self.root,MAC).read_bytes())
        self.assertNotIn("private fake detail",str(status))

    def test_changed_boot_or_interrupted_state_retains_preview(self):
        self.assertEqual(self.cycle()[0],"published")
        before=preview.current_revision(self.root,MAC)
        self.read.side_effect=[self.first,("different boot",self.first[1])]
        self.assertEqual(self.cycle()[0],"capture_failed")
        self.assertEqual(preview.current_revision(self.root,MAC),before)
        self.read.side_effect=None
        self.read.reset_mock()
        self.check.side_effect=[None,ValueError("robot not ready")]
        self.assertEqual(self.cycle()[0],"capture_failed")
        self.assertEqual(self.read.call_count,1)
        self.assertEqual(preview.current_revision(self.root,MAC),before)

    def test_reject_ambiguous_rooms_and_changed_state_after_inspection(self):
        self.assertEqual(self.cycle()[0],"published")
        before=preview.current_revision(self.root,MAC)
        self.read.return_value=(BOOT,fixture(gap=True))
        self.assertEqual(self.cycle()[0],"validation_failed")
        self.assertEqual(preview.current_revision(self.root,MAC),before)
        self.read.return_value=self.first
        self.check.side_effect=[None,None,None,ValueError("robot not ready")]
        self.assertEqual(self.cycle()[0],"capture_failed")
        self.assertEqual(preview.current_revision(self.root,MAC),before)

    def test_replace_is_explicit_and_concurrent_manual_preview_preserved(self):
        self.assertEqual(self.cycle()[0],"published")
        self.args.replace=False
        self.read.reset_mock()
        self.assertEqual(self.cycle()[0],"publication_refused")
        self.read.assert_not_called()
        self.args.replace=True
        m,c,l=preview.read_bundle(self.root,MAC,include_labels=True)
        manual=dict(m,floor_label="manual")
        def changed(*_):
            preview.publish(self.root,manual,c,MAC,replace=True,labels=l)
            return self.first
        self.read.side_effect=changed
        self.assertEqual(self.cycle()[0],"publication_refused")
        self.assertEqual(preview.read_bundle(self.root,MAC,include_labels=True)[0]["floor_label"],"manual")

    def test_lock_and_compare_and_swap(self):
        self.assertEqual(self.cycle()[0],"published")
        m,c,l=preview.read_bundle(self.root,MAC,include_labels=True)
        lock=preview.device_path(self.root,MAC).with_suffix(".publish.lock")
        with preview.exclusive_file_lock(lock):
            with self.assertRaisesRegex(ValueError,"Another native"):
                preview.publish(self.root,m,c,MAC,replace=True,labels=l)
        with self.assertRaises(preview.PreviewConflict):
            preview.publish(self.root,m,c,MAC,replace=True,labels=l,expected_revision=None)
        before=preview.current_revision(self.root,MAC)
        preview.publish(self.root,dict(m,floor_label="other"),c,MAC,replace=True,labels=l,
                        expected_revision=before)
        self.assertNotEqual(before,preview.current_revision(self.root,MAC))

    def test_status_reader_refuses_untrusted_data(self):
        self.assertEqual(self.cycle()[0],"published")
        status=preview.read_refresh_status(self.root,MAC)
        with self.assertRaises(ValueError):
            preview.write_refresh_status(self.root,MAC,dict(status,result="arbitrary"))
        with self.assertRaises(ValueError):
            preview.write_refresh_status(self.root,MAC,dict(status,attempt_started_at=
                (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()))
        path=preview.refresh_path(self.root,MAC)
        path.write_text('{"format":"unexpected"}')
        self.assertIsNone(preview.read_refresh_status(self.root,MAC))
        path.unlink()
        path.symlink_to(preview.device_path(self.root,MAC))
        self.assertIsNone(preview.read_refresh_status(self.root,MAC))
        with self.assertRaises(ValueError):
            preview.write_refresh_status(self.root,MAC,status)

    def test_interval_and_watch_opt_in(self):
        for v in (0,15,119,86401,True):
            with self.assertRaises(ValueError):
                worker.check_interval(v)
        self.assertEqual(worker.check_interval(300),300)
        args=SimpleNamespace(config_dir=self.root,mac=MAC,entity="vacuum.fixture",
                             watch=True,replace=False,interval=300)
        with self.assertRaisesRegex(ValueError,"explicit --replace"):
            worker.prepare_args(args)

if __name__=="__main__":
    unittest.main()
