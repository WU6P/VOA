# Shipped VOACAP (REAL*4) vs this port (float64)

**Summary.**
- Most output files differ somewhere: 751 of 1,000 point-to-point files and
  254 of 259 area files.
- Almost all differences are a rounding flip, one unit in the last printed
  digit.
- Point to point, 99.74% of SNR cells print the same, and 99.98% are within
  1 dB.
- 44 of 219,072 SNR cells are more than 1 dB apart:
  - In 21, the REAL*4 build takes a different ray (TANGLE, MODE, V HITE or
    DELAY differ). This is the biggest jump: SNR up to 39 dB.
  - The other 23 lie far above the MUF, at SNRs below −250 dB, where REAL*4
    can't hold the loss sum to 1 dB.
- REL never differs by more than 0.10.
- Area maps: SNR and signal never differ by more than 1.1 dB, and REL by no
  more than 0.016.
- So the JS port is as close to the downloadable VOACAP as two builds of the
  same Fortran at different precision can be. Where they disagree visibly,
  float64 is the better answer: the result moved because of float32's lack
  of precision, not because of the physics.

Same inputs through `ref/out_r4` (voacapl as built by its makefile, REAL*4)
and `ref/out_r8v` (the float64 build the JS reproduces bit for bit).
Seed 11: 1000 METHOD 30 decks and 150 METHOD 30 area files; see tools/drift.py.

**Point to point:** 249 of 1000 voacapx.out files byte-identical.

| row | cells | prints differently | > 1 last-digit unit apart | max Δ |
|---|---:|---:|---:|---:|
| FREQ | 288000 | 2.894% | 0 | 0.1 |
| MODE | 219072 | 0.002% | 4 | mode change |
| TANGLE | 219072 | 0.159% | 29 | 21.1 |
| DELAY | 219072 | 0.045% | 26 | 1.4 |
| V HITE | 219072 | 0.302% | 49 | 137 |
| MUFday | 219072 | 0.053% | 1 | 0.19 |
| LOSS | 219072 | 0.248% | 43 | 40 |
| DBU | 219072 | 0.233% | 47 | 40 |
| S DBW | 219072 | 0.232% | 44 | 40 |
| N DBW | 219072 | 0.002% | 0 | 1 |
| SNR | 219072 | 0.257% | 44 | 39 |
| RPWRG | 219072 | 0.247% | 46 | 40 |
| REL | 219072 | 0.078% | 7 | 0.1 |
| MPROB | 219072 | 0.000% | 0 | 0 |
| S PRB | 219072 | 0.054% | 6 | 0.08 |
| SIG LW | 219072 | 0.135% | 35 | 7.5 |
| SIG UP | 219072 | 0.159% | 66 | 5 |
| TGAIN | 219072 | 0.045% | 12 | 15.5 |
| RGAIN | 219072 | 0.047% | 13 | 7.9 |
| SNRxx | 219072 | 0.251% | 46 | 40 |

**Area:** 5 of 259 .vg files byte-identical, 32971 grid points.

| column | cells | prints differently | > 1 last-digit unit apart | max Δ |
|---|---:|---:|---:|---:|
| MUF | 32971 | 0.755% | 0 | 0.01 |
| MODE | 32971 | 0.000% | 0 | 0 |
| ANGLE | 32971 | 0.422% | 1 | 0.02 |
| DELAY | 32971 | 0.109% | 1 | 0.26 |
| VHITE | 32971 | 0.998% | 5 | 12.1 |
| MUFda | 32971 | 0.234% | 1 | 0.047 |
| LOSS | 32971 | 0.661% | 3 | 1.1 |
| DBU | 32971 | 0.570% | 2 | 1 |
| SDBW | 32971 | 0.594% | 2 | 1.1 |
| NDBW | 32971 | 0.003% | 0 | 0.1 |
| SNR | 32971 | 0.594% | 3 | 1 |
| RPWRG | 32971 | 0.770% | 2 | 1 |
| REL | 32971 | 0.276% | 3 | 0.016 |
| MPROB | 32971 | 0.045% | 0 | 0.001 |
| SPROB | 32971 | 0.130% | 3 | 0.009 |
| TGAIN | 32971 | 0.112% | 1 | 0.04 |
| RGAIN | 32971 | 0.091% | 0 | 0.01 |
| SNRxx | 32971 | 0.758% | 2 | 1 |
| DU | 32971 | 0.003% | 0 | 0.01 |
| DL | 32971 | 0.006% | 0 | 0.01 |
| SIGLW | 32971 | 0.443% | 15 | 0.62 |
| SIGUP | 32971 | 0.767% | 22 | 1.06 |
| PWRCT | 32971 | 0.045% | 0 | 0.001 |
| ANGLER | 32971 | 0.552% | 1 | 14 |

A cell counts as "> 1 last-digit unit apart" when the two printed values differ by more than one unit of their last decimal (a rounding flip is exactly one unit); a changed MODE always counts.
