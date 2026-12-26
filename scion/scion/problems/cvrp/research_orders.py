"""Opt-in public orders, independent of the development test fixture."""

from dataclasses import replace

from .adapter import CvrpAdapter
from .public_observation import CvrpPublicObservationProvider


class _Orders(CvrpPublicObservationProvider):
    def __init__(self, count):
        self.paths = tuple(f"data/research/{i:02}.json" for i in range(1, count + 1))

    def describe(self):
        return replace(super().describe(), fixture_paths=self.paths)


class OrderAdapter(CvrpAdapter):
    def public_observation_provider(self):
        return _Orders(1)


class OrderSetAdapter(CvrpAdapter):
    def public_observation_provider(self):
        return _Orders(4)
