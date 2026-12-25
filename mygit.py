#!/usr/bin/env python3
"""mygit - a tiny version control system, built step by step.

Step 1: repository layout + content-addressed object store.
"""
import argparse
import hashlib
import sys
import zlib
from pathlib import Path

REPO_DIR = ".mygit"


# ---------------------------------------------------------------------------
# Repository helpers
# ---------------------------------------------------------------------------

def find_repo(start: Path = None) -> Path:
    """Walk up from `start` until we find a .mygit directory (like git does)."""
    path = (start or Path.cwd()).resolve()
    for candidate in [path, *path.parents]:
        if (candidate / REPO_DIR).is_dir():
            return candidate / REPO_DIR
    sys.exit("fatal: not a mygit repository (or any parent directory)")


def cmd_init(args):
    root = Path(args.path).resolve()
    repo = root / REPO_DIR
    if repo.exists():
        print(f"Reinitialized existing mygit repository in {repo}")
        return
    (repo / "objects").mkdir(parents=True)
    (repo / "refs" / "heads").mkdir(parents=True)
    # HEAD says which branch we're on. The branch file doesn't exist until the first commit.
    (repo / "HEAD").write_text("ref: refs/heads/main\n")
    print(f"Initialized empty mygit repository in {repo}")


# ---------------------------------------------------------------------------
# Object store
#
# Every object is stored as:   "<type> <size>\0<content>"
# Its id is the SHA-1 of that whole byte string.
# On disk it lives zlib-compressed at .mygit/objects/<first 2 hex>/<remaining 38 hex>
# ---------------------------------------------------------------------------

def hash_object(data: bytes, obj_type: str = "blob", write: bool = True) -> str:
    header = f"{obj_type} {len(data)}".encode()
    full = header + b"\x00" + data
    oid = hashlib.sha1(full).hexdigest()
    if write:
        path = find_repo() / "objects" / oid[:2] / oid[2:]
        if not path.exists():  # same content => same id => already stored
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(zlib.compress(full))
    return oid


def resolve_oid(prefix: str) -> str:
    """Allow short hashes (min 4 chars), like git does."""
    if len(prefix) < 4:
        sys.exit(f"fatal: object id '{prefix}' too short")
    obj_dir = find_repo() / "objects" / prefix[:2]
    matches = [prefix[:2] + p.name for p in obj_dir.glob(prefix[2:] + "*")] if obj_dir.is_dir() else []
    if not matches:
        sys.exit(f"fatal: not a valid object name {prefix}")
    if len(matches) > 1:
        sys.exit(f"fatal: ambiguous object name {prefix}")
    return matches[0]


def read_object(oid: str) -> tuple[str, bytes]:
    oid = resolve_oid(oid)
    raw = zlib.decompress((find_repo() / "objects" / oid[:2] / oid[2:]).read_bytes())
    header, _, data = raw.partition(b"\x00")
    obj_type, size = header.decode().split(" ")
    if int(size) != len(data):
        sys.exit(f"fatal: object {oid} is corrupt (size mismatch)")
    return obj_type, data


def cmd_hash_object(args):
    data = Path(args.file).read_bytes()
    print(hash_object(data, args.type, write=args.write))


def cmd_cat_file(args):
    obj_type, data = read_object(args.object)
    if args.mode == "type":
        print(obj_type)
    elif args.mode == "size":
        print(len(data))
    else:  # pretty
        sys.stdout.buffer.write(data)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog="mygit")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create an empty repository")
    p.add_argument("path", nargs="?", default=".")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("hash-object", help="compute object id (and optionally store it)")
    p.add_argument("file")
    p.add_argument("-w", "--write", action="store_true", help="write the object into the store")
    p.add_argument("-t", "--type", default="blob")
    p.set_defaults(func=cmd_hash_object)

    p = sub.add_parser("cat-file", help="show an object's content, type or size")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("-p", dest="mode", action="store_const", const="pretty")
    group.add_argument("-t", dest="mode", action="store_const", const="type")
    group.add_argument("-s", dest="mode", action="store_const", const="size")
    p.add_argument("object")
    p.set_defaults(func=cmd_cat_file)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
