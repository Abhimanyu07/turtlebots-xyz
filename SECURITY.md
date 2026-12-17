# Security policy

## Supported code

Security fixes are currently maintained on `main` on a best-effort basis. There
is no long-term support commitment for older commits or deployed robot agents.
The project is intended for supervised robotics on a trusted local network.

## Report a vulnerability privately

Email **rosnect.dev@tutamail.com** with the subject
`turtlebots-xyz security report`. Do not publish exploit details, private keys,
robot credentials, or pairing codes in a public GitHub issue.

Include the affected commit, component, setup, reproduction steps, expected
impact, and a minimal proof of concept when possible. Use test credentials and
avoid operating or probing robots you do not own or have permission to test.
The maintainer will review reports and coordinate fixes and disclosure with the
reporter. Response time depends on maintainer availability; there is no bug
bounty or guaranteed response deadline.

## Trust boundaries and deployment

- Port 8000 is an unauthenticated HTTP directory. Treat names, addresses, and
  heartbeats as observations; they do not establish a robot's identity. Do not
  expose this listener or mDNS discovery to an untrusted network.
- Port 8443 uses HTTPS, operator authentication, and per-robot bearer credentials.
  Protect the operator password. Trust the generated server certificate before
  using browser controls; do not make bypassing certificate errors routine.
- First-time pairing codes expire after 15 minutes. A code pins the certificate
  and enrolls one robot identity. A fresh code can complete an earlier enrollment
  only before that robot's fleet agent has first connected. Treat codes as
  secrets until expired, including in screenshots and logs.
- A valid robot credential identifies a robot; it does not attest to its software
  integrity. The fleet server and the laptop's signing keys are trusted. Signed
  releases can build and execute ROS source as the configured robot user.
- Manual drive inputs expire and input release or browser focus loss requests a
  stop. These mechanisms are not a physical emergency stop or an obstacle
  avoidance system. Other ROS publishers can command the same robot.
- ROS 2 discovery and topics are not authenticated by this project. A ROS domain
  ID and namespace separate graphs and names; they are not access controls.
- The fleet agent runs as `tb3-fleet`; the drive receiver and bringup run as the
  configured ROS account. The installed sudo rule permits only starting/stopping
  the designated bringup service. Review installer changes before applying them.

## Protect credentials and backups

Keep the entire laptop `tb3_tools/tb3_ping/data/fleet/` directory private. It
contains TLS and release-signing keys, the operator password, database, and robot
pairings. Robot credentials are installed under `/etc/tb3-fleet/`. The public
certificates can be shared as needed; the private keys and bearer tokens cannot.
Back up fleet data securely, run only one server for a fleet at a time, and avoid
committing any of these files even to a private repository.

A leaked secret must be replaced or revoked; adding a file to `.gitignore` does
not remove it from Git history. Stop the fleet server before maintenance to its
database. For a leaked robot credential, remove the affected enrollment and
reprovision it with a new credential. If server or signing keys are compromised,
replace the fleet trust material and reprovision affected robots. The project
currently has no automatic key-rotation or recovery command.
