#!/usr/bin/env python3
"""Cut EVE's ship renders out of their background, for the fitting ring.

Each `public/images/ships/cutouts/<type id>.webp` is made once, looked at by a
person, and served as a plain file; `src/data/ship_cutouts.json` lists them. A
hull without one shows its ordinary render, faded into the ring.

Needs `pip install onnxruntime numpy pillow` and the IS-Net model (180 MB):
https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx

Usage, from frontend/app:
    python3 scripts/cutout_ships.py --model isnet-general-use.onnx 587 32880

Look at every new picture on a dark red ground: a hull part that is see-through
needs `--thorough`, which adds up four readings of the picture.
"""
import argparse
import io
import json
import pathlib
import urllib.request

import numpy as np
import onnxruntime
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDER = ROOT / "public/images/ships/cutouts"
LISTED = ROOT / "src/data/ship_cutouts.json"
RENDER = "https://images.evetech.net/types/{}/render?size=1024"
SIZE = 512


def ship_mask(session, pixels: np.ndarray, thorough: bool) -> np.ndarray:
    """How much each pixel is ship, 0 to 1."""
    readings = [(1.0, False)]
    if thorough:
        readings += [(0.6, False), (1.0, True), (0.6, True)]
    masks = []
    for gamma, mirrored in readings:
        values = (pixels / pixels.max()) ** gamma - 0.5
        if mirrored:
            values = values[:, ::-1]
        batch = values.transpose(2, 0, 1)[None].astype(np.float32)
        mask = session.run(None, {session.get_inputs()[0].name: batch})[0][0, 0]
        mask = (mask - mask.min()) / (mask.max() - mask.min())
        masks.append(mask[:, ::-1] if mirrored else mask)
    return np.max(masks, axis=0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("type_ids", type=int, nargs="+")
    parser.add_argument("--model", required=True)
    parser.add_argument("--thorough", action="store_true", help="for a ship that comes out partly see-through")
    args = parser.parse_args()

    session = onnxruntime.InferenceSession(args.model)
    FOLDER.mkdir(parents=True, exist_ok=True)
    for type_id in args.type_ids:
        with urllib.request.urlopen(RENDER.format(type_id), timeout=30) as response:
            render = Image.open(io.BytesIO(response.read())).convert("RGB").resize((1024, 1024), Image.LANCZOS)
        mask = ship_mask(session, np.asarray(render, np.float32), args.thorough)
        render.putalpha(Image.fromarray((mask * 255).astype(np.uint8)))
        render.resize((SIZE, SIZE), Image.LANCZOS).save(FOLDER / f"{type_id}.webp", quality=80, method=6)
        print(type_id)

    LISTED.write_text(json.dumps(sorted(int(file.stem) for file in FOLDER.glob("*.webp"))) + "\n")


if __name__ == "__main__":
    main()
