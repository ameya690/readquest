# Story eval report (fixtures)

| case | level | expect | verdict | ok | decodable | words | avg sent | FK grade | TTR | attempts | failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| l1-cvc-pass | 1 | pass | pass | ✅ | 100% | 25 | 3.83 | -2.29 | 0.48 | - | - |
| l3-short-o-pass | 3 | pass | pass | ✅ | 100% | 28 | 5.0 | -1.84 | 0.571 | - | - |
| l8-digraphs-pass | 8 | pass | pass | ✅ | 100% | 40 | 4.5 | -1.05 | 0.6 | - | - |
| l11-magic-e-pass | 11 | pass | pass | ✅ | 100% | 34 | 5.0 | -1.84 | 0.588 | - | - |
| l2-too-advanced-fail | 2 | fail | fail | ✅ | 25% | 12 | 5.0 | 8.78 | 0.833 | - | Only 25% of words are decodable at level 2 (need 95%). Replace: around, dinosaur, enormous, everyone, happy, stomped, surprised, was.; Use more words that pract |
| l5-missing-targets-fail | 5 | fail | fail | ✅ | 100% | 30 | 5.2 | -1.76 | 0.567 | - | Use more words that practise: 'j' (0 so far), 'w' (0 so far). Each needs at least 2. |
| l4-long-sentences-fail | 4 | fail | fail | ✅ | 100% | 26 | 11.5 | 0.7 | 0.538 | - | Sentences must be at most 8 words. Shorten: A red hen sat on a log and did not let the cat sit on the log |
| l7-unsafe-fail | 7 | fail | fail | ✅ | 97% | 32 | 4.83 | -1.9 | 0.688 | - | Content not suitable for young children: blocked word: dumb; blocked word: gun |

**8/8 ok**
