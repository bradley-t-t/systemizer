"""Carries .skills into the installed package. The rest of the packaging is in pyproject.toml, which cannot name a folder
outside the package beside the packages it finds."""
from setuptools import find_packages, setup

SKILLS = "systemizer.constants.skills"

setup(
    packages=[*find_packages(include=["systemizer*"], exclude=["*.__tests__"]), SKILLS],
    package_dir={SKILLS: ".skills"},
)
