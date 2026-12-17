# Third-party components and attribution

The [MIT license](LICENSE) applies to original project code and documentation.
External dependencies keep their own licenses. It does not relicense ROS,
TurtleBot3 drivers, Gazebo models, or software installed by rosdep or pip.

## Runtime dependencies

The dashboard declares dependencies on [FastAPI](https://github.com/fastapi/fastapi),
[Pydantic](https://github.com/pydantic/pydantic),
[Uvicorn](https://github.com/Kludex/uvicorn),
[python-zeroconf](https://github.com/python-zeroconf/python-zeroconf), and
[Jinja](https://github.com/pallets/jinja). Consult each installed distribution's
license and license files, including its transitive dependencies, when
redistributing an environment or binary image. In particular, python-zeroconf
uses LGPL-2.1-or-later; this repository's MIT license does not replace those
terms.

The ROS package's dependencies are declared in
[src/robots_bringup/package.xml](src/robots_bringup/package.xml). ROS 2, the
ROBOTIS TurtleBot3 packages, Dynamixel drivers, Gazebo plugins/models, and lidar
drivers retain their upstream licenses and notices. This repository loads
installed ROS/Gazebo assets and patches temporary SDF descriptions at runtime;
check the source asset's license if redistributing the resulting model.

## Community policy

[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) is adapted from Contributor Covenant 2.1
and retains its upstream attribution and links. Its upstream policy text is not
relicensed by this project's MIT license.

If you add third-party source, fonts, media, or models, preserve their notices
and document their origin and license here. Product and project names are used
for identification and do not imply endorsement.
