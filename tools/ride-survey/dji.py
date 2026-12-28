"""Read where a DJI drone was from the flight data in its video, a protobuf message for each frame."""
import struct

import numpy as np

EVERY = 10  # read one frame in this many, about three a second
FRAME = 3  # the field that holds a frame of video
PLACE = (3, 4, 4, 1)  # the fields to go through for the drone's place, starting with the frame
LATITUDE, LONGITUDE = 2, 3


def read(data, seconds):
    """Rows of seconds into the clip, latitude and longitude, for the frames that have a place."""
    frames = [value for field, value in fields(data) if field == FRAME]
    rows = []
    for number in range(0, len(frames), EVERY):
        found = frames[number]
        for step in PLACE[1:]:
            found = dict(fields(found)).get(step, b"")
        place = dict(fields(found))
        if place.get(LATITUDE) and place.get(LONGITUDE):
            rows.append((number / len(frames) * seconds, place[LATITUDE], place[LONGITUDE]))
    return np.array(rows).reshape(-1, 3)


def fields(data):
    """The number and value of each field: bytes, a double, or None for the kinds not needed here."""
    at = 0
    while at < len(data):
        try:
            key, at = number_at(data, at)
            kind, value = key & 7, None
            if kind == 0:
                _, at = number_at(data, at)
            elif kind == 1:
                value, at = struct.unpack_from("<d", data, at)[0], at + 8
            elif kind == 2:
                length, at = number_at(data, at)
                value, at = data[at:at + length], at + length
            elif kind == 5:
                at += 4
            else:
                return
        except (IndexError, struct.error):
            return
        if at > len(data):
            return
        yield key >> 3, value


def number_at(data, at):
    """A protobuf number, seven bits a byte with the lowest first, and where the next thing starts."""
    value = shift = 0
    while True:
        byte = data[at]
        value, shift, at = value | (byte & 127) << shift, shift + 7, at + 1
        if byte < 128:
            return value, at
