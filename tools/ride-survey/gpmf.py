"""Read the motion sensor and GPS readings a GoPro stores beside its video, in GoPro's GPMF format."""
import struct
from dataclasses import dataclass, field

import numpy as np

NUMBERS = {"s": ">i2", "S": ">u2", "l": ">i4", "L": ">u4", "f": ">f4"}
GPS_ROW = struct.Struct(">7i2H")


@dataclass
class Second:
    """One block of telemetry, which covers 1.001 seconds."""
    motion: np.ndarray | None = None  # meters per second squared, on three axes
    gps: list = field(default_factory=list)  # rows of latitude, longitude, height, two speeds, day, second, DOP, fix


def items(data, start, end):
    """The name, type, reading size, number of readings and place of each item."""
    while start + 8 <= end:
        if data[start:start + 4] == bytes(4):
            start += 4
            continue
        name = data[start:start + 4].decode("latin1")
        kind, size, count = struct.unpack(">BBH", data[start + 4:start + 8])
        first, last = start + 8, start + 8 + size * count
        if last > end:
            return  # the file was cut off
        yield name, chr(kind), size, count, first, last
        start = first + (size * count + 3 & ~3)


def read(data):
    return [read_second(data, first, last) for name, *_, first, last in items(data, 0, len(data)) if name == "DEVC"]


def read_second(data, start, end):
    second = Second()
    for name, *_, first, last in items(data, start, end):
        if name != "STRM":
            continue
        scale = None
        for name, kind, size, count, first, last in items(data, first, last):
            if name == "SCAL" and kind in NUMBERS:
                scale = np.frombuffer(data[first:last], NUMBERS[kind]).astype(float)
            elif name == "ACCL":
                second.motion = np.frombuffer(data[first:last], ">i2").reshape(count, 3) / scale
            elif name == "GPS9":
                second.gps += [np.array(GPS_ROW.unpack_from(data, first + size * row)) / scale for row in range(count)]
    return second
