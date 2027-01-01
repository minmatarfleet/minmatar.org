#!/usr/bin/env python3
"""Send original recordings to the alliance's footage library.

Needs only Python 3.8 or later. Ask Claude, with the Minmatar Fleet
connector, to store the recordings in a folder; it runs this for you
(docs/media/footage-library.md).

    python footage_upload.py FOLDER --list     # the files, for the connector
    python footage_upload.py FOLDER            # send them

The upload code comes from the FOOTAGE_UPLOAD_CODE environment variable.
Files go in parts; run it again after a stop and it sends only what is
missing. Every part is checked against the file on this computer before a
file counts as stored. It only reads your files: it never changes, moves or
deletes one.
"""

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

API = "https://api.minmatar.org/api/publishing/footage/upload"
VIDEOS = {".mp4", ".mov", ".mkv"}
TRIES = 6
AT_ONCE = 3


class Stopped(Exception):
    """Something a person has to look at."""


def videos(folder):
    found = []
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path.suffix.lower() in VIDEOS:
            stat = path.stat()
            found.append(
                {
                    "name": path.relative_to(folder).as_posix(),
                    "size": stat.st_size,
                    "recorded_on": datetime.date.fromtimestamp(
                        stat.st_mtime
                    ).isoformat(),
                }
            )
    return found


def send(request, timeout):
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read(), reply.headers


def call(api, code, path="", body=None):
    """One request to the site, tried again when it is briefly away."""
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(TRIES):
        request = urllib.request.Request(
            api + path,
            data=data,
            headers={
                "Authorization": f"Bearer {code}",
                "Content-Type": "application/json",
                "User-Agent": "minmatar-footage-upload",
            },
        )
        try:
            return json.loads(send(request, 180)[0])
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise Stopped(
                    "The upload code is wrong or too old. Ask for a new one; "
                    "what was sent is kept."
                ) from e
            if e.code < 500 and e.code != 429:
                raise Stopped(f"The site refused: {e.read().decode()}") from e
            problem = e
        except (OSError, ValueError) as e:
            problem = e
        time.sleep(min(60, 2**attempt))
    raise Stopped(f"The site can't be reached: {problem}")


def read_part(path, number, part_bytes):
    with open(path, "rb") as f:
        f.seek((number - 1) * part_bytes)
        return f.read(part_bytes)


def md5(data):
    return hashlib.md5(data).hexdigest()


def send_part(path, part, part_bytes):
    """True once storage has this part. A failed one is left for the next
    round, which asks for a fresh link."""
    data = read_part(path, part["number"], part_bytes)
    if len(data) != part["size"]:
        raise Stopped(f"{path.name} changed while it was being sent")
    try:
        send(
            urllib.request.Request(part["url"], data=data, method="PUT"), 900
        )
        return True
    except OSError as e:
        print(f"    part {part['number']} will be sent again ({e})")
        return False


def send_file(api, code, path, item, part_bytes):
    count = -(-item["size"] // part_bytes)
    checked = {}  # part number -> the checksum of this computer's copy
    redo, failures = [], 0
    while True:
        plan = call(api, code, f"/{item['id']}/links", {"redo": redo})
        if plan["status"] == "ready":
            return
        redo = []
        for held in plan["held"]:
            number = held["number"]
            if number not in checked:
                checked[number] = md5(read_part(path, number, part_bytes))
            if checked[number] != held["md5"]:
                redo.append(number)
        if plan["send"]:
            with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
                sent = list(
                    pool.map(
                        lambda part: send_part(path, part, part_bytes),
                        plan["send"],
                    )
                )
            print(
                f"    {min(len(plan['held']) + sum(sent), count)}"
                f" of {count} parts"
            )
            if any(sent):
                failures = 0
        if redo or (plan["send"] and not any(sent)):
            failures += 1
            if failures >= TRIES:
                raise Stopped("Storage keeps refusing parts. Try again later.")
            time.sleep(min(60, 2**failures))
            continue
        if plan["send"]:
            continue
        md5s = [checked[n] for n in range(1, count + 1)]
        reply = call(api, code, f"/{item['id']}/finish", {"md5s": md5s})
        if reply["status"] == "ready":
            return
        redo = reply["redo"]
        failures += 1
        if failures >= TRIES:
            raise Stopped("The stored parts keep differing from the file")


def run(api, code, folder):
    """Send every file of the upload; the number that isn't stored."""
    batch = call(api, code)
    missing = 0
    for item in batch["files"]:
        path = folder / item["name"]
        print(f"{item['name']} ({item['size'] / 1e9:.2f} GB)")
        if item["status"] == "ready":
            print("    already stored")
            continue
        try:
            if not path.is_file():
                raise Stopped("It isn't in this folder")
            if path.stat().st_size != item["size"]:
                raise Stopped("Its size changed since the code was made")
            send_file(api, code, path, item, batch["part_bytes"])
            print("    stored and checked")
        except (Stopped, OSError) as e:
            missing += 1
            print(f"    NOT stored: {e}")
    total = len(batch["files"])
    if missing:
        print(f"\n{missing} of {total} files are NOT stored. Run it again.")
    else:
        print(f"\nAll {total} files are stored and checked.")
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("folder", type=pathlib.Path)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--api", default=API, help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # progress as it happens
    if not args.folder.is_dir():
        sys.exit(f"No such folder: {args.folder}")
    if args.list:
        print(json.dumps(videos(args.folder), indent=1))
        return
    code = os.environ.get("FOOTAGE_UPLOAD_CODE", "").strip()
    if not code:
        sys.exit("Set FOOTAGE_UPLOAD_CODE to the code Claude was given")
    try:
        sys.exit(1 if run(args.api, code, args.folder) else 0)
    except Stopped as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
