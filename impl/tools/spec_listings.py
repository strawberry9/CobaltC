#!/usr/bin/env python3
"""The std source listings in spec/21, kept equal to the source (D-0349).

spec/21 shows the source of many `std` functions (and a few structs, enums
and constants) as indented listings and says that every build computes
exactly the listing. This tool finds each listing, finds the same item in
`impl/std/**/*.cb` by its name (`fn Type::name`, `export fn`, `unsafe extern
fn` and so on; several items of one name are told apart by their signature,
then by the likeness of their text), and compares the text.

    python3 impl/tools/spec_listings.py            # same as --check
    python3 impl/tools/spec_listings.py --check    # exits 1, listing every listing that differs or whose item is gone
    python3 impl/tools/spec_listings.py --write    # replaces each differing listing by the current source, exactly

A listing is the `//` comment lines directly above the item, then the item
from its first line to its closing `}` (or its `;` for a declaration), at
the indentation the spec gives it. `///` documentation lines are part of a
listing only when the listing has them already (the spec shows them in a
few places and not in most). An item that no longer exists is reported and
never rewritten: point its listing at the successor by hand, or delete it.
A listing marked `-- ` annotations (the tables of section 0) is a summary,
not a listing, and is left alone.
Standard library only, no third-party modules; runs on Windows too.
"""
import difflib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STD = os.path.join(ROOT, "impl", "std")
SPEC21 = os.path.join(ROOT, "spec", "21-standard-library-semantics.md")

KIND = r"(?:export\s+)?(?:resource\s+)?(?:unsafe\s+)?(?:extern\s+)?"
ITEM = re.compile(r"^(?P<ind> *)" + KIND + r"(?P<kw>fn|struct|enum|const)\s+(?P<name>[A-Za-z_][A-Za-z0-9_:]*)")


SUMMARY = re.compile(r"\s--(\s|$)")
TRUSTED = re.compile(r"^\s*// trusted:")


def read_lines(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n").split("\n")


def extract(lines, i, ind):
    """(first, last) line indexes of the item that starts at line i (indent ind), or None.

    A declaration ends at its first line ending in `;`; anything else at the first
    line that is only `}` (or `};`) at the item's own indentation."""
    pad = " " * ind
    for j in range(i, len(lines)):
        line = lines[j]
        if line.strip() and (len(line) - len(line.lstrip(" "))) < ind:
            return None
        s = line.rstrip()
        if j > i and ITEM.match(line) and len(ITEM.match(line).group("ind")) == ind:
            return None  # the next item begins: this one was a one-line summary
        if s in (pad + "}", pad + "};"):
            return (i, j)
        if s.endswith(";") and not any(lines[k].rstrip() in (pad + "{",) for k in range(i, j + 1)):
            return (i, j)
    return None


def leading_comments(lines, i, ind):
    pad = " " * ind
    k = i
    while k > 0 and lines[k - 1].startswith(pad + "//") and (lines[k - 1][ind:ind + 3] == "// " or lines[k - 1][ind:] in ("//", "///") or lines[k - 1][ind:ind + 4] == "/// "):
        k -= 1
    return k


def norm_sig(line):
    return re.sub(r"\s+", " ", line).strip()


def scan_std():
    items = {}
    for dp, dn, fn in os.walk(STD):
        dn.sort()
        for f in sorted(fn):
            if not f.endswith(".cb"):
                continue
            path = os.path.join(dp, f)
            lines = read_lines(path)
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            for i, line in enumerate(lines):
                m = ITEM.match(line)
                if not m or m.group("ind"):
                    continue
                ext = extract(lines, i, 0)
                if ext is None:
                    continue
                k = leading_comments(lines, i, 0)
                items.setdefault(m.group("name"), []).append({
                    "file": rel, "line": i + 1, "sig": norm_sig(line),
                    "comments": lines[k:i], "body": lines[i:ext[1] + 1]})
    return items


def spec_listings(lines):
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = ITEM.match(line)
        if not m or len(m.group("ind")) < 4 or SUMMARY.search(line):
            i += 1
            continue
        ind = len(m.group("ind"))
        ext = extract(lines, i, ind)
        if ext is None:
            i += 1  # a signature shown alone, in a summary: not a listing
            continue
        if any(SUMMARY.search(l) for l in lines[i:ext[1] + 1]) or (ext[0] == ext[1] and "{" in line):
            i = ext[1] + 1  # annotated or one-line: a summary, not a listing
            continue
        k = leading_comments(lines, i, ind)
        out.append({"first": k, "sigline": i, "last": ext[1], "ind": ind, "name": m.group("name"),
                    "kw": m.group("kw"), "sig": norm_sig(line)})
        i = ext[1] + 1
    return out


def choose(cands, listing, text):
    same = [c for c in cands if c["sig"] == listing["sig"]]
    if len(same) == 1:
        return same[0]
    pool = same or cands
    if len(pool) == 1:
        return pool[0]
    best = max(pool, key=lambda c: difflib.SequenceMatcher(None, "\n".join(c["body"]), text).ratio())
    return best


def wanted(cand, listing_lines, ind):
    """The text the listing should have: the `//` comments (and the `///` and `// trusted:` ones if the listing shows
    such lines) plus the item."""
    has_doc = any(l[ind:].startswith("///") for l in listing_lines)
    has_trusted = any(TRUSTED.match(l) for l in listing_lines)
    com = [c for c in cand["comments"] if has_doc or not c.startswith("///")]
    new = [l for l in com + cand["body"] if has_trusted or not TRUSTED.match(l)]
    pad = " " * ind
    return [(pad + l) if l.strip() else "" for l in new]


def run(write):
    items = scan_std()
    lines = read_lines(SPEC21)
    listings = spec_listings(lines)
    problems = []
    changes = []
    for L in listings:
        cands = items.get(L["name"])
        cur = lines[L["first"]:L["last"] + 1]
        if not cands:
            problems.append("spec/21:%d: %s: no longer in std" % (L["sigline"] + 1, L["name"]))
            continue
        c = choose(cands, L, "\n".join(l[L["ind"]:] for l in cur))
        new = wanted(c, cur, L["ind"])
        if new != cur:
            problems.append("spec/21:%d: %s: differs from %s:%d" % (L["sigline"] + 1, L["name"], c["file"], c["line"]))
            changes.append((L["first"], L["last"], new))
    if write:
        for a, b, new in sorted(changes, reverse=True):
            lines[a:b + 1] = new
        if changes:
            with open(SPEC21, "w", encoding="utf-8", newline="") as f:
                f.write("\n".join(lines))
        for p in problems:
            if "differs" not in p:
                print(p)
        print("spec_listings: %d listings, %d rewritten, %d unresolved" % (
            len(listings), len(changes), sum(1 for p in problems if "differs" not in p)))
        return 1 if any("differs" not in p for p in problems) else 0
    for p in problems:
        print(p)
    if problems:
        print("spec_listings: %d of %d listings are stale (python3 impl/tools/spec_listings.py --write)" % (len(problems), len(listings)))
        return 1
    print("spec_listings: %d listings match std" % len(listings))
    return 0


def main():
    args = sys.argv[1:]
    if args not in ([], ["--check"], ["--write"]):
        print("usage: spec_listings.py [--check | --write]")
        return 2
    return run(args == ["--write"])


if __name__ == "__main__":
    sys.exit(main())
