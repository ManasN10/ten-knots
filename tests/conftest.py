"""Test setup shared by every test file.

Spark starts its Python workers with whatever `python3` is first on PATH, which can be a different
minor version from the one running pytest. Pin both to the interpreter running the tests.
"""

import os
import sys

os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
