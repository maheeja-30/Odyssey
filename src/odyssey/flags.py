"""Thin wrapper over the Flagsmith Python SDK (>= 6.7) for this experiment.

- `assign()` calls `get_experiment_flag`, which resolves the variant for an identity and
  records the exposure event Flagsmith Experimentation needs.
- `game_completed()` and `played_again()` send the metric events.
"""
from __future__ import annotations

from typing import Any, Protocol

from .policies import Policy

GAME_COMPLETED = "game_completed"
PLAYED_AGAIN = "played_again"


def policy_from_flag(flag: Any) -> Policy:
    """Map a resolved flag to a policy.

    The flag *value* names the policy (`fixed`, `adaptive`, `humanlike`). The *variant key*
    can differ: Flagsmith names the control variant `control`. So the value is read first,
    and the variant key is only a fallback.
    """
    for candidate in (getattr(flag, "value", None), getattr(flag, "variant", None)):
        policy = Policy.parse(candidate, default=None)
        if policy is not None:
            return policy
    return Policy.FIXED


class ExperimentClient(Protocol):
    def assign(self, identifier: str, traits: dict[str, Any]) -> Policy: ...
    def game_completed(self, identifier: str, score: float, metadata: dict[str, Any]) -> None: ...
    def played_again(self, identifier: str, metadata: dict[str, Any]) -> None: ...
    def close(self) -> None: ...


class FlagsmithExperiment:
    def __init__(self, environment_key: str, api_url: str, flag_name: str):
        if not environment_key:
            raise ValueError("FLAGSMITH_ENVIRONMENT_KEY is empty")
        from flagsmith import Flagsmith  # imported here so tests don't need a server

        self._client = Flagsmith(environment_key=environment_key, api_url=api_url, enable_events=True)
        self._flag = flag_name

    def assign(self, identifier: str, traits: dict[str, Any]) -> Policy:
        flag = self._client.get_experiment_flag(self._flag, identifier, traits)
        return policy_from_flag(flag)

    def game_completed(self, identifier: str, score: float, metadata: dict[str, Any]) -> None:
        self._client.track_event(GAME_COMPLETED, identifier=identifier, value=score, metadata=metadata)

    def played_again(self, identifier: str, metadata: dict[str, Any]) -> None:
        self._client.track_event(PLAYED_AGAIN, identifier=identifier, metadata=metadata)

    def close(self) -> None:
        self._client.close()


class RecordingExperiment:
    """Offline stand-in: assigns round-robin and records events. For tests and dry runs only."""

    def __init__(self, policies: tuple[Policy, ...] = tuple(Policy)):
        import threading

        self._policies = policies
        self._next = 0
        self._lock = threading.Lock()
        self.assignments: dict[str, Policy] = {}
        self.events: list[tuple[str, str, Any]] = []

    def assign(self, identifier: str, traits: dict[str, Any]) -> Policy:
        with self._lock:
            if identifier not in self.assignments:
                self.assignments[identifier] = self._policies[self._next % len(self._policies)]
                self._next += 1
            return self.assignments[identifier]

    def game_completed(self, identifier: str, score: float, metadata: dict[str, Any]) -> None:
        with self._lock:
            self.events.append((GAME_COMPLETED, identifier, score))

    def played_again(self, identifier: str, metadata: dict[str, Any]) -> None:
        with self._lock:
            self.events.append((PLAYED_AGAIN, identifier, None))

    def close(self) -> None:
        pass
