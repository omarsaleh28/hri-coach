# -*- coding: utf-8 -*-
"""
"Rep Coach" Choregraphe box  (runs ON NAO, Python 2.7)
=======================================================

Says the rep count and the form corrections that come out of the
Coach Bridge box. One box instead of a Switch Case + five Say boxes.

Create a Python box called "Rep Coach" with EXACTLY these:

  Inputs
    onLoad    (default)
    repDone   number  onEvent   <- Coach Bridge.repDone
    repWrong  string  onEvent   <- Coach Bridge.repWrong

  Parameters
    CorrectionGap  double  default 4.0   seconds; a correction is not
                                          repeated more often than this

No outputs needed. Delete the default onStart / onStop / onStopped signals.

Speech uses post.say(), so the box never blocks while NAO is talking and a
quick rep is not missed.
"""
import time

try:
    GeneratedClass
except NameError:          # lets the file be imported and tested on a laptop
    GeneratedClass = object
try:
    ALProxy
except NameError:
    ALProxy = None

CORRECTIONS = {
    "higher":    "Try to lift a little higher.",
    "lower":     "Bring your arms all the way back down.",
    "both_arms": "Use both arms together.",
    "elbows_in": "Keep your elbows close to your body.",
    "slower":    "Nice and slow, there's no rush.",
}


class MyClass(GeneratedClass):
    def __init__(self):
        GeneratedClass.__init__(self)
        self.tts = None
        self._last_correction = 0.0

    def onLoad(self):
        try:
            self.tts = ALProxy("ALTextToSpeech") if ALProxy else None
        except Exception:
            self.tts = None
        self._last_correction = 0.0

    def onUnload(self):
        pass

    def onInput_repDone(self, p):
        try:
            self._say("%d!" % int(p))
        except (TypeError, ValueError):
            pass

    def onInput_repWrong(self, p):
        line = CORRECTIONS.get(str(p))
        if line is None:
            return
        now = time.time()
        if now - self._last_correction < self._gap():
            return
        self._last_correction = now
        self._say(line)

    def _gap(self):
        try:
            return float(self.getParameter("CorrectionGap"))
        except Exception:
            return 4.0

    def _say(self, text):
        if self.tts is None:
            print("NAO says: " + text)
            return
        try:
            self.tts.post.say(text)
        except Exception:
            pass
