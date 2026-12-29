"""
Rep checking for the three exercises.   OWNER: Person 1 (vision lead)

Rep logic (stable postures, cooldown, visibility check, arm_raise / side_raise /
overhead_stretch rules and the CSV rep log) comes from the team's vision
prototype. It has been fitted into the contract run_coach.py expects, so the
camera loop and the link to NAO stay in run_coach.py.

THE CONTRACT (keep these method names, run_coach.py calls them):

    checker = PoseChecker()
    checker.start("shoulder_press", 5)     # NAO sent START
    events = checker.update(landmarks, t)  # every frame while active
    checker.stop()                         # NAO sent STOP

`landmarks` is MediaPipe's list of 33 pose landmarks for one person
(each has .x, .y in 0..1, .z and .visibility), or None if nobody is seen.
`t` is the time in seconds. NOTE: y grows DOWNWARDS in the image, so
"wrist above shoulder" means  wrist.y < shoulder.y.

update() returns a list of events (usually empty):
    ("rep_done", count)      a good rep was finished; count = good reps so far
    ("rep_wrong", hint)      hint is one of: higher, lower, both_arms, elbows_in, slower
    ("set_done", count)      target reached; run_coach stops calling update()

Which rule is used for each exercise NAO can send:
    shoulder_press -> prototype's arm_raise at the top, but the rep ends with the hands
                      back at the shoulders (a real press), not down by the sides
    lateral_raise  -> prototype's side_raise  (both arms straight out at shoulder height)
    bicep_curl     -> teammate's rule: elbows tucked in below the shoulders, forearm curled
                      up above the elbow, then extended back down. Untested on real people.
"""
import csv
import os
import time

# MediaPipe pose landmark numbers
NOSE = 0
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16

# Tuning values (from the prototype unless marked NEW)
STABLE_FRAMES = 4        # a pose must last this many frames before it counts
COOLDOWN = 0.7           # seconds to ignore movement after a rep is judged
MIN_VISIBILITY = 0.5     # ignore frames where key body points are not seen
HEAD_MARGIN = 0.5        # wrist must be this far above the nose (in head-sizes)
DOWN_MARGIN = 0.8        # wrist must be this far below the shoulder to be "down"
LEVEL_TOLERANCE = 0.5    # side raise: wrist and elbow height from shoulder (in shoulder-widths)  [was 0.35]
ARM_EXTENSION = 0.9      # side raise: wrist distance out from shoulder (in shoulder-widths)  [was 1.1]
CURL_TOP = 1.0           # NEW bicep curl: wrist within this many head-sizes below the shoulder
PRESS_BOTTOM = 0.5       # NEW shoulder press: "down" once wrists are no higher than this many
                         # head-sizes above the shoulders (hands back by the shoulders/ears)
ELBOW_DRIFT = 0.6        # NEW bicep curl: elbow may move this many shoulder-widths out to the side
TUCK_MARGIN = 0.3        # bicep curl: elbow must stay at least this many head-sizes below the shoulder
CURL_MARGIN = 0.3        # bicep curl: wrist this many head-sizes above the elbow = curled,
                         #             this many below the elbow = arm extended
HOLD_SECONDS = {"overhead_stretch": 2.0}   # exercises that need the "up" pose held

LOG_FILE = "rep_log.csv"   # one row per judged rep, for the user study


def log_rep(exercise, outcome, detail=""):
    """Append one judged rep to the CSV log. Never lets a file error stop the coach."""
    try:
        new_file = not os.path.exists(LOG_FILE)
        with open(LOG_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            if new_file:
                writer.writerow(["time", "exercise", "result", "detail"])
            writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), exercise, outcome, detail])
    except OSError:
        pass


class PoseChecker:
    def __init__(self):
        self.exercise = None
        self.target = 0
        self.count = 0
        self.last_posture = ""     # what the camera sees right now: up / down / partial / between
        self._reset_tracking()

    # ---------------- contract ----------------
    @property
    def active(self):
        return self.exercise is not None

    def start(self, exercise, target_reps):
        if exercise not in self.RULES:
            raise ValueError("unknown exercise: %s" % exercise)
        self.exercise = exercise
        self.target = int(target_reps)
        self.count = 0
        self._reset_tracking()

    def stop(self):
        self.exercise = None

    def update(self, landmarks, t):
        if not self.active or landmarks is None:
            return []
        posture = self.RULES[self.exercise](self, landmarks)
        if posture is None:            # key points not visible this frame
            self.last_posture = "arms not fully visible"
            return []
        self.last_posture = posture[0] + (" (elbows out)" if posture[1] else "")
        result = self._judge(posture, t)
        if result is None:
            return []

        events = []
        kind, hint = result
        if kind == "good":
            self.count += 1
            log_rep(self.exercise, "correct")
            events.append(("rep_done", self.count))
            if self.count >= self.target:
                events.append(("set_done", self.count))
                self.stop()
        else:
            log_rep(self.exercise, "wrong", hint)
            events.append(("rep_wrong", hint))
        return events

    # ---------------- rep state machine (from the prototype) ----------------
    def _reset_tracking(self):
        self.attempt = self._new_attempt()
        self.candidate = None
        self.candidate_frames = 0
        self.stable = None
        self.last_event = -1e9

    @staticmethod
    def _new_attempt():
        return {"active": False, "both_seen": False, "partial_seen": False,
                "up_since": None, "hold_ok": False, "elbows_out": False}

    def _stable_posture(self, posture):
        if posture == self.candidate:
            self.candidate_frames += 1
        else:
            self.candidate = posture
            self.candidate_frames = 1
        if self.candidate_frames >= STABLE_FRAMES:
            self.stable = posture
        return self.stable

    def _judge(self, posture, t):
        """posture: (name, elbows_out). Returns ("good", None), ("wrong", hint) or None."""
        name, elbows_out = posture
        name = self._stable_posture(name)
        if name is None or t - self.last_event < COOLDOWN:
            return None
        a = self.attempt
        if elbows_out and name in ("up", "partial"):
            a["elbows_out"] = True
        hold = HOLD_SECONDS.get(self.exercise, 0.0)
        if name == "up":
            a["active"] = True
            a["both_seen"] = True
            if a["up_since"] is None:
                a["up_since"] = t
            if t - a["up_since"] >= hold:
                a["hold_ok"] = True
        else:
            a["up_since"] = None
            if name == "partial":
                a["active"] = True
                a["partial_seen"] = True
            elif name == "between":
                # CHANGED from the prototype: a half lift that comes back down now
                # counts as an attempt, so NAO can say "higher" instead of nothing
                a["active"] = True
        if name == "down" and a["active"]:
            self.attempt = self._new_attempt()
            self.last_event = t
            if a["both_seen"] and a["hold_ok"] and not a["elbows_out"]:
                return ("good", None)
            return ("wrong", self._hint(a))
        return None

    @staticmethod
    def _hint(a):
        if a["elbows_out"]:
            return "elbows_in"
        if a["both_seen"] and not a["hold_ok"]:
            return "slower"        # got up but did not hold it long enough
        if a["partial_seen"]:
            return "both_arms"     # only one arm got there
        return "higher"

    # ---------------- helpers (from the prototype) ----------------
    @staticmethod
    def _visible(*points):
        for p in points:
            v = getattr(p, "visibility", None)
            if v is not None and v < MIN_VISIBILITY:
                return False
        return True

    @staticmethod
    def _unit(lm):
        # head size: distance from the nose down to the middle of the shoulders
        shoulder_y = (lm[L_SHOULDER].y + lm[R_SHOULDER].y) / 2
        return max(abs(shoulder_y - lm[NOSE].y), 0.05)

    @staticmethod
    def _posture(left_up, right_up, left_down, right_down):
        if left_up and right_up:
            return "up"
        if left_up or right_up:
            return "partial"
        if left_down and right_down:
            return "down"
        return "between"

    def _above_head(self, lm):
        limit = lm[NOSE].y - HEAD_MARGIN * self._unit(lm)
        return lm[L_WRIST].y < limit, lm[R_WRIST].y < limit

    def _wrists_down(self, lm):
        unit = self._unit(lm)
        return (lm[L_WRIST].y > lm[L_SHOULDER].y + DOWN_MARGIN * unit,
                lm[R_WRIST].y > lm[R_SHOULDER].y + DOWN_MARGIN * unit)

    # ---------------- one rule per exercise ----------------
    # Each rule returns (posture, elbows_out) or None if key points are not visible.
    # posture is "up", "down", "partial" or "between"; _judge() decides about the rep.

    def _shoulder_press(self, lm):
        # Full rep: both wrists pushed above the head, then back down to the shoulders
        if not self._visible(lm[NOSE], lm[L_SHOULDER], lm[R_SHOULDER], lm[L_WRIST], lm[R_WRIST]):
            return None
        left_up, right_up = self._above_head(lm)
        unit = self._unit(lm)
        left_down = lm[L_WRIST].y > lm[L_SHOULDER].y - PRESS_BOTTOM * unit
        right_down = lm[R_WRIST].y > lm[R_SHOULDER].y - PRESS_BOTTOM * unit
        return self._posture(left_up, right_up, left_down, right_down), False

    def _side_raise(self, lm):
        # Full rep: both arms form a near straight line out from the shoulders
        if not self._visible(lm[NOSE], lm[L_SHOULDER], lm[R_SHOULDER], lm[L_ELBOW],
                             lm[R_ELBOW], lm[L_WRIST], lm[R_WRIST]):
            return None
        width = abs(lm[L_SHOULDER].x - lm[R_SHOULDER].x)
        if width < 0.05:
            return None

        def straight(shoulder, elbow, wrist):
            level_wrist = abs(wrist.y - shoulder.y) < LEVEL_TOLERANCE * width
            level_elbow = abs(elbow.y - shoulder.y) < LEVEL_TOLERANCE * width
            far_out = abs(wrist.x - shoulder.x) > ARM_EXTENSION * width
            wrist_beyond_elbow = abs(wrist.x - shoulder.x) > abs(elbow.x - shoulder.x)
            return level_wrist and level_elbow and far_out and wrist_beyond_elbow

        left_up = straight(lm[L_SHOULDER], lm[L_ELBOW], lm[L_WRIST])
        right_up = straight(lm[R_SHOULDER], lm[R_ELBOW], lm[R_WRIST])
        left_down, right_down = self._wrists_down(lm)
        return self._posture(left_up, right_up, left_down, right_down), False

    def _bicep_curl(self, lm):
        # Teammate's rule: forearms curl up with the elbows kept low, then extend back down.
        # Elbows drifting out to the side are reported separately so NAO can say "elbows in".
        if not self._visible(lm[L_SHOULDER], lm[R_SHOULDER], lm[L_ELBOW], lm[R_ELBOW],
                             lm[L_WRIST], lm[R_WRIST]):
            return None
        unit = self._unit(lm)
        width = abs(lm[L_SHOULDER].x - lm[R_SHOULDER].x)
        if width < 0.05:
            return None

        def curled(shoulder, elbow, wrist):
            elbow_low = elbow.y > shoulder.y + TUCK_MARGIN * unit
            return elbow_low and wrist.y < elbow.y - CURL_MARGIN * unit

        def extended(elbow, wrist):
            return wrist.y > elbow.y + CURL_MARGIN * unit

        def elbow_out(shoulder, elbow):
            return abs(elbow.x - shoulder.x) > ELBOW_DRIFT * width

        left_up = curled(lm[L_SHOULDER], lm[L_ELBOW], lm[L_WRIST])
        right_up = curled(lm[R_SHOULDER], lm[R_ELBOW], lm[R_WRIST])
        left_down = extended(lm[L_ELBOW], lm[L_WRIST])
        right_down = extended(lm[R_ELBOW], lm[R_WRIST])
        out = elbow_out(lm[L_SHOULDER], lm[L_ELBOW]) or elbow_out(lm[R_SHOULDER], lm[R_ELBOW])
        return self._posture(left_up, right_up, left_down, right_down), out

    RULES = {
        "shoulder_press": _shoulder_press,
        "lateral_raise": _side_raise,
        "bicep_curl": _bicep_curl,
    }