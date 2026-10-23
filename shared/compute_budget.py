"""Resource budget failures shared by core and frontend validation."""


class ComputeBudgetError(ValueError):
    """A requested precision, sample count or amount of work exceeds its limit."""
