# SPDX-License-Identifier: LicenseRef-OPD2515-NC-1.0
"""Check OPD2515 motion endpoints in the packed UniXNU Apple device tree."""
from __future__ import annotations

import struct

USAGES = {b"accel": 3, b"gyro": 9}


def validate(adt: bytes) -> dict:
    """Check complete nodes, not byte strings embedded in unrelated property data."""
    if not isinstance(adt, bytes):
        raise ValueError("expected a packed ADT")
    paths = set()
    found = set()

    def visit(pos: int, parent: tuple | None = None) -> int:
        if (parent and len(parent) > 64) or pos + 8 > len(adt):
            raise ValueError("invalid ADT depth or truncated header")
        count, children = struct.unpack_from("<II", adt, pos)
        pos += 8
        props = {}
        for _ in range(count):
            if pos + 36 > len(adt):
                raise ValueError("truncated ADT property header")
            field, size = struct.unpack_from("<32sI", adt, pos)
            pos += 36
            key = field.partition(b"\0")[0]
            if not key or len(key) > 31 or field != key.ljust(32, b"\0") or key in props:
                raise ValueError("invalid or duplicate ADT property")
            end = pos + size
            aligned = (end + 3) & ~3
            if aligned > len(adt) or any(adt[end:aligned]):
                raise ValueError("invalid ADT property size or padding")
            props[key] = adt[pos:end]
            pos = aligned
        name = props.get(b"name", b"")
        if len(name) < 2 or not name.endswith(b"\0") or b"\0" in name[:-1] or b"/" in name:
            raise ValueError("invalid ADT node name")
        key = name[:-1]
        path = () if parent is None else (*parent, key)
        if path in paths or (parent is None and key != b"device-tree"):
            raise ValueError("duplicate ADT node or unexpected root")
        paths.add(path)
        if key in USAGES:
            if parent != (b"arm-io",) or props != {
                b"name": name,
                b"device-usage-page": struct.pack("<I", 0xff00),
                b"device-usage": struct.pack("<I", USAGES[key]),
            } or children:
                raise ValueError("unexpected motion node path, properties or children")
            found.add(key)
        for _ in range(children):
            pos = visit(pos, path)
        return pos

    if visit(0) != len(adt) or found != USAGES.keys():
        raise ValueError("expected exactly /arm-io/accel and /arm-io/gyro in the complete ADT")
    return {"ok": True, "nodes": [key.decode() for key in USAGES]}
