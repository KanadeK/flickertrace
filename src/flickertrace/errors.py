"""Domain exceptions with stable CLI exit semantics."""


class FlickerTraceError(Exception):
    """Base class for expected, user-actionable failures."""


class InputError(FlickerTraceError):
    """The input cannot be decoded or does not contain a usable trace."""


class AnalysisError(FlickerTraceError):
    """The trace is readable but cannot support the requested analysis."""


class ReportError(FlickerTraceError):
    """A report cannot be written or verified safely."""
