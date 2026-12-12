#!/usr/bin/env python3
"""Build and run the two pure triple chains ArnoldC -> MnM -> Brainfuck.

Path 6: fixed ArnoldC MnM interpreter + fixed MnM BF interpreter. The host assembles the MnM
        program (parse, label resolution, opcode numbers) once, and maps BF characters to
        opcodes 1..8 per program.
Path 7: same tower, source-fed. ArnoldC receives the MnM source text as character codes and
        lexes / resolves labels itself; MnM receives the BF source as character codes. The
        host only turns bytes into integers.

Usage:
    python3 pure_chain.py build 6|7              # generate + compile into build_pure/pathN/
    python3 pure_chain.py stdin 6|7 PROG.b [INPUT_FILE]   # print the integer stream
    python3 pure_chain.py run   6|7 PROG.b [INPUT_FILE]   # build if needed, run, print bytes
    python3 pure_chain.py stdin 7 hello.b | java -cp build_pure/path7 mnm_vm_path7
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = os.path.join(HERE, "ArnoldC-patched.jar")
BF_OPS = {c: i + 1 for i, c in enumerate("><+-.,[]")}

# Capacity of the committed configuration (see README, "Parameterized memory").
VM_SIZES = {6: ["--prog", "5000", "--vars", "160", "--stack", "30", "--iq", "200"],
            7: ["--prog", "5000", "--vars", "160", "--stack", "30", "--iq", "400"]}
MNM_FILE = {6: "mnm_bf_generic.mnm", 7: "mnm_bf_src.mnm"}
MNM_GEN = {6: "build_mnm_bf_generic.py", 7: "build_mnm_bf_src.py"}
VM_GEN = {6: "build_mnm_vm.py", 7: "build_mnm_vm_src.py"}


def build_dir(path):
    return os.path.join(HERE, "build_pure", f"path{path}")


def build(path, force=False):
    """Generate the fixed ArnoldC interpreter and compile it. Returns the class directory."""
    d = build_dir(path)
    name = f"mnm_vm_path{path}"
    if os.path.exists(os.path.join(d, name + ".class")) and not force:
        return d
    os.makedirs(d, exist_ok=True)
    if not os.path.exists(os.path.join(HERE, MNM_FILE[path])):
        subprocess.run([sys.executable, MNM_GEN[path], MNM_FILE[path]], cwd=HERE, check=True)
    subprocess.run([sys.executable, os.path.join(HERE, VM_GEN[path]), name + ".arnoldc"] + VM_SIZES[path],
                   cwd=d, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["java", "-jar", JAR, name + ".arnoldc"], cwd=d, check=True, stdout=subprocess.DEVNULL)
    return d


_base6 = None


def stdin_path6(bf_source: bytes, bf_input: bytes = b""):
    """Path 6 stream: assembled MnM program, variables, then [len, opcodes, input] as queue."""
    global _base6
    from mnm_to_stdin import mnm_to_stdin
    if _base6 is None:
        src = open(os.path.join(HERE, MNM_FILE[6])).read()
        side = json.load(open(os.path.join(HERE, MNM_FILE[6] + ".json")))
        side["inputs"] = {"int": [], "str": []}
        _base6 = mnm_to_stdin(src, side)[:-1]          # drop the trailing numInputs = 0
    ops = [BF_OPS[chr(c)] for c in bf_source if chr(c) in BF_OPS]
    queue = [len(ops)] + ops + list(bf_input)
    return _base6 + [len(queue)] + queue


def stdin_path7(bf_source: bytes, bf_input: bytes = b""):
    """Path 7 stream: MnM source bytes, then [len, BF source bytes, input bytes] as queue."""
    mnm = open(os.path.join(HERE, MNM_FILE[7]), "rb").read()
    queue = [len(bf_source)] + list(bf_source) + list(bf_input)
    return [len(mnm)] + list(mnm) + [len(queue)] + queue


def stream(path, bf_source, bf_input=b""):
    return (stdin_path6 if path == 6 else stdin_path7)(bf_source, bf_input)


def run(path, bf_source: bytes, bf_input: bytes = b"", timeout=600):
    """Run a BF program through the chain. Returns the list of integers printed by ArnoldC."""
    d = build(path)
    data = "\n".join(map(str, stream(path, bf_source, bf_input))) + "\n"
    r = subprocess.run(["java", "-cp", d, f"mnm_vm_path{path}"], input=data,
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-300:])
    return [int(t) for t in r.stdout.split()]


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("build", "stdin", "run") or sys.argv[2] not in ("6", "7"):
        sys.exit(__doc__)
    cmd, path = sys.argv[1], int(sys.argv[2])
    if cmd == "build":
        print(build(path, force=True))
    else:
        prog = open(sys.argv[3], "rb").read()
        inp = open(sys.argv[4], "rb").read() if len(sys.argv) > 4 else b""
        if cmd == "stdin":
            print("\n".join(map(str, stream(path, prog, inp))))
        else:
            sys.stdout.buffer.write(bytes(v % 256 for v in run(path, prog, inp)))
