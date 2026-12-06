"""Actual POSIX-shell transfer operations, in generated local fixtures only."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools import native_transfer_executor as executor
from tools import native_inspect as inspect
from tools import native_capture as capture
from test_native_floors import make_archive,MAC,BOOT,MID

model=executor.model
journal=executor.journal

class ShellExecutorTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        a,b=self.root/"first.zip",self.root/"second.zip"
        make_archive(a)
        make_archive(b,mid=MID+1,variant=True)
        _,files=inspect.read_snapshot(a)
        files[model.RESUME]=b"exact newer source resume fixture"
        self.src=self.root/"current.zip"
        pair=(BOOT,files)
        capture.save_archive(self.src,pair,pair,"ground",device_mac=MAC)
        self.dst=b
        _,self.source,self.sd,_=model.read_private_snapshot(self.src,MAC)
        _,self.target,self.td,_=model.read_private_snapshot(self.dst,MAC)
        self.steps,self.states=executor.checked_states(self.source,self.target,self.sd,self.td)
        self.assertEqual(len(self.steps),5)
        self.originals=(self.src.read_bytes(),self.dst.read_bytes())

    def workspace(self):
        return executor.create_workspace(self.root,self.src,self.dst,MAC)

    def fixture(self):
        return executor.make_fixture(self.root,self.source,MAC,BOOT)

    def device(self,workspace):
        return workspace/executor.validate_workspace(workspace)[1]

    def read(self,fixture):
        return executor.read_fixture(fixture,set(self.source)|set(self.target))

    def assert_boundary(self,workspace,index,phase=None):
        status=executor.workspace_status(workspace)
        self.assertEqual(status["actual_boundary"],index)
        self.assertEqual(self.read(self.device(workspace)),self.states[index])
        if phase is not None:self.assertEqual(status["phase"],phase)
        for flag in ("device_execution_allowed","device_restore_verified",
                     "physical_localization_verified","power_loss_durability_verified"):
            self.assertIs(status[flag],False)
        self.assertEqual((self.src.read_bytes(),self.dst.read_bytes()),self.originals)

    def test_shell_finish_rollback_and_quarantine(self):
        w=self.workspace()
        self.assert_boundary(w,0,"stable")
        executor.run_workspace(w,"finish")
        self.assert_boundary(w,5,"stable")
        self.assertEqual(executor.run_workspace(w,"finish")["model_position"],"target")
        stage=self.device(w)/"mnt/UDISK"
        quarantined=[p.read_bytes() for p in stage.glob(".viomi-step-*/quarantined.bin")]
        self.assertIn(self.source[self.sd["scheme"]],quarantined)
        executor.run_workspace(w,"rollback")
        self.assert_boundary(w,0,"stable")
        self.assertEqual(executor.run_workspace(w,"rollback")["model_position"],"source")
        self.assertEqual((w/"source.zip").read_bytes(),self.originals[0])
        self.assertEqual((w/"target.zip").read_bytes(),self.originals[1])

    def test_interruption_before_mutation_then_resume(self):
        w=self.workspace()
        for event in ("after_stage","after_compare"):
            with self.assertRaises(InterruptedError):
                executor.run_workspace(w,"finish",fault_at=0,fault=event)
            self.assert_boundary(w,0,"intent")
        executor.run_workspace(w,"finish")
        self.assert_boundary(w,5,"stable")

    def test_interruption_after_rename_and_reverse_recovery(self):
        w=self.workspace()
        with self.assertRaises(InterruptedError):
            executor.run_workspace(w,"finish",fault_at=3,fault="after_rename")
        self.assert_boundary(w,4,"intent")
        with self.assertRaises(InterruptedError):
            executor.run_workspace(w,"rollback",fault_at=4,fault="after_readback")
        self.assert_boundary(w,3,"intent")
        executor.run_workspace(w,"rollback")
        self.assert_boundary(w,0,"stable")

    def test_actual_shell_cmp_refuses_same_size_changed_source(self):
        root=self.fixture()
        script,payload,_=executor.build_step(root,self.source,self.target,self.sd,self.td,0,
                         "finish",MAC,BOOT,".viomi-step-"+"a"*24)
        path=root/executor.native_name(model.RESUME)
        path.write_bytes(b"x"*len(self.source[model.RESUME]))
        before=self.read(root)
        result=subprocess.run(["sh","-c",script.decode("ascii")],input=payload,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(result.returncode,31)
        self.assertIn(b"REFUSED:bytes",result.stdout)
        self.assertEqual(self.read(root),before)

    def test_actual_shell_refuses_writer_boot_or_support_mismatch(self):
        for kind in ("writer","boot","support","inventory"):
            with self.subTest(kind=kind):
                root=self.fixture()
                if kind=="writer":
                    p=root/"proc/100";p.mkdir(mode=0o700)
                    journal.new_file(p/"comm",b"RobotApp\n")
                elif kind=="boot":
                    (root/"proc/sys/kernel/random/boot_id").write_text(
                        "12345678-1234-1234-1234-123456789abd\n")
                elif kind=="support":
                    (root/executor.service.MANAGER).write_bytes(b"changed")
                else:
                    journal.new_file(root/"mnt/UDISK/log/unknown.bin",b"untouched")
                script,payload,_=executor.build_step(root,self.source,self.target,self.sd,self.td,0,
                    "finish",MAC,BOOT,".viomi-step-"+"b"*24)
                result=subprocess.run(["sh","-c",script.decode("ascii")],input=payload,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
                self.assertEqual(result.returncode,31)
                self.assertIn(b"REFUSED:",result.stdout)
                self.assertEqual((root/executor.native_name(model.GRID)).read_bytes(),self.source[model.GRID])
                self.assertEqual((root/executor.native_name(model.MARKER)).read_bytes(),b"")

    def test_workspace_rejects_journal_and_archive_mismatch(self):
        w=self.workspace()
        path=w/"journal.json"
        old=path.read_bytes()
        import json
        j=json.loads(old)
        path.write_bytes(executor.preview.canonical(dict(j,cursor=1)))
        with self.assertRaisesRegex(ValueError,"Journal and shell"):
            executor.run_workspace(w,"finish")
        path.write_bytes(old)
        (w/"target.zip").write_bytes(b"bad")
        with self.assertRaises(model.floors.READ_ERRORS):
            executor.run_workspace(w,"finish")

    def test_no_arbitrary_fixture_or_stage_and_lock_contention(self):
        with self.assertRaises(ValueError):
            executor.fixture_root(self.root)
        root=self.fixture()
        with self.assertRaises(ValueError):
            executor.build_step(root,self.source,self.target,self.sd,self.td,0,
                                "finish",MAC,BOOT,"../outside")
        w=self.workspace()
        with executor.preview.exclusive_file_lock(w/".lock"):
            with self.assertRaises(ValueError):
                executor.run_workspace(w,"finish")
        self.assert_boundary(w,0,"stable")

if __name__=="__main__":
    unittest.main()
