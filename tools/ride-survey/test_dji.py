import struct
import unittest

import numpy as np

import dji


def number(value):
    """A protobuf number: seven bits a byte, lowest first."""
    data = b""
    while value > 127:
        data, value = data + bytes([value & 127 | 128]), value >> 7
    return data + bytes([value])


def message(field, data):
    return number(field << 3 | 2) + number(len(data)) + data


def frame(place=None):
    """The data of one frame of video, maybe with the drone's latitude and longitude."""
    where = b"" if place is None else b"".join(number(field << 3 | 1) + struct.pack("<d", value)
                                               for field, value in zip((2, 3), place))
    return message(3, message(1, b"\x08\x05") + message(4, message(4, message(1, b"\x08\x01" + where))))


def flight(places):
    """Flight data with ten frames for each place."""
    return message(1, b"\x08\x01") + b"".join(frame(place) * 10 for place in places)


class FlightTest(unittest.TestCase):
    def test_reads_where_the_drone_was_three_times_a_second(self):
        places = dji.read(flight([(38, -108), (38.1, -108.1), (38.2, -108.2)]), 1)

        np.testing.assert_allclose(places, [(0, 38, -108), (1 / 3, 38.1, -108.1), (2 / 3, 38.2, -108.2)])

    def test_leaves_out_frames_without_a_place(self):
        places = dji.read(flight([None, (0, 0), (38, -108)]), 1)

        np.testing.assert_allclose(places, [(2 / 3, 38, -108)])

    def test_reads_what_there_is_of_broken_data(self):
        self.assertEqual(len(dji.read(flight([(38, -108)] * 3)[:-350], 1)), 2)
        self.assertEqual(dji.read(b"", 1).shape, (0, 3))


if __name__ == "__main__":
    unittest.main()
