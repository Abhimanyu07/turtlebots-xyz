# Contributing to turtlebots-xyz

Bug reports, documentation fixes, tests, and improvements to simulation and real
robot operation are welcome. Read the [Code of Conduct](CODE_OF_CONDUCT.md).

## Report an issue

Search [existing issues](https://github.com/Abhimanyu07/turtlebots-xyz/issues)
first. For a bug, include the commit, operating system, Python and ROS versions,
robot model and lidar when relevant, reproduction steps, and expected versus
actual behavior. State whether you used simulation or physical hardware.
Include a short, sanitized log excerpt. Remove credentials, pairing codes,
private keys, personal information, and sensitive network details.

Report vulnerabilities privately using [SECURITY.md](SECURITY.md), rather than
opening a public issue. For larger changes, discuss the intended behavior in an
issue before investing in an implementation.

## Development setup

Fork the repository, clone your fork, and create a branch from `main`:

```bash
git clone https://github.com/YOUR_USERNAME/turtlebots-xyz.git
cd turtlebots-xyz
git switch -c fix/describe-the-change
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tb3_tools/tb3_ping/requirements-dev.txt
```

Python 3.10 or later, OpenSSL 3 or later, Bash, and Node.js 24 are used by the
portable checks. ROS is not needed for those checks. To run the dashboard:

```bash
python tb3_tools/tb3_ping/main.py
```

The dashboard stores credentials in `tb3_tools/tb3_ping/data/fleet/`. Keep these
local; never put fleet data in a pull request or example fixture.

## Run checks

From the repository root with the virtual environment active:

```bash
bash scripts/checks.sh
```

This runs the dashboard, enrollment, installer, heartbeat, frame, and SDF tests
that do not need ROS, browser input tests, and shell/JavaScript syntax checks.
Tests use temporary fleet data and local loopback listeners. They do not operate
a physical robot. The `ros` marker identifies the release-build integration test
that needs the Humble underlay and colcon.

For ROS behavior, use Ubuntu 22.04 with ROS 2 Humble, colcon, and initialized
rosdep. Keep ROS tests outside the dashboard virtual environment so the system
Python can load the distribution's ROS packages:

```bash
source /opt/ros/humble/setup.bash
rosdep update --rosdistro humble
rosdep install --from-paths src --ignore-src --rosdistro humble -y
python3 -m pip install -r tb3_tools/tb3_ping/requirements-dev.txt
colcon build --packages-select robots_bringup --symlink-install
source install/setup.bash
export PYTHONPATH="$PWD/tb3_tools/tb3_ping${PYTHONPATH:+:$PYTHONPATH}"
python3 -m pytest src/robots_bringup/test tb3_tools/tb3_ping/test -m 'not linter'
```

The ROS CI job runs these functional tests, including launch descriptions and
signed-release building. Existing ament style checks are available separately:

```bash
cd src/robots_bringup
python3 -m pytest test/test_flake8.py test/test_pep257.py
```

Hardware behavior is not established by CI. For a change to bringup or drive,
report the tested robot model, namespace/domain, hardware settings, and observed
Start, Stop, input release, and focus-loss behavior. Use a clear test area with
an operator able to stop the robot. See [fleet operation](docs/fleet.md).

## Submit a pull request

Keep each pull request focused on one problem. Explain the resulting behavior,
include reproduction steps when fixing a bug, and state what you tested and what
you could not test. Add meaningful regression coverage for behavior changes and
update the user documentation when commands or defaults change.

Follow the surrounding Python, Bash, JavaScript, and ROS naming conventions.
Prefer explicit robot namespaces and configured paths over machine-specific
values. Do not commit generated `build/`, `install/`, `log/`, bytecode, virtual
environments, fleet credentials, or downloaded ROS/vendor packages.

Submit the pull request against `main`. Maintainer review is needed before
merging; keep follow-up changes on the same branch. No contribution agreement or
signed-off commit is currently required. By submitting a contribution, you
confirm you have permission to contribute it and agree to license your original
contribution under [MIT](LICENSE). Retain third-party license and attribution
notices and identify any externally sourced code or assets in the pull request.
