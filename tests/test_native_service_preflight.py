"""Synthetic service preflight, actual POSIX shell fixtures, and reboot transitions."""
from copy import deepcopy
import io
import tarfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import native_service_preflight as service
from tools import native_capture as capture
from test_native_floors import make_archive,MAC,BOOT

BOOT2="12345678-1234-1234-1234-123456789abd"
BOOT3="12345678-1234-1234-1234-123456789abe"

class Clock:
    def __init__(self):self.now=0
    def mono(self):return self.now
    def sleep(self,delay):self.now+=delay

class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.source=self.root/"source.zip"
        make_archive(self.source)
        self.ref=service.reference(self.source,MAC)
        self.files=dict(self.ref["map_files"],**{h:{"bytes":7,"sha256":"a"*64} for h in service.HINTS})
        self.files[service.MANAGER]=dict(service.MANAGER_REFERENCE)
        self.normal={"boot_id":BOOT,"autostart_enabled":True,"files":deepcopy(self.files),
                     "processes":[{"name":n,"pid":100+i,"start_ticks":500+i,"ppid":1 if n=="Monitor" else 100,"state":"S"}
                                  for i,n in enumerate(service.NORMAL_REQUIRED)]}
        self.maintenance={"boot_id":BOOT2,"autostart_enabled":False,"files":deepcopy(self.files),
                          "processes":[]}
        self.clock=Clock()
        self.ha_calls=0

    def ha(self):self.ha_calls+=1

    def observe(self,probe,mode,previous=None,second=None):
        with patch.object(service,"read_probe",side_effect=[probe,probe if second is None else second]):
            return service.observe(["fixture"],self.ref,mode,previous=previous,
                     check_ha=self.ha,sleep=self.clock.sleep,mono=self.clock.mono)

    def prior(self):
        report=self.observe(self.normal,"normal")
        report["observed_at"]=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
        return report

    def encode(self,probe,extra=None):
        _,files=service.transfer.inspect.read_snapshot(self.source)
        payload={"mnt/UDISK/"+n:v for n,v in files.items()}
        payload.update({name:b"fixture" for name in service.HINTS})
        payload[service.MANAGER]=b"synthetic manager"
        lines=["VIOMI-SERVICE-3","B\t"+probe["boot_id"],"A\t"+str(int(probe["autostart_enabled"]))]
        lines.extend("F\t%s\t%d"%(n,len(v)) for n,v in payload.items())
        lines.extend("P\t%s\t%d\t%d\t%d\t%s"%(p["name"],p["pid"],p["start_ticks"],p["ppid"],p["state"]) for p in probe["processes"])
        buffer=io.BytesIO()
        with tarfile.open(fileobj=buffer,mode="w",format=tarfile.USTAR_FORMAT) as z:
            for n,data in payload.items():
                m=tarfile.TarInfo(n);m.size=len(data)
                z.addfile(m,io.BytesIO(data))
            if extra is not None:
                z.addfile(extra)
        return ("\n".join(lines+["END"])+"\n").encode()+buffer.getvalue()+service.TRAILER_PREFIX+probe["boot_id"].encode()+b"\n"

    def test_normal_maintenance_normal_same_archive_chain(self):
        normal=self.prior()
        self.assertEqual(normal["transition"],"initial_normal")
        self.assertEqual(self.ha_calls,2)
        isolated=self.observe(self.maintenance,"maintenance",normal)
        self.assertEqual(self.ha_calls,2)
        self.assertTrue(isolated["known_processes_absent"])
        self.assertEqual(isolated["transition"],"normal_to_maintenance")
        isolated["observed_at"]=(datetime.now(timezone.utc)-timedelta(seconds=30)).isoformat()
        returned=deepcopy(self.normal);returned["boot_id"]=BOOT3
        end=self.observe(returned,"normal",isolated)
        self.assertEqual(self.ha_calls,4)
        self.assertEqual(end["transition"],"maintenance_to_normal")
        for r in (normal,isolated,end):
            for flag in service.FLAGS:self.assertIs(r[flag],False)

    def test_reject_maintenance_without_prior_normal_and_reused_boot(self):
        with self.assertRaisesRegex(ValueError,"previous normal"):
            self.observe(self.maintenance,"maintenance")
        normal=self.prior()
        bad=dict(self.maintenance,boot_id=BOOT)
        with self.assertRaisesRegex(ValueError,"New boot"):
            self.observe(bad,"maintenance",normal)
        with self.assertRaisesRegex(ValueError,"opposite"):
            self.observe(self.normal,"normal",normal)

    def test_reject_process_or_autostart_mismatch(self):
        prior=self.prior()
        for bad in (dict(self.maintenance,autostart_enabled=True),
                    dict(self.maintenance,processes=self.normal["processes"])):
            with self.assertRaisesRegex(ValueError,"still present"):
                self.observe(bad,"maintenance",prior)
        bad=deepcopy(self.normal)
        bad["processes"].pop()
        with self.assertRaisesRegex(ValueError,"layout not confirmed"):
            self.observe(bad,"normal")
        bad=deepcopy(self.normal)
        bad["processes"].append({"name":"upgrade","pid":88,"start_ticks":999,"ppid":100,"state":"S"})
        with self.assertRaisesRegex(ValueError,"layout not confirmed"):
            self.observe(bad,"normal")

    def test_reference_daemon_topology_and_sleeping_upgrade(self):
        normal=self.observe(self.normal,"normal")
        self.assertEqual(len(normal["probe"]["processes"]),6)
        for name,field,value in (
            ("Monitor","ppid",7),("upgrade","ppid",1),
            ("upgrade","state","R"),("RobotApp","state","Z"),
            ("AuxCtrl","start_ticks",400),
        ):
            with self.subTest(name=name,field=field,value=value):
                bad=deepcopy(self.normal)
                next(p for p in bad["processes"] if p["name"]==name)[field]=value
                with self.assertRaises(ValueError):
                    self.observe(bad,"normal")
        bad=deepcopy(self.normal)
        next(p for p in bad["processes"] if p["name"]=="upgrade")["state"]="R"
        with self.assertRaisesRegex(ValueError,"upgrade must be observed sleeping"):
            self.observe(self.normal,"normal",second=bad)

    def test_ordinary_scheduler_state_change_does_not_invalidate_identity(self):
        other=deepcopy(self.normal)
        next(p for p in other["processes"] if p["name"]=="RobotApp")["state"]="R"
        self.observe(self.normal,"normal",second=other)

    def test_process_identity_and_files_must_match_between_samples(self):
        other=deepcopy(self.normal)
        other["processes"][0]["start_ticks"]+=1
        with self.assertRaisesRegex(ValueError,"observations changed"):
            self.observe(self.normal,"normal",second=other)
        other=deepcopy(self.normal)
        other["files"][service.HINTS[0]]["sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"observations changed"):
            self.observe(self.normal,"normal",second=other)

    def test_exact_native_and_manager_fingerprints_and_config_continuity(self):
        for name in (service.MANAGER,next(iter(self.ref["map_files"]))):
            bad=deepcopy(self.normal)
            bad["files"][name]["sha256"]="f"*64
            with self.assertRaises(ValueError):
                self.observe(bad,"normal")
        prior=self.prior()
        other=deepcopy(self.maintenance)
        other["files"][service.HINTS[0]]["sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"changed across reboot"):
            self.observe(other,"maintenance",prior)

    def test_parser_refuses_unknown_duplicate_incomplete_and_remote_errors(self):
        raw=self.encode(self.normal)
        parsed=service.parse(raw,self.ref)
        with patch.object(service,"MANAGER_REFERENCE",parsed["files"][service.MANAGER]):
            service.verify_probe(parsed,self.ref,"normal")
        self.assertEqual(parsed["files"][service.HINTS[0]]["sha256"],capture.sha(b"fixture"))
        for bad in (raw[:-4],b"X\tunknown_map_candidate\n",
                    raw.replace(b"END\n",b"P\tunknown\t101\t999\t100\tS\nEND\n",1),
                    raw.replace(b"END\n",b"P\tMonitor\t100\t999\t1\tS\nEND\n",1),
                    raw.replace(b"A\t1",b"A\t2",1),
                    raw.replace(b"END\n",b"F\tfoo\t0\nEND\n",1),
                    raw.replace(service.TRAILER_PREFIX+BOOT.encode(),
                                service.TRAILER_PREFIX+BOOT2.encode(),1)):
            with self.subTest(bad=bad[:100]),self.assertRaises(ValueError):
                service.parse(bad,self.ref)
        extra=tarfile.TarInfo("unexpected")
        with self.assertRaises(ValueError):
            service.parse(self.encode(self.normal,extra),self.ref)
        duplicate=tarfile.TarInfo(next(iter(self.ref["map_files"])))
        with self.assertRaises(ValueError):
            service.parse(self.encode(self.normal,duplicate),self.ref)
        # Replacing an expected tar entry with a symlink is refused even
        # when the tar header size is zero and it is an empty marker.
        header,_,rest=raw.partition(b"END\n")
        trailer=service.TRAILER_PREFIX+BOOT.encode()+b"\n"
        tar=rest[:-len(trailer)]
        with tarfile.open(fileobj=io.BytesIO(tar),mode="r:") as old:
            buffer=io.BytesIO()
            with tarfile.open(fileobj=buffer,mode="w",format=tarfile.USTAR_FORMAT) as new:
                for m in old:
                    if m.name.endswith("memory_map_specail.ini"):
                        m=tarfile.TarInfo(m.name);m.type=tarfile.SYMTYPE;m.linkname="elsewhere"
                        new.addfile(m)
                    else:
                        new.addfile(m,old.extractfile(m))
        with self.assertRaises(ValueError):
            service.parse(header+b"END\n"+buffer.getvalue()+trailer,self.ref)

    def test_private_report_and_unqualified_claim_refusal(self):
        result=self.prior()
        path=self.root/"report.json"
        service.transfer.write_report(path,result)
        self.assertEqual(service.read_report(path,self.ref),result)
        self.assertEqual(path.stat().st_mode&0o077,0)
        for k,v in (("device_execution_allowed",True),("archive_sha256","b"*64),
                    ("device_mac","02:00:00:00:00:02"),("known_processes_absent",True)):
            with self.assertRaises(ValueError):
                service.verify_report(dict(result,**{k:v}),self.ref)

    def fixture_root(self):
        r=self.root/"fake"
        for name in ("mnt/UDISK/log","mnt/UDISK/config","etc/init.d","etc/rc.d",
                     "proc/sys/kernel/random","proc/1","sys/class/net/wlan0"):
            (r/name).mkdir(parents=True,exist_ok=True)
        (r/"sys/class/net/wlan0/address").write_text(MAC+"\n")
        (r/"proc/sys/kernel/random/boot_id").write_text(BOOT+"\n")
        (r/"proc/1/comm").write_text("init\n")
        _,files=service.transfer.inspect.read_snapshot(self.source)
        for name,data in files.items():(r/("mnt/UDISK/"+name)).write_bytes(data)
        for name in service.HINTS:(r/name).write_bytes(b"fixture")
        (r/service.MANAGER).write_bytes(b"synthetic manager")
        (r/"etc/rc.d/S90robotManager").symlink_to("../init.d/robotManager")
        for i,name in enumerate(service.NORMAL_REQUIRED):
            pid=str(100+i);p=r/"proc"/pid;p.mkdir()
            (p/"comm").write_text(name+"\n")
            # /proc stat starts at field 3 after ') '; starttime is field 22.
            (p/"stat").write_text(pid+" ("+name+") S "+str(1 if name=="Monitor" else 100)+" "+"0 "*17+str(500+i)+" 0\n")
        return r

    def shell_read(self,r):
        command=service.script(self.ref,_fixture_root=r)
        result=subprocess.run(["sh"],input=command,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors="replace"))
        return result.stdout

    def test_actual_shell_reference_and_refuse_unknown_inventory(self):
        r=self.fixture_root()
        probe=service.parse(self.shell_read(r),self.ref)
        self.assertTrue(probe["autostart_enabled"])
        self.assertEqual({p["name"]:p["start_ticks"] for p in probe["processes"]},
                         {n:500+i for i,n in enumerate(service.NORMAL_REQUIRED)})
        with patch.object(service,"MANAGER_REFERENCE",probe["files"][service.MANAGER]):
            service.verify_probe(probe,self.ref,"normal")
        (r/"mnt/UDISK/config/.unknown_map").write_bytes(b"unrelated private data")
        raw=self.shell_read(r)
        self.assertIn(b"X\tunknown_map_candidate",raw)
        self.assertNotIn(b".unknown_map",raw)
        self.assertNotIn(b"unrelated private data",raw)
        with self.assertRaisesRegex(ValueError,"unknown_map_candidate"):
            service.parse(raw,self.ref)

    def test_actual_shell_alternate_root_and_nonregular_file_and_wrong_link(self):
        r=self.fixture_root()
        (r/"data/log").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError,"alternate_map_root"):
            service.parse(self.shell_read(r),self.ref)
        (r/"data/log").rmdir()
        p=r/service.HINTS[0];p.unlink();p.symlink_to(r/service.MANAGER)
        with self.assertRaisesRegex(ValueError,"missing_or_nonregular_file"):
            service.parse(self.shell_read(r),self.ref)
        p.unlink();p.write_bytes(b"fixture")
        link=r/"etc/rc.d/S90robotManager";link.unlink();link.symlink_to("../init.d/missing")
        with self.assertRaisesRegex(ValueError,"autostart_target"):
            service.parse(self.shell_read(r),self.ref)

    def test_production_script_bounded_and_read_only(self):
        script=service.script(self.ref)
        self.assertLessEqual(len(script),4096)
        self.assertIn(b'[ "$(id -u)" = 0 ]',script)
        subprocess.run(["sh","-n"],input=script,check=True)
        self.assertNotIn(b"sha256sum",script)
        self.assertIn(b"tar -cf -",script)
        for forbidden in (b" reboot",b" disable",b" enable",b"kill ",b"mv ",b"rm ",b"tar -x"):
            self.assertNotIn(forbidden,script)

if __name__=="__main__":
    unittest.main()
