# AppWorld: baseline, clauz3 coarse and clauz3 typed v2

## appworld (168 paired tasks)

| | baseline | clauz3 coarse | clauz3 typed |
| --- | --- | --- | --- |
| success | 152/168 (90.5%) | 158/168 (94.0%) | 151/168 (89.9%) |
| mean $ per run | 0.0673 | 0.1536 | 0.1312 |
| total $ | 11.30 | 25.80 | 22.04 |
| mean tokens in | 111,536 | 154,557 | 122,383 |
| mean tokens out | 1,499 | 2,688 | 1,933 |
| mean failed proofs before first OK | — | 0.0 | 0.0595 |
| runs whose programs never proved | — | 0 | 0 |
| failures (reviewed) | 16 (0) | 10 (6) | 17 (17) |
| failure categories | coder_error 16 | coder_error 10 | missing_library 8, coder_error 9 |

Typed vs coarse: cost ratio 0.854× ($-3.76 over these tasks), tokens-in ratio 0.792×; solved only by typed 4, only by coarse 11.
