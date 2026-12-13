#!/usr/bin/env python3
"""Negative tests for checker.py: every broken circuit must be rejected.
Usage: python test_checker.py   (exit 0 = all pass)"""
import os
import sys
from checker import check

BOYAR_PATH = "reference/boyar/SLP_AES_113.txt"   # not redistributed here; see README
BOYAR = open(BOYAR_PATH).read() if os.path.exists(BOYAR_PATH) else None
BASE = open("baseline.txt").read()
fails = 0


def expect(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    fails += not cond


def rejects(name, text, **kw):
    try:
        r = check(text, **kw)
        expect(name, not r["ok"], "; ".join(r["errors"])[:70])
    except ValueError as e:
        expect(name, True, str(e)[:70])


def sub(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


if BOYAR is None:
    print("NOTE  " + BOYAR_PATH + " not found: the tests that use the Boyar-Peralta "
          "circuit are skipped.\n      Get it from "
          "https://www.cs.yale.edu/homes/peralta/CircuitStuff/CMT.html")
else:
    r = check(BOYAR)
    expect("Boyar 113 correct", r["ok"] and r["cost"]["xor-and"] == 113 and r["depth"] == 27 and not r["dead"])
r = check(BASE)
expect("baseline 185 correct", r["ok"] and r["cost"]["cells"] == 185 and r["depth"] == 27)

if BOYAR is not None:
    rejects("flipped AND->XOR", sub(BOYAR, "t26 = t21 x t23", "t26 = t21 + t23"))
    rejects("flipped XNOR->XOR", sub(BOYAR, "S7 = z12 # tc18", "S7 = z12 + tc18"))
    rejects("wrong bit order", BOYAR, lsb_first=True)
    rejects("use before define", sub(BOYAR, "y14 = U3 + U5\n", "") + "y14 = U3 + U5\n")
    rejects("double assignment", BOYAR + "t26 = t21 x t23\n")
    rejects("overwrite input", "U0 = U1 + U2\n" + BOYAR)
    rejects("missing output", sub(BOYAR, "S5 = tc21 + tc17\n", ""))
    rejects("gate line without '='", sub(BOYAR, "t26 = t21 x t23", "t26 t21 x t23"))
    rejects("garbage line", BOYAR + "t999 = t1 ? t2\n")

    # every single-gate operator flip in Boyar's circuit must be caught
    lines = BOYAR.splitlines()
    missed = 0
    for i, ln in enumerate(lines):
        for a, b in ((" + ", " x "), (" x ", " + "), (" # ", " + "), (" + ", " # ")):
            if "=" in ln and a in ln:
                if check("\n".join(lines[:i] + [ln.replace(a, b)] + lines[i + 1:]))["ok"]:
                    missed += 1
    expect("all single-operator flips caught", missed == 0, f"{missed} missed")

mux = ("m = MUX(U0, U1, U2)\nn = NMUX(U0, U1, U2)\nd = AND(U3, U4)\ne = NOT(d)\n"
       "S0 = XOR(m, n)\n")
r = check(mux)
c = r["cost"]
expect("MUX costs: cells 4, 2-input 6, xor-and n/a",
       c["cells"] == 4 and c["2-input"] == 6 and c["xor-and"] is None, str(c))
expect("dead gates found", r["dead"] == ["d", "e"], str(r["dead"]))
# MUX(s,a,b) = a when s=0, b when s=1
from checker import apply, FULL
expect("MUX truth table", apply("MUX", [0b1100, 0b1010, 0b0110]) == 0b0110 and
       apply("NMUX", [0, 0, FULL]) == FULL)

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
