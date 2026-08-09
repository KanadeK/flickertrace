"""FlickerTrace public package interface."""

__version__ = "0.1.1"

from flickertrace.analysis import analyze_path
from flickertrace.models import AnalysisBundle, LightTrace

__all__ = ["AnalysisBundle", "LightTrace", "analyze_path"]
