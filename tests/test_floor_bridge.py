"""Synthetic archives, a private Unix socket, fake MiIO and a disposable shell tree."""
import importlib.util
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import floor_bridge as bridge, floor_transfer as ft, native_transfer_executor as fixture
from test_native_floors import make_archive, library, MAC, MID, BOOT

spec = importlib.util.spec_from_file_location("ops", Path(__file__).resolve().parents[1] /
                                            "custom_components/viomi_v8_local/operations.py")
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


class Robot:
    def __init__(self):
        self.calls = []
        self.ack = ["ok"]
        self.props = dict(sw_info="3.5.3_0017", run_state=5, err_state=0, is_charge=0,
                          has_map=1, remember_map=1, battary_life=75, is_mop=0, mop_type=0,
                          repeat_state=0)

    def info(self):
        return SimpleNamespace(mac_address=MAC, model="viomi.vacuum.v8")

    def send(self, name, payload, retry_count):
        self.calls.append((name, payload, retry_count))
        return self.ack


class Local(ft.Transfer):
    def sample(self):
        return ((self.boot, self.live),) * 2

    def run(self, lines):
        if any("echo on" in line for line in lines):
            return b"on" if self.enabled else b"off"
        return b""

    def verify(self, boot, files, mode, hints=None):
        assert self.boot == boot and self.live == files and self.enabled == (mode == "normal")
        return {}

    def reboot(self, old, enable):
        assert self.boot == old
        self.enabled = enable
        self.boot = ("1" if enable else "2") + old[1:]
        return self.boot


class TestBridge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for i, name in enumerate(("ground", "upper")):
            path = self.root/(name+".zip")
            make_archive(path, MID+i, bool(i))
            library.save(self.root, MAC, name, path, "rooms")
        self.tx = Local(self.root, MAC, [])
        self.tx.enabled, self.tx.boot = True, BOOT
        self.a, self.b = [ft.plan.slot_candidate(self.root, MAC, key)
                          for key in ("ground", "upper")]
        self.tx.live = self.a[1]
        self.states = ft.plan.states_for(self.a[1], self.b[1], ft.plan.make_plan(
            self.a[1], self.b[1], self.a[2], self.b[2]))
        self.worker = bridge.Bridge(self.root, self.tx, "192.0.2.1", "ground", False)
        self.robot = Robot()
        self.opsdir = self.root/"sock"
        self.opsdir.mkdir(mode=0o700)
        self.coord = SimpleNamespace(ops_root=self.opsdir, ops_host=self.worker.host,
                                     mac=MAC, device=self.robot)
        self.socket = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.socket.close)
        path = self.opsdir/"bridge.sock"
        self.socket.bind(str(path))
        path.chmod(0o600)
        self.socket.listen()

    def call(self, action="inspect", **overrides):
        def serve():
            conn, _ = self.socket.accept()
            with conn:
                bridge.respond(conn, self.worker)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        request = dict(user="tester", action=action, active="ground", floor="ground", rooms=[11],
                       ticket=getattr(self, "ticket", ""), confirmed=True)
        request.update(overrides)
        try:
            result = ops.operate(self.coord, request, lambda device, keys: device.props)
            if action == "inspect":
                self.ticket = result["ticket"]
            return result
        finally:
            thread.join(2)
            self.assertFalse(thread.is_alive())

    def test_room_command_single_use(self):
        self.assertEqual(self.call()["targets"], [])
        self.assertEqual(self.call("clean")["acknowledged"], [11])
        with self.assertRaises(ops.Refused):
            self.call("clean")
        self.assertEqual(self.robot.calls, [("set_mode_withroom", [0, 1, 1, 11], 1)])
        self.call()
        self.robot.ack = None
        with self.assertRaisesRegex(ops.Refused, "Unknown start"):
            self.call("clean")
        self.assertEqual(len(self.robot.calls), 2)

    def test_refusals(self):
        for kwargs in (dict(rooms=[]), dict(rooms=[11,11]), dict(rooms=[22]), dict(rooms=[True]),
                       dict(user="other"), dict(floor="upper")):
            self.call()
            with self.assertRaises(ops.Refused):
                self.call("clean", **kwargs)
        self.call()
        with self.assertRaises(ops.Refused):
            self.call("switch", floor="upper", rooms=[])
        self.call()
        self.tx.live = self.b[1]
        with self.assertRaises(ops.Refused):
            self.call("clean")
        self.assertFalse(self.robot.calls)
        self.assertFalse(self.tx.pending.exists())

    def test_fresh_miio_required(self):
        for key, value in (("remember_map",0), ("has_map",0), ("run_state",3),
                           ("is_charge",1), ("battary_life",20), ("sw_info","other"),
                           ("err_state",503), ("is_mop",1), ("repeat_state",1)):
            with patch.dict(self.robot.props, {key:value}), self.assertRaises(ops.Refused):
                ops.status(self.robot, MAC, True, lambda d,k:d.props, True)

    def shell(self, current, script, payload):
        root = fixture.make_fixture(self.root, current, MAC, self.tx.boot)
        self.assertLessEqual(len(script), ft.transport.MAX_SCRIPT)
        self.assertEqual(script.count(b"\ncd /\n"), 1)
        script = script.replace(b"\ncd /\n", b"\ntest -f .fixture\n").replace(
            b"df -k /mnt/UDISK", b"df -k mnt/UDISK")
        out = subprocess.run(["sh", "-c", script.decode()], input=payload, cwd=root,
                             capture_output=True, check=True, timeout=15)
        self.tx.live = {name:(root/"mnt/UDISK"/name).read_bytes()
                        for name in self.a[1].keys() | self.b[1].keys()
                        if (root/"mnt/UDISK"/name).exists()}
        return out.stdout

    def test_transfer_socket_to_shell(self):
        self.worker.allow_transfer = True
        self.assertEqual(self.call()["targets"], ["upper"])
        self.robot.props.update(run_state=0, is_charge=1)
        def exchange(ssh, script, payload, **kw):
            self.assertTrue(self.tx.pending.exists())
            self.assertFalse(self.tx.enabled)
            return self.shell(self.tx.live, script, payload)
        with patch.object(ft.transport, "ssh_exchange", exchange):
            self.assertEqual(self.call("switch", floor="upper", rooms=[]), {"switched":"upper"})
        self.assertTrue(self.tx.enabled)
        self.assertEqual(self.tx.live, self.b[1])
        self.assertFalse(self.tx.pending.exists())
        self.assertEqual(self.call()["active"], "upper")
        self.assertFalse(self.robot.calls)

    def test_rollback_all_partial_states(self):
        for index in range(1, len(self.states)):
            script, payload = ft.transaction(MAC, BOOT, self.states, index, 0)
            self.shell(self.states[index], script, payload)
            self.assertEqual(self.tx.live, self.a[1])

    def test_interruption_preserves_evidence(self):
        self.worker.allow_transfer = True
        self.call()
        self.robot.props.update(run_state=0, is_charge=1)
        with patch.object(ft.transport, "ssh_exchange", side_effect=TimeoutError), self.assertRaises(ops.Refused):
            self.call("switch", floor="upper", rooms=[])
        self.assertTrue(ops.pending(self.root))
        self.assertEqual(self.tx.journal()[1], self.states)
        self.tx.live = {"unexpected":b"unknown"}
        with self.assertRaises(ValueError):
            self.tx.complete("source")
        self.assertTrue(ops.pending(self.root))
