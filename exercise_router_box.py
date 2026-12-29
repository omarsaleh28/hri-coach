# -*- coding: utf-8 -*-
"""
"Exercise Router" Choregraphe box  (runs ON NAO, Python 2.7)
=============================================================

Remembers which exercise the user picked in the dialogue, plays the right
demonstration, and builds the "<exercise> <reps>" string for the
Coach Bridge box's startExercise input.

Create a Python box called "Exercise Router" with EXACTLY these:

  Inputs
    onLoad        (default)
    choosePress   bang   onEvent   user confirmed "press"
    chooseRaises  bang   onEvent   user confirmed "raises"
    chooseCurls   bang   onEvent   user confirmed "curls"
    demo          bang   onEvent   play the demo of the chosen exercise (also used for "again")
    go            bang   onEvent   start counting with the normal number of reps
    easier        bang   onEvent   start counting with fewer reps

  Outputs
    demoPress      bang    punctual  -> Shoulder Press demo (text + motion)
    demoRaises     bang    punctual  -> Lateral Raise demo
    demoCurls      bang    punctual  -> Bicep curl demo
    startExercise  string  punctual  -> Coach Bridge.startExercise

  Parameters
    Reps        int  default 5
    EasierReps  int  default 3

Delete the default onStart / onStop / onStopped signals.
"""

try:
    GeneratedClass
except NameError:          # lets the file be imported and tested on a laptop
    GeneratedClass = object

# dialogue word -> (name the laptop expects, demo output name)
EXERCISES = {
    "press":  ("shoulder_press", "demoPress"),
    "raises": ("lateral_raise", "demoRaises"),
    "curls":  ("bicep_curl", "demoCurls"),
}


class MyClass(GeneratedClass):
    def __init__(self):
        GeneratedClass.__init__(self)
        self.choice = None

    def onLoad(self):
        self.choice = None

    def onUnload(self):
        pass

    # ----- the user's choice -----
    def onInput_choosePress(self):
        self.choice = "press"

    def onInput_chooseRaises(self):
        self.choice = "raises"

    def onInput_chooseCurls(self):
        self.choice = "curls"

    # ----- actions -----
    def onInput_demo(self):
        if not self._ready("demo"):
            return
        getattr(self, EXERCISES[self.choice][1])()

    def onInput_go(self):
        self._start(self._param("Reps", 5))

    def onInput_easier(self):
        self._start(self._param("EasierReps", 3))

    # ----- helpers -----
    def _start(self, reps):
        if not self._ready("start"):
            return
        name = EXERCISES[self.choice][0]
        self.startExercise("%s %d" % (name, int(reps)))

    def _ready(self, what):
        if self.choice in EXERCISES:
            return True
        self._log("%s ignored: no exercise chosen yet" % what)
        return False

    def _param(self, name, default):
        try:
            return int(self.getParameter(name))
        except Exception:
            return default

    def _log(self, text):
        try:
            self.logger.warning(text)
        except Exception:
            print(text)
