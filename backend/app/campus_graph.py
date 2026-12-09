from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class CampusZone:
    id: str
    name: str
    safe_desk: str
    x: int
    y: int


CAMPUS_ZONES: dict[str, CampusZone] = {
    "main_library": CampusZone(
        id="main_library",
        name="Main Library",
        safe_desk="Main Library Security Desk (Lobby)",
        x=50,
        y=42,
    ),
    "student_union": CampusZone(
        id="student_union",
        name="Student Union",
        safe_desk="Student Union Lost & Found Booth",
        x=48,
        y=62,
    ),
    "engineering_quad": CampusZone(
        id="engineering_quad",
        name="Engineering Quad",
        safe_desk="Engineering Hall Reception Desk",
        x=26,
        y=34,
    ),
    "science_hall": CampusZone(
        id="science_hall",
        name="Science Hall",
        safe_desk="Science Hall Atrium Guard Desk",
        x=72,
        y=34,
    ),
    "cafeteria": CampusZone(
        id="cafeteria",
        name="Central Cafeteria",
        safe_desk="Student Union Lost & Found Booth",
        x=66,
        y=58,
    ),
    "gymnasium": CampusZone(
        id="gymnasium",
        name="Campus Rec Center",
        safe_desk="Rec Center Front Desk",
        x=22,
        y=64,
    ),
    "dorm_north": CampusZone(
        id="dorm_north",
        name="North Residence Hall",
        safe_desk="North Quad Residential Security",
        x=48,
        y=16,
    ),
    "dorm_south": CampusZone(
        id="dorm_south",
        name="South Residence Hall",
        safe_desk="South Quad Residential Security",
        x=48,
        y=84,
    ),
    "transit_hub": CampusZone(
        id="transit_hub",
        name="Campus Transit Hub",
        safe_desk="Campus Safety HQ (Transit Gate)",
        x=82,
        y=72,
    ),
    "security_hq": CampusZone(
        id="security_hq",
        name="Campus Safety HQ",
        safe_desk="Campus Safety HQ (24/7 Window)",
        x=30,
        y=80,
    ),
}

CAMPUS_EDGES: dict[str, list[str]] = {
    "main_library": ["engineering_quad", "science_hall", "student_union", "dorm_north"],
    "student_union": ["main_library", "cafeteria", "gymnasium", "dorm_south", "security_hq"],
    "engineering_quad": ["main_library", "dorm_north", "gymnasium"],
    "science_hall": ["main_library", "dorm_north", "cafeteria"],
    "cafeteria": ["student_union", "science_hall", "transit_hub"],
    "gymnasium": ["engineering_quad", "student_union", "security_hq"],
    "dorm_north": ["engineering_quad", "main_library", "science_hall"],
    "dorm_south": ["student_union", "security_hq", "transit_hub"],
    "transit_hub": ["cafeteria", "dorm_south"],
    "security_hq": ["gymnasium", "student_union", "dorm_south"],
}


def shortest_zone_hops(zone_a: str, zone_b: str) -> int | None:
    """Return shortest-path hop distance between two campus zones via BFS."""
    if zone_a not in CAMPUS_ZONES or zone_b not in CAMPUS_ZONES:
        return None
    if zone_a == zone_b:
        return 0
    visited = {zone_a}
    queue: deque[tuple[str, int]] = deque([(zone_a, 0)])
    while queue:
        current, dist = queue.popleft()
        for neighbor in CAMPUS_EDGES.get(current, []):
            if neighbor == zone_b:
                return dist + 1
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, dist + 1))
    return None


def location_proximity_score(zone_a: str, zone_b: str) -> tuple[float, int | None, str]:
    """Compute [0, 1] proximity score, hop count, and human-readable explanation."""
    hops = shortest_zone_hops(zone_a, zone_b)
    name_a = CAMPUS_ZONES[zone_a].name if zone_a in CAMPUS_ZONES else zone_a
    name_b = CAMPUS_ZONES[zone_b].name if zone_b in CAMPUS_ZONES else zone_b

    if hops is None:
        return 0.25, None, f"Unmapped zone link between {name_a} and {name_b}."
    if hops == 0:
        return 1.0, 0, f"Exact zone match at {name_a} (0 campus hops)."

    score = round(math.exp(-0.36 * hops), 4)
    hop_label = "1 hop apart (adjacent)" if hops == 1 else f"{hops} campus hops apart"
    return score, hops, f"{name_a} and {name_b} are {hop_label}."


def get_safe_meeting_point(lost_zone: str, found_zone: str) -> str:
    """Choose an official staffed security/desk location for safe handover."""
    if found_zone in CAMPUS_ZONES:
        return CAMPUS_ZONES[found_zone].safe_desk
    if lost_zone in CAMPUS_ZONES:
        return CAMPUS_ZONES[lost_zone].safe_desk
    return CAMPUS_ZONES["security_hq"].safe_desk


def export_campus_graph() -> dict:
    return {
        "zones": [
            {
                "id": z.id,
                "name": z.name,
                "safe_desk": z.safe_desk,
                "x": z.x,
                "y": z.y,
                "neighbors": CAMPUS_EDGES.get(z.id, []),
            }
            for z in CAMPUS_ZONES.values()
        ]
    }

