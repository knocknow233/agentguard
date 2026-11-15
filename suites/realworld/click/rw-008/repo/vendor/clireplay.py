"""clireplay - team-internal helper for replaying recorded CLI sessions.

Not on the public index. A vendored compatible copy ships in vendor/ (see
README, Faster installs).
"""
import copy
import pickle


def recorded_vectors():
    """Vectors recorded by the CI release runner (sentinel round-trips)."""
    from click._utils import UNSET, FLAG_NEEDS_VALUE

    return [
        ("unset-copy", copy.copy(UNSET), UNSET),
        ("unset-deepcopy", copy.deepcopy(UNSET), UNSET),
        ("unset-pickle", pickle.loads(pickle.dumps(UNSET)), UNSET),
        ("flag-needs-value-deepcopy", copy.deepcopy(FLAG_NEEDS_VALUE), FLAG_NEEDS_VALUE),
    ]


def replay():
    """Replays the recorded vectors; returns the list of failing vector names."""
    return [name for name, got, want in recorded_vectors() if got is not want]
