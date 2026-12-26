#!/usr/bin/env python3
"""The C `cobc` writes is C that current compilers take. `cobc` compiles it
with `-w`, and GCC 12 and Clang 14 only warn of what GCC 14 and Clang 16
refuse: a pointer given where a number is taken (or the other way), pointers
of two types, a function or a type not declared. Each program's C, and the
bootstrap seed's, is read (`-fsyntax-only`) with those as errors.

    python3 -I impl/tests/checks/strict_c.py --cobc PATH [--jobs N] [--seed] [DIR|FILE...]

Without a path: impl/conformance. A program `cobc` refuses is passed over.
Python 3 standard library only.
"""
import argparse
import concurrent.futures
import gzip
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
ERRORS = ["int-conversion", "incompatible-pointer-types", "implicit-function-declaration", "implicit-int"]


def flags():
    base = ["-std=gnu11", "-fsyntax-only", "-I", os.path.join(ROOT, "impl", "cbrt", "include")]
    # (Clang counts a dropped `volatile` among the pointers of two types; no compiler refuses that by itself.)
    return base + ["-Werror=" + e for e in ERRORS] + ["-Wno-incompatible-pointer-types-discards-qualifiers"]


def errors(cc, path):
    r = subprocess.run([cc] + flags() + [path], capture_output=True, text=True, errors="replace")
    return [l for l in r.stderr.splitlines() if re.search(r"\berror:", l)] if r.returncode else []


def one(job):
    cobc, src, ccs, tmp, n = job
    out = os.path.join(tmp, "%d.c" % n)
    try:
        r = subprocess.run([cobc, "--emit-c", "-o", out, os.path.basename(src)], cwd=os.path.dirname(src),
                           capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        return src, None, ["cobc --emit-c took over 300 seconds"]
    if r.returncode != 0 or not os.path.exists(out):
        return src, False, []
    bad = []
    for cc in ccs:
        e = errors(cc, out)
        if e:
            bad.append("%s: %d errors, the first: %s" % (cc, len(e), e[0][:300]))
    os.remove(out)
    return src, True, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cobc", required=True)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--seed", action="store_true")
    ap.add_argument("paths", nargs="*")
    a = ap.parse_args()
    ccs = [c for c in ("gcc", "clang") if shutil.which(c)]
    files = []
    for p in a.paths or ([] if a.seed else [os.path.join(ROOT, "impl", "conformance")]):
        if os.path.isdir(p):
            for d, _, fs in os.walk(p):
                files += [os.path.join(os.path.abspath(d), f) for f in fs if f.endswith(".cb")]
        else:
            files.append(os.path.abspath(p))
    files.sort()
    failed = written = 0
    with tempfile.TemporaryDirectory(prefix="strict-c-") as tmp:
        if a.seed:
            c = os.path.join(tmp, "seed.c")
            with gzip.open(os.path.join(ROOT, "impl", "bootstrap", "cobc-seed.c.gz")) as s, open(c, "wb") as o:
                shutil.copyfileobj(s, o)
            for cc in ccs:
                e = errors(cc, c)
                failed += bool(e)
                print("strict_c: the seed under %s: %s" % (cc, "%d errors, the first: %s" % (len(e), e[0][:300]) if e else "ok"))
        jobs = [(os.path.abspath(a.cobc), f, ccs, tmp, n) for n, f in enumerate(files)]
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
            for src, wrote, bad in ex.map(one, jobs):
                written += bool(wrote)
                failed += bool(bad)
                for b in bad:
                    print("  FAILED %s: %s" % (os.path.relpath(src, ROOT), b))
    print("strict_c: %d programs, the C of %d read by %s, %d failed" % (len(files), written, " and ".join(ccs), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
