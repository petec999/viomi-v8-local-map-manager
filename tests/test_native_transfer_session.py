"""Integrated service evidence, local rehearsal and target readback tests."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import native_transfer_session as session
from test_native_floors import make_archive,MAC,BOOT,MID

service=session.service
journal=session.journal
BOOT2="12345678-1234-1234-1234-123456789abd"
BOOT3="12345678-1234-1234-1234-123456789abe"

class Clock:
    def __init__(self):self.t=0
    def mono(self):return self.t
    def sleep(self,delay):self.t+=delay

class SessionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        src,dst=self.root/"source.zip",self.root/"target.zip"
        make_archive(src)
        make_archive(dst,mid=MID+1,variant=True)
        self.workspace=journal.create(self.root,src,dst,MAC)
        self.src=service.reference(src,MAC)
        self.dst=service.reference(dst,MAC)
        self.normal_path=self.root/"normal.json"
        self.maint_path=self.root/"maint.json"
        self.normal=self.source_report("normal",BOOT,120)
        self.maint=self.source_report("maintenance",BOOT2,60)
        service.transfer.write_report(self.normal_path,self.normal)
        service.transfer.write_report(self.maint_path,self.maint)
        self.clock=Clock()
        self.ha_calls=0

    def probe(self,ref,mode,boot):
        files=deepcopy(ref["map_files"])
        files.update({name:{"bytes":7,"sha256":"a"*64} for name in service.HINTS})
        files[service.MANAGER]=dict(service.MANAGER_REFERENCE)
        return {"boot_id":boot,"autostart_enabled":mode=="normal","files":files,
                "processes":[{"name":n,"pid":100+i,"start_ticks":500+i,"ppid":1 if n=="Monitor" else 100,"state":"S"}
                             for i,n in enumerate(service.NORMAL_REQUIRED)]
                            if mode=="normal" else []}

    def source_report(self,mode,boot,age):
        return {"format":service.FORMAT,"device_mac":MAC,
                "archive_sha256":self.src["archive_sha256"],"map_id":self.src["map_id"],
                "mode":mode,"observed_at":(datetime.now(timezone.utc)-timedelta(seconds=age)).isoformat(),
                "transition":"initial_normal" if mode=="normal" else "normal_to_maintenance",
                "sample_gap_seconds":8,"probe":self.probe(self.src,mode,boot),
                "known_processes_absent":mode=="maintenance",**service.FLAGS}

    def context(self):
        return session.context(self.workspace,self.normal_path,self.maint_path)

    def ha(self):self.ha_calls+=1

    def target(self,ctx,mode,probe=None,previous=None,second=None):
        if probe is None:
            probe=self.probe(self.dst,mode,BOOT2 if mode=="maintenance" else BOOT3)
        with patch.object(service,"read_probe",side_effect=[probe,probe if second is None else second]):
            return session.observe_target(ctx,["fixture"],mode,previous=previous,
                     check_ha=self.ha,sleep=self.clock.sleep,mono=self.clock.mono)

    def finished(self):
        result=session.rehearse(self.context(),"finish")
        self.assertEqual(result["local_rehearsal"]["model_position"],"target")
        self.assertFalse(result["device_execution_allowed"])
        return self.context()

    def test_end_to_end_and_reverse_rehearsal(self):
        ctx=self.finished()
        maintenance=self.target(ctx,"maintenance")
        normal=self.target(ctx,"normal",previous=maintenance)
        self.assertEqual(self.ha_calls,2)
        report=session.compare(ctx,maintenance,normal)
        self.assertTrue(report["target_persisted_bytes_match"])
        for flag in service.FLAGS:self.assertIs(report[flag],False)
        self.assertTrue(report["physical_localization_required"])
        self.assertEqual(session.rehearse(ctx,"rollback")["local_rehearsal"]["model_position"],"source")

    def test_source_boot_configuration_or_chronology_mismatch(self):
        for bad in (dict(self.maint,probe=dict(self.maint["probe"],boot_id=BOOT)),
                    dict(self.maint,observed_at=self.normal["observed_at"])):
            self.maint_path.write_bytes(session.preview.canonical(bad))
            with self.assertRaises(ValueError):self.context()
        bad=deepcopy(self.maint)
        bad["probe"]["files"][service.HINTS[0]]["sha256"]="b"*64
        self.maint_path.write_bytes(session.preview.canonical(bad))
        with self.assertRaisesRegex(ValueError,"changed across service"):
            self.context()
        self.assertEqual(journal.status(self.workspace)["model_position"],"source")

    def test_refuse_target_observation_before_rehearsal(self):
        with patch.object(service,"read_probe") as read:
            with self.assertRaisesRegex(ValueError,"First finish"):
                session.observe_target(self.context(),["fixture"],"maintenance")
            read.assert_not_called()

    def test_target_maintenance_requires_same_boot_and_distinct_map(self):
        ctx=self.finished()
        with self.assertRaisesRegex(ValueError,"same service boot"):
            self.target(ctx,"maintenance",self.probe(self.dst,"maintenance",BOOT3))
        with self.assertRaises(ValueError):
            self.target(ctx,"maintenance",self.probe(self.src,"maintenance",BOOT2))
        bad=self.probe(self.dst,"maintenance",BOOT2)
        bad["files"][service.HINTS[0]]["sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"configuration fingerprint"):
            self.target(ctx,"maintenance",bad)

    def test_target_normal_requires_predecessor_and_third_boot(self):
        ctx=self.finished()
        with self.assertRaisesRegex(ValueError,"requires target maintenance"):
            self.target(ctx,"normal")
        prev=self.target(ctx,"maintenance")
        for boot in (BOOT,BOOT2):
            with self.assertRaisesRegex(ValueError,"New normal boot"):
                self.target(ctx,"normal",self.probe(self.dst,"normal",boot),previous=prev)
        final=self.target(ctx,"normal",previous=prev)
        bad=dict(final,previous_target_sha256="b"*64)
        with self.assertRaises(ValueError):session.compare(ctx,prev,bad)
        bad=dict(final,device_restore_verified=True)
        with self.assertRaises(ValueError):session.compare(ctx,prev,bad)
        bad=dict(prev,binding="b"*64)
        with self.assertRaises(ValueError):session.compare(ctx,bad,final)

    def test_two_samples_must_match(self):
        ctx=self.finished()
        prev=self.target(ctx,"maintenance")
        probe=self.probe(self.dst,"normal",BOOT3)
        second=deepcopy(probe)
        second["processes"][0]["start_ticks"]+=1
        with self.assertRaisesRegex(ValueError,"observations changed"):
            self.target(ctx,"normal",probe,previous=prev,second=second)

    def test_archive_binding_checked_before_mutation(self):
        ctx=self.context()
        wrong=dict(ctx,archives=(MAC,ctx["archives"][1],"a"*64))
        with self.assertRaisesRegex(ValueError,"identity changed after preflight"):
            session.rehearse(wrong,"finish")
        self.assertEqual(journal.status(self.workspace)["model_position"],"source")

    def test_private_target_report_roundtrip(self):
        ctx=self.finished()
        result=self.target(ctx,"maintenance")
        path=self.root/"target-maintenance.json"
        service.transfer.write_report(path,result)
        self.assertEqual(session.read_target(ctx,path,"maintenance"),result)
        self.assertEqual(path.stat().st_mode&0o077,0)

if __name__=="__main__":
    unittest.main()
