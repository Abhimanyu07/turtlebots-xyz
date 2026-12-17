# Los gehts TurtleBots! · C-069 Lab

A small FastAPI app that runs on your laptop and advertises **http://tb3.local:8000/** using mDNS. Robots POST their names; the dashboard shows their IPs and online/offline status, with animated TurtleBot illustrations. Everything runs locally, including the page assets.

For one-tap bringup, robot logs, and signed OTA releases, see the [fleet setup and rollout guide](fleet.md).

## Start on the laptop

Connect the laptop to the robot Wi-Fi. From the repository root, use Python 3.10+:

```sh
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Open **http://tb3.local:8000/**. On the laptop, `http://localhost:8000/` also works. Stop with Ctrl+C. Run only one instance on the network.

### Firefox: homepage blocked by HTTPS-Only mode

If Firefox shows **Secure Site Not Available**, it may be upgrading the dashboard's HTTP address to HTTPS. This server listens for plain HTTP on port 8000. Use the full address **http://tb3.local:8000/**, including `http://`.

On each affected computer, in a normal Firefox window:

1. Open **Settings → Privacy & Security** and find **HTTPS-Only Mode**. Depending on the version, it may be under **Connection and software security → Advanced settings**.
2. Open **Manage Exceptions…** and enter `http://tb3.local:8000`.
3. Choose **Turn Off**, then **Save Changes**, and reopen the dashboard. This saves an exception for this site; HTTPS-Only mode can remain enabled elsewhere.

For a temporary visit, the warning page's **Continue to HTTP Site** button also works. See [Mozilla's HTTPS-Only instructions](https://support.mozilla.org/en-US/kb/https-only-prefs). This requires no robot or server changes.

For centrally managed lab computers, IT can deploy Firefox's [HttpAllowlist policy](https://firefox-admin-docs.mozilla.org/reference/policies/httpallowlist/) with the origin `http://tb3.local:8000` (Firefox 127+ / ESR 128+).

If Firefox instead says **Server Not Found**, try `http://<laptop-Wi-Fi-IP>:8000/`, using the LAN IP printed when the server starts. If that works, investigate `.local` name resolution on the affected computer. `localhost` only works on the laptop running this app.

To serve the dashboard over HTTPS without browser exceptions, add an HTTPS reverse proxy on the laptop with a certificate trusted by the viewing computers. Keep the existing HTTP listener and `/robot_data` endpoint on port 8000 for robot heartbeats; use a separate HTTPS port for browsers. Homepage JavaScript cannot override Firefox's connection policy because it runs only after the page loads.

## Add to robot bringup

Copy `robot/heartbeat.py` onto each robot. It needs only Python 3, with no extra Python packages. Run it alongside bringup, using a permanent, unique name:

```sh
python3 /path/to/heartbeat.py --name timmy
```

Use `shark` on another robot, for example. Names use letters, digits, underscores or hyphens, up to 40 characters, and are stored lowercase. The helper runs continuously; launch it as a separate process so it doesn't block ROS bringup. For a ROS 2 Python launch file, add this action to your existing `LaunchDescription`:

```python
from launch.actions import ExecuteProcess

ExecuteProcess(
    cmd=['python3', '/path/to/heartbeat.py', '--name', 'timmy'],
    output='screen',
)
```

The helper reads the integer `ROS_DOMAIN_ID` from its environment (defaults to `0`). You can also pass `--ros-domain-id 42`; use the same value as the robot's ROS bringup. Each card displays it next to the IP address.

The helper sends **POST `http://tb3.local:8000/robot_data`** immediately on startup, then waits 10 seconds between requests:

```json
{"name": "timmy", "ros_domain_id": 42}
```

The server reads the IP from the connection. Existing clients can also send `{"name":"timmy","ip":"192.168.1.73"}`. Every POST updates the existing entry for that name and resets its last-seen time. The default offline timeout is 20 seconds. Robots may send a positive integer `heartbeat_interval` in seconds. For those robots the timeout is the greater of 20 seconds and twice the reported interval. The page refreshes its robot cards every 5 seconds, so new robots and status changes appear on the next refresh (normally within 5 seconds).

Send heartbeats more often than the offline timeout: sending every 20 seconds with a 20-second timeout would leave no margin for network delays. If a robot stops sending, its card normally changes to offline 20–25 seconds after its last successful heartbeat. A later POST makes it online again.

Keep the helper as a separate process in bringup, as in the launch example above. Its HTTP requests and sleeps run in that process; do not call the looping `main()` function inside a ROS node callback or while constructing the launch description. If the dashboard is unavailable, the helper catches connection errors and retries; bringup can continue. Each request has a 5-second timeout. Run one helper per robot with a unique name so its updates only replace its own entry.

The API accepts `ros_domain_id` or `ROS_DOMAIN_ID` as an integer; omitted values default to `0` for existing clients.

Repeating the POST matters: it handles changing robot IPs and lets robots register when the laptop starts after them. “Online” means a recent heartbeat, not a ROS health check. The registry is in memory: restarting the server clears it, and active robots reappear on their next heartbeat.

## Network notes

- Devices must share the same local network, with client-to-client traffic and mDNS multicast (UDP 5353) allowed. The laptop must accept TCP 8000. Some university/guest Wi-Fi networks isolate devices even on the same Wi-Fi name.
- Ubuntu robots need working `.local` resolution. If missing, run `sudo apt install avahi-daemon libnss-mdns` and `sudo systemctl enable --now avahi-daemon`. Check with `getent hosts tb3.local` while the server is running.
- If a VPN or second interface causes the wrong laptop IP to be advertised, run `TB3_ADVERTISE_IP=192.168.1.42 python main.py`, using your actual Wi-Fi IPv4 address.
- Restart the server if the **laptop's** IP/network changes. Robot IP changes are picked up automatically. Keep the laptop awake during use.
- This is an unauthenticated directory for a trusted lab network. Each robot needs a unique name; duplicate names overwrite each other.

## Where to make changes

| File | What it does |
| --- | --- |
| `main.py` | mDNS startup/shutdown, POST registration, in-memory robot list, HTML rendering |
| `templates/index.html` | Homepage layout and TurtleBot SVG artwork |
| `templates/robots.html` | Robot cards and empty state |
| `static/styles.css` | Styling, mobile layout and animations |
| `static/dashboard.js` | Refresh, search, filters and IP copying |
| `robot/heartbeat.py` | Small POST loop to run on each robot |

Change `OFFLINE_AFTER` in `main.py` for the offline timeout; keep it above the heartbeat interval. CSS/HTML changes need no build. Restart Python after backend changes.

The homepage and its refresh return HTML. `/robot_data` is POST-only; the old `/get_data` endpoint and FastAPI's API documentation routes are disabled. IPs are displayed as copyable text, with no links to robot web services.

References: [mDNS protocol](https://datatracker.ietf.org/doc/html/rfc6762/), [python-zeroconf](https://python-zeroconf.readthedocs.io/en/stable/api.html), [Ubuntu/Linux mDNS resolution](https://github.com/avahi/nss-mdns), [ROS 2 process launch](https://github.com/ros2/launch/blob/rolling/launch/launch/actions/execute_process.py).
