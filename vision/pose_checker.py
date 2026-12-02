"""
Rep checking for the three exercises.   OWNER: Person 1 (vision lead)

run_coach.py already handles the camera, MediaPipe, person found/lost and
talking to NAO. This file only has to answer one question per camera frame:
"did the user just finish a rep, and was it a good one?"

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

The simple state machine sketched below (DOWN -> UP -> DOWN = 1 rep) is the
same idea for all three exercises; only the "is up" / "is down" tests change.
"""

# MediaPipe pose landmark numbers
NOSE = 0
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24


class PoseChecker:
    def __init__(self):
        self.exercise = None
        self.target = 0
        self.count = 0
        self.phase = "down"

    @property
    def active(self):
        return self.exercise is not None

    def start(self, exercise, target_reps):
        self.exercise = exercise
        self.target = target_reps
        self.count = 0
        self.phase = "down"

    def stop(self):
        self.exercise = None

    def update(self, landmarks, t):
        if not self.active or landmarks is None:
            return []

        # TODO (Person 1): replace these two tests per exercise.
        #   shoulder_press : up   = both wrists above the nose, arms near straight
        #                    down = both wrists back at about shoulder height
        #   lateral_raise  : up   = both wrists level with shoulders, far out to the side
        #                    down = both wrists back near the hips
        #   bicep_curl     : up   = both wrists close to the shoulders, elbows still near the hips
        #                    down = both arms straight (wrists near the hips)
        is_up = False
        is_down = True

        events = []
        if self.phase == "down" and is_up:
            self.phase = "up"
        elif self.phase == "up" and is_down:
            self.phase = "down"
            self.count += 1
            events.append(("rep_done", self.count))
            if self.count >= self.target:
                events.append(("set_done", self.count))
                self.stop()
        # TODO (Person 1): add ("rep_wrong", hint) when an arm comes down
        #                  without ever getting high enough, etc.
        return events
