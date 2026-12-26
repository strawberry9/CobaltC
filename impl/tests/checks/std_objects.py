#!/usr/bin/env python3
# The compiled std (D-0352): a program built with the library's objects runs as the same program built whole
# (`--no-std-objects`), and the key an object is kept under covers every flag that changes it: a build with
# another level, `-g`, another `-march` or the other C compiler compiles objects of its own instead of linking
# the first build's. The store is the one `cobc --build-std` made beside the runtime (or COBALTC_STD_DIR).
#
#   python3 -I impl/tests/checks/std_objects.py [--cobc PATH]
import os
import resource
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
cobc = os.path.join(ROOT, "impl", "target", "release", "cobc")
args = sys.argv[1:]
if len(args) == 2 and args[0] == "--cobc":
    cobc = os.path.abspath(args[1])
elif args:
    sys.exit("usage: std_objects.py [--cobc PATH]")

made = os.environ.get("COBALTC_STD_DIR") or os.path.join(os.environ.get("COBALTC_CBRT_DIR") or os.path.dirname(cobc), "std")
if not os.path.isdir(made):
    sys.exit("std_objects: no compiled std in %s (cobc --build-std makes it)" % made)

# Hashing, a map and text: std functions large enough to be the library's.
PROGRAM = """import std;

fn main()
{
    Sha256 h = Sha256::new();
    Sha256::update(&mut h, StringView::as_bytes("compiled std"));
    array<u8, 32> d = Sha256::finish(h);
    printf("%s\\n", &to_hex(&d[0..32]));
    HashMap<String, usize> m = HashMap::new();
    foreach (w in StringView::split("a b a c b a", " "))
    {
        usize n = match (HashMap::get(&m, w))
        {
            Some(c) : *c,
            None    : 0,
        };
        HashMap::insert(&mut m, String::copy(w), n + 1);
    }
    printf("%v %v\\n", HashMap::len(&m), *Option::unwrap(HashMap::get(&m, "a")));
}
"""

# A program that keeps its record of references: `main` writes an element of `other` while a thread holds a part
# of it, which only the values decide.
KEPT = """import std;

fn bump(slice<u32, exclusive> v)
{
    foreach (i in 0..slice_len(v))
    {
        v[i] = v[i] + 1;
    }
}

fn main()
{
    Vec<u32> other = Vec::filled(40, 1: u32);
    Vec<slice<u32, exclusive>> parts = slice_parts(&mut other, 4);
    slice<u32, exclusive> part = Vec::remove(&mut parts, 3);
    handle<void> h = spawn(bump, part);
    drop(parts);
    other[0] = other[0] + 1;
    join(h);
    HashMap<String, usize> m = HashMap::new();
    HashMap::insert(&mut m, String::copy("a"), 1);
    printf("%v %v %v\\n", other[0], other[39], HashMap::len(&m));
}
"""

# A function of the program's given to a library function that calls it (`Once::call`): the library's copy of
# the code that calls a `fn()` value serves every program's values, not `std`'s own alone (it once called the
# one closure `std` itself makes of that type, whatever it was given).
FN_VALUE = """import std;

fn hello()
{
    printf("the program's function ran\\n");
}

fn main()
{
    Once o = Once::new();
    Once::call(&o, hello);
    Once::call(&o, hello);
    printf("done %v\\n", Once::is_done(&o));
}
"""

# D-0355 (finding 089-1, 052-2): programs whose own instances once differed from the library's, or whose decided lowering
# asked for what the walk had not reached, so that the library served neither: a `HashMap<u32, usize>` walked by
# `foreach` (an instance only `std`'s own tests made), and `Vec::sort_by` with a named function.
SERVED = {"hist.cb": """import std;

fn main()
{
    HashMap<u32, usize> hist = HashMap::new();
    HashMap::insert(&mut hist, 3, 1);
    foreach (d, n in &hist)
    {
        printf("%d %d\\n", *d, *n);
    }
    String s = String::new();
    String::appendf(&mut s, "%v", Vec::len(&StringView::split("a b", " ")));
    printf("%v\\n", &s);
}
""", "sortby.cb": """import std;

fn later(ref<u64, shared> a, ref<u64, shared> b) : bool
{
    *a > *b
}

fn main()
{
    HashMap<String, u64> seen = HashMap::new();
    Vec<u64> v = Vec::new();
    for (u64 i = 0; i < 20; i += 1)
    {
        u64 x = (i * 7) % 11;
        Vec::push(&mut v, x);
        HashMap::insert(&mut seen, sprintf("k%v", x), i);
    }
    Vec::sort_by(&mut v, later);
    printf("%v %v %v\\n", v[0], v[19], HashMap::len(&seen));
}
"""}

# Each flag the key must cover, as cobc takes it (the first build's are cobc's defaults: GCC, -O2).
VARIANTS = [["-O", "1"], ["-O", "3"], ["-g"], ["-march=x86-64-v2"], ["--cc", "clang"]]


def limit():
    resource.setrlimit(resource.RLIMIT_CPU, (900, 900))


def objects():
    return set(os.listdir(objs)) if os.path.isdir(objs) else set()


def build_and_run(d, name, flags, source="p.cb", units=None):
    env = dict(os.environ, COBALTC_STD_DIR=store)
    env.pop("COBALTC_STD_UNITS", None)
    if units is not None:
        env["COBALTC_STD_UNITS"] = units
    r = subprocess.run([cobc, "-v", *flags, "-o", name, source], cwd=d, env=env, capture_output=True, text=True, preexec_fn=limit)
    if r.returncode != 0:
        return None, r.stderr
    linked = [l for l in r.stderr.splitlines() if "compiled std:" in l]
    if units == "all-notes":
        linked = [" | ".join(linked)]
    out = subprocess.run([os.path.join(d, name)], cwd=d, capture_output=True, text=True, preexec_fn=limit)
    return (out.returncode, out.stdout), (linked[0] if linked else "no compiled-std note")


bad = 0
with tempfile.TemporaryDirectory() as d:
    # The library's C, without any object: each build here compiles what it needs, under its own key.
    store = os.path.join(d, "std")
    shutil.copytree(made, store, ignore=lambda dirpath, names: ["obj"] if dirpath == made else [])
    objs = os.path.join(store, "obj")
    with open(os.path.join(d, "p.cb"), "w") as f:
        f.write(PROGRAM)
    whole, note = build_and_run(d, "whole", ["--no-std-objects"])
    if whole is None or whole[0] != 0:
        sys.exit("std_objects: the program does not build or run whole: %s" % note)
    if "linked from" in note:
        print("std_objects: --no-std-objects linked the library: " + note)
        bad += 1
    got, note = build_and_run(d, "lib", [])
    if got != whole:
        print("std_objects: built with the library it runs otherwise: %r, whole %r (%s)" % (got, whole, note))
        bad += 1
    if "linked from" not in note:
        print("std_objects: the library was not used: " + note)
        bad += 1
    # Stages D and E (D-0352 §8-§10): the default build left whole units of the library unlowered; built with
    # every function lowered and checked (COBALTC_STD_UNITS=0) it runs alike; and nothing made the build start
    # again (strict).
    if " 0 of them never lowered here" in note or "never lowered here" not in note:
        print("std_objects: no unit was left to the library: " + note)
        bad += 1
    lowered, lnote = build_and_run(d, "lowered", [], units="0")
    if lowered != whole or " 0 of them never lowered here" not in lnote:
        print("std_objects: COBALTC_STD_UNITS=0: %r, whole %r (%s)" % (lowered, whole, lnote))
        bad += 1
    strict, snote = build_and_run(d, "strict", [], units="strict")
    if strict != whole:
        print("std_objects: COBALTC_STD_UNITS=strict: %r, whole %r (%s)" % (strict, whole, snote))
        bad += 1
    # A program that keeps paths cannot leave units to the library: its build is made again whole, says so
    # under -v, shows its warning once, and runs as the whole build's does.
    with open(os.path.join(d, "kept.cb"), "w") as f:
        f.write(KEPT)
    kwhole, note = build_and_run(d, "kwhole", ["--no-std-objects"], "kept.cb")
    kgot, knote = build_and_run(d, "klib", [], "kept.cb", units="all-notes")
    if kwhole is None or kwhole[0] != 0 or kgot != kwhole:
        print("std_objects: the program that keeps paths: %r, whole %r (%s)" % (kgot, kwhole, knote))
        bad += 1
    elif "the build is made again" not in knote:
        print("std_objects: the program that keeps paths was not built again whole: " + knote)
        bad += 1
    kenv = dict(os.environ, COBALTC_STD_DIR=store, COBALTC_STD_UNITS="strict")
    kr = subprocess.run([cobc, "-o", "kstrict", "kept.cb"], cwd=d, env=kenv, capture_output=True, text=True, preexec_fn=limit)
    if kr.returncode != 0 or kr.stderr.count("keeps a record of references") != 1:
        print("std_objects: the program that keeps paths, strict: status %d, its note %d times: %s"
              % (kr.returncode, kr.stderr.count("keeps a record of references"), kr.stderr))
        bad += 1
    with open(os.path.join(d, "fnv.cb"), "w") as f:
        f.write(FN_VALUE)
    fwhole, note = build_and_run(d, "fwhole", ["--no-std-objects"], "fnv.cb")
    fgot, fnote = build_and_run(d, "flib", [], "fnv.cb")
    if fwhole is None or fwhole[0] != 0 or "the program's function ran" not in fwhole[1]:
        print("std_objects: the fn-value program does not build or run whole: %r (%s)" % (fwhole, note))
        bad += 1
    elif fgot != fwhole:
        print("std_objects: a fn value given to the library: runs otherwise: %r, whole %r (%s)" % (fgot, fwhole, fnote))
        bad += 1
    elif "compiled std:" not in fnote:
        # `Once::call` is short, so it stays in a program whose own code calls it (D-0352 §2); the library's
        # copy serves `std`'s own callers.
        print("std_objects: the fn-value program's build says nothing of the library: " + fnote)
        bad += 1
    for src, text in SERVED.items():
        with open(os.path.join(d, src), "w") as f:
            f.write(text)
        swhole, note = build_and_run(d, "swhole", ["--no-std-objects"], src)
        sgot, snote = build_and_run(d, "slib", [], src)
        if swhole is None or swhole[0] != 0 or sgot != swhole:
            print("std_objects: %s: runs otherwise with the library: %r, whole %r (%s)" % (src, sgot, swhole, snote))
            bad += 1
        elif "linked from" not in snote:
            print("std_objects: %s: the library was not used: %s" % (src, snote))
            bad += 1
    for v in VARIANTS:
        before = objects()
        got, note = build_and_run(d, "v", v)
        new = objects() - before
        if got != whole:
            print("std_objects: %s: runs otherwise: %r (%s)" % (" ".join(v), got, note))
            bad += 1
        elif "linked from" not in note:
            print("std_objects: %s: the library was not used: %s" % (" ".join(v), note))
            bad += 1
        elif not new:
            print("std_objects: %s: no object of its own: the key leaves the flag out" % " ".join(v))
            bad += 1
if bad:
    sys.exit(1)
print("std_objects: the same run with and without the library; %d flags each with objects of their own" % len(VARIANTS))
