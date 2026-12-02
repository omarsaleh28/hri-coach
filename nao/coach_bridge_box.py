# -*- coding: utf-8 -*-
"""
"Coach Bridge" Choregraphe box  (runs ON NAO, Python 2.7)
==========================================================

Paste this whole file into a Python box in Choregraphe
(right-click the box > Edit box > then double-click to open the script).
It opens a TCP server on NAO. The laptop's vision program connects to it,
and every message from the laptop comes out of one of the box's outputs.

Create the box with EXACTLY these inputs, outputs and parameters
(right-click the box > Edit box):

  Inputs
    onStart        bang    starts the server (connect it to the behaviour start)
    onStop         bang    stops the server
    startExercise  string  e.g. "shoulder_press 5" -> tells the laptop to start counting
    stopExercise   bang    tells the laptop to stop counting

  Outputs
    connected      bang    laptop connected
    disconnected   bang    laptop lost (say "Give me a moment" here)
    personFound    bang    someone sat down in front of the camera
    personLost     bang    nobody in front of the camera for ~2 s
    repDone        number  a correct rep was done; value = reps so far
    repWrong       string  a rep was not right; value = hint
                           (higher, lower, both_arms, elbows_in, slower)
    setDone        number  the set is finished; value = reps counted

  Parameters
    Port           int     default 5005
    Timeout        double  default 6.0  seconds without any message
                                         before the laptop counts as lost

Every message is also raised as an ALMemory event called
"CoachBridge/<Command>" (e.g. "CoachBridge/RepDone"), which is handy for
debugging in the Memory Watcher and for "Subscribe to Event" boxes.

The BridgeServer class below does not depend on NAOqi, so it is also used
by nao/fake_nao.py and the tests on a normal laptop.
"""
from __future__ import print_function

import select
import socket
import threading
import time

DEFAULT_PORT = 5005
DEFAULT_TIMEOUT = 6.0

EXERCISES = ("shoulder_press", "lateral_raise", "bicep_curl")
HINTS = ("higher", "lower", "both_arms", "elbows_in", "slower")

# command -> number of arguments (must match vision/protocol.py)
ARG_COUNT = {
    "HELLO": 1, "PING": 0, "PONG": 0,
    "PERSON_FOUND": 0, "PERSON_LOST": 0,
    "REP_DONE": 1, "REP_WRONG": 1, "SET_DONE": 1,
    "START": 2, "STOP": 0,
}
LAPTOP_TO_NAO = ("HELLO", "PING", "PERSON_FOUND", "PERSON_LOST",
                 "REP_DONE", "REP_WRONG", "SET_DONE")
MAX_LINE = 256


def parse_line(line):
    """Turn one laptop line into (command, args). Returns None if invalid."""
    try:
        text = line.decode("utf-8") if isinstance(line, bytes) else line
    except UnicodeDecodeError:
        return None
    parts = text.strip().split()
    if not parts:
        return None
    # Python 2.7: turn unicode back into plain str, which NAOqi handles best
    parts = [p if isinstance(p, str) else p.encode("utf-8") for p in parts]
    command, args = parts[0].upper(), parts[1:]
    if command not in LAPTOP_TO_NAO or len(args) != ARG_COUNT[command]:
        return None
    if command in ("REP_DONE", "SET_DONE"):
        try:
            args[0] = int(args[0])
        except ValueError:
            return None
        if args[0] < 0:
            return None
    return command, args


class BridgeServer(object):
    """Small TCP server: one laptop at a time, one message per line.

    Callbacks (all optional) run on the server's own thread:
        on_connect(address)
        on_disconnect(reason)
        on_message(command, args)
        on_log(text)
    """

    def __init__(self, port=DEFAULT_PORT, timeout=DEFAULT_TIMEOUT, host="0.0.0.0",
                 on_connect=None, on_disconnect=None, on_message=None, on_log=None):
        self.host = host
        self.port = int(port)
        self.timeout = float(timeout)
        self.on_connect = on_connect
        self.on_disconnect = on_disconnect
        self.on_message = on_message
        self.on_log = on_log
        self._listener = None
        self._client = None
        self._send_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._running = threading.Event()
        self._thread = None
        self._current = None      # last START we sent, re-sent if the laptop reconnects

    # ---------- public ----------
    def start(self):
        if self._running.is_set():
            return
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((self.host, self.port))
        s.listen(1)
        self.port = s.getsockname()[1]   # real port if 0 was asked for (tests)
        self._listener = s
        self._running.set()
        self._thread = threading.Thread(target=self._run, name="CoachBridgeServer")
        self._thread.daemon = True
        self._thread.start()
        self._log("listening on port %d" % self.port)

    def stop(self):
        self._running.clear()
        self._close_client("server stopped", notify=False)
        if self._listener is not None:
            try:
                self._listener.close()
            except (socket.error, OSError):
                pass
            self._listener = None
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(2.0)
        self._thread = None

    @property
    def is_connected(self):
        return self._client is not None

    def start_exercise(self, exercise, reps):
        """Tell the laptop which exercise to count and the target reps."""
        if exercise not in EXERCISES:
            raise ValueError("unknown exercise: %s" % exercise)
        reps = int(reps)
        with self._state_lock:
            self._current = (exercise, reps)
            return self.send("START %s %d" % (exercise, reps))

    def stop_exercise(self):
        with self._state_lock:
            self._current = None
            return self.send("STOP")

    def send(self, line):
        """Send one line to the laptop. Returns False if nobody is connected."""
        client = self._client
        if client is None:
            return False
        data = (line.strip() + "\n").encode("utf-8")
        try:
            with self._send_lock:
                client.sendall(data)
            return True
        except (socket.error, OSError) as e:
            self._log("send failed: %s" % e)
            return False

    # ---------- internals ----------
    def _log(self, text):
        if self.on_log:
            try:
                self.on_log(text)
            except Exception:
                pass

    def _call(self, fn, *args):
        if fn is None:
            return
        try:
            fn(*args)
        except Exception as e:   # a bug in a callback must not kill the server
            self._log("callback error: %s" % e)

    def _run(self):
        pending = None
        while self._running.is_set():
            if pending is None:
                pending = self._accept(0.5)
                if pending is None:
                    continue
            conn, address = pending
            # _serve returns a NEW connection if the laptop reconnected
            # while the old one was still open (e.g. the script was restarted)
            pending = self._serve(conn, address)

    def _accept(self, wait):
        listener = self._listener
        if listener is None:
            return None
        try:
            ready = select.select([listener], [], [], wait)[0]
            if not ready:
                return None
            return listener.accept()
        except (socket.error, OSError, ValueError):
            return None

    def _serve(self, conn, address):
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with self._state_lock:   # so a START sent right now is not sent twice
            self._client = conn
            self.send("HELLO nao")
            if self._current is not None:   # laptop came back mid-exercise
                self.send("START %s %d" % self._current)
        self._log("laptop connected from %s:%d" % address)
        self._call(self.on_connect, address)

        buffer = b""
        last_heard = time.time()
        reason = "laptop closed the connection"
        replacement = None
        while self._running.is_set():
            if time.time() - last_heard > self.timeout:
                reason = "no message for %.0f s" % self.timeout
                break
            listener = self._listener
            watch = [conn] + ([listener] if listener is not None else [])
            try:
                ready = select.select(watch, [], [], 0.2)[0]
            except (socket.error, OSError, ValueError):
                reason = "socket error"
                break
            if not ready:
                continue
            if listener is not None and listener in ready:
                replacement = self._accept(0)
                if replacement is not None:
                    reason = "replaced by a new connection"
                    break
            if conn not in ready:
                continue
            try:
                chunk = conn.recv(4096)
            except (socket.error, OSError) as e:
                reason = "socket error: %s" % e
                break
            if not chunk:
                break
            last_heard = time.time()
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                self._handle(line)
            if len(buffer) > MAX_LINE:     # garbage with no newline
                self._log("dropping over-long line")
                buffer = b""
        if self._client is conn:
            # no "disconnected" output when a new laptop connection takes over
            self._close_client(reason, notify=self._running.is_set() and replacement is None)
        elif replacement is not None:
            try:
                conn.close()
            except (socket.error, OSError):
                pass
        return replacement

    def _handle(self, line):
        parsed = parse_line(line)
        if parsed is None:
            if line.strip():
                self._log("ignored bad line: %r" % line[:60])
            return
        command, args = parsed
        if command == "PING":
            self.send("PONG")
            return
        if command == "HELLO":
            return
        self._call(self.on_message, command, args)

    def _close_client(self, reason, notify=True):
        conn, self._client = self._client, None
        if conn is None:
            return
        try:
            conn.close()
        except (socket.error, OSError):
            pass
        self._log("laptop disconnected (%s)" % reason)
        if notify:
            self._call(self.on_disconnect, reason)


# ======================================================================
# Choregraphe box. Choregraphe defines GeneratedClass and ALProxy for us;
# the fallbacks below only let this file be imported on a laptop.
# ======================================================================
try:
    GeneratedClass
except NameError:
    GeneratedClass = object

try:
    ALProxy
except NameError:
    ALProxy = None


# command -> (box output name, ALMemory event name)
OUTPUTS = {
    "PERSON_FOUND": ("personFound", "CoachBridge/PersonFound"),
    "PERSON_LOST": ("personLost", "CoachBridge/PersonLost"),
    "REP_DONE": ("repDone", "CoachBridge/RepDone"),
    "REP_WRONG": ("repWrong", "CoachBridge/RepWrong"),
    "SET_DONE": ("setDone", "CoachBridge/SetDone"),
}


class MyClass(GeneratedClass):
    def __init__(self):
        GeneratedClass.__init__(self)
        self.server = None
        self.memory = None

    def onLoad(self):
        try:
            self.memory = ALProxy("ALMemory") if ALProxy else None
        except Exception:
            self.memory = None

    def onUnload(self):
        # IMPORTANT: always free the port, or the next run fails with
        # "Address already in use".
        if self.server is not None:
            self.server.stop()
            self.server = None

    # ----- inputs -----
    def onInput_onStart(self):
        if self.server is not None:
            return
        port = self._param("Port", DEFAULT_PORT)
        timeout = self._param("Timeout", DEFAULT_TIMEOUT)
        self.server = BridgeServer(
            port=port, timeout=timeout,
            on_connect=self._on_connect,
            on_disconnect=self._on_disconnect,
            on_message=self._on_message,
            on_log=self._log)
        try:
            self.server.start()
        except Exception as e:
            self._log("could not start server on port %s: %s" % (port, e))
            self.server = None

    def onInput_onStop(self):
        self.onUnload()

    def onInput_startExercise(self, p):
        # p looks like "shoulder_press 5"
        if self.server is None:
            self._log("startExercise ignored: server not started")
            return
        try:
            exercise, reps = str(p).split()
            self.server.start_exercise(exercise, int(reps))
        except Exception as e:
            self._log("bad startExercise value %r: %s" % (p, e))

    def onInput_stopExercise(self):
        if self.server is not None:
            self.server.stop_exercise()

    # ----- server callbacks -----
    def _on_connect(self, address):
        self._raise("CoachBridge/Connected", "%s" % address[0])
        self.connected()

    def _on_disconnect(self, reason):
        self._raise("CoachBridge/Disconnected", reason)
        self.disconnected()

    def _on_message(self, command, args):
        if command not in OUTPUTS:
            return
        output_name, event = OUTPUTS[command]
        value = args[0] if args else 1
        self._raise(event, value)
        output = getattr(self, output_name)
        if args:
            output(args[0])
        else:
            output()

    # ----- helpers -----
    def _param(self, name, default):
        try:
            return self.getParameter(name)
        except Exception:
            return default

    def _raise(self, event, value):
        if self.memory is not None:
            try:
                self.memory.raiseEvent(event, value)
            except Exception:
                pass

    def _log(self, text):
        try:
            self.logger.info(text)
        except Exception:
            print("[CoachBridge] " + text)
