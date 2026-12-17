"""
Candidate Steam installation roots for the user Decky runs the plugin as
"""
import decky
from pathlib import Path
from typing import List


def steam_roots() -> List[Path]:
    """Steam roots to probe, in order (duplicates removed). DECKY_USER_HOME first, so a user
    other than `deck` works; /home/deck is kept as a last resort."""
    candidates = []
    for home in (Path(decky.DECKY_USER_HOME), Path.home(), Path("/home/deck")):
        candidates += [home / ".local/share/Steam", home / ".steam/steam"]
    return list(dict.fromkeys(candidates))
