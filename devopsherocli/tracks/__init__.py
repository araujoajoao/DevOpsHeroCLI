"""Tracks catalog registry for DevOpsHeroCLI."""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from devopsherocli.models import Mission, Track
from devopsherocli.tracks.aws_track import AWS_TRACK
from devopsherocli.tracks.datadog_track import DATADOG_TRACK
from devopsherocli.tracks.docker_track import DOCKER_TRACK
from devopsherocli.tracks.git_track import GIT_TRACK
from devopsherocli.tracks.k8s_track import K8S_TRACK
from devopsherocli.tracks.linux_track import LINUX_TRACK
from devopsherocli.tracks.sysadmin_track import SYSADMIN_TRACK
from devopsherocli.tracks.terraform_track import TERRAFORM_TRACK

ALL_TRACKS: List[Track] = [
    LINUX_TRACK,
    SYSADMIN_TRACK,
    GIT_TRACK,
    DOCKER_TRACK,
    AWS_TRACK,
    TERRAFORM_TRACK,
    K8S_TRACK,
    DATADOG_TRACK,
]

TRACKS_MAP: Dict[str, Track] = {t.id: t for t in ALL_TRACKS}


def first_uncompleted_mission(track: Track, completed: Set[str]) -> Optional[Mission]:
    """Where a track resumes: its first mission not yet completed (or the first one)."""
    for m in track.missions:
        if m.id not in completed:
            return m
    return track.missions[0] if track.missions else None


def get_mission(track_id: str, mission_id: str) -> Optional[Mission]:
    track = TRACKS_MAP.get(track_id)
    if not track:
        return None
    for m in track.missions:
        if m.id == mission_id:
            return m
    return None


def get_next_mission(
    current_track_id: str,
    current_mission_id: str,
    completed_missions: Optional[Set[str]] = None,
) -> Optional[Tuple[str, str]]:
    """Next mission in order: 1 -> 2 -> 3, matching the X/Y counter and the locks.

    With ``completed_missions``, missions already done are skipped (first the ones
    after the current mission, then any earlier gap). When the track has nothing
    left, continue at the first mission of the next track.
    """
    track = TRACKS_MAP.get(current_track_id)
    if not track:
        return None

    completed = completed_missions or set()
    ids = [m.id for m in track.missions]
    start = ids.index(current_mission_id) + 1 if current_mission_id in ids else 0
    for m in track.missions[start:] + track.missions[:start]:
        if m.id != current_mission_id and m.id not in completed:
            return current_track_id, m.id

    track_keys = [t.id for t in ALL_TRACKS]
    if current_track_id in track_keys:
        curr_idx = track_keys.index(current_track_id)
        if curr_idx + 1 < len(track_keys):
            next_t = ALL_TRACKS[curr_idx + 1]
            if next_t.missions:
                return next_t.id, next_t.missions[0].id

    return None
