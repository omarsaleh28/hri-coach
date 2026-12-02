"""
Laptop side of the bridge (Python 3).

    from nao_bridge import NaoBridge

    bridge = NaoBridge("192.168.1.42",                     # NAO's IP (press its chest button)
                       on_start=lambda ex, reps: ...,     # NAO asked us to count an exercise
                       on_stop=lambda: ...)               # NAO asked us to stop counting
    bridge.start()                # connects in the background and keeps reconnecting
    bridge.person_found()
    bridge.rep_done(1)
    bridge.rep_wrong("higher")
    bridge.set_done(5)
    bridge.close()

Nothing here blocks: if NAO is not connected, messages are dropped (and
send methods return False), except the person present / absent state,
which is re-sent as soon as the connection comes back.
"""
import logging
import socket
import threading
import time

import protocol as P

log = logging.getLogger("nao_bridge")


class NaoBridge:
    def __init__(self, host, port=P.DEFAULT_PORT, on_start=None, on_stop=None,
                 on_connection=None, ping_every=2.0, retry_max=5.0):
        """
        host, port     where NAO's Coach Bridge box is listening
        on_start       called as on_start(exercise, target_reps)
        on_stop        called as on_stop()
        on_connection  called as on_connection(True/False) when the link changes
        ping_every     seconds between heartbeats (NAO's timeout is 6 s)
        retry_max      longest wait between reconnect attempts, in seconds
        """
        self.host = host
        self.port = port
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_connection = on_connection
        self.ping_every = ping_every
        self.retry_max = retry_max

        self.exercise = None          # (name, reps) NAO last asked for, or None
        self.last_pong = None         # time of the last PONG (for checking latency)
        self._person_present = None   # last presence state we were told
        self._sock = None
        self._send_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop = threading.Event()
        self._connected = threading.Event()
        self._thread = None

    # ---------------- lifecycle ----------------
    def start(self):
        """Start connecting in the background. Returns immediately."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="NaoBridge", daemon=True)
        self._thread.start()

    def wait_connected(self, timeout=None):
        """Block until connected (or timeout). Returns True if connected."""
        return self._connected.wait(timeout)

    @property
    def connected(self):
        return self._connected.is_set()

    def close(self):
        self._stop.set()
        self._drop("closed by us")
        if self._thread:
            self._thread.join(3)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    # ---------------- messages to NAO ----------------
    def person_found(self):
        """Someone is in front of the camera. Only sent when the state changes."""
        return self._set_presence(True)

    def person_lost(self):
        """Nobody in front of the camera. Only sent when the state changes."""
        return self._set_presence(False)

    def rep_done(self, count):
        return self._send(P.REP_DONE, int(count))

    def rep_wrong(self, hint):
        if hint not in P.HINTS:
            log.warning("unusual hint %r (NAO knows %s)", hint, ", ".join(P.HINTS))
        return self._send(P.REP_WRONG, hint)

    def set_done(self, count):
        return self._send(P.SET_DONE, int(count))

    # ---------------- internals ----------------
    def _set_presence(self, present):
        with self._state_lock:
            if self._person_present == present:
                return True
            self._person_present = present
            return self._send(P.PERSON_FOUND if present else P.PERSON_LOST)

    def _send(self, command, *args):
        data = P.encode(command, *args)       # raises ProtocolError on bad input
        sock = self._sock
        if sock is None:
            log.debug("not connected, dropped %s", data.strip())
            return False
        try:
            with self._send_lock:
                sock.sendall(data)
            return True
        except OSError as e:
            log.warning("send failed (%s), reconnecting", e)
            self._drop("send failed")
            return False

    def _run(self):
        wait = 0.5
        while not self._stop.is_set():
            try:
                sock = socket.create_connection((self.host, self.port), timeout=3)
            except OSError as e:
                log.info("cannot reach NAO at %s:%s (%s), retrying in %.1fs",
                         self.host, self.port, e, wait)
                self._stop.wait(wait)
                wait = min(wait * 2, self.retry_max)
                continue
            wait = 0.5
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(0.2)
            with self._state_lock:      # so presence is never sent twice
                self._sock = sock
                self._send(P.HELLO, "vision")
                if self._person_present is not None:       # re-send what NAO missed
                    self._send(P.PERSON_FOUND if self._person_present else P.PERSON_LOST)
            self._connected.set()
            log.info("connected to NAO at %s:%s", self.host, self.port)
            self._notify_connection(True)
            self._read_loop(sock)
            self._drop("connection lost")

    def _read_loop(self, sock):
        buffer = b""
        next_ping = time.monotonic()
        while not self._stop.is_set() and self._sock is sock:
            now = time.monotonic()
            if now >= next_ping:
                if not self._send(P.PING):
                    return
                next_ping = now + self.ping_every
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                return
            if not chunk:
                log.warning("NAO closed the connection")
                return
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                self._handle(line)
            if len(buffer) > 256:
                buffer = b""

    def _handle(self, line):
        try:
            command, args = P.decode(line)
        except P.ProtocolError as e:
            log.warning("ignored bad line from NAO %r: %s", line[:60], e)
            return
        if command == P.PONG:
            self.last_pong = time.monotonic()
        elif command == P.START:
            self.exercise = (args[0], args[1])
            log.info("NAO: start %s x%d", args[0], args[1])
            self._callback(self.on_start, args[0], args[1])
        elif command == P.STOP:
            self.exercise = None
            log.info("NAO: stop")
            self._callback(self.on_stop)

    def _drop(self, reason):
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        if self._connected.is_set():
            self._connected.clear()
            log.warning("disconnected from NAO (%s)", reason)
            self._notify_connection(False)

    def _notify_connection(self, up):
        self._callback(self.on_connection, up)

    @staticmethod
    def _callback(fn, *args):
        if fn is None:
            return
        try:
            fn(*args)
        except Exception:
            log.exception("error in bridge callback")
