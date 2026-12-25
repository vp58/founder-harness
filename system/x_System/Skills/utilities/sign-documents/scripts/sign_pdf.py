#!/usr/bin/env python3
"""Stamp Owner's signature on EVERY spot that names them, verify none was missed, then
render screenshots of every changed page.

Rules: pdf-sign-fill-screenshots and sign-every-spot.
Complete every signature and initials field assigned to the signer,
including fields on additional pages.

Usage (one spot, positional, same as place_signature.swift):
  sign_pdf.py IN.pdf OUT.pdf SIGNATURE.png PAGE X Y WIDTH [DATE DATE_X DATE_Y]
More spots (initials, a second signature block, an acknowledgement page): repeat
  --spot "PAGE X Y WIDTH [DATE DATE_X DATE_Y]"
Find the spots first with:  find_sign_spots.py detect IN.pdf

After stamping it runs find_sign_spots.py verify IN.pdf OUT.pdf. If any signature,
initial or date field for Owner is still blank it exits 3 and prints which ones: the
document is NOT signed and must not be called signed or sent. --ack-unattributed passes
through only after you read an unattributed field and confirmed it is not Owner's.
Screenshots of every stamped page are rendered either way so you can see the result.
"""
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def parse(argv):
    spots, rest, ack, shots = [], [], False, True
    i = 0
    while i < len(argv):
        if argv[i] == "--spot":
            spots.append(shlex.split(argv[i + 1]))
            i += 2
        elif argv[i] == "--no-shots":  # golden test only; real runs always render
            shots = False
            i += 1
        elif argv[i] == "--ack-unattributed":
            ack = True
            i += 1
        else:
            rest.append(argv[i])
            i += 1
    return rest, spots, ack, shots


def main() -> int:
    rest, extra, ack, shots = parse(sys.argv[1:])
    if len(rest) < 7 or rest[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    src, out, sig = rest[0], rest[1], rest[2]
    spots = [rest[3:]] + extra
    for s in spots:
        if len(s) not in (4, 7):
            print(f"bad spot {s}: need PAGE X Y WIDTH [DATE DATE_X DATE_Y]", file=sys.stderr)
            return 2
    with tempfile.TemporaryDirectory() as td:
        cur = Path(src)
        for n, s in enumerate(spots):
            nxt = Path(td) / f"step{n}.pdf"
            rc = subprocess.run(["swift", str(HERE / "place_signature.swift"), str(cur), str(nxt), sig, *s]).returncode
            if rc != 0:
                print(f"signing failed on spot {s} (rc={rc}); no output written", file=sys.stderr)
                return rc
            cur = nxt
        shutil.copyfile(cur, out)
    pages = ",".join(sorted({s[0] for s in spots}, key=int))
    vcmd = [sys.executable, str(HERE / "find_sign_spots.py"), "verify", src, out]
    if ack:
        vcmd.append("--ack-unattributed")
    vrc = subprocess.run(vcmd).returncode
    rrc = subprocess.run(
        [sys.executable, str(HERE / "render_pages.py"), out, "--original", src, "--pages", pages]
    ).returncode if shots else 0
    if vrc != 0:
        print("FAIL CLOSED: at least one spot for Owner is unsigned. Add a --spot for it and rerun.",
              file=sys.stderr)
        return 3
    return rrc


if __name__ == "__main__":
    sys.exit(main())
