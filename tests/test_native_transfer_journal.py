"""Real local filesystem and abrupt child-process interruption tests."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import native_transfer_journal as rehearsal
from tools import native_transfer_plan as model
from tools import native_capture as capture
from tools import native_inspect as inspect
from test_native_floors import make_archive,MAC,BOOT,MID

CHILD = """
import os,sys
from pathlib import Path
from tools import native_transfer_journal as rehearsal
root,direction,event,index=sys.argv[1:]
def fault(name,i):
    if name==event and i==int(index):
        os._exit(91)
rehearsal.run(Path(root),direction,fault=fault)
sys.exit(92)
"""

class JournalTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent=Path(temp.name)
        self.source=self.parent/"source.zip"
        self.target=self.parent/"target.zip"
        initial=self.parent/"initial.zip"
        make_archive(initial)
        make_archive(self.target,mid=MID+1,variant=True)
        _,src=inspect.read_snapshot(initial)
        src[model.RESUME]=b"exact newer source resume fixture"
        pair=(BOOT,src)
        capture.save_archive(self.source,pair,pair,"ground",device_mac=MAC)
        self.source_bytes=self.source.read_bytes()
        self.target_bytes=self.target.read_bytes()
        self.src=src
        _,self.dst=inspect.read_snapshot(self.target)
        _,_,sd,_=model.read_private_snapshot(self.source,MAC)
        _,_,td,_=model.read_private_snapshot(self.target,MAC)
        self.steps=model.make_plan(self.src,self.dst,sd,td)
        self.states=model.states_for(self.src,self.dst,self.steps)
        self.assertEqual(len(self.steps),5)

    def workspace(self):
        return rehearsal.create(self.parent,self.source,self.target,MAC)

    def assert_state(self,root,index):
        s=rehearsal.status(root)
        self.assertEqual(s["actual_boundary"],index)
        self.assertFalse(s["device_execution_allowed"])
        self.assertFalse(s["device_restore_verified"])
        self.assertFalse(s["power_loss_durability_verified"])
        self.assertEqual(rehearsal.read_area(root/"state",set(self.src)|set(self.dst)),
                         self.states[index])
        self.assertEqual(self.source.read_bytes(),self.source_bytes)
        self.assertEqual(self.target.read_bytes(),self.target_bytes)
        self.assertEqual((root/"source.zip").read_bytes(),self.source_bytes)
        self.assertEqual((root/"target.zip").read_bytes(),self.target_bytes)
        return s

    def crash(self,root,direction,event,index):
        result=subprocess.run([sys.executable,"-c",CHILD,str(root),direction,event,str(index)],
                              cwd=Path(__file__).resolve().parents[1],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(result.returncode,91,result.stderr.decode(errors="replace"))

    def test_roundtrip_idempotence_and_private_files(self):
        root=self.workspace()
        self.assert_state(root,0)
        self.assertEqual(rehearsal.run(root,"finish")["model_position"],"target")
        self.assert_state(root,5)
        rehearsal.run(root,"finish")
        self.assert_state(root,5)
        self.assertEqual(rehearsal.run(root,"rollback")["model_position"],"source")
        self.assert_state(root,0)
        rehearsal.run(root,"rollback")
        self.assert_state(root,0)
        for path in root.rglob("*"):
            self.assertEqual(path.stat().st_mode&0o077,0)

    def test_abrupt_exit_before_and_after_each_atomic_change(self):
        # Actual abrupt process exits. New interpreter, same private files.
        for direction in ("finish","rollback"):
            forward=direction=="finish"
            for index in (range(5) if forward else range(5,0,-1)):
                for event in ("intent_durable","state_renamed","readback_verified"):
                    with self.subTest(direction=direction,index=index,event=event):
                        root=self.workspace()
                        if not forward:
                            rehearsal.run(root,"finish")
                        self.crash(root,direction,event,index)
                        after=index if event=="intent_durable" else index+(1 if forward else -1)
                        state=self.assert_state(root,after)
                        self.assertEqual(state["phase"],"intent")
                        # Exercise the opposite recovery choice as well as resume.
                        recovery="rollback" if event=="state_renamed" else "finish"
                        rehearsal.run(root,recovery)
                        end=0 if recovery=="rollback" else 5
                        self.assertEqual(self.assert_state(root,end)["phase"],"stable")
                        # A full reverse pass proves quarantine is reversible.
                        rehearsal.run(root,"finish" if end==0 else "rollback")
                        self.assert_state(root,5-end)

    def test_staged_file_and_journal_crash_windows(self):
        for event,index,actual,scratch in (
            ("journal_staged",0,0,True),("journal_renamed",0,0,False),
            ("state_staged",0,0,True),("state_durable",0,1,False),
            ("journal_staged",1,1,True),("journal_renamed",1,1,False),
            ("boundary_committed",1,1,False)):
            with self.subTest(event=event,index=index):
                root=self.workspace()
                self.crash(root,"finish",event,index)
                self.assertEqual(self.assert_state(root,actual)["uncommitted_scratch"],scratch)
                rehearsal.run(root,"rollback")
                self.assertFalse(self.assert_state(root,0)["uncommitted_scratch"])
                rehearsal.run(root,"finish")
                self.assert_state(root,5)

    def test_recovery_can_itself_be_interrupted(self):
        root=self.workspace()
        self.crash(root,"finish","state_renamed",3)
        self.assert_state(root,4)
        self.crash(root,"rollback","state_renamed",4)
        self.assert_state(root,3)
        self.crash(root,"rollback","state_renamed",3)
        self.assert_state(root,2)
        rehearsal.run(root,"finish")
        self.assert_state(root,5)
        rehearsal.run(root,"rollback")
        self.assert_state(root,0)

    def test_torn_or_unknown_committed_state_refused_without_writes(self):
        root=self.workspace()
        path=root/"state"/"grid.bin"
        path.write_bytes(b"torn fixture")
        journal=(root/"journal.json").read_bytes()
        with self.assertRaisesRegex(ValueError,"Unknown or ambiguous"):
            rehearsal.run(root,"rollback")
        self.assertEqual(path.read_bytes(),b"torn fixture")
        self.assertEqual((root/"journal.json").read_bytes(),journal)

    def test_journal_archive_quarantine_and_staging_corruption_refused(self):
        root=self.workspace()
        j=rehearsal.load_journal(root)
        (root/"journal.json").write_bytes(rehearsal.preview.canonical(dict(j,cursor=1)))
        with self.assertRaisesRegex(ValueError,"Journal and committed"):
            rehearsal.run(root,"finish")
        root=self.workspace()
        (root/"target.zip").write_bytes(b"bad")
        with self.assertRaises(rehearsal.floors.READ_ERRORS):
            rehearsal.run(root,"finish")
        root=self.workspace()
        rehearsal.run(root,"finish")
        old=next((root/"quarantine").iterdir())
        old.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError,"Quarantine"):
            rehearsal.run(root,"rollback")
        root=self.workspace()
        unknown=root/"stage"/"unknown"
        unknown.write_bytes(b"keep")
        unknown.chmod(0o600)
        with self.assertRaisesRegex(ValueError,"Unknown staging"):
            rehearsal.run(root,"finish")
        self.assertEqual(unknown.read_bytes(),b"keep")

    def test_lock_and_symlink_refusal(self):
        root=self.workspace()
        with rehearsal.preview.exclusive_file_lock(root/".lock"):
            with self.assertRaisesRegex(ValueError,"Another native"):
                rehearsal.run(root,"finish")
        path=root/"state"/"grid.bin"
        path.unlink()
        path.symlink_to(self.source)
        with self.assertRaises(OSError):
            rehearsal.run(root,"finish")
        self.assertEqual(self.source.read_bytes(),self.source_bytes)
        with self.assertRaisesRegex(ValueError,"dedicated simulator"):
            rehearsal.run(self.parent,"finish")

if __name__=="__main__":
    unittest.main()
