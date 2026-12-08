"""Minimal setup.py shim — compile the C++ extension with CMake first.

  tools/glacier build --preset cuda|metal|cpu    (in the glacier repository)

Then install in development mode:

  pip install -e python                         (in the glacier repository)
"""
from setuptools import setup
setup()
