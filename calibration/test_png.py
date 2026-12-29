"""A 5.x render can carry both a colour profile and a workstation-specific path."""

import struct
import unittest
import zlib
from png_clean import clean_bytes, SIGNATURE


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


class RenderMetadata(unittest.TestCase):
    def test_keep_encoded_profile_without_leaking_paths(self):
        header = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        profile = chunk(b"iCCP", b"sRGB\x00\x00" + zlib.compress(b"profile"))
        path = chunk(b"tEXt", b"File\x00temp/factory-scene.blend")
        data = chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b"")
        src = SIGNATURE + header + profile + path + data
        with self.assertRaises(ValueError):
            clean_bytes(src)
        try:
            result = clean_bytes(src, keep_profile=True)
        except (ValueError, TypeError) as exc:
            self.fail(f"Cannot prepare a colour-managed exhibition render: {exc}")
        self.assertEqual(result, SIGNATURE + header + profile + data)
