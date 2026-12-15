# Third-party circuits

Nothing in this folder is the work of this repository's author except the
format conversions and the one transcription noted below.

- `converted/calistra_*.txt`: AES S-box circuits from Calistra Labs,
  `verified-constructions` (MIT; see `calistra/LICENSE`, `calistra/CITATION.cff`
  and `calistra/THIRD_PARTY_NOTICES.md`, which records their own upstream
  sources: the Few Shots project, CC0, and NIST's usnistgov/Circuits).
  Changed here: converted to the `name = OP(args)` format with `convert_ref.py`;
  gates and wiring are unchanged. File names keep their and/depth/gate tags.
- `converted/jain_*.txt`: AES S-box circuits from S. Jain, `gf2m-circuits`
  (Apache-2.0; see `jain/LICENSE` and `jain/NOTICE`). Changed here: converted to
  the same format with `convert_ref.py`; gates and wiring are unchanged.
- `maximov-ekdahl/forward_bonus_102.txt`: a hand transcription of the "forward
  SBox (bonus)" circuit from A. Maximov and P. Ekdahl, "New Circuit Minimization
  Techniques for Smaller and Faster AES SBoxes", TCHES 2019(4), Appendix D.5.
  The header of the file lists every difference from the paper's text.
- `derived/me_102_noconst.txt`: the transcription above with the GF(16)
  inverter rearranged so that it needs no constant input (two XORs become
  XNORs, two constant-input MUXes become NANDs). Still 102 cells; 192.44 GE
  instead of 195.10. The rearrangement is by this repository's author; the
  circuit is otherwise Maximov and Ekdahl's. The file header gives the counts.
- Not included: `boyar/SLP_AES_113.txt` (Boyar and Peralta). Get it from
  https://www.cs.yale.edu/homes/peralta/CircuitStuff/CMT.html