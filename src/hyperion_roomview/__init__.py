"""Hyperion Room View: the AudioControl Hyperion APR-16's speaker levels, live, in a room."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("hyperion-roomview")
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "0.0.0"
