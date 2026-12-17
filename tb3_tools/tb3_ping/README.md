# TurtleBot directory and fleet dashboard

Run these two laptop applications on the robot Wi-Fi. The **directory** shows names, addresses, and recent heartbeats. The **fleet dashboard** manages enrolled robots and signed software releases.

## Start the directory

From the repository root on the laptop, using Python 3.10 or later:

```bash
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Open **http://tb3.local:8000/** on the lab network or **http://localhost:8000/** on the laptop. Leave the terminal running so it advertises `tb3.local`. Install the heartbeat on each physical robot using the [robot setup guide](../../src/robots_bringup/README.md).

## Start fleet controls

In another laptop terminal, from the repository root:

```bash
cd tb3_tools/tb3_ping
source .venv/bin/activate
python fleet.py init --host tb3.local
python fleet.py enroll blinky --namespace tb3_0
python fleet.py serve
```

Run `init` once per fleet and `enroll` once per robot. On subsequent starts, activate the environment and run `python fleet.py serve`. Trust `data/fleet/tls.crt` on the operator computer, then open **https://tb3.local:8443/**. The username is `fleet` and the generated password is in `data/fleet/operator.password`.

Copy the robot's pairing directory to that robot and run its installer. Once the agent checks in and the local or assigned release is ready, use **Start bringup**. The **Control** button becomes available when the drive receiver checks in. Hold W/S to move or A/D to rotate. Release the key or press Space to stop.

[Pairing, publishing, rollback, and drive setup](../../docs/fleet.md) · [Heartbeat protocol and Wi-Fi troubleshooting](../../docs/robot-directory.md)
