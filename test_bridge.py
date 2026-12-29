"""
Tests for the laptop <-> NAO bridge. No robot needed.

    python3 -m unittest discover -s tests -v
"""
import os
import socket
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "vision"))
sys.path.insert(0, os.path.join(ROOT, "nao"))

import coach_bridge_box as box          # noqa: E402
import protocol as P                    # noqa: E402
from nao_bridge import NaoBridge        # noqa: E402


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class Recorder:
    def __init__(self):
        self.items = []
        self.lock = threading.Lock()

    def __call__(self, *args):
        with self.lock:
            self.items.append(args)

    def snapshot(self):
        with self.lock:
            return list(self.items)


class ProtocolTests(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(P.decode(P.encode(P.REP_DONE, 3)), (P.REP_DONE, [3]))
        self.assertEqual(P.decode(P.encode(P.START, P.BICEP_CURL, 8)),
                         (P.START, [P.BICEP_CURL, 8]))
        self.assertEqual(P.decode(b"person_found\r\n"), (P.PERSON_FOUND, []))

    def test_bad_messages(self):
        for bad in [b"", b"DANCE", b"REP_DONE", b"REP_DONE two", b"REP_DONE -1",
                    b"START squats 5", b"\xff\xfe"]:
            with self.assertRaises(P.ProtocolError, msg=bad):
                P.decode(bad)
        with self.assertRaises(P.ProtocolError):
            P.encode(P.REP_WRONG, "two words")

    def test_box_copy_matches_protocol(self):
        # the Choregraphe box keeps its own copy of the names: they must agree
        self.assertEqual(box.ARG_COUNT, P.ARG_COUNT)
        self.assertEqual(tuple(box.EXERCISES), tuple(P.EXERCISES))
        self.assertEqual(tuple(box.HINTS), tuple(P.HINTS))
        self.assertEqual(tuple(box.LAPTOP_TO_NAO), tuple(P.LAPTOP_TO_NAO))
        self.assertEqual(box.DEFAULT_PORT, P.DEFAULT_PORT)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.messages = Recorder()
        self.connects = Recorder()
        self.disconnects = Recorder()
        self.server = box.BridgeServer(port=0, host="127.0.0.1", timeout=1.5,
                                       on_message=self.messages,
                                       on_connect=self.connects,
                                       on_disconnect=self.disconnects)
        self.server.start()
        self.starts = Recorder()
        self.stops = Recorder()
        self.client = NaoBridge("127.0.0.1", self.server.port, on_start=self.starts,
                                on_stop=self.stops, ping_every=0.3, retry_max=0.3)

    def tearDown(self):
        self.client.close()
        self.server.stop()

    def connect(self):
        self.client.start()
        self.assertTrue(self.client.wait_connected(3))
        self.assertTrue(wait_for(lambda: self.server.is_connected))

    def test_all_laptop_messages_reach_nao(self):
        self.connect()
        self.client.person_found()
        self.client.rep_done(1)
        self.client.rep_wrong("higher")
        self.client.rep_done(2)
        self.client.set_done(2)
        self.client.person_lost()
        expected = [("PERSON_FOUND", []), ("REP_DONE", [1]), ("REP_WRONG", ["higher"]),
                    ("REP_DONE", [2]), ("SET_DONE", [2]), ("PERSON_LOST", [])]
        self.assertTrue(wait_for(lambda: len(self.messages.snapshot()) == 6))
        self.assertEqual(self.messages.snapshot(), expected)
        self.assertEqual(len(self.connects.snapshot()), 1)

    def test_start_and_stop_reach_laptop(self):
        self.connect()
        self.server.start_exercise("shoulder_press", 5)
        self.assertTrue(wait_for(lambda: self.starts.snapshot() == [("shoulder_press", 5)]))
        self.assertEqual(self.client.exercise, ("shoulder_press", 5))
        self.server.stop_exercise()
        self.assertTrue(wait_for(lambda: len(self.stops.snapshot()) == 1))
        self.assertIsNone(self.client.exercise)
        with self.assertRaises(ValueError):
            self.server.start_exercise("squats", 5)

    def test_presence_only_sent_on_change(self):
        self.connect()
        for _ in range(5):
            self.client.person_found()
        self.client.rep_done(1)
        self.assertTrue(wait_for(lambda: len(self.messages.snapshot()) == 2))
        time.sleep(0.2)
        self.assertEqual(self.messages.snapshot(), [("PERSON_FOUND", []), ("REP_DONE", [1])])

    def test_heartbeat_keeps_link_alive_and_gets_pong(self):
        self.connect()
        time.sleep(2.5)      # longer than the 1.5 s server timeout
        self.assertTrue(self.server.is_connected)
        self.assertTrue(self.client.connected)
        self.assertIsNotNone(self.client.last_pong)
        self.assertEqual(self.disconnects.snapshot(), [])

    def test_silent_laptop_is_dropped_after_timeout(self):
        raw = socket.create_connection(("127.0.0.1", self.server.port))
        try:
            self.assertTrue(wait_for(lambda: self.server.is_connected))
            self.assertTrue(wait_for(lambda: len(self.disconnects.snapshot()) == 1, 4))
            self.assertIn("no message", self.disconnects.snapshot()[0][0])
        finally:
            raw.close()

    def test_bad_lines_are_ignored(self):
        raw = socket.create_connection(("127.0.0.1", self.server.port))
        try:
            raw.sendall(b"DANCE\nREP_DONE x\n\xff\xff\nREP_DONE 4\n" + b"A" * 1000 + b"\nSET_DONE 4\n")
            self.assertTrue(wait_for(lambda: len(self.messages.snapshot()) == 2))
            self.assertEqual(self.messages.snapshot(), [("REP_DONE", [4]), ("SET_DONE", [4])])
            self.assertTrue(self.server.is_connected)
        finally:
            raw.close()

    def test_laptop_reconnects_after_nao_restarts(self):
        self.connect()
        self.client.person_found()
        self.assertTrue(wait_for(lambda: len(self.messages.snapshot()) == 1))
        port = self.server.port
        self.server.stop()
        self.assertTrue(wait_for(lambda: not self.client.connected, 3))

        # NAO behaviour restarted: new server on the same port
        again = Recorder()
        self.server = box.BridgeServer(port=port, host="127.0.0.1", timeout=1.5, on_message=again)
        self.server.start()
        self.assertTrue(self.client.wait_connected(5))
        # presence is re-sent so the new state machine knows someone is there
        self.assertTrue(wait_for(lambda: again.snapshot() == [("PERSON_FOUND", [])]))

    def test_nao_resends_current_exercise_when_laptop_reconnects(self):
        self.connect()
        self.server.start_exercise("bicep_curl", 8)
        self.assertTrue(wait_for(lambda: len(self.starts.snapshot()) == 1))
        self.client.close()     # vision script crashed and was restarted
        self.client = NaoBridge("127.0.0.1", self.server.port, on_start=self.starts,
                                ping_every=0.3, retry_max=0.3)
        self.client.start()
        self.assertTrue(self.client.wait_connected(3))
        self.assertTrue(wait_for(lambda: len(self.starts.snapshot()) == 2))
        self.assertEqual(self.client.exercise, ("bicep_curl", 8))

    def test_new_connection_replaces_stuck_one(self):
        stuck = socket.create_connection(("127.0.0.1", self.server.port))
        try:
            self.assertTrue(wait_for(lambda: self.server.is_connected))
            self.connect()      # the real client takes over at once, without waiting for the timeout
            self.client.rep_done(1)
            self.assertTrue(wait_for(lambda: self.messages.snapshot() == [("REP_DONE", [1])]))
            self.assertEqual(self.disconnects.snapshot(), [])
        finally:
            stuck.close()

    def test_sending_while_disconnected_does_not_crash(self):
        self.assertFalse(self.client.rep_done(1))
        self.assertFalse(self.server.send("PONG"))

    def test_latency_under_half_a_second(self):
        self.connect()
        times = []
        for n in range(1, 21):
            sent = time.perf_counter()
            self.client.rep_done(n)
            self.assertTrue(wait_for(lambda: len(self.messages.snapshot()) == n))
            times.append(time.perf_counter() - sent)
        print("\n    REP_DONE delivery on localhost: max %.1f ms, mean %.1f ms"
              % (max(times) * 1000, sum(times) / len(times) * 1000))
        self.assertLess(max(times), 0.5)


class BoxTests(unittest.TestCase):
    """Runs the Choregraphe box class with fake Choregraphe pieces."""

    def make_box(self, port):
        b = box.MyClass()
        outputs = Recorder()
        for name in ("connected", "disconnected", "personFound", "personLost",
                     "repDone", "repWrong", "setDone"):
            setattr(b, name, (lambda n: lambda *a: outputs(n, *a))(name))
        b.getParameter = lambda name: {"Port": port, "Timeout": 2.0}[name]
        logs = Recorder()
        b.logger = type("L", (), {"info": staticmethod(logs)})()
        return b, outputs, logs

    def test_box_outputs(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        b, outputs, _ = self.make_box(port)
        b.onLoad()
        b.onInput_onStart()
        client = NaoBridge("127.0.0.1", port, ping_every=0.3)
        starts = Recorder()
        client.on_start = starts
        try:
            client.start()
            self.assertTrue(client.wait_connected(3))
            client.person_found()
            client.rep_done(1)
            client.rep_wrong("elbows_in")
            client.set_done(1)
            self.assertTrue(wait_for(lambda: len(outputs.snapshot()) == 5))
            self.assertEqual(outputs.snapshot(), [("connected",), ("personFound",), ("repDone", 1),
                                                  ("repWrong", "elbows_in"), ("setDone", 1)])
            b.onInput_startExercise("lateral_raise 6")
            self.assertTrue(wait_for(lambda: starts.snapshot() == [("lateral_raise", 6)]))
            b.onInput_startExercise("nonsense")        # logged, does not crash
        finally:
            client.close()
            b.onUnload()
        # the port is free again after onUnload
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))


if __name__ == "__main__":
    unittest.main(verbosity=2)
