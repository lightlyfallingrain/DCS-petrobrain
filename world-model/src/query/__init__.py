"""Query API: `describe_position`, plus `find_place_by_name` (name ->
position lookup) and `line_of_sight_clear` (ownship-agnostic
point-A-to-point-B LOS primitive).

See `describe.describe_position` for the contract.
"""

from .describe import describe_position
from .line_of_sight import line_of_sight_clear
from .search import PlaceMatch, find_place_by_name

__all__ = [
    "PlaceMatch",
    "describe_position",
    "find_place_by_name",
    "line_of_sight_clear",
]
