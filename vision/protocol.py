# -*- coding: utf-8 -*-
"""
Message protocol shared by the laptop (Python 3) and NAO (Python 2.7).

Every message is ONE line of plain text ending in "\n":

    COMMAND [arg1] [arg2]

Laptop -> NAO                      NAO -> Laptop
-------------                      -------------
HELLO vision                       HELLO nao
PING                               PONG
PERSON_FOUND                       START <exercise> <target_reps>
PERSON_LOST                        STOP
REP_DONE <count>
REP_WRONG <hint>
SET_DONE <count>

This file is written to run on both Python 2.7 and Python 3, so it can be
copied onto the robot if needed. The Choregraphe box keeps its own copy of
these names (Choregraphe boxes must be self-contained); the test suite checks
that both copies match.
"""
from __future__ import print_function, unicode_literals

DEFAULT_PORT = 5005

# Exercises (the names sent in START messages)
SHOULDER_PRESS = "shoulder_press"
LATERAL_RAISE = "lateral_raise"
BICEP_CURL = "bicep_curl"
EXERCISES = (SHOULDER_PRESS, LATERAL_RAISE, BICEP_CURL)

# Laptop -> NAO
HELLO = "HELLO"
PING = "PING"
PERSON_FOUND = "PERSON_FOUND"
PERSON_LOST = "PERSON_LOST"
REP_DONE = "REP_DONE"
REP_WRONG = "REP_WRONG"
SET_DONE = "SET_DONE"

# NAO -> Laptop
PONG = "PONG"
START = "START"
STOP = "STOP"

# Hints sent with REP_WRONG, so NAO knows which correction to say
HINTS = (
    "higher",      # arms did not go high enough
    "lower",       # did not come back down fully
    "both_arms",   # only one arm moved
    "elbows_in",   # bicep curl: elbows drifted away from the body
    "slower",      # moving too fast to count
)

# How many arguments each command must have
ARG_COUNT = {
    HELLO: 1,
    PING: 0,
    PONG: 0,
    PERSON_FOUND: 0,
    PERSON_LOST: 0,
    REP_DONE: 1,
    REP_WRONG: 1,
    SET_DONE: 1,
    START: 2,
    STOP: 0,
}

# Commands that carry a whole number
INT_ARGS = {REP_DONE: (0,), SET_DONE: (0,), START: (1,)}

LAPTOP_TO_NAO = (HELLO, PING, PERSON_FOUND, PERSON_LOST, REP_DONE, REP_WRONG, SET_DONE)
NAO_TO_LAPTOP = (HELLO, PONG, START, STOP)


class ProtocolError(ValueError):
    """Raised when a line is not a valid message."""


def encode(command, *args):
    """Build one message line, e.g. encode(REP_DONE, 3) -> b'REP_DONE 3\\n'."""
    if command not in ARG_COUNT:
        raise ProtocolError("unknown command: %s" % command)
    if len(args) != ARG_COUNT[command]:
        raise ProtocolError("%s needs %d argument(s), got %d"
                            % (command, ARG_COUNT[command], len(args)))
    parts = [command] + ["%s" % a for a in args]
    for p in parts:
        if not p or any(c.isspace() for c in p):
            raise ProtocolError("arguments must be single words: %r" % (parts,))
    return (" ".join(parts) + "\n").encode("utf-8")


def decode(line):
    """Parse one line (bytes or text) into (command, [args]).

    Whole-number arguments are converted to int. Raises ProtocolError if
    the line is not a valid message.
    """
    if isinstance(line, bytes):
        try:
            line = line.decode("utf-8")
        except UnicodeDecodeError:
            raise ProtocolError("line is not UTF-8")
    parts = line.strip().split()
    if not parts:
        raise ProtocolError("empty line")
    command, args = parts[0].upper(), parts[1:]
    if command not in ARG_COUNT:
        raise ProtocolError("unknown command: %s" % command)
    if len(args) != ARG_COUNT[command]:
        raise ProtocolError("%s needs %d argument(s), got %d"
                            % (command, ARG_COUNT[command], len(args)))
    for i in INT_ARGS.get(command, ()):
        try:
            args[i] = int(args[i])
        except ValueError:
            raise ProtocolError("%s argument %d must be a whole number" % (command, i + 1))
        if args[i] < 0:
            raise ProtocolError("%s argument %d must not be negative" % (command, i + 1))
    if command == START and args[0] not in EXERCISES:
        raise ProtocolError("unknown exercise: %s" % args[0])
    return command, args
