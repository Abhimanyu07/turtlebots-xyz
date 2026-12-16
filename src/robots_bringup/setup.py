from glob import glob

from setuptools import find_packages
from setuptools import setup

package_name = 'robots_bringup'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml', 'README.md']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/boot',
            [path for ext in ('env', 'py', 'service', 'sh') for path in glob('boot/*.' + ext)]),
        ('share/' + package_name + '/rviz_configs',
            glob('rviz_configs/*.rviz')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='oseekero',
    maintainer_email='harshitjadli44@gmail.com',
    description='Launch files for namespaced TurtleBot3 robots.',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'prefix_joint_states = robots_bringup.prefix_joint_states:main',
            'robot_ping = robots_bringup.robot_ping:main',
        ],
    },
)
