"""Binary transport, bounded input/output and generated scratch shell tests."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,call

from tools import native_ssh_transport as transport
from test_native_floors import MAC,BOOT

NONCE="a"*24

class TransportTests(unittest.TestCase):
    def probe_response(self,missing=()):
        lines=["VIOMI-TOOLS-1","B\t"+BOOT]
        lines.extend("T\t"+k+"\t"+("0" if k in missing else "1")
                     for k in transport.TOOLS+transport.OPTIONAL)
        lines.extend(["C\t"+("0" if "cmp" in missing else "1"),"END"])
        return ("\n".join(lines)+"\n").encode()

    def fixture(self,parent):
        root=Path(parent)
        for directory in ("tmp","sys/class/net/wlan0","proc/sys/kernel/random"):
            (root/directory).mkdir(parents=True)
        (root/"sys/class/net/wlan0/address").write_text(MAC+"\n")
        (root/"proc/sys/kernel/random/boot_id").write_text(BOOT+"\n")
        return root

    def test_binary_full_duplex_and_empty_input(self):
        data=bytes(range(256))*4096
        command=[sys.executable,"-c",
                 "import os; b=os.read(0,65536)\nwhile b:\n os.write(1,b); b=os.read(0,65536)"]
        # The child emits while consuming input; a sequential write/read
        # implementation can deadlock on pipe capacity.
        self.assertEqual(transport.exchange(command,data,max_reply=len(data),timeout=5),data)
        self.assertEqual(transport.exchange(["sh","-c","printf ok"],b"",max_reply=2,timeout=2),b"ok")

    def test_bounded_timeout_oversize_and_nonzero(self):
        with self.assertRaisesRegex(ValueError,"timed out"):
            transport.exchange([sys.executable,"-c","import time;time.sleep(2)"],
                               b"a"*65536,max_reply=16,timeout=.1)
        with self.assertRaisesRegex(ValueError,"size limit"):
            transport.exchange(["sh","-c","printf 12345"],b"",max_reply=4,timeout=2)
        with self.assertRaisesRegex(ValueError,"outcome uncertain"):
            transport.exchange(["sh","-c","exit 1"],b"",max_reply=4,timeout=2)
        with self.assertRaises(ValueError):
            transport.exchange(["sh"],b"",max_reply=0,timeout=1)

    def test_shell_argument_and_binary_stdin_separated(self):
        payload=b"\0\xff\n'\""
        script=b"printf 'a quoted value'; cat"
        with patch.object(transport,"exchange",return_value=b"ok") as run:
            self.assertEqual(transport.ssh_exchange(["ssh","root@192.0.2.10","sh -s"],
                    script,payload,max_reply=40,timeout=2),b"ok")
        args,data=run.call_args.args
        self.assertEqual(data,payload)
        self.assertEqual(args[:-1],["ssh","root@192.0.2.10"])
        self.assertEqual(subprocess.check_output(["sh","-c",args[-1]],input=data),
                         b"a quoted value"+payload)
        with self.assertRaises(ValueError):
            transport.ssh_exchange(["ssh","arbitrary"],script,payload,max_reply=40,timeout=2)

    def test_capability_probe_not_dependent_on_hash_or_stat(self):
        result=transport.parse_probe(self.probe_response(("sha256sum","stat")))
        self.assertTrue(result["required_commands_present"])
        self.assertTrue(result["cmp_equal_and_different"])
        self.assertFalse(result["tools"]["sha256sum"])
        self.assertFalse(result["native_map_write_tested"])
        result=transport.parse_probe(self.probe_response(("cmp",)))
        self.assertFalse(result["required_commands_present"])
        self.assertFalse(result["cmp_equal_and_different"])
        with self.assertRaises(ValueError):
            transport.parse_probe(self.probe_response().replace(b"T\tcmp\t1",b"T\tbad\t1"))
        with self.assertRaises(ValueError):
            transport.parse_probe(self.probe_response().replace(b"T\tcmp\t1",b"T\ttar\t1"))
        subprocess.run(["sh","-n"],input=transport.probe_script(MAC),check=True)

    def test_actual_scratch_tar_cmp_copy_rename_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            root=self.fixture(d)
            script=transport.scratch_script(MAC,BOOT,NONCE,_fixture_root=root)
            payload,data=transport.scratch_payload()
            raw=transport.exchange(["sh","-c",script.decode()],payload,
                                   max_reply=transport.PAYLOAD_SIZE+512,timeout=10)
            transport.verify_scratch(raw,BOOT,NONCE,data)
            self.assertEqual(list((root/"tmp").iterdir()),[])
            self.assertEqual((root/"proc/sys/kernel/random/boot_id").read_text(),BOOT+"\n")
            self.assertFalse((root/"mnt").exists())
            with self.assertRaises(ValueError):
                transport.verify_scratch(raw[:-1],BOOT,NONCE,data)

    def test_scratch_refuses_existing_path_and_boot_change(self):
        with tempfile.TemporaryDirectory() as d:
            root=self.fixture(d)
            existing=root/"tmp"/(".viomi-ssh-test-"+NONCE)
            existing.mkdir()
            (existing/"keep").write_text("unchanged")
            script=transport.scratch_script(MAC,BOOT,NONCE,_fixture_root=root)
            payload,_=transport.scratch_payload()
            with self.assertRaises(ValueError):
                transport.exchange(["sh","-c",script.decode()],payload,max_reply=32768,timeout=5)
            self.assertEqual((existing/"keep").read_text(),"unchanged")
            (root/"proc/sys/kernel/random/boot_id").write_text("different\n")
            with self.assertRaises(ValueError):
                transport.exchange(["sh","-c",script.decode()],payload,max_reply=32768,timeout=5)
            self.assertEqual((existing/"keep").read_text(),"unchanged")

    def test_scratch_roundtrip_requires_fresh_ha_and_second_probe(self):
        first=transport.parse_probe(self.probe_response(("sha256sum","stat")))
        calls=[]
        data=b"\x99"*transport.PAYLOAD_SIZE
        header=("VIOMI-SCRATCH-1\t"+BOOT+"\t"+NONCE+"\n").encode()
        footer=("\nVIOMI-SCRATCH-END\t"+NONCE+"\n").encode()
        with patch.object(transport,"scratch_payload",return_value=(b"tar",data)), \
             patch.object(transport.secrets,"token_hex",return_value=NONCE), \
             patch.object(transport,"ssh_exchange",return_value=header+data+footer) as sent, \
             patch.object(transport,"probe",return_value=first) as probe:
            result=transport.scratch_roundtrip(["fixture"],MAC,first,lambda:calls.append("ha"))
            self.assertTrue(result["scratch_roundtrip_verified"])
            self.assertEqual(calls,["ha","ha"])
            sent.assert_called_once();probe.assert_called_once()
        bad=dict(first,required_commands_present=False)
        with patch.object(transport,"ssh_exchange") as sent:
            with self.assertRaises(ValueError):
                transport.scratch_roundtrip(["fixture"],MAC,bad,lambda:None)
            sent.assert_not_called()

if __name__=="__main__":
    unittest.main()
