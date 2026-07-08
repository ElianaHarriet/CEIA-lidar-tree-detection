"""Initialize PyArrow filesystem early to avoid ArrowKeyError conflicts when run alongside other test modules."""
import pyarrow.fs  # noqa: F401
