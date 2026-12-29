**NAO Exercise Coach**



Staying active is important at any age, but exercising on your own at home can sometimes get a bit boring. It can also be easy to lose count of your reps or not perform an exercise correctly.



So, we wanted to explore how a robot could make exercising a little more interactive and enjoyable.



NAO Exercise Coach is a project that uses a NAO robot to guide older adults through three seated arm exercises: shoulder press, lateral raise and bicep curls.



NAO talks to the user, demonstrates each exercise and then uses a laptop camera to track their movements. It counts repetitions out loud and provides feedback when an exercise is done wrongly. For example, it might say "Try to lift a little higher" to help the user adjust their movement.



The aim is to make exercising at home feel more engaging while giving users some guidance and encouragement along the way.



UWE Bristol · Human-Robot Interaction Technologies (UFMFUT-15-3) · 2026/27 · HRI Group 4. Supports UN SDG 3: Good Health and Well-being.





**What a session looks like**



Here's what happens when someone uses NAO Exercise Coach:



1\. The user sits in front of the laptop camera. Once NAO detects someone, it says hello.

2\. NAO asks whether they'd like to exercise and lets them choose between press, raises or curl.

3\. NAO confirms the exercise they've chosen and demonstrates how to perform it.

4\. Once the user says they're ready, NAO starts counting their repetitions out loud: "One! Two!...Five" depending on what was chosen

5\. If a movement isn't quite right, NAO tells the User what they've done wrong and how to correct it . Users can also say "again" to watch the demonstration another time or "easier" to try a shorter set.

6\. Once the exercise is finished, NAO asks whether the user would like to try another exercise or finish or go over it again.



At any question or any part of the session, the user can simply say "stop" to end the session.





&#x20;**How it works**



The project is split into two main parts: the laptop side and the NAO robot side. Both communicate with each other over a network connection.



&#x20;           **Laptop Python 3                                 Nao (Python 2.7 , Choregraphe)**

&#x20; \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_                   \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

&#x20;|                                     |      TCP:5005   |                                  |

&#x20;|  webcam -  Mediaipe pose            |One line messages|  Coach Bridge box (TCP server)   |

&#x20;|         -  PresenceTracker          | --------------> |  Exercise Router + Rep Coach     |

&#x20;|         -  PoseChecker (reps)       | <-------------  |  Dialogue + demonstrations       |
 |         -  NaoBridge (TCP client)   |                 |  State machine (Choregraphe)     |
 |\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_|                 |\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_|





**The laptop: NAO's eyes**



The laptop handles the camera and movement tracking. It uses Google's MediaPipe to detect important body points, including the shoulders, elbows and wrists.



These points are then used to work out how the user is moving, whether they've completed a repetition and whether the movement made is correct.





**NAO: The coach**



NAO handles the interaction with the user. It listens, talks, demonstrates the exercises, counts repetitions and gives feedback when needed.



Why did we split it into two parts?



One of the main reasons is that NAO's software runs on Python 2.7, whereas MediaPipe requires Python 3.



Rather than trying to run everything on the robot, we moved the vision processing to the laptop. The laptop and NAO then communicate by sending short text messages over TCP.



For a more detailed explanation of the architecture and UML diagrams, see **\[docs/architecture.md]**.





**Getting started**



**1. Setting up the laptop (first time only)**



You'll need Python 3.9 or newer.



On Windows, open a terminal and run:



Powershell / Terminal 

**cd hri-coach-main

py -m venv .venv

.venv\\\\Scripts\\\\activate

pip install -r requirements.txt**


On Mac/Linux, use:



**bash

python3 -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt**



Once everything is installed, you can check that the project is working by running the tests:



Powershell / Terminal 

**python -m unittest discover -s tests**




If everything passes, the tests should finish with `OK`.



**>Note: Try not to move the project folder after creating the `.venv` environment. If you move it, the environment may stop working and you'll need to delete it and create it again.**





**2. Getting NAO ready**



1\. Switch NAO on by holding the chest button for around 3 seconds. Wait for it to finish starting up.

2\. Press the chest button \*\*once\*\* to make NAO say its IP address. Make a note of this because you'll need it later.

3\. Open Choregraphe and load `Nao\\nao\_coach\\Nao\_coach.pml`.

4\. Go to Connection -> connect to nao and select your robot

5\. Press Play. Open the Log viewer and wait until you see:



&#x20;  **`Coach Bridge: listening on port 5005`**



**3. Starting the laptop side**



Once NAO is ready, open another terminal and run:



Powershell /Terminal 

**python vision/run\\Nao\_coach.py --host <NAO IP address> --show**




A camera window should open. Stand around 2–3 metres away from the camera so that your hands remain visible, even when your arms are raised.



Once you're in view, NAO should detect you and start the conversation.





**Testing without everything connected**



You don't always need the physical robot and camera to test the project. There are a few ways to test different parts independently.

| **What you want to test**|**Terminal 1**|**Terminal 2**|
|-|-|-|
|Everything working together|Press \*\*Play\*\* on NAO|python vision/run\_coach.py --host <NAO IP address> --show|
|NAO's conversation without the camera|Press \*\*Play\*\* on NAO|python vision/fake\_vision.py --host <NAO IP address> --auto, then type f|
|Camera and rep counting without NAO|python nao/fake\_nao.py|python vision/run\_coach.py --host 127.0.0.1 --show, then type **start shoulder\_press 5** in terminal 1 and  **start shoulder\_press 3** if you want easier|
|Connection between both sides on one laptop|python nao/fake\_nao.py|python vision/fake\_vision.py --host 127.0.0.1 --auto|



There are also two scripts that make testing easier:



**fake\_vision.py** acts as a replacement for the camera. You can type `f` to simulate detecting a person. Using --auto will automatically run through a full set.

**fake\_nao.py** acts as a replacement for the NAO robot, allowing you to test the laptop side without needing the physical robot.



**Note: Only run one laptop program at a time. Close the current program using `q` or Ctrl+C before starting another one. Running two at once can cause them to disconnect from each other.**





**How repetitions are counted**



The file vision/pose\\\_checker.py is responsible for checking the user's movements and deciding whether a repetition has been completed correctly.



It tracks different body points to identify two main positions: down and up.



A repetition is counted when the user moves through the following sequence:



Down → Up → Down



Both arms need to follow the movement, and each position must be held briefly before the repetition is counted.



| **Exercise**|**Down position**|**Up position**|
|-|-|-|
|Shoulder press|Hands by the shoulders|Both hands raised above the head|
|Lateral raise|Arms resting by the sides|Arms extended out at shoulder height|
|Bicep curl|Arms straight down|Forearms curled upwards, with elbows kept low and close to the body|





**Checking your movements**



With --show, the camera window has a "sees:" line telling you what the

checker thinks you're doing (down, up, partial, between, or

arms not fully visible). It's the quickest way to see why a rep didn't count.

This is particularly useful when testing because it helps explain why a repetition might not have been counted.



**Rep logging**



Every repetition that gets assessed is saved in rep\\\_log.csv. The file records the time, exercise and whether the repetition was correct or incorrect.

We used this data as part of our user study. **o videos or photos are saved.**



The thresholds used to decide whether a movement is high enough, low enough and so on can be adjusted near the top of pose\\\_checker.py.





**How the laptop and NAO communicate**



The two sides communicate by sending short text messages over TCP. Each message is sent on a single line.



For example: REP\_DONE 3



Here's what the different messages mean:



|**From -> To**|**Message**|**What it does**|
|-|-|-|
|Laptop -> NAO|PERSON\_FOUND|A person has been detected for 0.5 seconds.|
|Laptop -> NAO|PERSON\_LOST|No person has been detected for 2 seconds.|
|Laptop -> NAO|REP\_DONE <n>|A correct repetition has been completed. 'n' shows number of reps done correctly so far.|
|Laptop -> NAO|REP\_WRONG <hint>|The movement needs to be corrected .|
|Laptop -> NAO		|SET\_DONE <n>|The total number of repetition is done           |
|NAO -> Laptop|START <exercise> <reps>|Starts counting repetitions for that exercise|
|NAO -> Laptop|STOP|Stops the robot at any point|
|Both ways |HELLO,PING/PONG|To maintain connection|



The possible correction hints are **higher, lower, both\_arms, elbows\_in and slower**.



**What happens if the connection drops?**



The connection is designed to handle occasional network problems.



If the Wi-Fi connection drops, the laptop automatically tries to reconnect. NAO responds with **"Give me a moment"** while waiting for the connection to return.



The system also resends its current progress when reconnecting, helping both sides stay in sync. If an invalid or incomplete message is received, it is ignored rather than causing the whole program to crash.





**What's in the project?**



Here's a quick overview of the main folders and files:

| **Path**|**Description**|
|-|-|
|vision/run\_coach.py|This is the  Main laptop program.It handles the camera, MediaPipe, repetition counting and communication with NAO.|
|vision/pose\_checker.py|This checks the user's movements and decides whether repetitions are correct|
|vision/nao\_bridge.py, vision/protocol.py|This handles the laptop side of the connection and the message format.|
|vision/fake\_vision.py|This simulates the camera for testing|
|nao/coach\_bridge\_box.py|The code for the Coach Bridge box, which receives messages from the laptop|
|nao/exercise\_router\_box.py|The code for the Exercise Router box, which handles exercise choices and demonstrations|
|nao/rep\_coach\_box.py|The code for the Rep Coach box, which handles repetition counts and corrections.|
|nao/fake\_nao.py|This simulates the NAO robot for testing|
|Nao\\nao\_coach\\Nao\_coach.pml|This contains the Choregraphe project, including the dialogue, demonstrations and state machine|
|tests/|This are automated tests for checking the connection without needing a robot|
|docs/|This are project documentation, architecture, UML diagrams, Choregraphe setup and study data|





**Troubleshooting**



If something isn't working as expected, here are a few things to check.



|**Problem**|**Possible solution**|
|-|-|
|Can't open file|Make sure that you're in the correct project folder. You should be in the folder containing vision and nao|
|The laptop keeps saying "Connecting…"|Check NAO's IP address, make sure **Play** is running on the physical robot and confirm the log says listening on port 5005|
|"Connected / lost connection" keeps appearing|Make sure that you haven't accidentally started two laptop programs at the same time. Close them and restart just one|
|The log says `Address already in use`|Stop current behaviour, wait around 5 seconds and press Play again|
|NAO keeps saying "Give me a moment"|The laptop program may have stopped, or the network connection may be unstable.|
|Repetitions aren't being counted|Check the \*\*"sees:"\*\* line in the camera window. You may need to move further back so both hands are visible|
|NAO doesn't recognise your speech|Try speaking clearly, standing closer to NAO and saying one word at a time.|
|The wrong webcam opens|Try adding `--camera 1` or `--camera 2` to the command|
|Speech recognition doesn't work in Choregraphed|The virtual robot cannot listen to speech. Use the physical NAO robot instead|





**Known limitations**



There are still a few things that could be improved in the current version:



\- The repetition detection thresholds were tested using our own movements rather than a wide range of different users. People with limited mobility may need different thresholds.

\- The shoulder press currently checks whether the hands reach above the head, but doesn't check whether the arms are fully straight.

\- NAO can only respond to the \*\*"stop"\*\* command when asking questions, not while the user is actively completing a set.

\- If someone leaves the camera's view and then comes back during a session, NAO starts the greeting again.



These are areas that could be explored further in future development.



The team



|**Team member**|**Main responsibility**|
|-|-|
|1|Vision lead – repetition counting (pose\_checker.p`)|
|2|Integration and code lead – laptop-to-NAO communication and Choregraphe boxes|
|3|Dialogue and speech lead|
|4|Animation and exercise demonstrations lead|
|5|State machine and testing lead|







