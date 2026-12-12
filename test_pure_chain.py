#!/usr/bin/env python3
"""Regression test for the pure triple chains (Path 6 and Path 7).

Runs the 38 programs of test_bf.py plus programs that use input, comments and 8-bit
wraparound through ArnoldC -> MnM -> BF, and compares the integers printed by ArnoldC with a
Brainfuck oracle in this file (8-bit wrapping cells, ',' at end of input leaves the cell).

    python3 test_pure_chain.py            # both paths
    python3 test_pure_chain.py --path 7   # one path
    python3 test_pure_chain.py -k hello

Path 6 has no cell wraparound; the tests that need it are expected to fail there (XFAIL).
"""
import sys
import time

from pure_chain import build, run
from test_bf import TEST_SUITE


def oracle(src: bytes, inp: bytes = b"", max_steps=5_000_000):
    code = [c for c in src if c in b"><+-.,[]"]
    match, stack = {}, []
    for i, c in enumerate(code):
        if c == 91:
            stack.append(i)
        elif c == 93:
            j = stack.pop(); match[i], match[j] = j, i
    tape, dp, ip, k, out, steps = [0] * 30000, 0, 0, 0, [], 0
    while ip < len(code) and steps < max_steps:
        c = code[ip]
        if c == 62: dp += 1
        elif c == 60: dp -= 1
        elif c == 43: tape[dp] = (tape[dp] + 1) & 255
        elif c == 45: tape[dp] = (tape[dp] - 1) & 255
        elif c == 46: out.append(tape[dp])
        elif c == 44:
            if k < len(inp): tape[dp] = inp[k]; k += 1
        elif c == 91 and tape[dp] == 0: ip = match[ip]
        elif c == 93 and tape[dp] != 0: ip = match[ip]
        ip += 1; steps += 1
    return out


# (name, source, input, needs 8-bit wraparound)
EXTRA = [
    ("in_echo_inc", b",+.,+.", b"AB", False),
    ("in_reverse4", b",>,>,>,.<.<.<.", b"abcd", False),
    ("in_multiply", b",>,<[>[>+>+<<-]>>[<<+>>-]<<<-]>>.", bytes([3, 5]), False),
    ("in_double", b",[>++<-]>.", b"!", False),
    ("comments", b"add 3 and 2: +++ > ++ [<+>-] <\nthen print it .", b"", False),
    ("wrap_dec_from_zero", b"-.", b"", True),
    ("wrap_overflow_loop", b"+[+]+.", b"", True),
]


def main():
    args = sys.argv[1:]
    paths = [int(args[args.index("--path") + 1])] if "--path" in args else [6, 7]
    key = args[args.index("-k") + 1] if "-k" in args else ""
    cases = [(t.name, t.bf_source.encode(), b"", False) for t in TEST_SUITE] + EXTRA
    cases = [c for c in cases if key in c[0]]
    bad = 0
    for path in paths:
        build(path)
        passed = failed = xfail = 0
        t0 = time.time()
        for name, src, inp, wrap in cases:
            want = oracle(src, inp)
            try:
                got = run(path, src, inp, timeout=60)
            except Exception as exc:          # timeout or JVM error
                got = f"{type(exc).__name__}"
            if got == want:
                passed += 1; status = "PASS"
            elif wrap and path == 6:
                xfail += 1; status = "XFAIL (no wraparound in Path 6)"
            else:
                failed += 1; status = f"FAIL expected {want[:12]} got {got if isinstance(got, str) else got[:12]}"
            if status != "PASS" or "-v" in args:
                print(f"  [path {path}] {name}: {status}")
        print(f"Path {path}: {passed} passed, {failed} failed, {xfail} expected failures "
              f"({len(cases)} programs, {time.time() - t0:.0f}s)")
        bad += failed
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
