"""Offline checks for the owner-operated no-dock experiment."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest

from tools import no_dock_experiment as nd

MAC="02:00:00:00:00:01"
BOOT="12345678-1234-1234-1234-123456789abc"
COORD = """import time
READ_ERRORS=(OSError,ValueError,TypeError,IndexError,KeyError)
class Coordinator:
    def _poll(self):
        raw={"run_state":self.device.props["run_state"]}
        data={"firmware":"3.5.3_0017"}
"""+nd.COORD_ANCHOR+"""        return data
    async def _async_update_data(self):
        return self._poll()
"""
VAC="""class Vacuum:
    async def async_send_command(self,command,params=None,**kwargs):
        return None
"""

class Device:
    def __init__(self):
        self.props={"sw_info":"3.5.3_0017","run_state":0,"err_state":0,
                    "battary_life":80,"remember_map":1,"is_charge":1,"has_newmap":1}
        self.calls=[]
        self.reply=["ok"]
    def send(self,name,params,retry_count):
        self.calls.append((name,params,retry_count))
        if name=="get_prop":return [self.props[params[0]]]
        if name=="set_newmap":return self.reply
        raise AssertionError(name)
    def saves(self):return [c for c in self.calls if c[0]=="set_newmap"]

class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.work=self.root/"viomi-map-manager"
        self.work.mkdir(mode=0o700)
        a,b,changed=nd.patched_sources(COORD,VAC)
        self.assertTrue(changed)
        ns={}
        exec(compile(a,"coordinator.py","exec"),ns)
        self.c=ns["Coordinator"]()
        self.c.slow={}
        self.c.device=Device()
        self.c.hass=SimpleNamespace(config=SimpleNamespace(path=lambda *p:str(self.root.joinpath(*p))))
        self.assertEqual(nd.patched_sources(a,b),(a,b,False))
    def test_idle_lease_and_expiry(self):
        self.assertIsNone(self.c._poll()["has_newmap"])
        self.assertEqual(self.c.device.calls,[])
        with nd.Lease(self.work,"pietro",False) as lease:
            s=self.c._poll()
            self.assertEqual(s["has_newmap"],1)
            self.assertEqual(s["no_dock_is_charge"],1)
            self.assertEqual(s["no_dock_run_state"],0)
            with self.assertRaises(ValueError):
                self.c._no_dock_accept_waiting_map(lease.data["nonce"],1)
            self.assertEqual(self.c.device.saves(),[])
            os.utime(lease.path,(time.time()-200,time.time()-200))
            n=len(self.c.device.calls)
            self.assertIsNone(self.c._poll()["has_newmap"])
            self.assertEqual(len(self.c.device.calls),n)
        self.assertFalse((self.work/nd.LEASE_NAME).exists())
    def test_guard_rejects_nonmatching_properties(self):
        with nd.Lease(self.work,"pietro",True) as lease:
            for prop,value in (("has_newmap",0),("has_newmap",2),("run_state",3),
                               ("is_charge",0),("battary_life",29),
                               ("remember_map",0),("err_state",99),("err_state",2102),("sw_info","other")):
                old=self.c.device.props[prop]
                self.c.device.props[prop]=value
                with self.subTest(prop=prop,value=value),self.assertRaises(ValueError):
                    self.c._no_dock_accept_waiting_map(lease.data["nonce"],1)
                self.c.device.props[prop]=old
            with self.assertRaises(ValueError):
                self.c._no_dock_accept_waiting_map("0"*24,1)
            self.assertEqual(self.c.device.saves(),[])
    def test_single_accept_and_no_retry_on_unknown_ack(self):
        self.c.device.reply=["unexpected"]
        with nd.Lease(self.work,"pietro",True) as lease:
            nonce=lease.data["nonce"]
            with self.assertRaisesRegex(ValueError,"outcome uncertain"):
                self.c._no_dock_accept_waiting_map(nonce,1)
            with self.assertRaises(FileExistsError):
                self.c._no_dock_accept_waiting_map(nonce,1)
            self.assertEqual(self.c.device.saves(),[("set_newmap",[1],0)])
            self.assertTrue((self.work/("no-dock-save-"+nonce+".intent")).is_file())
    def test_prepare_preserves_rollback_and_is_idempotent(self):
        d=self.root/"custom_components"/"xiaomi_viomi"
        d.mkdir(parents=True)
        a=d/"coordinator.py";b=d/"vacuum.py"
        a.write_text(COORD);b.write_text(VAC)
        nd.prepare(self.root)
        backups=list(self.work.glob("no-dock-backup-*"))
        self.assertEqual(len(backups),1)
        self.assertEqual((backups[0]/a.name).read_text(),COORD)
        self.assertEqual((backups[0]/b.name).read_text(),VAC)
        aa=a.read_bytes();bb=b.read_bytes()
        nd.prepare(self.root)
        self.assertEqual((a.read_bytes(),b.read_bytes()),(aa,bb))
        self.assertEqual(len(list(self.work.glob("no-dock-backup-*"))),1)
    def test_wrong_anchor_refused(self):
        with self.assertRaises(ValueError):
            nd.patched_sources(COORD.replace(nd.COORD_ANCHOR,""),VAC)

class ObserveTests(unittest.TestCase):
    def test_real_shell_partial_and_empty(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for d in ("sys/class/net/wlan0","proc/sys/kernel/random","mnt/UDISK/log","mnt/UDISK/config"):
                (root/d).mkdir(parents=True)
            (root/"sys/class/net/wlan0/address").write_text(MAC+"\n")
            (root/"proc/sys/kernel/random/boot_id").write_text(BOOT+"\n")
            files={"log/unfinished_carto_slam.data":b"partial",
                   "log/scheme_data.info123":b"scheme",
                   "log/resume_data.info":b"resume",
                   "config/memory_map_specail.ini":b""}
            for name,data in files.items():(root/"mnt/UDISK"/name).write_bytes(data)
            script=nd.observation_script(MAC,fixture_root=root)
            raw=subprocess.run(["sh"],input=script,capture_output=True,check=True).stdout
            self.assertEqual(nd.parse_observation(raw),(BOOT,files))
            with self.assertRaises(ValueError):nd.parse_observation(raw[:-1])
            with self.assertRaises(ValueError):nd.parse_observation(raw.replace(b"F\tlog/resume_data.info\t6\n",b"F\tlog/resume_data.info\t7\n"))
            for name in files:(root/"mnt/UDISK"/name).unlink()
            raw=subprocess.run(["sh"],input=script,capture_output=True,check=True).stdout
            self.assertEqual(nd.parse_observation(raw),(BOOT,{}))
            (root/"mnt/UDISK/log/resume_data.info").symlink_to(root/"proc/sys/kernel/random/boot_id")
            self.assertNotEqual(subprocess.run(["sh"],input=script,capture_output=True).returncode,0)
    def status(self,run=0,flag=1,sample=1000,state="idle",battery=80,changed="idle-start",now=None,charge=1):
        a={"no_dock_probe_active":True,"firmware":"3.5.3_0017","remember_map":"on",
           "error_code":0,"battery_level":battery,"no_dock_run_state":run,
           "has_newmap":flag,"no_dock_is_charge":charge,
           "no_dock_core_sampled_at":sample,"no_dock_waiting_sampled_at":sample,
           "no_dock_charge_sampled_at":sample}
        return nd.extract_status({"state":state,"last_changed":changed,"attributes":a},
                                 now=sample if now is None else now)
    def test_pending_requires_observed_clean_and_two_distinct_idle_samples(self):
        p=nd.Pending()
        self.assertFalse(p.update(self.status()))
        self.assertFalse(p.update(self.status(run=3,flag=0,state="cleaning")))
        self.assertFalse(p.update(self.status(run=4,flag=1,state="returning")))
        self.assertFalse(p.update(self.status(sample=1001)))
        self.assertFalse(p.update(self.status(sample=1001)))
        self.assertTrue(p.update(self.status(sample=1002)))
        self.assertFalse(p.update(self.status(sample=1003,changed="new-idle")))
        self.assertFalse(p.update(self.status(sample=1004,now=1060)))
    def test_battery_guard_and_idle_eligibility(self):
        self.assertTrue(nd.battery_pause_due(self.status(run=4,state="returning",battery=30),30))
        self.assertFalse(nd.battery_pause_due(self.status(run=3,state="cleaning",battery=30,now=1100),30))
        self.assertFalse(nd.battery_pause_due(self.status(run=3,state="cleaning",battery=29,charge=0),30))
        self.assertFalse(nd.eligible_idle(self.status(battery=29)))
        self.assertTrue(nd.eligible_idle(self.status()))
        self.assertFalse(nd.eligible_idle(self.status(charge=0)))
    def test_returning_2102_is_pause_only_not_save_eligible(self):
        returning=self.status(run=4,flag=1,state="returning",battery=35)
        returning["error_code"]=2102
        self.assertTrue(nd.battery_pause_due(returning,35))
        self.assertTrue(nd.waiting_pause_due(returning,True))
        self.assertFalse(nd.waiting_pause_due(returning,False))
        self.assertFalse(nd.eligible_idle(returning))
        wrong=dict(returning,state="idle",run_state=0)
        self.assertFalse(nd.eligible_idle(wrong))
        self.assertFalse(nd.battery_pause_due(wrong,35))
        self.assertFalse(nd.waiting_pause_due(wrong,True))
        for bad in (dict(returning,error_code=501),dict(returning,error_code=None),
                    dict(returning,run_state=None),dict(returning,is_charge=0),
                    dict(returning,has_newmap=0)):
            self.assertFalse(nd.waiting_pause_due(bad,True))
        self.assertFalse(nd.battery_pause_due(dict(returning,error_code=501),35))
        self.assertFalse(nd.battery_pause_due(dict(returning,state="cleaning",run_state=3),35))

if __name__=="__main__":
    unittest.main()
