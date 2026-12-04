#!/usr/bin/env python3
"""Gunzip XMLTV files and confirm each one parses as XML.

Missing files are reported and left for the publisher to keep the previous
copy. A file that exists but does not parse, or that has no channels, is
removed so it cannot replace a good guide, and the process exits 1.

A full country guide (hundreds of programmes) must also carry show
descriptions and programme poster icons. Below the floor, the file is removed
so a grab that dropped them cannot replace the published guide.
"""

from __future__ import annotations

import gzip
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


# Published guides are thousands of programmes. These floors sit under the
# coverage the current sources actually provide, and above a grab that kept
# titles only or left posters in <image> instead of <icon>.
FULL_GUIDE_PROGRAMMES = 500
MIN_DESC_RATIO = 0.20
MIN_ICON_RATIO = 0.25


def programme_has_desc(programme: ET.Element) -> bool:
    return any(child.tag == "desc" and (child.text or "").strip() for child in programme)


def programme_has_icon(programme: ET.Element) -> bool:
    return any(child.tag == "icon" and (child.get("src") or "").strip() for child in programme)


def inspect(path: Path) -> tuple[int, int, int, int]:
    with gzip.open(path, "rb") as handle:
        payload = handle.read()
    root = ET.fromstring(payload)
    if root.tag != "tv":
        raise ValueError(f"root element is {root.tag!r}, expected 'tv'")
    channels = [element for element in root if element.tag == "channel"]
    programmes = [element for element in root if element.tag == "programme"]
    channel_ids = {element.get("id") for element in channels if element.get("id")}
    programme_channels = {element.get("channel") for element in programmes if element.get("channel")}
    if not channels or not programmes:
        raise ValueError(f"expected channels and programmes, found {len(channels)} and {len(programmes)}")
    missing = programme_channels - channel_ids
    if missing:
        raise ValueError(f"programmes reference unknown channels: {sorted(missing)[:5]}")
    with_desc = sum(1 for programme in programmes if programme_has_desc(programme))
    with_icon = sum(1 for programme in programmes if programme_has_icon(programme))
    if len(programmes) >= FULL_GUIDE_PROGRAMMES:
        desc_ratio = with_desc / len(programmes)
        icon_ratio = with_icon / len(programmes)
        if desc_ratio < MIN_DESC_RATIO or icon_ratio < MIN_ICON_RATIO:
            raise ValueError(
                f"descriptions {with_desc}/{len(programmes)} ({desc_ratio:.1%}), "
                f"programme icons {with_icon}/{len(programmes)} ({icon_ratio:.1%}); "
                f"expected at least {MIN_DESC_RATIO:.0%} with <desc> and "
                f"{MIN_ICON_RATIO:.0%} with <icon>"
            )
    return len(channels), len(programmes), with_desc, with_icon


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: validate_guides.py us.xml.gz mx.xml.gz", file=sys.stderr)
        return 1
    failed = False
    for raw in argv:
        path = Path(raw)
        if not path.is_file():
            print(f"{path}: missing, keeping any previously published file")
            continue
        try:
            channels, programmes, with_desc, with_icon = inspect(path)
        except Exception as error:  # noqa: BLE001 - report gzip/XML failures uniformly
            print(f"{path}: invalid ({error}); removing so it is not published", file=sys.stderr)
            path.unlink(missing_ok=True)
            failed = True
            continue
        desc_pct = 100 * with_desc / programmes if programmes else 0
        icon_pct = 100 * with_icon / programmes if programmes else 0
        print(
            f"{path}: {channels} channels, {programmes} programmes, "
            f"{with_desc} with desc ({desc_pct:.1f}%), {with_icon} with icon ({icon_pct:.1f}%)"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
