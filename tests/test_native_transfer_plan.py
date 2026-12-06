"""Exact-byte transfer and failure-boundary model tests (no device operations)."""
from pathlib import Path
import tempfile
import unittest

from tools import native_transfer_plan as transfer
from tools import native_inspect as inspect
from tools import native_capture as capture
from tools import native_floor_library as library
from test_native_floors import make_archive,MAC,BOOT,MID

class TransferPlanTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.first=self.root/"first.zip"
        self.second=self.root/"second.zip"
        make_archive(self.first)
        make_archive(self.second,mid=MID+1,variant=True)
        library.save(self.root,MAC,"ground",self.first)
        library.save(self.root,MAC,"upper",self.second,"rooms")
        self.source=self.root/"current.zip"
        _,files=inspect.read_snapshot(self.first)
        # Exact pre-transfer bytes differ from the previously saved source slot.
        files[transfer.RESUME]=b"newer private opaque resume fixture"
        self.current=files
        pair=(BOOT,files)
        capture.save_archive(self.source,pair,pair,"ground",device_mac=MAC)

    def test_exact_source_and_target_at_every_boundary(self):
        sm,src,sd,_=transfer.read_private_snapshot(self.source,MAC)
        tm,dst,td,_=transfer.read_private_snapshot(self.second,MAC)
        steps=transfer.make_plan(src,dst,sd,td)
        states=transfer.states_for(src,dst,steps)
        self.assertEqual(len(states),6)
        self.assertEqual(steps[-1]["file"],transfer.CATALOG)
        self.assertEqual(steps[-2],{"action":"quarantine_source_only","file":sd["scheme"]})
        for i,state in enumerate(states):
            with self.subTest(boundary=i):
                self.assertEqual(transfer.classify_state(state,states),i)
                self.assertEqual(transfer.recover_model(state,src,dst,steps,"rollback"),self.current)
                self.assertEqual(transfer.recover_model(state,src,dst,steps,"finish"),dst)
                self.assertEqual(state[transfer.MARKER],b"")
        self.assertEqual(transfer.exercise(src,dst,steps)["rollback_cases_passed"],6)

    def test_plan_references_exact_capture_and_never_qualifies_execution(self):
        plan=transfer.plan(self.root,MAC,"ground","upper",self.source)
        _,target=inspect.read_snapshot(self.second)
        self.assertEqual(plan["rollback_files"],transfer.fingerprint(self.current))
        self.assertEqual(plan["target_files"],transfer.fingerprint(target))
        self.assertEqual(plan["simulation"]["atomic_boundaries_exercised"],6)
        self.assertEqual(plan["source_capture_sha256"],library.floors.file_hash(self.source))
        self.assertEqual(plan["target_archive_sha256"],library.floors.file_hash(self.second))
        self.assertEqual(plan["preserve_unchanged"],[transfer.MARKER])
        for key in ("source_is_currently_on_robot_verified","complete_native_backup_verified",
                    "writer_isolation_verified","device_restore_verified",
                    "physical_localization_verified","execution_allowed"):
            self.assertIs(plan[key],False)
        output=self.root/"plan.json"
        transfer.write_report(output,plan)
        self.assertEqual(output.stat().st_mode&0o077,0)
        with self.assertRaises(ValueError):
            transfer.write_report(output,plan)

    def test_unknown_partial_states_are_not_recoverable(self):
        _,src,sd,_=transfer.read_private_snapshot(self.source,MAC)
        _,dst,td,_=transfer.read_private_snapshot(self.second,MAC)
        steps=transfer.make_plan(src,dst,sd,td)
        states=transfer.states_for(src,dst,steps)
        for bad in (dict(src,**{transfer.GRID:b"torn write"}),
                    dict(src,**{transfer.MARKER:b"unexpected"}),
                    dict(src,**{transfer.CATALOG:dst[transfer.CATALOG]}),
                    dict(src,**{"log/unknown":b"unexpected"})):
            with self.subTest(bad=list(bad)):
                with self.assertRaisesRegex(ValueError,"Unknown or ambiguous"):
                    transfer.classify_state(bad,states)
                with self.assertRaises(ValueError):
                    transfer.recover_model(bad,src,dst,steps,"rollback")

    def test_refuse_wrong_source_or_same_floor(self):
        with self.assertRaisesRegex(ValueError,"does not match"):
            transfer.plan(self.root,MAC,"ground","upper",self.second)
        with self.assertRaisesRegex(ValueError,"different named"):
            transfer.plan(self.root,MAC,"ground","ground",self.source)
        with self.assertRaisesRegex(ValueError,"Foreign or unbound"):
            transfer.read_private_snapshot(self.source,"02:00:00:00:00:02")

    def test_exact_inventory_and_marker_gate(self):
        manifest,files=inspect.read_snapshot(self.first)
        for modified in ({k:v for k,v in files.items() if k!=transfer.MARKER},
                         dict(files,**{"log/unfinished_carto_slam.data":files[transfer.GRID]}),
                         dict(files,**{transfer.MARKER:b"nonempty"})):
            with self.assertRaises(ValueError):
                transfer.exact_candidate(manifest,modified,MAC)
        with self.assertRaises(ValueError):
            transfer.exact_candidate(dict(manifest,device_mac=None),files,MAC)

    def test_tampered_target_archive_refused(self):
        folder=library.floors.slot_path(self.root,MAC,"upper")
        (folder/"archive.zip").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"archive hash mismatch"):
            transfer.plan(self.root,MAC,"ground","upper",self.source)

if __name__=="__main__":
    unittest.main()
