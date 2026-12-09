"""Pytest defaults for the portfolio repo."""

import os

# Headless plots. Numerical tests do not import pyplot.
os.environ.setdefault("MPLBACKEND", "Agg")
