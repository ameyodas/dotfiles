"""Type detection and actions shared with the copy notifications (clip-actions.py).

The daemon's file has a dash in its name, so it is loaded by path; `clip` is that module.
"""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    "clip_actions", os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "daemons", "clip-actions.py"))
clip = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clip)
