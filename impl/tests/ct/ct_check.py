#!/usr/bin/env python3
"""Reads valgrind's log of one constant-time target and sorts its reports.

  ct_check.py PROGRAM LOG [--src DIR]... [--c DIR]... [--must-leak] [--sites]

Only reports between the log's "ct-phase 1" and "ct-phase 2" lines count (a
target's own preparation and printing are outside them).

memcheck reports every conditional jump, and every memory address, that
depends on bytes the target marked secret. Each report is one of:

  leak     a jump or an address that depends on a secret: a finding;
  guard    a conditional jump into a fault of the language's checks (an
           overflow, a bound, a narrowing): it is never taken in a run that
           ends normally, so the path does not vary with the secret, but the
           check itself reads secret-derived values. Listed, not failed;
  public   the source marks the line `// ct-public: reason` (or its function
           `// ct-public-fn: reason`): an outcome or a value that the
           operation publishes although it is computed from the secret (a
           refusal, a signature's bytes, the ML-KEM matrix seed rho). The
           sources are found under the --src directories. (--public NAME,
           by function name, is the older form.);
  known    the source marks the line `// ct-known: reason`: a recorded
           finding. Counted and shown, not failed.

A guard is recognised in the program's code: the jump at the reported
address goes, on one of its two sides, straight into a call of one of the
runtime's fault functions (cb_fault*, cb_index_check's failure, ...).
Prints one summary line; status 0 when there is no leak (with --must-leak:
when there is at least one, for the toys that prove the method detects)."""
import os
import re
import subprocess
import sys

FAULT = re.compile(r"<(cb_fault\w*|cb_\w*fail\w*|cb_index_check\w*|cb_trap\w*|__stack_chk_fail\w*|abort)[@>+]")
JCC = re.compile(r"^j(?!mp)\w+$")


def disassemble(program):
    out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", program], capture_output=True, text=True, check=True).stdout
    ins = []
    index = {}
    for line in out.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", line)
        if m:
            index[int(m.group(1), 16)] = len(ins)
            ins.append((int(m.group(1), 16), m.group(2), m.group(3)))
    return ins, index


def faults_from(ins, index, addr, limit=60, hops=4):
    """Whether the code from addr, followed through unconditional jumps, reaches a fault call before
    any conditional jump or return (the compiler shares the tail of several fault calls)."""
    i = index.get(addr)
    if i is None:
        return False
    for _, op, args in ins[i:i + limit]:
        if op in ("call", "callq"):
            return bool(FAULT.search(args))
        if op in ("jmp", "jmpq"):
            if FAULT.search(args):
                return True
            m = re.match(r"([0-9a-f]+)\b", args)
            return bool(m) and hops > 0 and faults_from(ins, index, int(m.group(1), 16), limit, hops - 1)
        if op.startswith("j") or op.startswith("ret"):
            return False
    return False


SOURCES = {}


def source_lines(srcs, name):
    """The lines of every file called `name` under the --src directories."""
    if name not in SOURCES:
        found = []
        for d in srcs:
            for root, _, files in os.walk(d, followlinks=True):
                if name in files:
                    found.append(open(os.path.join(root, name), errors="replace").read().split("\n"))
        SOURCES[name] = found
    return SOURCES[name]


STD_FNS = {}


def std_function(srcs, cname):
    """The source lines of the std function a C name of the generated code stands for (`f_std__aes_gcm_open__raw`
    is `aes_gcm_open`, `f_std__SecretBytes__drop` is `SecretBytes::drop`, `f_std__zeroize_Lu8_R` is `zeroize`):
    (head comment lines, body lines), or None. cobc gives std's code no `#line` directives, so a report inside
    std names the C file's line and the function, and the function is all there is to go by."""
    if cname in STD_FNS:
        return STD_FNS[cname]
    rest = re.sub(r"_L.*$", "", cname[len("f_std__"):])
    parts = rest.split("__")
    found = None
    for n in range(len(parts), 0, -1):
        name = "::".join(parts[:n])
        head = re.compile(r"(export )?fn %s[(<]" % re.escape(name))
        for d in srcs:
            for root, _, files in os.walk(d, followlinks=True):
                for f in sorted(files):
                    if not f.endswith(".cb"):
                        continue
                    lines = open(os.path.join(root, f), errors="replace").read().split("\n")
                    for i, l in enumerate(lines):
                        if head.match(l):
                            k = i - 1
                            above = []
                            while k >= 0 and lines[k].startswith("//"):
                                above.append(lines[k])
                                k -= 1
                            j = i
                            while j < len(lines) and lines[j] != "}":
                                j += 1
                            found = (above, lines[i:j + 1])
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        if found:
            break
    STD_FNS[cname] = found
    return found


C_FUNCS = {}
C_DIRS = []


def c_functions(name):
    """The C function each line of the generated file `name` is in, by the numbers a debugger sees (`#line`
    followed as the C compiler does), or None without the file. The --c directories hold the C files as they
    were compiled: a compiled std object's (D-0352) under its own name, the program's own C, which leaves out
    what comes from those objects, as `X-program.c` for `X.c`. A number two functions share is in neither."""
    if name not in C_FUNCS:
        found = None
        for d in C_DIRS:
            for root, _, files in os.walk(d, followlinks=True):
                for f in (name, name[:-2] + "-program.c"):
                    if f in files and found is None:
                        found = {}
                        at, n, fn = name, 0, None
                        for l in open(os.path.join(root, f), errors="replace"):
                            m = re.match(r'^#line (\d+)(?: "([^"]*)")?', l)
                            if m:
                                n = int(m.group(1)) - 1
                                at = os.path.basename(m.group(2)) if m.group(2) else at
                                continue
                            n += 1
                            m = re.match(r"^(?:static )?[\w \*]+?\b(f_\w+|cb_\w+)\([^;]*$", l)
                            if m:
                                fn = m.group(1)
                            if at == name and fn:
                                found[n] = fn if found.get(n, fn) == fn else "?"
        C_FUNCS[name] = found
    return C_FUNCS[name]


def c_function(frame):
    """The C function whose definition holds the line of generated C that `frame` names; None when the
    frame names no such line (line 0 is code clang made of several), and "?" when the line's function is
    not known (a report nothing can excuse). An optimising C compiler inlines std's small functions, and
    valgrind then names the function inlined into with the line of the one inlined: the line is the one to
    go by."""
    at = re.search(r"\((?:[^()\s]*/)?([\w.-]+\.c):(\d+)\)$", frame)
    if not at or at.group(2) == "0":
        return None
    funcs = c_functions(at.group(1))
    return funcs.get(int(at.group(2)), "?") if funcs else "?"


LISTED = None


def listed(here, name):
    """"public" or "known" when ct_std_markers.txt beside this script lists std's function `name`
    (lines `NAME public: reason` / `NAME known: reason`): the exceptions the std source states in
    its own comments, kept here so that the harness needs no marker inside those functions."""
    global LISTED
    if LISTED is None:
        LISTED = {}
        try:
            for l in open(os.path.join(here, "ct_std_markers.txt")):
                m = re.match(r"^([\w:]+) (public|known): \S", l)
                if m:
                    LISTED[m.group(1)] = m.group(2)
        except OSError:
            pass
    return LISTED.get(name)


def std_name(cname):
    """`f_std__sample_in_ball__raw.constprop.0` -> the candidates `sample_in_ball::raw`, `sample_in_ball`."""
    rest = re.sub(r"_L.*$", "", cname[len("f_std__"):])
    parts = rest.split("__")
    return ["::".join(parts[:n]) for n in range(len(parts), 0, -1)]


def marker(srcs, frames):
    """"public" or "known" when the source marks the reported line (the innermost .cb frame): a
    `// ct-public: reason` or `// ct-known: reason` on the line or in the comment lines straight
    above it, or `// ct-public-fn:` / `// ct-known-fn:` in the comment above the enclosing function."""
    for fr in frames:
        # The file as gcc names it (kem.cb) or as clang does, with its directories (ct/../kem.cb).
        m = re.search(r"\((?:[^()\s]*/)?([\w.]+\.cb):(\d+)\)$", fr)
        if not m:
            # A frame inside std (the generated C's own line): decided by its function. Any
            # `// ct-public:` or `// ct-known:` line in the function, or a `-fn` marker above it, marks
            # every report in it: coarser than a line (see README.md, "In the tree").
            c = re.search(r"\b(f_std__\w+)[.\w]* \(", fr)
            if c:
                cname = c.group(1)
                inner = c_function(fr)
                if inner == "?":
                    return None
                if inner and inner.startswith("f_std__"):
                    cname = inner
                for name in std_name(cname):
                    kind = listed(os.path.dirname(os.path.abspath(__file__)), name)
                    if kind:
                        return kind
                fn = std_function(srcs, cname)
                if fn is None:
                    return None
                above, body = fn
                for word, kind in (("ct-known", "known"), ("ct-public", "public")):
                    if any(word + ":" in l for l in body) or any(word + "-fn:" in l for l in above):
                        return kind
                return None
            continue
        for lines in source_lines(srcs, m.group(1)):
            at = int(m.group(2)) - 1
            if at >= len(lines):
                continue
            block = [lines[at]]
            k = at - 1
            while k >= 0 and lines[k].strip().startswith("//"):
                block.append(lines[k])
                k -= 1
            k = at
            while k >= 0 and not re.match(r"(export )?fn ", lines[k]):
                k -= 1
            head = []
            k -= 1
            while k >= 0 and lines[k].startswith("//"):
                head.append(lines[k])
                k -= 1
            for word, kind in (("ct-public", "public"), ("ct-known", "known")):
                if any(word + ":" in l for l in block) or any(word + "-fn:" in l for l in head):
                    return kind
        return None
    return None


def main():
    args = sys.argv[1:]
    must_leak = "--must-leak" in args
    public = [args[i + 1] for i, a in enumerate(args) if a == "--public"]
    srcs = [args[i + 1] for i, a in enumerate(args) if a == "--src"]
    program, log = args[0], args[1]
    C_DIRS.extend(args[i + 1] for i, a in enumerate(args) if a == "--c")
    ins, index = disassemble(program)
    # valgrind loads a position-independent executable at 0x108000 on x86-64;
    # an address that is then not an instruction's start is left a leak.
    header = subprocess.run(["readelf", "-h", program], capture_output=True, text=True, check=True).stdout
    base = 0x108000 if re.search(r"Type:\s+DYN", header) else 0
    blocks = []
    cur = None
    text = open(log, errors="replace").read()
    phased = "ct-phase 1" in text
    inside = not phased
    for line in text.splitlines():
        m = re.search(r"ct-phase (\d+)", line)
        if m:
            inside = m.group(1) == "1"
            cur = None
            continue
        line = re.sub(r"^==\d+== ?", "", line.rstrip("\n"))
        if not inside:
            cur = None
            continue
        if re.match(r"(Conditional jump or move depends on uninitialised|Use of uninitialised value|Syscall param .* uninitialised)", line):
            cur = {"kind": line, "frames": []}
            blocks.append(cur)
        elif cur is not None and re.match(r"\s+(at|by) 0x", line):
            cur["frames"].append(line.strip())
        elif cur is not None and not line.strip():
            cur = None
    other = sum(1 for line in open(log, errors="replace") if re.search(r"Invalid (read|write)|Process terminating|Jump to the invalid", line))
    counts = {"leak": 0, "guard": 0, "public": 0, "known": 0}
    leaks = []
    sites = {}
    for b in blocks:
        text = " ".join(b["frames"])
        kind = "leak"
        marked = marker(srcs, b["frames"])
        if marked:
            kind = marked
        elif any(re.search(r"\b\w*%s\w*\b" % re.escape(p), text) for p in public):
            kind = "public"
        elif b["kind"].startswith("Conditional") and b["frames"]:
            addr = int(re.match(r"at 0x([0-9A-Fa-f]+)", b["frames"][0]).group(1), 16) - base
            i = index.get(addr)
            if i is not None and JCC.match(ins[i][1]):
                target = int(ins[i][2].split()[0], 16)
                nxt = ins[i + 1][0] if i + 1 < len(ins) else None
                if faults_from(ins, index, target) or (nxt is not None and faults_from(ins, index, nxt)):
                    kind = "guard"
        counts[kind] += 1
        where = "?"
        for fr in b["frames"]:
            m = re.search(r"\((?:[^()\s]*/)?([\w.]+\.cb:\d+)\)$", fr) or re.search(r"\b(f_std__\w+)[.\w]* \(", fr)
            if m:
                where = m.group(1)
                inner = c_function(fr) if where.startswith("f_std__") else None
                if inner and inner != "?":
                    where = inner
                break
        sites[(where, kind)] = sites.get((where, kind), 0) + 1
        if kind == "leak":
            leaks.append("%s %s" % (b["kind"].split(" depends")[0].split(" of size")[0], b["frames"][0] if b["frames"] else "?"))
    ok = (counts["leak"] > 0) if must_leak else (counts["leak"] == 0 and other == 0)
    if "--strict" in args:
        # Constant-time by construction: no guard on a secret and no recorded exception either.
        ok = ok and counts["guard"] == 0 and counts["known"] == 0
    print("%d leak, %d guard, %d public, %d known%s" % (counts["leak"], counts["guard"], counts["public"], counts["known"], ", %d other memory errors" % other if other else ""))
    if "--sites" in args:
        # Every reported source line (the innermost .cb frame), for finding what to change.
        for (where, kind), n in sorted(sites.items()):
            print("    %-28s %-6s %d" % (where, kind, n))
    else:
        for l in leaks[:6]:
            print("    " + l)
    sys.exit(0 if ok else 1)


main()
