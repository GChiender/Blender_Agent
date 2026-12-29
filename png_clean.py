"""Keep PNG pixels and colour information unchanged. Discard ancillary metadata."""
from pathlib import Path
import struct
import zlib

SIGNATURE = b'\x89PNG\r\n\x1a\n'
KEEP = {b'IHDR', b'PLTE', b'IDAT', b'IEND', b'sRGB', b'gAMA', b'cHRM', b'sBIT'}


def clean_bytes(raw: bytes, *, keep_profile: bool = False) -> bytes:
    if not raw.startswith(SIGNATURE):
        raise ValueError('Expected a PNG image')
    pos = len(SIGNATURE)
    result = bytearray(SIGNATURE)
    while pos + 12 <= len(raw):
        size, tag = struct.unpack_from('>I4s', raw, pos)
        end = pos + 12 + size
        if end > len(raw) or zlib.crc32(raw[pos+4:end-4]) != struct.unpack_from('>I', raw, end-4)[0]:
            raise ValueError('Invalid PNG chunk')
        if tag in KEEP or (keep_profile and tag in {b'iCCP', b'cICP'}):
            result.extend(raw[pos:end])
        elif tag in {b'iCCP', b'tRNS', b'acTL'} or tag[0] & 32 == 0:
            raise ValueError('Expected a static 8-bit RGB PNG without ICC or transparency')
        if tag == b'IEND':
            if result[24:26] != bytes([8, 2]):
                raise ValueError('Expected an 8-bit RGB PNG')
            return bytes(result)
        pos = end
    raise ValueError('Missing PNG end chunk')


def copy_clean(source: Path, target: Path) -> None:
    target.write_bytes(clean_bytes(source.read_bytes()))
