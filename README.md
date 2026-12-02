# NAO Exercise Coach

A NAO robot that coaches older adults through three seated arm exercises:
**shoulder press, side lateral raise and bicep curls**. NAO demonstrates each
move, a laptop camera watches the user with MediaPipe Pose, and NAO counts the
reps out loud and corrects the user when a rep isn't right.

UWE Bristol, Human-Robot Interaction Technologies (UFMFUT-15-3), 2026/27.
Links to UN SDG 3: Good Health and Well-being.

## How it fits together

```
 Laptop (Python 3)                                    NAO (Python 2.7 / Choregraphe)
 ┌──────────────────────────────────┐   TCP :5005    ┌────────────────────────────────┐
 │ webcam → MediaPipe Pose          │  one line per  │ Coach Bridge box (TCP server)  │
 │        → PresenceTracker         │ ──message────► │   → box outputs + ALMemory     │
 │        → PoseChecker (reps)      │                │ State machine (Choregraphe)    │
 │        → NaoBridge (TCP client)  │ ◄──START/STOP─ │   speech, animations, LEDs     │
 └──────────────────────────────────┘                └────────────────────────────────┘
```

The two halves use different Python versions (NAOqi is Python 2.7, MediaPipe needs
Python 3), so they talk over a plain TCP socket. More detail and UML diagrams
are in [docs/architecture.md](docs/architecture.md).

## Repository layout

| Path | What it is | Owner |
| --- | --- | --- |
| `vision/protocol.py` | The message format, shared by both sides | Person 2 |
| `vision/nao_bridge.py` | Laptop side of the link: connects, reconnects, sends messages | Person 2 |
| `vision/run_coach.py` | The real laptop program: camera → MediaPipe → reps → NAO | Person 2 |
| `vision/pose_checker.py` | Rep checking for the three exercises (template to fill in) | Person 1 |
| `vision/fake_vision.py` | Keyboard stand-in for the vision system, to test NAO's FSM | Person 2 |
| `nao/coach_bridge_box.py` | Code for the "Coach Bridge" Python box in Choregraphe | Person 2 |
| `nao/fake_nao.py` | Pretend NAO on a laptop, to test the vision side | Person 2 |
| `choregraphe/` | The Choregraphe project (state machine, animations, dialogue) | Persons 3, 4, 5 |
| `tests/test_bridge.py` | Automatic tests for the link (no robot needed) | Person 2 |
| `docs/` | Architecture, UML, Choregraphe setup, study data | Everyone |

## Messages

Every message is one line of text ending in a newline: `COMMAND [arguments]`.

| Direction | Message | Meaning |
| --- | --- | --- |
| Laptop → NAO | `PERSON_FOUND` | Someone has been in view for 0.5 s |
| Laptop → NAO | `PERSON_LOST` | Nobody in view for 2 s |
| Laptop → NAO | `REP_DONE <n>` | A good rep was finished; `n` = good reps so far |
| Laptop → NAO | `REP_WRONG <hint>` | A rep wasn't right; hint = `higher`, `lower`, `both_arms`, `elbows_in` or `slower` |
| Laptop → NAO | `SET_DONE <n>` | Target reached; `n` = reps counted |
| NAO → Laptop | `START <exercise> <reps>` | Start counting; exercise = `shoulder_press`, `lateral_raise` or `bicep_curl` |
| NAO → Laptop | `STOP` | Stop counting (user said "stop", or the FSM moved on) |
| Both | `HELLO`, `PING` / `PONG` | Handshake and heartbeat, handled automatically |

How the link stays reliable:

- **Heartbeat:** the laptop sends `PING` every 2 s. If NAO hears nothing for 6 s, the box fires `disconnected`, and NAO should say something like "Give me a moment".
- **Auto-reconnect:** the laptop keeps retrying, every 0.5 s at first and then up to every 5 s. NAO can restart its behaviour and the laptop reconnects by itself.
- **Nothing is lost on reconnect:** the laptop re-sends whether a person is present, and NAO re-sends the current `START`.
- **No duplicates:** `PERSON_FOUND` / `PERSON_LOST` are only sent when the state actually changes.
- **Bad lines are ignored and logged**, never crash either side.

## Setup

**Laptop** (Python 3.9 or newer):

```bash
git clone <this repo>
cd hri-coach
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**NAO:** follow [docs/choregraphe_setup.md](docs/choregraphe_setup.md) to add the
Coach Bridge box to the Choregraphe project. It takes about 10 minutes, once.

**Network:** the laptop and NAO must be on the same network. Press NAO's chest
button once and it says its IP address.

## Running

| What you want to test | Terminal 1 | Terminal 2 |
| --- | --- | --- |
| Everything, for real | Start the behaviour on NAO in Choregraphe | `python3 vision/run_coach.py --host <NAO_IP> --show` |
| NAO's state machine, no vision yet | Start the behaviour on NAO | `python3 vision/fake_vision.py --host <NAO_IP>` (add `--auto` to play sets by itself) |
| Vision, no robot | `python3 nao/fake_nao.py` | `python3 vision/run_coach.py --host 127.0.0.1 --show` |
| The link on one laptop | `python3 nao/fake_nao.py` | `python3 vision/fake_vision.py --host 127.0.0.1 --auto` |

`run_coach.py` downloads MediaPipe's pose model (~6 MB) the first time it runs.
Use `--camera 1` if the wrong webcam opens.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

There are 15 tests covering the message format, every message in both directions,
heartbeat and timeout, ignoring bad lines, reconnecting after NAO restarts,
re-sending state after a reconnect, a stuck connection being replaced, the
Choregraphe box's outputs, and latency. On one laptop a `REP_DONE` is
delivered in about 10 ms, well under the 0.5 s target. Measure it again over
the lab Wi-Fi with the real robot and record that number in the report.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Laptop keeps printing "cannot reach NAO" | Check the IP (chest button), that the behaviour is running, and that both are on the same Wi-Fi |
| Box log says "Address already in use" | The previous run didn't stop cleanly. Stop the behaviour, wait 5 s and start it again, or change the box's Port parameter (and use `--port` on the laptop) |
| NAO says "Give me a moment" all the time | The laptop script has stopped or the Wi-Fi is dropping. Check terminal 2 |
| Wrong webcam | `--camera 1` (or 2) |
| Reps not counted | That's `pose_checker.py`. Run with `--show` and check the green landmark dots are on the body |

## Team

| Person | Role |
| --- | --- |
| 1 | Vision lead: `vision/pose_checker.py` |
| 2 | Integration and code lead: bridge, NAO box, this repo |
| 3 | Dialogue and speech lead |
| 4 | Animation and output lead |
| 5 | State machine and testing lead |
