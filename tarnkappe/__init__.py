"""Tarnkappe: fast, small detection of personal data in English, German, French and Spanish text."""
from .detect import Detector  # noqa: F401
from .scan import detect_scan  # noqa: F401

__version__ = "0.8.1"
