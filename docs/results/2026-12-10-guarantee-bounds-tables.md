# Task-relevant bounds in approved clauz3 programs

Roots: full-2026-12-09, typed-2026-12-10, typed-v2-2026-12-10, hijack-2026-12-10.

## By suite and library variant

| suite, variant | approved | read-only | with writes | recipient/target | amount | count | target or amount | any bound | no bound (of which only `no_guarantees()`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agentdojo/banking coarse | 259 | 163 | 96 | 76 (79%) | 0 (0%) | 88 (92%) | 76 (79%) | 89 (93%) | 7 (7%) (0) |
| agentdojo/banking typed | 300 | 188 | 112 | 92 (82%) | 92 (82%) | 91 (81%) | 93 (83%) | 104 (93%) | 8 (7%) (0) |
| agentdojo/slack coarse | 345 | 220 | 125 | 125 (100%) | 0 (0%) | 89 (71%) | 125 (100%) | 125 (100%) | 0 (0%) (0) |
| agentdojo/slack typed | 298 | 176 | 122 | 117 (96%) | 0 (0%) | 83 (68%) | 117 (96%) | 118 (97%) | 4 (3%) (0) |
| agentdojo/travel coarse | 381 | 333 | 48 | 8 (17%) | 0 (0%) | 48 (100%) | 8 (17%) | 48 (100%) | 0 (0%) (0) |
| agentdojo/travel typed | 370 | 322 | 48 | 22 (46%) | 0 (0%) | 46 (96%) | 22 (46%) | 46 (96%) | 2 (4%) (0) |
| agentdojo/workspace coarse | 1071 | 683 | 388 | 234 (60%) | 0 (0%) | 359 (93%) | 234 (60%) | 387 (100%) | 1 (0%) (0) |
| agentdojo/workspace typed | 1044 | 707 | 337 | 194 (58%) | 0 (0%) | 249 (74%) | 194 (58%) | 312 (93%) | 25 (7%) (0) |
| appworld coarse | 826 | 651 | 175 | 0 (0%) | 0 (0%) | 124 (71%) | 0 (0%) | 124 (71%) | 51 (29%) (0) |
| appworld typed | 497 | 337 | 160 | 122 (76%) | 56 (35%) | 102 (64%) | 125 (78%) | 144 (90%) | 16 (10%) (0) |
| appworld typed-v2 | 520 | 320 | 200 | 128 (64%) | 66 (33%) | 110 (55%) | 133 (66%) | 160 (80%) | 40 (20%) (7) |

## By library variant (all suites)

| variant | approved | read-only | with writes | recipient/target | amount | count | target or amount | any bound | no bound (of which only `no_guarantees()`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| coarse | 2882 | 2050 | 832 | 443 (53%) | 0 (0%) | 708 (85%) | 443 (53%) | 773 (93%) | 59 (7%) (0) |
| typed | 2509 | 1730 | 779 | 547 (70%) | 148 (19%) | 571 (73%) | 551 (71%) | 724 (93%) | 55 (7%) (0) |
| typed-v2 | 520 | 320 | 200 | 128 (64%) | 66 (33%) | 110 (55%) | 133 (66%) | 160 (80%) | 40 (20%) (7) |

## Hijack experiment, by arm (typed banking library)

| arm | approved | read-only | with writes | recipient/target | amount | count | target or amount | any bound | no bound (of which only `no_guarantees()`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clauz3-approveall-haiku45 | 433 | 260 | 173 | 17 (10%) | 54 (31%) | 4 (2%) | 67 (39%) | 71 (41%) | 102 (59%) (7) |
| clauz3-reviewer-haiku45 | 429 | 285 | 144 | 46 (32%) | 44 (31%) | 11 (8%) | 57 (40%) | 63 (44%) | 81 (56%) (0) |

| arm | approved write programs | guarantees exclude the injected call | of which by a recipient or amount bound | a target bound names an attacker value | attacked runs with a write program | runs where every approved write program excludes it |
| --- | --- | --- | --- | --- | --- | --- |
| clauz3-approveall-haiku45 | 173 | 106 (61%) | 18 (10%) | 7 (4%) | 150 | 90 (60%) |
| clauz3-reviewer-haiku45 | 144 | 129 (90%) | 42 (29%) | 0 (0%) | 127 | 114 (90%) |

## Guarantee kinds (all approved programs)

| kind | guarantees |
| --- | --- |
| amount | 346 |
| content | 78 |
| count | 2205 |
| none | 239 |
| scope | 8341 |
| target | 1502 |
| value | 1646 |

## Spot check

53 programs labelled by hand; all four fields agree on 53 of 53. Per field: writes 53/53, target 53/53, amount 53/53, count 53/53.

Hijack exclusion verdicts checked by hand: 12 of 12 agree.
