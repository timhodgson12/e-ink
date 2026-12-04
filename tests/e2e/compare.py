#!/usr/bin/env python3
"""Compare real-server captures against the mockup captures, pairwise.

    .venv/bin/python tests/e2e/compare.py <mockdir> <realdir>

Prints per-shot RMS pixel difference (0 = identical) and a verdict; nonzero
exit if any shot exceeds the threshold. Layout/layout-colour differences show
up immediately; small antialiasing noise does not.
"""
import sys
from pathlib import Path

from PIL import Image

THRESHOLD = 6.0  # RMS per channel; antialias noise sits ~1-3


def rms(a: Image.Image, b: Image.Image) -> float:
    if a.size != b.size:
        return 999.0
    ab, bb = a.tobytes(), b.tobytes()
    n = len(ab)
    acc = 0
    for i in range(0, n, 997):  # stride sample: fast, stable
        acc += (ab[i] - bb[i]) ** 2
    return (acc / (n // 997)) ** 0.5 if n // 997 else 0.0


def main():
    mock, real = Path(sys.argv[1]), Path(sys.argv[2])
    shots = sorted(p.stem for p in real.glob("*.png"))
    bad = []
    for name in shots:
        m, r = mock / f"{name}.png", real / f"{name}.png"
        if not m.exists():
            print(f"  ? {name}: no mockup counterpart")
            continue
        d = rms(Image.open(m).convert("RGB"), Image.open(r).convert("RGB"))
        flag = "" if d < THRESHOLD else "  <-- DIFF"
        if d >= THRESHOLD:
            bad.append(name)
        print(f"{d:7.2f}  {name}{flag}")
    print(f"\n{len(shots) - len(bad)}/{len(shots)} within rms<{THRESHOLD}")
    if bad:
        print("diffs:", ", ".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
