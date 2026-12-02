#!/usr/bin/env python3
"""
Pretend to be the vision system, from the keyboard.

Use this to test the Choregraphe state machine on the real NAO before the
MediaPipe code is ready (or to test fake_nao.py on one laptop).

    python3 vision/fake_vision.py --host <NAO_IP>
    python3 vision/fake_vision.py --host 127.0.0.1     # with nao/fake_nao.py

Keys (type then Enter):
    f            person found
    l            person lost
    r            one correct rep
    w <hint>     wrong rep   (higher, lower, both_arms, elbows_in, slower)
    d            set done
    auto         when NAO has sent START: play a whole set automatically
                 (one rep every 2 s, with one wrong rep in the middle)
    q            quit

With --auto, a whole set is played every time NAO sends START,
so the state machine can run hands-free.
"""
import argparse
import logging
import threading
import time

import protocol as P
from nao_bridge import NaoBridge


class FakeVision:
    def __init__(self, host, port, auto):
        self.reps = 0
        self.auto = auto
        self._set_thread = None
        self.bridge = NaoBridge(host, port, on_start=self.on_start, on_stop=self.on_stop,
                                on_connection=self.on_connection)

    # --- callbacks from NAO ---
    def on_connection(self, up):
        print("** %s NAO" % ("connected to" if up else "lost connection to"))

    def on_start(self, exercise, reps):
        self.reps = 0
        print("<- NAO: START %s, target %d reps" % (exercise, reps))
        if self.auto:
            self.play_set()

    def on_stop(self):
        print("<- NAO: STOP")

    # --- actions ---
    def rep(self):
        self.reps += 1
        self.bridge.rep_done(self.reps)
        print("-> REP_DONE %d" % self.reps)

    def play_set(self):
        if not self.bridge.exercise:
            print("!! NAO has not sent START yet")
            return
        if self._set_thread and self._set_thread.is_alive():
            print("!! a set is already playing")
            return
        exercise, target = self.bridge.exercise

        def run():
            self.reps = 0
            wrong_at = max(1, target // 2)
            for i in range(target):
                time.sleep(2)
                if self.bridge.exercise != (exercise, target):
                    print("   (set stopped by NAO)")
                    return
                if i == wrong_at:
                    self.bridge.rep_wrong("higher")
                    print("-> REP_WRONG higher")
                    time.sleep(2)
                self.rep()
            time.sleep(1)
            self.bridge.set_done(self.reps)
            print("-> SET_DONE %d" % self.reps)

        self._set_thread = threading.Thread(target=run, daemon=True)
        self._set_thread.start()

    def loop(self):
        self.bridge.start()
        print("Connecting to NAO at %s:%d ... (type 'help' for keys)"
              % (self.bridge.host, self.bridge.port))
        while True:
            try:
                parts = input("> ").strip().split()
            except (EOFError, KeyboardInterrupt):
                break
            if not parts:
                continue
            key = parts[0].lower()
            if key == "q":
                break
            elif key == "f":
                self.bridge.person_found() and print("-> PERSON_FOUND")
            elif key == "l":
                self.bridge.person_lost() and print("-> PERSON_LOST")
            elif key == "r":
                self.rep()
            elif key == "w":
                hint = parts[1] if len(parts) > 1 else "higher"
                self.bridge.rep_wrong(hint)
                print("-> REP_WRONG %s" % hint)
            elif key == "d":
                self.bridge.set_done(self.reps)
                print("-> SET_DONE %d" % self.reps)
            elif key == "auto":
                self.play_set()
            else:
                print(__doc__.split("Keys")[1])
            if not self.bridge.connected and key in ("f", "l", "r", "w", "d"):
                print("!! not connected: message not delivered (presence is re-sent on reconnect)")
        self.bridge.close()


def main():
    parser = argparse.ArgumentParser(description="Keyboard stand-in for the vision system")
    parser.add_argument("--host", required=True, help="NAO's IP address (127.0.0.1 for fake_nao)")
    parser.add_argument("--port", type=int, default=P.DEFAULT_PORT)
    parser.add_argument("--auto", action="store_true", help="play a set automatically on every START")
    parser.add_argument("-v", "--verbose", action="store_true")
    opts = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if opts.verbose else logging.WARNING,
                        format="   [%(name)s] %(message)s")
    FakeVision(opts.host, opts.port, opts.auto).loop()


if __name__ == "__main__":
    main()
