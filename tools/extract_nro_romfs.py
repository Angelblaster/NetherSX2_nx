#!/usr/bin/env python3
"""Extract the RomFS embedded in a homebrew NRO into a directory.

The Korean launcher build reuses the emulator cores, emulator NROs and bundled
resources from an official NetherSX2.nro release, so only the launcher itself has
to be rebuilt.  This reads the NRO asset section written by elf2nro and unpacks
its RomFS (the standard Switch level-3 layout produced by build_romfs).
"""

import argparse
import struct
import sys
from pathlib import Path

EMPTY = 0xFFFFFFFF


def read_romfs_location(nro: bytes):
    if len(nro) < 0x20 or nro[0x10:0x14] != b"NRO0":
        raise ValueError("not an NRO file")
    asset_offset = struct.unpack_from("<I", nro, 0x18)[0]
    if asset_offset + 0x38 > len(nro) or nro[asset_offset:asset_offset + 4] != b"ASET":
        raise ValueError("NRO has no asset section")
    romfs_offset, romfs_size = struct.unpack_from("<QQ", nro, asset_offset + 0x28)
    start = asset_offset + romfs_offset
    if not romfs_size or start + romfs_size > len(nro):
        raise ValueError("NRO has no embedded RomFS")
    return start, romfs_size


def safe_name(raw: bytes) -> str:
    name = raw.decode("utf-8")
    if not name or name in (".", "..") or "/" in name or "\\" in name or "\0" in name:
        raise ValueError(f"unsafe RomFS entry name: {name!r}")
    return name


def extract(romfs: bytes, output: Path):
    (header_size, _dir_hash_off, _dir_hash_size, dir_meta_off, dir_meta_size,
     _file_hash_off, _file_hash_size, file_meta_off, file_meta_size,
     data_off) = struct.unpack_from("<10Q", romfs, 0)
    if header_size != 0x50:
        raise ValueError(f"unexpected RomFS header size 0x{header_size:x}")

    def directory(offset):
        if offset + 0x18 > dir_meta_size:
            raise ValueError("directory entry outside the table")
        parent, sibling, child_dir, child_file, _next, name_size = struct.unpack_from(
            "<6I", romfs, dir_meta_off + offset)
        name = romfs[dir_meta_off + offset + 0x18:dir_meta_off + offset + 0x18 + name_size]
        return sibling, child_dir, child_file, name

    def file(offset):
        if offset + 0x20 > file_meta_size:
            raise ValueError("file entry outside the table")
        _parent, sibling, data, size, _next, name_size = struct.unpack_from(
            "<IIQQII", romfs, file_meta_off + offset)
        name = romfs[file_meta_off + offset + 0x20:file_meta_off + offset + 0x20 + name_size]
        return sibling, data, size, name

    files = 0
    total = 0
    pending = [(0, output)]
    visited = set()
    while pending:
        offset, path = pending.pop()
        if offset in visited:
            raise ValueError("RomFS directory loop")
        visited.add(offset)
        path.mkdir(parents=True, exist_ok=True)
        _sibling, child_dir, child_file, _name = directory(offset)
        entry = child_file
        while entry != EMPTY:
            sibling, data, size, name = file(entry)
            begin = data_off + data
            if begin + size > len(romfs):
                raise ValueError("file data outside the RomFS image")
            (path / safe_name(name)).write_bytes(romfs[begin:begin + size])
            files += 1
            total += size
            entry = sibling
        entry = child_dir
        while entry != EMPTY:
            sibling, _child_dir, _child_file, name = directory(entry)
            pending.append((entry, path / safe_name(name)))
            entry = sibling
    return files, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nro", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    nro = args.nro.read_bytes()
    start, size = read_romfs_location(nro)
    files, total = extract(memoryview(nro)[start:start + size].tobytes(), args.output)
    print(f"Extracted {files} files ({total / 1048576:.1f} MiB) from {args.nro} into {args.output}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error, UnicodeDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)
