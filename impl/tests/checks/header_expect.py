#!/usr/bin/env python3
# A conformance case that records its standard output twice, in its header
# (`// expect-stdout-hex:`, read by impl/conformance/run.py) and in its
# NAME.expect (`stdout-hex`, read by cbtest), must record the same bytes in
# both: Update 218 changed a message, re-recorded the .expect alone, and the
# run that reads headers failed after the push.
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
both = 0
bad = []
for cb in sorted(glob.glob(os.path.join(ROOT, "impl/conformance/**/*.cb"), recursive=True)):
    ex = cb[:-3] + ".expect"
    if not os.path.exists(ex):
        continue
    with open(cb, encoding="utf-8") as f:
        h = re.search(r"^// expect-stdout-hex: ?([0-9a-f]*)\s*$", f.read(), re.M)
    if not h:
        continue
    with open(ex, encoding="utf-8") as f:
        e = re.search(r"^stdout-hex ?([0-9a-f]*)\s*$", f.read(), re.M)
    both += 1
    if not e or e.group(1) != h.group(1):
        bad.append(os.path.relpath(cb, ROOT))
for b in bad:
    print("header_expect: %s: the header's expect-stdout-hex is not its .expect's stdout-hex" % b)
print("header_expect: %d cases record their output in both places, %d disagree" % (both, len(bad)))
sys.exit(1 if bad else 0)
