"""Pack the CC0 Blender Studio bust as a small, offline WebGL geometry.

Development only. Requires numpy, trimesh and fast-simplification 0.2.0.
Usage: py -3.14 tools/pack-sculpture.py <original .stl> web/hall/sculpture.js
"""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import fast_simplification
import numpy as np
import trimesh

SOURCE_SHA256 = "63cdcac1722ea6bf5d8f6758aafc7c8adee962d7b2e505c79f39eb4ea7e6c86b"


def pack(vertices, faces):
    # Blender's +Z is up. Convert metres to 0.01 mm and centre the face.
    points = (vertices - np.array([1.7858, -0.052, 0.746]))[:, [0, 2, 1]]
    quantised = np.rint(points * [100000, 100000, -100000])
    if len(vertices) >= 65536 or np.max(np.abs(quantised)) > 32767:
        raise ValueError("Geometry outside packing range")
    payload = quantised.astype("<i2").tobytes() + faces.astype("<u2").tobytes()
    model = dict(id="bust", n=len(points), vertices=base64.b64encode(payload).decode("ascii"))
    return (
        "// Blender Studio / Dan Ulrich, CC0. See CREDITS.md.\nwindow.Guangda.sculpture="
        + json.dumps(model)
        + ";\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stl", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.stl.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Use the CC0 head STL referenced in CREDITS.md")
    mesh = trimesh.load(args.stl, process=True)
    vertices, faces = fast_simplification.simplify(
        np.asarray(mesh.vertices), np.asarray(mesh.faces, dtype=np.int32), target_count=69000, agg=6
    )
    args.output.write_text(pack(vertices, faces), encoding="utf-8", newline="\n")
