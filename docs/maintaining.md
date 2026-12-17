# Maintainer guide

The maintainer is [@Abhimanyu07](https://github.com/Abhimanyu07). Private security
and conduct reports go to **rosnect.dev@tutamail.com**. There is currently one
maintainer; do not imply an additional review or escalation team exists.

## GitHub repository settings

The files in Git do not change repository settings. Before announcing a public
release, the repository owner should:

1. Review the license, copyright, upstream provenance, docs, and credential scan.
   MIT applies to original content; retain third-party notices.
2. Confirm the repository's intended visibility and enable Issues and Actions.
   Making a repository public is a separate owner decision.
3. Run the Checks workflow and inspect both portable Python jobs and the ROS 2
   Humble job. A workflow file alone does not establish a passing build.
4. Protect `main` with a ruleset requiring pull requests and passing checks.
   Permit a suitable single-maintainer review policy; do not require an approval
   from the same person who authored the pull request.
5. Enable Dependabot alerts and secret scanning/push protection where available.
   Dependabot version updates are configured monthly in `.github/dependabot.yml`.
   The policy's reporting email works independently of GitHub private reporting.
6. Add a repository description and topics such as `ros2`, `turtlebot3`,
   `robotics`, `multi-robot`, and `gazebo`. Review community files on GitHub.

CI uses read-only repository permissions, does not persist checkout credentials,
and pins external actions to commit hashes. Do not run untrusted pull request
code on robots or self-hosted machines with credentials. The normal PR workflow
must not be converted to `pull_request_target` to gain secrets.

## Before tagging a release

- Review the diff, update [CHANGELOG.md](../CHANGELOG.md), and run the documented
  portable and Humble checks from [CONTRIBUTING.md](../CONTRIBUTING.md).
- Validate simulation and physical Start/Stop/Control on supported hardware.
  Verify input release and focus loss stop manual drive, then record the tested
  OS, ROS, robot model, lidar, and relevant firmware versions in release notes.
- Set the same version in `src/robots_bringup/package.xml` and `setup.py`.
  The initial `0.0.0` metadata does not represent a stable release.
- Check that the release archive excludes generated workspaces, logs, `.env`
  files, robot pairings, and `data/fleet/`. Include the project license and any
  required upstream notices when packaging additional dependencies.
- Create a version tag and GitHub release only after reviewing the resulting
  source archive and release notes. Do not publish a live fleet's credentials or
  signing keys as release assets. Fleet OTA versions are separate from Git tags.

## Credentials and deployment

Keep an encrypted backup of the full laptop fleet directory outside this
repository. Moving that data preserves a fleet's identity, but the paired
hostname must remain reachable and only one server should run for that fleet.
GitHub releases and CI artifacts must never include a live fleet directory.

The project has no automatic fleet key rotation. Coordinate credential
revocation and robot reprovisioning privately after an exposure, and review
history before deciding whether a separate, carefully coordinated history
cleanup is necessary. Removing generated logs from tracking does not erase
previous commits; do not rewrite shared history as routine housekeeping.
