"""Shared pytest configuration for every workspace member.

Hypothesis profiles (NFR-U0-T4, PBT-08):
- ``dev`` (default): 100 examples per property.
- ``ci``: 300 examples and ``print_blob=True``, so every failure prints a blob that
  replays the exact failing case. Shrinking is never disabled.

Select a profile with the ``HYPOTHESIS_PROFILE`` environment variable. Hypothesis
prints the seed of any failing run; replay it with ``pytest --hypothesis-seed=<seed>``.
"""

import os

from hypothesis import HealthCheck, settings

settings.register_profile("dev", max_examples=100)
settings.register_profile(
    "ci",
    max_examples=300,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
