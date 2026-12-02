# Design change log

Every change to the plan, and why. The Discussion section (plan vs final) is written from this.

| Date | What changed | Why | Who |
| --- | --- | --- | --- |
| 2 Dec 2026 | Exercises changed from arm raises / side raises / overhead stretch to **shoulder press, side lateral raise, bicep curls** | (fill in the group's reason) | Group |
| 2 Dec 2026 | Laptop ↔ NAO link built as a TCP socket with heartbeat and auto-reconnect; message list finalised (see README) | NAOqi is Python 2.7, MediaPipe needs Python 3 | Person 2 |
| 2 Dec 2026 | Added `REP_WRONG` hints `elbows_in` (for bicep curls) and `slower` | New exercises need different corrections | Person 2 |
| 2 Dec 2026 | NAO re-sends `START` and the laptop re-sends presence after a reconnect | A dropped link mid-set would otherwise leave the FSM stuck | Person 2 |
