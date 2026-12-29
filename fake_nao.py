#!/usr/bin/env python3
"""
Pretend to be NAO, on your own laptop.

Runs the same server code as the Choregraphe box, so the vision side can be
tested without the robot. Messages from the laptop are printed with what NAO
would say. Type commands to send to the laptop:

    start shoulder_press 5
    start lateral_raise 5
    start bicep_curl 8
    stop
    quit

Run (in one terminal):   python3 nao/fake_nao.py
Then (in another):       python3 vision/fake_vision.py --host 127.0.0.1
"""
from __future__ import print_function

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coach_bridge_box import BridgeServer, DEFAULT_PORT, EXERCISES  # noqa: E402

NUMBERS = ["zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven",
           "Eight", "Nine", "Ten", "Eleven", "Twelve"]

CORRECTIONS = {
    "higher": "Try to push a little higher.",
    "lower": "Bring your arms all the way down.",
    "both_arms": "Use both arms together.",
    "elbows_in": "Keep your elbows close to your body.",
    "slower": "Nice and slow, there's no rush.",
}


def say(text):
    print("  NAO says: \"%s\"" % text)


def on_message(command, args):
    print("<- %s %s" % (command, " ".join(str(a) for a in args)))
    if command == "PERSON_FOUND":
        say("Hello! Would you like to do some exercises with me?")
    elif command == "PERSON_LOST":
        say("Are you still there?")
    elif command == "REP_DONE":
        n = args[0]
        say(NUMBERS[n] + "!" if n < len(NUMBERS) else "%d!" % n)
    elif command == "REP_WRONG":
        say(CORRECTIONS.get(args[0], "Let's try that one again."))
    elif command == "SET_DONE":
        say("Well done, that's %d reps!" % args[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--timeout", type=float, default=6.0)
    opts = parser.parse_args()

    server = BridgeServer(
        port=opts.port, timeout=opts.timeout,
        on_connect=lambda a: print("** laptop connected from %s" % a[0]),
        on_disconnect=lambda r: (print("** laptop lost: %s" % r), say("Give me a moment.")),
        on_message=on_message,
        on_log=lambda t: print("   [server] " + t))
    server.start()
    print("Fake NAO ready on port %d. Exercises: %s" % (server.port, ", ".join(EXERCISES)))
    try:
        while True:
            try:
                line = input("> ").strip()
            except EOFError:
                break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd in ("quit", "exit", "q"):
                break
            if cmd == "start" and len(parts) == 3:
                try:
                    ok = server.start_exercise(parts[1], int(parts[2]))
                except ValueError as e:
                    print("!! %s" % e)
                    continue
                print("-> START sent" if ok else "!! laptop not connected (will send when it connects)")
            elif cmd == "stop":
                print("-> STOP sent" if server.stop_exercise() else "!! laptop not connected")
            else:
                print("commands: start <exercise> <reps> | stop | quit")
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()


if __name__ == "__main__":
    main()
