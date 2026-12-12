#!/usr/bin/env python3
"""Build the fixed MnM interpreter in ArnoldC, source-fed variant.

Path 7. Derived from build_mnm_vm.py (Path 6). The execution loop and the
slot/dispatch methods are unchanged. The loader is new: instead of receiving an assembled
program (opcode numbers, resolved jump targets), the ArnoldC program receives the MnM SOURCE
TEXT as character codes and does the work itself:

  * lexing: runs of colour letters, whitespace, '#' comments, blank lines
  * decoding: (colour, run length) -> opcode, operand = run length - 1
  * label resolution: LABEL table, then JMP/JZ/JNZ/CALL operands -> instruction indices

Input protocol (integers from stdin):
  1. srcLen, then srcLen character codes of the .mnm source
  2. numInputs, then numInputs values of MnM input queue 0

All MnM variables exist and start at 0 (a reference MnM sidecar would list them).
Requires the patched ArnoldC compiler.
"""

import os
import sys

# ── Fixed sizes ──────────────────────────────────────────────────────────────

PROG_SIZE  = 100   # instruction slots
STACK_SIZE = 30    # stack cells
VAR_SIZE   = 50    # MnM variable slots
CS_SIZE    = 10    # call stack levels
IQ_SIZE    = 10    # input queue values
LABEL_SIZE = 700   # label ids

# ── Internal opcode numbers (same as generate_mnm_interpreter.py) ────────────

MNM_TOKENS = {   # (colour letter, run length) -> mnemonic
    ('B', 1): 'JMP',   ('B', 2): 'JZ',    ('B', 3): 'JNZ',  ('B', 4): 'CALL', ('B', 5): 'RET', ('B', 6): 'HALT',
    ('G', 1): 'PUSH',  ('G', 2): 'LOAD',  ('G', 3): 'STORE', ('G', 4): 'DUP',  ('G', 5): 'POP',
    ('G', 6): 'INC',   ('G', 7): 'DEC',
    ('Y', 1): 'ADD',   ('Y', 2): 'SUB',   ('Y', 3): 'MUL',  ('Y', 4): 'DIV',  ('Y', 5): 'MOD',
    ('Y', 6): 'EQ',    ('Y', 7): 'LT',    ('Y', 8): 'GT',
    ('O', 1): 'PRINT', ('O', 3): 'READ_INT', ('O', 5): 'EMIT_CHAR', ('O', 6): 'NEWLINE',
    ('N', 1): 'LABEL',
    ('R', 1): 'SWAP',  ('R', 2): 'ROT',   ('R', 3): 'AND',  ('R', 4): 'OR',   ('R', 5): 'NOT',
}

OPCODES = {
    'HALT': 0,   'NOP': 1,   'LABEL': 2,
    'PUSH': 10,  'LOAD': 11,  'STORE': 12,  'DUP': 13,
    'POP': 14,   'INC': 15,   'DEC': 16,
    'ADD': 20,   'SUB': 21,   'MUL': 22,    'DIV': 23,   'MOD': 24,
    'EQ': 25,    'LT': 26,    'GT': 27,
    'JMP': 30,   'JZ': 31,    'JNZ': 32,    'CALL': 33,  'RET': 34,
    'PRINT': 40, 'READ_INT': 42, 'EMIT_CHAR': 44, 'NEWLINE': 45,
    'SWAP': 50,  'ROT': 51,   'AND': 52,    'OR': 53,    'NOT': 54,
}


def build():
    lines = []

    def emit(s=""):
        lines.append(s)

    def emit_end_if():
        emit("YOU HAVE NO RESPECT FOR LOGIC")

    # ═════════════════════════════════════════════════════════════════════
    # A.  VARIABLE DECLARATIONS (all become static fields)
    # ═════════════════════════════════════════════════════════════════════
    emit("IT'S SHOWTIME")
    emit()

    # Program storage
    for i in range(PROG_SIZE):
        emit(f"HEY CHRISTMAS TREE po{i}")
        emit("YOU SET US UP 0")
    for i in range(PROG_SIZE):
        emit(f"HEY CHRISTMAS TREE pa{i}")
        emit("YOU SET US UP 0")
    emit()

    # Stack
    for i in range(STACK_SIZE):
        emit(f"HEY CHRISTMAS TREE s{i}")
        emit("YOU SET US UP 0")
    emit()

    # Variables
    for i in range(VAR_SIZE):
        emit(f"HEY CHRISTMAS TREE v{i}")
        emit("YOU SET US UP 0")
    emit()

    # Call stack
    for i in range(CS_SIZE):
        emit(f"HEY CHRISTMAS TREE cs{i}")
        emit("YOU SET US UP 0")
    emit()

    # Input queue
    for i in range(IQ_SIZE):
        emit(f"HEY CHRISTMAS TREE iq{i}")
        emit("YOU SET US UP 0")
    emit()

    # Label table
    for i in range(LABEL_SIZE):
        emit(f"HEY CHRISTMAS TREE lb{i}")
        emit("YOU SET US UP 0")
    emit()

    # Control variables
    ctrl = [
        ("ip", 0), ("sp", 0), ("csp", 0), ("iqp", 0),
        ("running", 1), ("opcode", 0), ("operand", 0),
        ("a", 0), ("b", 0), ("c", 0), ("result", 0),
        ("isOp", 0), ("jumped", 0), ("notJumped", 0), ("spTmp", 0),
        ("progLen", 0), ("numVars", 0), ("numInputs", 0),
        ("readIdx", 0), ("readCond", 0),
        ("srcLen", 0), ("ch", 0), ("inCom", 0), ("tok", 0), ("color", 0),
        ("len1", 0), ("len2", 0), ("t1", 0), ("t2", 0), ("t3", 0),
    ]
    for name, val in ctrl:
        emit(f"HEY CHRISTMAS TREE {name}")
        emit(f"YOU SET US UP {val}")
    emit()

    # ═════════════════════════════════════════════════════════════════════
    # B.  READ PROGRAM FROM STDIN
    # ═════════════════════════════════════════════════════════════════════

    def emit_read_into(var):
        """Read one integer from stdin into var."""
        emit(f"GET YOUR ASS TO MARS {var}")
        emit("DO IT NOW")
        emit("I WANT TO ASK YOU A BUNCH OF QUESTIONS AND I WANT TO HAVE THEM ANSWERED IMMEDIATELY")

    def emit_read_loop(count_var, write_method, read_per_iter=1):
        """Emit a loop that reads count_var items from stdin via write_method."""
        emit("GET TO THE CHOPPER readIdx")
        emit("HERE IS MY INVITATION 0")
        emit("ENOUGH TALK")
        emit(f"GET TO THE CHOPPER readCond")
        emit(f"HERE IS MY INVITATION {count_var}")
        emit("LET OFF SOME STEAM BENNET readIdx")
        emit("ENOUGH TALK")
        emit("STICK AROUND readCond")
        if read_per_iter == 2:
            # Read opcode + operand pair
            emit_read_into("a")
            emit(f"DO IT NOW {write_method}Op readIdx a")
            emit_read_into("a")
            emit(f"DO IT NOW {write_method}Arg readIdx a")
        else:
            emit_read_into("a")
            emit(f"DO IT NOW {write_method} readIdx a")
        emit("GET TO THE CHOPPER readIdx")
        emit("HERE IS MY INVITATION readIdx")
        emit("GET UP 1")
        emit("ENOUGH TALK")
        emit(f"GET TO THE CHOPPER readCond")
        emit(f"HERE IS MY INVITATION {count_var}")
        emit("LET OFF SOME STEAM BENNET readIdx")
        emit("ENOUGH TALK")
        emit("CHILL")
        emit()

    def SET(var, first, *ops):
        emit(f"GET TO THE CHOPPER {var}")
        emit(f"HERE IS MY INVITATION {first}")
        for op in ops:
            emit(op)
        emit("ENOUGH TALK")

    EQ, GT, ADD, SUB, AND = ("YOU ARE NOT YOU YOU ARE ME", "LET OFF SOME STEAM BENNET",
                             "GET UP", "GET DOWN", "KNOCK KNOCK")

    def IF(var):
        emit(f"BECAUSE I'M GOING TO SAY PLEASE {var}")

    def ELSE():
        emit("BULLSHIT")

    def emit_flush_line():
        """End of a source line: decode (color, len1, len2) into one instruction."""
        SET("t1", "len1", f"{GT} 0")
        IF("t1")
        SET("opcode", OPCODES['NOP'])
        for (letter, run), name in MNM_TOKENS.items():
            SET("t2", "color", f"{EQ} {ord(letter)}")
            SET("t3", "len1", f"{EQ} {run}")
            SET("t2", "t2", f"{AND} t3")
            IF("t2")
            SET("opcode", OPCODES[name])
            emit_end_if()
        SET("operand", 0)
        SET("t2", "len2", f"{GT} 0")
        IF("t2")
        SET("operand", "len2", f"{SUB} 1")
        emit_end_if()
        emit("DO IT NOW progWriteOp progLen opcode")
        emit("DO IT NOW progWriteArg progLen operand")
        SET("progLen", "progLen", f"{ADD} 1")
        emit_end_if()
        for v in ("color", "len1", "len2", "tok", "inCom"):
            SET(v, 0)

    # ── B1. Lex the MnM source text, one character code at a time ──────
    # tok: 0 = line start, 1 = inside opcode run, 2 = gap, 3 = inside operand run, 4 = rest
    emit_read_into("srcLen")
    SET("readIdx", 0)
    SET("readCond", "srcLen", f"{GT} readIdx")
    emit("STICK AROUND readCond")
    emit_read_into("ch")
    SET("t1", "ch", f"{EQ} 10")
    IF("t1")
    emit_flush_line()
    ELSE()
    IF("inCom")
    ELSE()
    SET("t1", "ch", f"{EQ} 35")
    IF("t1")
    SET("inCom", 1)
    ELSE()
    SET("t1", "ch", f"{GT} 32")
    IF("t1")
    SET("t2", "tok", f"{EQ} 0")
    IF("t2")
    SET("tok", 1); SET("color", "ch"); SET("len1", 1)
    ELSE()
    SET("t2", "tok", f"{EQ} 1")
    IF("t2")
    SET("len1", "len1", f"{ADD} 1")
    ELSE()
    SET("t2", "tok", f"{EQ} 2")
    IF("t2")
    SET("tok", 3); SET("len2", 1)
    ELSE()
    SET("t2", "tok", f"{EQ} 3")
    IF("t2")
    SET("len2", "len2", f"{ADD} 1")
    emit_end_if()
    emit_end_if()
    emit_end_if()
    emit_end_if()
    ELSE()
    SET("t2", "tok", f"{EQ} 1")
    IF("t2")
    SET("tok", 2)
    emit_end_if()
    SET("t2", "tok", f"{EQ} 3")
    IF("t2")
    SET("tok", 4)
    emit_end_if()
    emit_end_if()
    emit_end_if()
    emit_end_if()
    emit_end_if()
    SET("readIdx", "readIdx", f"{ADD} 1")
    SET("readCond", "srcLen", f"{GT} readIdx")
    emit("CHILL")
    emit_flush_line()          # last line without a trailing newline
    emit()

    # ── B2. Label table: lb[label id] = index of its LABEL instruction ──
    SET("readIdx", 0)
    SET("readCond", "progLen", f"{GT} readIdx")
    emit("STICK AROUND readCond")
    emit("GET YOUR ASS TO MARS opcode")
    emit("DO IT NOW fetchOp readIdx")
    SET("t1", "opcode", f"{EQ} {OPCODES['LABEL']}")
    IF("t1")
    emit("GET YOUR ASS TO MARS operand")
    emit("DO IT NOW fetchArg readIdx")
    emit("DO IT NOW labW operand readIdx")
    SET("a", OPCODES['NOP'])
    emit("DO IT NOW progWriteOp readIdx a")
    emit_end_if()
    SET("readIdx", "readIdx", f"{ADD} 1")
    SET("readCond", "progLen", f"{GT} readIdx")
    emit("CHILL")
    emit()

    # ── B3. Resolve JMP / JZ / JNZ / CALL operands ─────────────────────
    SET("readIdx", 0)
    SET("readCond", "progLen", f"{GT} readIdx")
    emit("STICK AROUND readCond")
    emit("GET YOUR ASS TO MARS opcode")
    emit("DO IT NOW fetchOp readIdx")
    SET("t1", "opcode", f"{GT} {OPCODES['JMP'] - 1}")
    SET("t2", OPCODES['RET'], f"{GT} opcode")
    SET("t1", "t1", f"{AND} t2")
    IF("t1")
    emit("GET YOUR ASS TO MARS operand")
    emit("DO IT NOW fetchArg readIdx")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW labR operand")
    emit("DO IT NOW progWriteArg readIdx a")
    emit_end_if()
    SET("readIdx", "readIdx", f"{ADD} 1")
    SET("readCond", "progLen", f"{GT} readIdx")
    emit("CHILL")
    emit()

    # ── B4. MnM input queue ─────────────────────────────────────────────
    emit_read_into("numInputs")
    emit_read_loop("numInputs", "iqInit")

    # ═════════════════════════════════════════════════════════════════════
    # C.  MAIN EXECUTION LOOP
    # ═════════════════════════════════════════════════════════════════════
    emit("STICK AROUND running")
    emit()

    # Fetch
    emit("GET YOUR ASS TO MARS opcode")
    emit("DO IT NOW fetchOp ip")
    emit("GET YOUR ASS TO MARS operand")
    emit("DO IT NOW fetchArg ip")
    emit()

    # Reset jumped
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 0")
    emit("ENOUGH TALK")
    emit()

    def check_op(name):
        emit("GET TO THE CHOPPER isOp")
        emit("HERE IS MY INVITATION opcode")
        emit(f"YOU ARE NOT YOU YOU ARE ME {OPCODES[name]}")
        emit("ENOUGH TALK")
        emit("BECAUSE I'M GOING TO SAY PLEASE isOp")

    def end_op():
        emit_end_if()
        emit()

    # ── HALT ────────────────────────────────────────────────────────
    check_op('HALT')
    emit("GET TO THE CHOPPER running")
    emit("HERE IS MY INVITATION 0")
    emit("ENOUGH TALK")
    end_op()

    # ── PUSH ────────────────────────────────────────────────────────
    check_op('PUSH')
    emit("DO IT NOW stackW sp operand")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── LOAD ────────────────────────────────────────────────────────
    check_op('LOAD')
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW varR operand")
    emit("DO IT NOW stackW sp a")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── STORE ───────────────────────────────────────────────────────
    check_op('STORE')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("DO IT NOW varW operand a")
    end_op()

    # ── DUP ─────────────────────────────────────────────────────────
    check_op('DUP')
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR spTmp")
    emit("DO IT NOW stackW sp a")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── POP ─────────────────────────────────────────────────────────
    check_op('POP')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    end_op()

    # ── INC ─────────────────────────────────────────────────────────
    check_op('INC')
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW varR operand")
    emit("GET TO THE CHOPPER a")
    emit("HERE IS MY INVITATION a")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW varW operand a")
    end_op()

    # ── DEC ─────────────────────────────────────────────────────────
    check_op('DEC')
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW varR operand")
    emit("GET TO THE CHOPPER a")
    emit("HERE IS MY INVITATION a")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW varW operand a")
    end_op()

    # ── Binary arithmetic ───────────────────────────────────────────
    binops = [
        ('ADD', 'GET UP'),
        ('SUB', 'GET DOWN'),
        ('MUL', "YOU'RE FIRED"),
        ('DIV', 'HE HAD TO SPLIT'),
        ('MOD', 'I LET HIM GO'),
    ]
    for op_name, kw in binops:
        check_op(op_name)
        # Pop b (top)
        emit("GET TO THE CHOPPER sp")
        emit("HERE IS MY INVITATION sp")
        emit("GET DOWN 1")
        emit("ENOUGH TALK")
        emit("GET YOUR ASS TO MARS b")
        emit("DO IT NOW stackR sp")
        # Pop a (second)
        emit("GET TO THE CHOPPER sp")
        emit("HERE IS MY INVITATION sp")
        emit("GET DOWN 1")
        emit("ENOUGH TALK")
        emit("GET YOUR ASS TO MARS a")
        emit("DO IT NOW stackR sp")
        # result = a OP b
        emit("GET TO THE CHOPPER result")
        emit("HERE IS MY INVITATION a")
        emit(f"{kw} b")
        emit("ENOUGH TALK")
        # Push result
        emit("DO IT NOW stackW sp result")
        emit("GET TO THE CHOPPER sp")
        emit("HERE IS MY INVITATION sp")
        emit("GET UP 1")
        emit("ENOUGH TALK")
        end_op()

    # ── EQ ──────────────────────────────────────────────────────────
    check_op('EQ')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("YOU ARE NOT YOU YOU ARE ME b")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp result")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── LT (second < first ⇔ b > a) ───────────────────────────────
    check_op('LT')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION b")
    emit("LET OFF SOME STEAM BENNET a")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp result")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── GT (second > first ⇔ a > b) ───────────────────────────────
    check_op('GT')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("LET OFF SOME STEAM BENNET b")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp result")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── AND ─────────────────────────────────────────────────────────
    check_op('AND')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("KNOCK KNOCK b")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp result")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── OR ──────────────────────────────────────────────────────────
    check_op('OR')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("CONSIDER THAT A DIVORCE b")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp result")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── NOT ─────────────────────────────────────────────────────────
    check_op('NOT')
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR spTmp")
    emit("GET TO THE CHOPPER a")
    emit("HERE IS MY INVITATION a")
    emit("YOU ARE NOT YOU YOU ARE ME 0")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp a")
    end_op()

    # ── SWAP ────────────────────────────────────────────────────────
    check_op('SWAP')
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR spTmp")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 2")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR spTmp")
    # Write b to sp-2, a to sp-1
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 2")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp b")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp a")
    end_op()

    # ── ROT  [..., a, b, c] → [..., b, c, a] ──────────────────────
    check_op('ROT')
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS c")
    emit("DO IT NOW stackR spTmp")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 2")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS b")
    emit("DO IT NOW stackR spTmp")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 3")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR spTmp")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 3")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp b")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 2")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp c")
    emit("GET TO THE CHOPPER spTmp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW spTmp a")
    end_op()

    # ── JMP ─────────────────────────────────────────────────────────
    check_op('JMP')
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION operand")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 1")
    emit("ENOUGH TALK")
    end_op()

    # ── JZ (nested if) ──────────────────────────────────────────────
    check_op('JZ')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("YOU ARE NOT YOU YOU ARE ME 0")
    emit("ENOUGH TALK")
    emit("BECAUSE I'M GOING TO SAY PLEASE result")
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION operand")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 1")
    emit("ENOUGH TALK")
    emit_end_if()
    end_op()

    # ── JNZ (nested if/else) ────────────────────────────────────────
    check_op('JNZ')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("GET TO THE CHOPPER result")
    emit("HERE IS MY INVITATION a")
    emit("YOU ARE NOT YOU YOU ARE ME 0")
    emit("ENOUGH TALK")
    emit("BECAUSE I'M GOING TO SAY PLEASE result")
    emit("BULLSHIT")
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION operand")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 1")
    emit("ENOUGH TALK")
    emit_end_if()
    end_op()

    # ── CALL ────────────────────────────────────────────────────────
    check_op('CALL')
    emit("GET TO THE CHOPPER a")
    emit("HERE IS MY INVITATION ip")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW csW csp a")
    emit("GET TO THE CHOPPER csp")
    emit("HERE IS MY INVITATION csp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION operand")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 1")
    emit("ENOUGH TALK")
    end_op()

    # ── RET ─────────────────────────────────────────────────────────
    check_op('RET')
    emit("GET TO THE CHOPPER csp")
    emit("HERE IS MY INVITATION csp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW csR csp")
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION a")
    emit("ENOUGH TALK")
    emit("GET TO THE CHOPPER jumped")
    emit("HERE IS MY INVITATION 1")
    emit("ENOUGH TALK")
    end_op()

    # ── PRINT ───────────────────────────────────────────────────────
    check_op('PRINT')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("TALK TO THE HAND a")
    end_op()

    # ── EMIT_CHAR (prints integer value — ArnoldC limitation) ──────
    check_op('EMIT_CHAR')
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET DOWN 1")
    emit("ENOUGH TALK")
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW stackR sp")
    emit("TALK TO THE HAND a")
    end_op()

    # ── READ_INT ────────────────────────────────────────────────────
    check_op('READ_INT')
    emit("GET YOUR ASS TO MARS a")
    emit("DO IT NOW iqR iqp")
    emit("GET TO THE CHOPPER iqp")
    emit("HERE IS MY INVITATION iqp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    emit("DO IT NOW stackW sp a")
    emit("GET TO THE CHOPPER sp")
    emit("HERE IS MY INVITATION sp")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    end_op()

    # ── Advance ip if no jump ───────────────────────────────────────
    emit("GET TO THE CHOPPER notJumped")
    emit("HERE IS MY INVITATION 1")
    emit("GET DOWN jumped")
    emit("ENOUGH TALK")
    emit("BECAUSE I'M GOING TO SAY PLEASE notJumped")
    emit("GET TO THE CHOPPER ip")
    emit("HERE IS MY INVITATION ip")
    emit("GET UP 1")
    emit("ENOUGH TALK")
    emit_end_if()
    emit()

    emit("CHILL")
    emit()
    emit("YOU HAVE BEEN TERMINATED")
    emit()

    # ═════════════════════════════════════════════════════════════════════
    # D.  METHODS (all access static fields via GETSTATIC/PUTSTATIC)
    # ═════════════════════════════════════════════════════════════════════

    CHUNK = 1500  # max entries per method (~45KB bytecode, under 64KB with array-backed vars)

    def emit_read_chunk(name, prefix, start, end):
        """Non-void sub-method for a range of entries."""
        emit(f"LISTEN TO ME VERY CAREFULLY {name}")
        emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE idx")
        emit("GIVE THESE PEOPLE AIR")
        emit("HEY CHRISTMAS TREE res")
        emit("YOU SET US UP 0")
        emit("HEY CHRISTMAS TREE eq")
        emit("YOU SET US UP 0")
        for i in range(start, end):
            emit("GET TO THE CHOPPER eq")
            emit("HERE IS MY INVITATION idx")
            emit(f"YOU ARE NOT YOU YOU ARE ME {i}")
            emit("ENOUGH TALK")
            emit("BECAUSE I'M GOING TO SAY PLEASE eq")
            emit("GET TO THE CHOPPER res")
            emit(f"HERE IS MY INVITATION {prefix}{i}")
            emit("ENOUGH TALK")
            emit_end_if()
        emit("I'LL BE BACK res")
        emit("HASTA LA VISTA, BABY")
        emit()

    def emit_write_chunk(name, prefix, start, end):
        """Void sub-method for a range of entries."""
        emit(f"LISTEN TO ME VERY CAREFULLY {name}")
        emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE idx")
        emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE val")
        emit("HEY CHRISTMAS TREE eq")
        emit("YOU SET US UP 0")
        for i in range(start, end):
            emit("GET TO THE CHOPPER eq")
            emit("HERE IS MY INVITATION idx")
            emit(f"YOU ARE NOT YOU YOU ARE ME {i}")
            emit("ENOUGH TALK")
            emit("BECAUSE I'M GOING TO SAY PLEASE eq")
            emit(f"GET TO THE CHOPPER {prefix}{i}")
            emit("HERE IS MY INVITATION val")
            emit("ENOUGH TALK")
            emit_end_if()
        emit("HASTA LA VISTA, BABY")
        emit()

    def emit_read_method(name, prefix, size):
        """Non-void method with auto-splitting for large sizes."""
        if size <= CHUNK:
            emit_read_chunk(name, prefix, 0, size)
        else:
            chunks = [(s, min(s + CHUNK, size)) for s in range(0, size, CHUNK)]
            # Dispatcher
            emit(f"LISTEN TO ME VERY CAREFULLY {name}")
            emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE idx")
            emit("GIVE THESE PEOPLE AIR")
            emit("HEY CHRISTMAS TREE res")
            emit("YOU SET US UP 0")
            emit("HEY CHRISTMAS TREE gt")
            emit("YOU SET US UP 0")
            # Nested if/else cascade: exclusive dispatch
            for ci in range(len(chunks) - 1, 0, -1):
                start, _ = chunks[ci]
                cn = f"{name}C{ci}"
                emit("GET TO THE CHOPPER gt")
                emit("HERE IS MY INVITATION idx")
                emit(f"LET OFF SOME STEAM BENNET {start - 1}")
                emit("ENOUGH TALK")
                emit("BECAUSE I'M GOING TO SAY PLEASE gt")
                emit("GET YOUR ASS TO MARS res")
                emit(f"DO IT NOW {cn} idx")
                emit("BULLSHIT")
            # Default: chunk 0
            emit("GET YOUR ASS TO MARS res")
            emit(f"DO IT NOW {name}C0 idx")
            for _ in range(len(chunks) - 1):
                emit_end_if()
            emit("I'LL BE BACK res")
            emit("HASTA LA VISTA, BABY")
            emit()
            # Sub-methods
            for ci, (start, end) in enumerate(chunks):
                emit_read_chunk(f"{name}C{ci}", prefix, start, end)

    def emit_write_method(name, prefix, size):
        """Void method with auto-splitting for large sizes."""
        if size <= CHUNK:
            emit_write_chunk(name, prefix, 0, size)
        else:
            chunks = [(s, min(s + CHUNK, size)) for s in range(0, size, CHUNK)]
            # Dispatcher (void)
            emit(f"LISTEN TO ME VERY CAREFULLY {name}")
            emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE idx")
            emit("I NEED YOUR CLOTHES YOUR BOOTS AND YOUR MOTORCYCLE val")
            emit("HEY CHRISTMAS TREE gt")
            emit("YOU SET US UP 0")
            # Nested if/else cascade: exclusive dispatch
            for ci in range(len(chunks) - 1, 0, -1):
                start, _ = chunks[ci]
                cn = f"{name}C{ci}"
                emit("GET TO THE CHOPPER gt")
                emit("HERE IS MY INVITATION idx")
                emit(f"LET OFF SOME STEAM BENNET {start - 1}")
                emit("ENOUGH TALK")
                emit("BECAUSE I'M GOING TO SAY PLEASE gt")
                emit(f"DO IT NOW {cn} idx val")
                emit("BULLSHIT")
            # Default: chunk 0
            emit(f"DO IT NOW {name}C0 idx val")
            for _ in range(len(chunks) - 1):
                emit_end_if()
            emit("HASTA LA VISTA, BABY")
            emit()
            # Sub-methods
            for ci, (start, end) in enumerate(chunks):
                emit_write_chunk(f"{name}C{ci}", prefix, start, end)

    # Program read
    emit_read_method("fetchOp", "po", PROG_SIZE)
    emit_read_method("fetchArg", "pa", PROG_SIZE)

    # Program write (used during input phase)
    emit_write_method("progWriteOp", "po", PROG_SIZE)
    emit_write_method("progWriteArg", "pa", PROG_SIZE)

    # Stack
    emit_read_method("stackR", "s", STACK_SIZE)
    emit_write_method("stackW", "s", STACK_SIZE)

    # Variables
    emit_read_method("varR", "v", VAR_SIZE)
    emit_write_method("varW", "v", VAR_SIZE)

    # Labels
    emit_read_method("labR", "lb", LABEL_SIZE)
    emit_write_method("labW", "lb", LABEL_SIZE)

    # Call stack
    emit_read_method("csR", "cs", CS_SIZE)
    emit_write_method("csW", "cs", CS_SIZE)

    # Input queue
    emit_read_method("iqR", "iq", IQ_SIZE)
    emit_write_method("iqInit", "iq", IQ_SIZE)

    return "\n".join(lines) + "\n"


# ── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Build a fixed MnM VM interpreter in ArnoldC")
    parser.add_argument("output", nargs="?", default="mnm_src_vm.arnoldc")
    parser.add_argument("--prog", type=int, default=PROG_SIZE, help=f"Max instructions (default {PROG_SIZE})")
    parser.add_argument("--stack", type=int, default=STACK_SIZE, help=f"Max stack depth (default {STACK_SIZE})")
    parser.add_argument("--vars", type=int, default=VAR_SIZE, help=f"Max variables (default {VAR_SIZE})")
    parser.add_argument("--cs", type=int, default=CS_SIZE, help=f"Max call stack (default {CS_SIZE})")
    parser.add_argument("--labels", type=int, default=LABEL_SIZE)
    parser.add_argument("--iq", type=int, default=IQ_SIZE, help=f"Max input queue (default {IQ_SIZE})")
    args = parser.parse_args()

    # Override globals
    PROG_SIZE = args.prog
    STACK_SIZE = args.stack
    VAR_SIZE = args.vars
    CS_SIZE = args.cs
    IQ_SIZE = args.iq
    LABEL_SIZE = args.labels

    source = build()
    with open(args.output, "w") as f:
        f.write(source)
    n_lines = source.count('\n')
    print(f"Built {n_lines} lines → {args.output}")
    print(f"  PROG_SIZE={PROG_SIZE}, STACK_SIZE={STACK_SIZE}, VAR_SIZE={VAR_SIZE}, CS_SIZE={CS_SIZE}, IQ_SIZE={IQ_SIZE}")
