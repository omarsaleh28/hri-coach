# Architecture

GitHub draws the diagrams below automatically. For the report, screenshot
them, or paste the code into <https://mermaid.live> and export as PNG or SVG.

## 1. Components

```mermaid
flowchart LR
    subgraph Laptop["Laptop · Python 3"]
        CAM[Webcam] --> MP[MediaPipe<br/>Pose Landmarker]
        MP --> PT[PresenceTracker<br/>found / lost]
        MP --> PC[PoseChecker<br/>rep counting]
        PT --> NB[NaoBridge<br/>TCP client]
        PC --> NB
        NB -- START / STOP --> PC
    end
    subgraph NAO["NAO · Python 2.7 / Choregraphe"]
        BS[Coach Bridge box<br/>TCP server] --> FSM[State machine]
        FSM --> SAY[Speech<br/>ALTextToSpeech]
        FSM --> ANIM[Animations<br/>timelines]
        FSM --> LED[Eye LEDs]
        MIC[Microphones] --> ASR[Speech recognition<br/>ALSpeechRecognition] --> FSM
        BS --> MEM[(ALMemory<br/>CoachBridge/*)]
    end
    NB <-- "TCP :5005<br/>one text line per message" --> BS
```

## 2. One exercise set (sequence)

```mermaid
sequenceDiagram
    participant U as User
    participant V as Laptop (vision)
    participant B as Coach Bridge box
    participant F as NAO state machine

    V->>B: HELLO vision
    B->>V: HELLO nao
    loop every 2 s
        V->>B: PING
        B->>V: PONG
    end
    U->>V: sits in front of camera
    V->>B: PERSON_FOUND
    B->>F: personFound
    F->>U: "Hello! Would you like to exercise?"
    U->>F: "Yes" … "Shoulder press"
    F->>U: demonstrates shoulder press
    F->>B: startExercise "shoulder_press 5"
    B->>V: START shoulder_press 5
    U->>V: does a rep
    V->>B: REP_DONE 1
    B->>F: repDone(1)
    F->>U: "One!"
    U->>V: rep not high enough
    V->>B: REP_WRONG higher
    B->>F: repWrong("higher")
    F->>U: "Try to push a little higher."
    Note over U,F: … reps 2 to 5 …
    V->>B: SET_DONE 5
    B->>F: setDone(5)
    F->>U: "Well done! Another exercise?"
```

## 3. Classes

```mermaid
classDiagram
    class NaoBridge {
        +host: str
        +port: int
        +exercise: (str, int)
        +connected: bool
        +start()
        +close()
        +person_found()
        +person_lost()
        +rep_done(count)
        +rep_wrong(hint)
        +set_done(count)
        -_run()  reconnect loop
        -_read_loop()  heartbeat + receive
    }
    class PresenceTracker {
        +present: bool
        +update(seen, t) found/lost/None
    }
    class PoseChecker {
        +exercise: str
        +count: int
        +start(exercise, reps)
        +stop()
        +update(landmarks, t) events
    }
    class BridgeServer {
        +port: int
        +is_connected: bool
        +start()
        +stop()
        +start_exercise(exercise, reps)
        +stop_exercise()
        +send(line)
    }
    class CoachBridgeBox {
        +onInput_onStart()
        +onInput_startExercise(p)
        +onInput_stopExercise()
        +onUnload()
        outputs: personFound, personLost, repDone, repWrong, setDone, connected, disconnected
    }
    class protocol {
        <<module>>
        +encode(command, args) bytes
        +decode(line) (command, args)
    }
    run_coach ..> NaoBridge : uses
    run_coach ..> PresenceTracker : uses
    run_coach ..> PoseChecker : uses
    NaoBridge ..> protocol : uses
    CoachBridgeBox *-- BridgeServer : owns
    NaoBridge ..> BridgeServer : TCP
```

## 4. Link states (laptop side)

```mermaid
stateDiagram-v2
    [*] --> Connecting
    Connecting --> Connecting: refused / unreachable<br/>wait 0.5 s, 1 s, 2 s … max 5 s
    Connecting --> Connected: TCP connected<br/>send HELLO + current presence
    Connected --> Connected: PING every 2 s / PONG
    Connected --> Connecting: NAO closed / send failed
    Connected --> [*]: close()
```

On NAO's side, the box fires `disconnected` if nothing arrives for 6 s, which is
three missed heartbeats.

## 5. Design decisions (useful for the report)

| Decision | Why | Alternative considered |
| --- | --- | --- |
| Plain TCP socket between laptop and NAO | NAOqi's Python SDK is Python 2.7 only, but MediaPipe needs Python 3, so they can't run in one program | The Python 3 `qi` SDK only supports newer NAOqi versions; ROS adds far too much setup for this project |
| NAO is the server, the laptop is the client | NAO's IP is easy to find (chest button) and stays the same; the laptop's changes. The laptop can retry while NAO restarts its behaviour | Laptop as server: NAO would need to know the laptop's IP every session |
| One line of text per message | Easy to read in logs, easy to test by hand (even with `nc`), easy to explain in the report | JSON: more flexible, but not needed for 10 message types |
| Heartbeat (PING/PONG) plus a 6 s timeout | A Wi-Fi dropout doesn't always close the socket, so without it NAO could wait forever | TCP keep-alive: its timing can't be set reliably from a Choregraphe box |
| Box outputs **and** ALMemory events | Outputs are easiest to wire in the FSM; events can be watched in the Memory watcher and caught anywhere | Events only: harder for teammates new to Choregraphe |
| Laptop webcam rather than NAO's camera | Streaming NAO's camera needs ALVideoDevice (Python 2.7) on the laptop, plus a second hop that adds latency. A webcam at chest height also sees seated arms better | NAO's head camera: possible, but lower frame rate and a narrower view of the arms |
| Presence decided on the laptop (0.5 s to find, 2 s to lose) | Stops NAO greeting someone who just walked past, or giving up when a hand covers the camera for a moment | NAO's built-in face tracking: kept for head movement only, not for the interaction logic |
