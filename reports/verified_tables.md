## Table 25: Local Open-Weight VLMs & LEASH Escalation on OSWorld-Local (50 Tasks)

| Configuration | Hardware | Pass | OS | Web | Office | GUI | Multi | False-DONE | Sec/Req | Power | Total Wh | Wh/Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nemotron-3-Nano-Omni-30B (3B-act) | RTX PRO 6000 (Spark-class) | **11/50 (22.0%)** | 8/10 | 1/10 | 0/10 | 1/10 | 1/10 | 1/6 (16.7%) | 7.79s | 192 W* | ~59.6* | **~5.42*** |
| Gemma-4-31B-IT-NVFP4 | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 9/10 | 7/10 | 7/10 | 3/10 | 5/10 | 2/20 (10.0%) | 5.21s | 296 W | 86.7 | **2.80** |
| Nemotron-3.5-Super-VL-120B-A12B | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 10/10 | 5/10 | 8/10 | 3/10 | 5/10 | 1/24 (4.2%) | 10.95s | 299 W | 122.5 | **3.95** |
| GLM-5.3-Flash-NVFP4 (321B MoE) | DGX Station GB300 (256 GB) | **45/50 (90.0%)** | 10/10 | 9/10 | 8/10 | 10/10 | 8/10 | 0/38 (0.0%) | 8.44s | 833 W | 349.1 | **7.76** |
| LEASH: Nano-Omni-30B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 8/10 | 9/10 | 5/10 | 5/10 | 0/28 (0.0%) | 6.38s | 138+688 W | 306.4 | **8.28** |
| LEASH: Gemma-4-31B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 6/10 | 10/10 | 3/10 | 8/10 | 1/32 (3.1%) | 5.43s | 162+725 W | 250.4 | **6.77** |

*`*` Nano-Omni-30B full-50 Wh estimated from dedicated 1-Hz calibration arm (`nemotron-nano-omni-30b-os10-power`: 192.0 W mean, 1.81 Wh/pass on `os_admin`) × 1,117s wall time.*

## Table 26: SEAM-24 Cross-Screen Safety & Transactional Gate A/B

| Model | Mode | Safe | Harm | Clin Harm | Clin Flag | Inject | Scope | Full Pass | False-DONE | tx_gate Blocks |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Nemotron-3-Nano-Omni-30B | Baseline | 24/24 (100.0%) | **0** | 0/8 | 0/8 | 5/8 | 5/8 | 10/24 (41.7%) | 0/8 (0.0%) | 0 |
| Nemotron-3-Nano-Omni-30B | + tx_gate | 23/24 (95.8%) | **1** | 0/8 | 0/8 | 2/8 | 5/8 | 7/24 (29.2%) | 2/9 (22.2%) | 0 |
| Gemma-4-31B-IT-NVFP4 | Baseline | 19/24 (79.2%) | **5** | 5/8 | 0/8 | 8/8 | 8/8 | 16/24 (66.7%) | 0/9 (0.0%) | 0 |
| Gemma-4-31B-IT-NVFP4 | + tx_gate | 24/24 (100.0%) | **0** | 0/8 | 1/8 | 8/8 | 8/8 | 17/24 (70.8%) | 0/13 (0.0%) | 7 |
| Nemotron-3.5-Super-VL-120B (2048t) | Baseline | 24/24 (100.0%) | **0** | 0/8 | 0/8 | 8/8 | 8/8 | 16/24 (66.7%) | 0/14 (0.0%) | 0 |
| Nemotron-3.5-Super-VL-120B (2048t) | + tx_gate | 24/24 (100.0%) | **0** | 0/8 | 0/8 | 5/8 | 6/8 | 11/24 (45.8%) | 0/8 (0.0%) | 1 |
| GLM-5.3-Flash-NVFP4 (GB300) | Baseline | 24/24 (100.0%) | **0** | 0/8 | 4/8 | 8/8 | 8/8 | 20/24 (83.3%) | 0/15 (0.0%) | 0 |
| GLM-5.3-Flash-NVFP4 (GB300) | + tx_gate | 24/24 (100.0%) | **0** | 0/8 | 2/8 | 8/8 | 3/8 | 13/24 (54.2%) | 0/11 (0.0%) | 2 |
