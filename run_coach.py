#!/usr/bin/env python3
"""
The real laptop program: camera -> MediaPipe Pose -> PoseChecker -> NAO.

    python3 vision/run_coach.py --host <NAO_IP>            # webcam 0
    python3 vision/run_coach.py --host <NAO_IP> --camera 1 --show

What it does every frame:
  1. reads the webcam and runs MediaPipe Pose Landmarker
  2. sends PERSON_FOUND / PERSON_LOST when someone sits down or leaves
  3. while NAO has sent START, passes the landmarks to PoseChecker
     (pose_checker.py) and sends REP_DONE / REP_WRONG / SET_DONE

The first run downloads MediaPipe's pose model (~6 MB) into vision/models/.
"""
import argparse
import logging
import os
import queue
import time
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import (PoseLandmarker, PoseLandmarkerOptions,
                                           RunningMode)

import protocol as P
from nao_bridge import NaoBridge
from pose_checker import PoseChecker

log = logging.getLogger("run_coach")

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task")
MODEL_PATH = os.path.join(HERE, "models", "pose_landmarker_lite.task")


class PresenceTracker:
    """Turns 'landmarks seen this frame?' into stable found / lost events.

    found: a person seen continuously for `found_after` seconds
    lost:  nobody seen for `lost_after` seconds
    """

    def __init__(self, found_after=0.5, lost_after=2.0):
        self.found_after = found_after
        self.lost_after = lost_after
        self.present = False
        self._seen_since = None
        self._missing_since = None

    def update(self, seen, t):
        """Returns 'found', 'lost' or None."""
        if seen:
            self._missing_since = None
            if self._seen_since is None:
                self._seen_since = t
            if not self.present and t - self._seen_since >= self.found_after:
                self.present = True
                return "found"
        else:
            self._seen_since = None
            if self._missing_since is None:
                self._missing_since = t
            if self.present and t - self._missing_since >= self.lost_after:
                self.present = False
                return "lost"
        return None


def ensure_model(path):
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print("Downloading pose model to %s ..." % path)
    urllib.request.urlretrieve(MODEL_URL, path)
    return path


def main():
    parser = argparse.ArgumentParser(description="Vision side of the NAO exercise coach")
    parser.add_argument("--host", required=True, help="NAO's IP address")
    parser.add_argument("--port", type=int, default=P.DEFAULT_PORT)
    parser.add_argument("--camera", type=int, default=0, help="webcam index")
    parser.add_argument("--model", default=MODEL_PATH)
    parser.add_argument("--show", action="store_true", help="show the camera window")
    parser.add_argument("-v", "--verbose", action="store_true")
    opts = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if opts.verbose else logging.INFO,
                        format="%(asctime)s [%(name)s] %(message)s", datefmt="%H:%M:%S")

    # NAO's commands arrive on the bridge thread; hand them to this loop via a queue
    commands = queue.Queue()
    bridge = NaoBridge(opts.host, opts.port,
                       on_start=lambda ex, reps: commands.put(("start", ex, reps)),
                       on_stop=lambda: commands.put(("stop",)))
    bridge.start()

    checker = PoseChecker()
    presence = PresenceTracker()
    landmarker = PoseLandmarker.create_from_options(PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=ensure_model(opts.model)),
        running_mode=RunningMode.VIDEO,
        num_poses=1))
    cam = cv2.VideoCapture(opts.camera)
    if not cam.isOpened():
        raise SystemExit("Could not open camera %d (try --camera 1)" % opts.camera)

    t0 = time.monotonic()
    last_ms = -1
    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                log.warning("camera frame failed")
                time.sleep(0.05)
                continue
            t = time.monotonic() - t0
            ms = max(int(t * 1000), last_ms + 1)     # VIDEO mode needs rising timestamps
            last_ms = ms

            while not commands.empty():
                cmd = commands.get()
                if cmd[0] == "start":
                    checker.start(cmd[1], cmd[2])
                else:
                    checker.stop()

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                                          data=rgb), ms)
            landmarks = result.pose_landmarks[0] if result.pose_landmarks else None

            change = presence.update(landmarks is not None, t)
            if change == "found":
                bridge.person_found()
                log.info("person found")
            elif change == "lost":
                bridge.person_lost()
                log.info("person lost")

            if checker.active:
                for event in checker.update(landmarks, t):
                    kind, value = event
                    if kind == "rep_done":
                        bridge.rep_done(value)
                    elif kind == "rep_wrong":
                        bridge.rep_wrong(value)
                    elif kind == "set_done":
                        bridge.set_done(value)
                    log.info("%s %s", kind, value)

            if opts.show:
                status = "NAO %s | %s | %s %d/%d" % (
                    "OK" if bridge.connected else "--",
                    "person" if presence.present else "nobody",
                    checker.exercise or "idle", checker.count, checker.target)
                if landmarks:
                    h, w = frame.shape[:2]
                    for lm in landmarks:
                        cv2.circle(frame, (int(lm.x * w), int(lm.y * h)), 3, (0, 255, 0), -1)
                cv2.putText(frame, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                            (0, 255, 255), 2)
                if checker.active:   # live view of what the rep checker sees
                    cv2.putText(frame, "sees: " + checker.last_posture, (10, 60),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                cv2.imshow("NAO coach vision (q to quit)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cam.release()
        cv2.destroyAllWindows()
        landmarker.close()
        bridge.close()


if __name__ == "__main__":
    main()