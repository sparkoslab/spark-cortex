"""Spark Cortex: one brain vault and one endless conversation, shared by every AI model you use."""
__version__ = "1.0.0"


class Problem(Exception):
    """Something the person or the agent should read. `code` is the HTTP status it becomes on the page."""

    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code
