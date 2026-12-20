"""Reject impossible known nullable-list counts before durable gameplay intake.

This is a minimum-space check, not a decoder for unknown nested Goal events.
It does not change the original journal or any saved episode policy identity.
"""
import struct
from toz_gameplay_journal import GOAL_EVENT_UPDATE,gameplay_metadata


def guarded_gameplay_metadata(outer_id,body):
    metadata=gameplay_metadata(outer_id,body)
    if outer_id==GOAL_EVENT_UPDATE and metadata['map_entries']:
        first_count=struct.unpack_from('<i',body,19)[0]
        # Remaining groups need at least key64 + list marker8 + count32.
        # Every nullable item in the first group needs at least one marker.
        available=len(body)-23-13*(metadata['map_entries']-1)
        if first_count>available:
            raise ValueError('First Goal list exceeds minimum nullable-marker space')
    return metadata
