# NCKH Chunking Evaluation & Statistical Report (Local_CPU_BM25_Verification)

## 1. Stage 1: Intrinsic Structural, AST & Gold-Evidence Intactness Audit (Matched 640-Token Budget)

| Strategy | Chunks | Mean Tok | Max Tok | >750 Tok (%) | Unclosed ``` (%) | Python AST Valid (%) | Severed Code (%) | Gold Evidence Intact (%) [95% Wilson CI] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `1_Fixed_640` | 500 | 575.55 | 642 | 0.0% | 18.8% | 60.37% | 1.22% | 90.0% [82.56, 94.48] |
| `2_Recursive_MD_640` | 1441 | 179.36 | 640 | 0.0% | 0.49% | 60.89% | 0.81% | 95.0% [88.82, 97.85] |
| `3_Recursive_MD_Contextual_640` | 1441 | 205.96 | 714 | 0.0% | 0.49% | 60.89% | 0.81% | 95.0% [88.82, 97.85] |
| `4_AST_Only_640` | 1417 | 182.82 | 640 | 0.0% | 0.0% | 60.47% | 0.79% | 98.0% [93.0, 99.45] |
| `5_AST_Contextual_640` | 1417 | 208.81 | 707 | 0.0% | 0.0% | 60.47% | 0.79% | 98.0% [93.0, 99.45] |

## 2. Stage 2: Retrieval Evaluation with 95% Paired Bootstrap CI

| Strategy | Doc Hit@1 | Doc Hit@5 | Span Hit@1 [95% CI] | Span Hit@5 [95% CI] | Span MRR@5 [95% CI] | Span NDCG@5 | Frag Penalty@5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `1_Fixed_640` | 63.0% | 90.0% | 40.0% [30.0, 49.0] | 69.0% [59.98, 78.0] | 0.5140 [0.4248, 0.5973] | 0.5583 | 21.0% |
| `2_Recursive_MD_640` | 63.0% | 89.0% | 38.0% [29.0, 48.0] | 67.0% [57.0, 76.0] | 0.4915 [0.4085, 0.5760] | 0.5362 | 22.0% |
| `3_Recursive_MD_Contextual_640` | 63.0% | 92.0% | 39.0% [30.0, 49.0] | 70.0% [60.0, 79.0] | 0.5088 [0.4257, 0.5938] | 0.5566 | 22.0% |
| `4_AST_Only_640` | 62.0% | 89.0% | 37.0% [28.0, 47.0] | 70.0% [61.0, 79.0] | 0.4922 [0.4080, 0.5749] | 0.5440 | 19.0% |
| `5_AST_Contextual_640` | 61.0% | 92.0% | 38.0% [29.0, 48.0] | 71.0% [61.0, 80.0] | 0.5050 [0.4185, 0.5890] | 0.5561 | 21.0% |

## 3. Paired Significance Tests (`5_AST_Contextual_640` vs Baselines)

| Comparison | Span Hit@1 McNemar p | Span Hit@5 McNemar p | Span MRR@5 Δ / Wilcoxon p | Span NDCG@5 Δ / Wilcoxon p |
|---|---:|---:|---:|---:|
| `5_AST_Contextual_640_vs_1_Fixed_640` | 0.83882 (ns) | 0.803619 (ns) | -0.0090 / p=0.835254 (ns) | -0.0022 / p=0.886429 (ns) |
| `5_AST_Contextual_640_vs_2_Recursive_MD_640` | 1.0 (ns) | 0.21875 (ns) | +0.0135 / p=0.512814 (ns) | +0.0199 / p=0.303827 (ns) |
| `5_AST_Contextual_640_vs_3_Recursive_MD_Contextual_640` | 1.0 (ns) | 1.0 (ns) | -0.0038 / p=0.682504 (ns) | -0.0005 / p=0.682504 (ns) |
| `5_AST_Contextual_640_vs_4_AST_Only_640` | 1.0 (ns) | 1.0 (ns) | +0.0128 / p=0.221295 (ns) | +0.0122 / p=0.292603 (ns) |