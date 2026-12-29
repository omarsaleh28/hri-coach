# Adding the Coach Bridge box in Choregraphe

You only do this once. After it's done, the state machine gets the vision
events as ordinary box outputs.

## 1. Create the box

1. In the Choregraphe project, right-click on the flow diagram, then **Create a new box → Python...**
2. Name it **Coach Bridge**.
3. Delete the default `onStart` / `onStop` / `onStopped` signals, then add exactly these. Use the **+** buttons in the dialog, and keep the names case-sensitive.

| Kind | Name | Type | Nature |
| --- | --- | --- | --- |
| Input | `onStart` | Bang | onStart |
| Input | `onStop` | Bang | onStop |
| Input | `startExercise` | String | onEvent |
| Input | `stopExercise` | Bang | onEvent |
| Output | `connected` | Bang | punctual |
| Output | `disconnected` | Bang | punctual |
| Output | `personFound` | Bang | punctual |
| Output | `personLost` | Bang | punctual |
| Output | `repDone` | Number | punctual |
| Output | `repWrong` | String | punctual |
| Output | `setDone` | Number | punctual |
| Parameter | `Port` | Integer | default 5005, min 1024, max 65535 |
| Parameter | `Timeout` | Double | default 6.0, min 1, max 60 |

4. Click OK, then double-click the box to open its script. **Select everything,
   delete it, and paste the whole of `nao/coach_bridge_box.py`.** Save.

Keep the pasted script and the repo file identical. If you change one, copy it
into the other and commit.

## 2. Wire it into the state machine

The box runs for the whole behaviour, *beside* the state machine, not inside one
state:

- Connect the behaviour's start (the left edge of the root diagram) → `onStart`.
- `personFound` → the FSM's Greet state.
- `personLost` → a "Are you still there?" Say box, then a Wait (about 10 s), then back to Idle.
- `repDone` (number) → a Python box or Switch Case that says the number out loud ("One!", "Two!"…).
- `repWrong` (string) → a Switch Case on the hint (`higher`, `lower`, `both_arms`, `elbows_in`, `slower`) → the matching correction line.
- `setDone` → the Feedback state ("Well done!") and the "Another exercise?" question.
- `disconnected` → "Give me a moment" (and pause the current state).
- `connected` → optionally "I can see you now" or green eyes.

To tell the laptop what to count, send a string into `startExercise` when the
Monitor reps state begins. The string is `"<exercise> <reps>"`, for example
`"shoulder_press 5"`. The easiest way is a **Text Edit** box holding that text,
triggered at the end of the demonstration animation. When the user says
"stop" or "I'm tired", or the state machine leaves Monitor reps, trigger
`stopExercise`.

Exercise names: `shoulder_press`, `lateral_raise`, `bicep_curl`.

The same events are also raised in ALMemory as `CoachBridge/PersonFound`,
`CoachBridge/RepDone` and so on. You can watch them in **View → Memory watcher**,
or catch them with the **Subscribe to Event** box anywhere in the project.

## 3. Test it before the vision is ready

1. Start the behaviour on NAO (green play button).
2. On a laptop on the same network, run `python3 vision/fake_vision.py --host <NAO_IP>`.
3. The box should fire `connected`. Type `f`, and NAO should greet you. When NAO
   sends `START`, type `r` a few times, then `d`.
4. Stop the fake vision script (`q`). After about 6 seconds the box should fire `disconnected`.

## Notes

- The box log (the Log Viewer in Choregraphe) shows every connection, disconnection and ignored line.
- **"Address already in use"**: the previous run didn't free the port. Stopping the
  behaviour normally calls `onUnload`, which frees it. If it still happens, wait a few seconds or change `Port`.
- Only one laptop can be connected at a time. If a second one connects, it takes over.
