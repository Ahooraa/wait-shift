# Graph/set placement sensitivity results

Completed 25 Nov 2026: 144 unique run files in 72 matched scenarios, on development seeds 447–448. Frozen F7 and frozen graph/set checkpoint; paired HOST-1 and CAP-W2 inputs. F7 sizing, routing, mover, initial layout, trace arrivals, service sampling and common leftover fill were held consistent within each pair. Descriptive development results only; two seeds per cell do not support confirmatory inference.

## Integrity and placement diagnostics

- All 144 unique result files passed completion and pairing checks. Each pair had matching arrivals, initial-layout hash, and checkpoint hash; no P99 was censored.
- Graph/set logged 1452 placement decisions; 816 requested replicas were reduced across 736 decisions. Feasible fallback was used 61 times; accepted packing-repair moves: 133.
- Graph/set allocation time: mean 28.98 ms, P95 91.42 ms. This simulator wall time is excluded from makespan.
- Transfer accounting reconciled state MB to same-host plus cross-host MB for every run. Relocated MB is a subset. The study measures traffic outcomes; it does not scale state size. Same-node transfers have zero modeled network time and are not counted as transferred MB.

Latency columns are the arithmetic mean of the two seed-specific metrics (seconds). Paired percentage deltas are computed per seed as (graph/set − F7)/F7 × 100 and then averaged; negative means graph/set is lower. Seed ranges list the two observed paired changes, not confidence intervals.

## Load sensitivity

| Condition | App | F7 mean | F7 P50 | F7 P99 | G/S mean | G/S P50 | G/S P99 | F7 cold | G/S cold | Δ mean % | Δ P99 % | seed Δ mean range % | seed Δ P99 range % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cap05 | 690.ml | 0.617 | 0.611 | 0.772 | 0.617 | 0.611 | 0.770 | 0.0 | 20.5 | -0.0 | -0.3 | -0.2 to 0.1 | -0.7 to 0.1 |
| cap05 | 660.map-reduce | 0.988 | 0.984 | 1.252 | 0.967 | 0.966 | 1.165 | 9.5 | 9.5 | -2.1 | -6.8 | -2.8 to -1.5 | -10.1 to -3.6 |
| cap05 | 650.vid | 23.055 | 22.101 | 27.388 | 23.288 | 22.331 | 27.457 | 0.0 | 1.5 | 1.0 | 0.3 | 0.7 to 1.4 | -1.6 to 2.2 |
| cap05 | 680.excamera | 74.436 | 74.514 | 82.614 | 75.045 | 75.171 | 82.914 | 1.0 | 11.5 | 0.8 | 0.4 | 0.2 to 1.4 | -0.4 to 1.1 |
| uncap05 | 690.ml | 0.621 | 0.615 | 0.795 | 0.624 | 0.616 | 0.808 | 0.0 | 21.5 | 0.4 | 1.7 | 0.0 to 0.8 | -0.1 to 3.6 |
| uncap05 | 660.map-reduce | 1.196 | 1.053 | 2.311 | 0.990 | 0.980 | 1.427 | 8.0 | 8.0 | -15.5 | -25.1 | -28.1 to -2.9 | -61.5 to 11.3 |
| uncap05 | 650.vid | 23.055 | 22.101 | 27.388 | 23.288 | 22.331 | 27.457 | 0.0 | 1.5 | 1.0 | 0.3 | 0.7 to 1.4 | -1.6 to 2.2 |
| uncap05 | 680.excamera | 74.436 | 74.514 | 82.614 | 75.045 | 75.171 | 82.914 | 1.0 | 11.5 | 0.8 | 0.4 | 0.2 to 1.4 | -0.4 to 1.1 |
| rho07 | 690.ml | 6.665 | 3.024 | 20.881 | 5.659 | 1.135 | 19.116 | 0.0 | 1.0 | -20.4 | -7.7 | -31.8 to -9.0 | -9.1 to -6.2 |
| rho07 | 660.map-reduce | 8.137 | 4.641 | 24.184 | 7.879 | 4.038 | 23.879 | 8.0 | 8.0 | -2.7 | -0.9 | -3.9 to -1.5 | -1.7 to -0.1 |
| rho07 | 650.vid | 36.195 | 31.443 | 66.369 | 31.323 | 27.354 | 53.108 | 1.0 | 4.5 | -11.6 | -16.0 | -19.1 to -4.0 | -26.0 to -6.0 |
| rho07 | 680.excamera | 96.276 | 93.520 | 141.534 | 93.936 | 87.055 | 135.248 | 0.5 | 8.0 | -2.4 | -4.3 | -2.8 to -2.1 | -5.3 to -3.3 |
| rho09 | 690.ml | 53.020 | 52.853 | 113.339 | 50.114 | 49.818 | 108.676 | 0.5 | 1.0 | -5.4 | -4.1 | -5.8 to -5.0 | -4.3 to -4.0 |
| rho09 | 660.map-reduce | 53.528 | 53.578 | 113.970 | 52.687 | 52.407 | 112.810 | 5.0 | 5.0 | -1.8 | -1.0 | -3.3 to -0.3 | -1.7 to -0.3 |
| rho09 | 650.vid | 89.912 | 87.821 | 165.070 | 77.068 | 75.672 | 141.471 | 1.0 | 3.5 | -14.5 | -13.8 | -20.7 to -8.4 | -20.9 to -6.7 |
| rho09 | 680.excamera | 166.662 | 176.499 | 248.763 | 160.740 | 169.833 | 233.071 | 1.0 | 7.0 | -3.5 | -6.3 | -4.2 to -2.8 | -7.9 to -4.7 |

cap05 is nominal ρ=0.5 with peak cap 300 tasks/s; uncap05, rho07 and rho09 are uncapped nominal ρ=0.5, 0.7 and 0.9. Effective load can differ after trace shaping.

## Node-count sensitivity

| Condition | App | F7 mean | F7 P50 | F7 P99 | G/S mean | G/S P50 | G/S P99 | F7 cold | G/S cold | Δ mean % | Δ P99 % | seed Δ mean range % | seed Δ P99 range % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n10-ref | 690.ml | 0.621 | 0.615 | 0.795 | 0.624 | 0.616 | 0.808 | 0.0 | 21.5 | 0.4 | 1.7 | 0.0 to 0.8 | -0.1 to 3.6 |
| n10-ref | 660.map-reduce | 1.196 | 1.053 | 2.311 | 0.990 | 0.980 | 1.427 | 8.0 | 8.0 | -15.5 | -25.1 | -28.1 to -2.9 | -61.5 to 11.3 |
| n10-ref | 650.vid | 23.055 | 22.101 | 27.388 | 23.288 | 22.331 | 27.457 | 0.0 | 1.5 | 1.0 | 0.3 | 0.7 to 1.4 | -1.6 to 2.2 |
| n10-ref | 680.excamera | 74.436 | 74.514 | 82.614 | 75.045 | 75.171 | 82.914 | 1.0 | 11.5 | 0.8 | 0.4 | 0.2 to 1.4 | -0.4 to 1.1 |
| n20 | 690.ml | 0.622 | 0.614 | 0.804 | 0.627 | 0.618 | 0.839 | 0.5 | 5.0 | 0.9 | 4.2 | 0.5 to 1.2 | 2.5 to 5.9 |
| n20 | 660.map-reduce | 1.122 | 1.028 | 2.135 | 1.277 | 1.029 | 3.142 | 9.0 | 9.0 | 15.8 | 58.6 | -7.8 to 39.4 | 1.7 to 115.6 |
| n20 | 650.vid | 23.052 | 22.089 | 27.207 | 23.461 | 22.459 | 28.793 | 1.0 | 2.0 | 1.8 | 5.8 | 1.5 to 2.0 | 5.8 to 5.9 |
| n20 | 680.excamera | 74.509 | 74.375 | 86.886 | 74.939 | 74.817 | 85.908 | 1.5 | 4.5 | 0.6 | -1.0 | -0.1 to 1.2 | -3.0 to 1.0 |
| n40 | 690.ml | 0.618 | 0.612 | 0.777 | 0.620 | 0.613 | 0.793 | 0.0 | 30.0 | 0.4 | 2.0 | 0.3 to 0.6 | 1.0 to 2.9 |
| n40 | 660.map-reduce | 1.105 | 1.018 | 2.337 | 1.233 | 1.007 | 3.691 | 11.5 | 13.5 | 11.5 | 58.9 | 4.4 to 18.7 | 44.4 to 73.5 |
| n40 | 650.vid | 22.999 | 22.037 | 26.777 | 23.024 | 22.051 | 26.750 | 0.5 | 8.5 | 0.1 | -0.1 | -0.0 to 0.3 | -0.5 to 0.3 |
| n40 | 680.excamera | 73.726 | 73.726 | 80.479 | 74.032 | 74.034 | 81.260 | 0.0 | 618.0 | 0.4 | 1.0 | 0.4 to 0.5 | 0.8 to 1.1 |

n10-ref is the 10-node ρ=0.5 uncapped reference; n20 and n40 are uncapped at nominal ρ=0.5.

## Cold-start-duration sensitivity

| Condition | App | F7 mean | F7 P50 | F7 P99 | G/S mean | G/S P50 | G/S P99 | F7 cold | G/S cold | Δ mean % | Δ P99 % | seed Δ mean range % | seed Δ P99 range % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| measured-ref | 690.ml | 0.617 | 0.611 | 0.772 | 0.617 | 0.611 | 0.770 | 0.0 | 20.5 | -0.0 | -0.3 | -0.2 to 0.1 | -0.7 to 0.1 |
| measured-ref | 660.map-reduce | 0.988 | 0.984 | 1.252 | 0.967 | 0.966 | 1.165 | 9.5 | 9.5 | -2.1 | -6.8 | -2.8 to -1.5 | -10.1 to -3.6 |
| measured-ref | 650.vid | 23.055 | 22.101 | 27.388 | 23.288 | 22.331 | 27.457 | 0.0 | 1.5 | 1.0 | 0.3 | 0.7 to 1.4 | -1.6 to 2.2 |
| measured-ref | 680.excamera | 74.436 | 74.514 | 82.614 | 75.045 | 75.171 | 82.914 | 1.0 | 11.5 | 0.8 | 0.4 | 0.2 to 1.4 | -0.4 to 1.1 |
| 2 s | 690.ml | 0.617 | 0.611 | 0.772 | 0.617 | 0.612 | 0.771 | 0.0 | 20.5 | -0.0 | -0.2 | -0.1 to 0.1 | -0.5 to 0.1 |
| 2 s | 660.map-reduce | 0.988 | 0.984 | 1.253 | 0.967 | 0.966 | 1.165 | 9.5 | 9.5 | -2.1 | -6.9 | -2.8 to -1.5 | -10.3 to -3.5 |
| 2 s | 650.vid | 23.055 | 22.101 | 27.388 | 23.292 | 22.333 | 27.551 | 0.0 | 1.5 | 1.0 | 0.6 | 0.7 to 1.4 | -0.7 to 1.9 |
| 2 s | 680.excamera | 74.436 | 74.514 | 82.614 | 75.079 | 75.096 | 82.917 | 1.0 | 11.5 | 0.9 | 0.4 | 0.2 to 1.5 | -0.4 to 1.1 |
| 5 s | 690.ml | 0.617 | 0.611 | 0.772 | 0.617 | 0.612 | 0.772 | 0.0 | 20.5 | 0.0 | -0.0 | -0.1 to 0.1 | -0.2 to 0.1 |
| 5 s | 660.map-reduce | 0.989 | 0.984 | 1.255 | 0.968 | 0.966 | 1.167 | 9.5 | 9.5 | -2.1 | -6.9 | -2.9 to -1.2 | -10.6 to -3.2 |
| 5 s | 650.vid | 23.055 | 22.101 | 27.388 | 23.286 | 22.315 | 27.675 | 0.0 | 1.5 | 1.0 | 1.1 | 0.7 to 1.3 | -1.2 to 3.4 |
| 5 s | 680.excamera | 74.436 | 74.514 | 82.614 | 75.084 | 75.203 | 83.105 | 1.0 | 11.5 | 0.9 | 0.6 | 0.3 to 1.4 | -0.5 to 1.7 |
| 10 s | 690.ml | 0.617 | 0.611 | 0.772 | 0.617 | 0.612 | 0.774 | 0.0 | 20.5 | 0.1 | 0.2 | 0.0 to 0.1 | 0.1 to 0.3 |
| 10 s | 660.map-reduce | 0.991 | 0.984 | 1.264 | 0.970 | 0.966 | 1.172 | 9.5 | 9.5 | -2.0 | -7.1 | -3.2 to -0.9 | -11.6 to -2.6 |
| 10 s | 650.vid | 23.054 | 22.102 | 27.388 | 23.287 | 22.316 | 27.655 | 0.0 | 1.5 | 1.0 | 1.0 | 0.7 to 1.4 | -1.2 to 3.3 |
| 10 s | 680.excamera | 74.416 | 74.479 | 82.563 | 75.045 | 75.113 | 82.724 | 1.0 | 11.5 | 0.8 | 0.2 | 0.3 to 1.4 | 0.1 to 0.3 |

measured-ref uses measured per-function cold-start durations at the capped 10-node reference. The other rows set every function's cold-start duration to 2, 5 or 10 seconds.

## State-transfer outcomes

MB per arrived request, averaged equally over seeds. Relocated MB is separately reported as a subset.

### Load conditions

| Condition | App | F7 state | F7 same-host | F7 cross-host | F7 relocated | G/S state | G/S same-host | G/S cross-host | G/S relocated | Δ cross-host % | Δ state % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cap05 | 690.ml | 0.835 | 0.567 | 0.268 | 0.000 | 2.436 | 2.234 | 0.202 | 0.000 | -9.5 | 199.6 |
| cap05 | 660.map-reduce | 0.023 | 0.019 | 0.004 | 0.000 | 0.032 | 0.022 | 0.010 | 0.000 | 226.3 | 37.9 |
| cap05 | 650.vid | 13.630 | 9.233 | 4.398 | 0.138 | 24.722 | 5.956 | 18.766 | 0.857 | 371.2 | 83.9 |
| cap05 | 680.excamera | 11.215 | 5.382 | 5.833 | 1.268 | 14.058 | 3.951 | 10.107 | 2.775 | 74.8 | 27.4 |
| uncap05 | 690.ml | 1.308 | 0.823 | 0.486 | 0.002 | 3.005 | 2.507 | 0.498 | 0.004 | 12.1 | 135.4 |
| uncap05 | 660.map-reduce | 0.031 | 0.020 | 0.011 | 0.000 | 0.038 | 0.020 | 0.018 | 0.000 | 72.9 | 22.0 |
| uncap05 | 650.vid | 13.630 | 9.233 | 4.398 | 0.138 | 24.722 | 5.956 | 18.766 | 0.857 | 371.2 | 83.9 |
| uncap05 | 680.excamera | 11.215 | 5.382 | 5.833 | 1.268 | 14.058 | 3.951 | 10.107 | 2.775 | 74.8 | 27.4 |
| rho07 | 690.ml | 2.193 | 1.066 | 1.126 | 0.005 | 3.549 | 1.731 | 1.818 | 0.007 | 58.7 | 62.1 |
| rho07 | 660.map-reduce | 0.039 | 0.016 | 0.023 | 0.000 | 0.043 | 0.016 | 0.027 | 0.000 | 18.9 | 10.8 |
| rho07 | 650.vid | 18.328 | 8.393 | 9.935 | 0.456 | 25.395 | 4.585 | 20.810 | 0.504 | 111.0 | 38.6 |
| rho07 | 680.excamera | 14.760 | 5.112 | 9.648 | 1.701 | 16.524 | 5.060 | 11.464 | 2.227 | 18.7 | 12.0 |
| rho09 | 690.ml | 2.704 | 1.229 | 1.475 | 0.005 | 3.706 | 1.944 | 1.762 | 0.010 | 19.0 | 36.8 |
| rho09 | 660.map-reduce | 0.044 | 0.013 | 0.031 | 0.000 | 0.045 | 0.012 | 0.034 | 0.000 | 9.7 | 3.4 |
| rho09 | 650.vid | 20.378 | 7.451 | 12.927 | 0.613 | 25.877 | 3.838 | 22.039 | 0.438 | 86.4 | 29.6 |
| rho09 | 680.excamera | 15.819 | 4.164 | 11.655 | 1.786 | 16.807 | 3.093 | 13.714 | 2.826 | 18.7 | 6.7 |

### Node counts

| Condition | App | F7 state | F7 same-host | F7 cross-host | F7 relocated | G/S state | G/S same-host | G/S cross-host | G/S relocated | Δ cross-host % | Δ state % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n10-ref | 690.ml | 1.308 | 0.823 | 0.486 | 0.002 | 3.005 | 2.507 | 0.498 | 0.004 | 12.1 | 135.4 |
| n10-ref | 660.map-reduce | 0.031 | 0.020 | 0.011 | 0.000 | 0.038 | 0.020 | 0.018 | 0.000 | 72.9 | 22.0 |
| n10-ref | 650.vid | 13.630 | 9.233 | 4.398 | 0.138 | 24.722 | 5.956 | 18.766 | 0.857 | 371.2 | 83.9 |
| n10-ref | 680.excamera | 11.215 | 5.382 | 5.833 | 1.268 | 14.058 | 3.951 | 10.107 | 2.775 | 74.8 | 27.4 |
| n20 | 690.ml | 1.710 | 1.447 | 0.263 | 0.003 | 2.405 | 2.008 | 0.397 | 0.006 | 47.6 | 43.5 |
| n20 | 660.map-reduce | 0.035 | 0.028 | 0.007 | 0.000 | 0.037 | 0.025 | 0.012 | 0.000 | 84.9 | 5.4 |
| n20 | 650.vid | 20.654 | 18.186 | 2.468 | 0.171 | 27.036 | 10.793 | 16.243 | 1.988 | 720.3 | 31.3 |
| n20 | 680.excamera | 12.262 | 8.832 | 3.431 | 0.969 | 15.117 | 6.298 | 8.819 | 2.258 | 159.3 | 23.0 |
| n40 | 690.ml | 1.811 | 1.771 | 0.039 | 0.002 | 2.712 | 2.635 | 0.077 | 0.003 | 98.3 | 53.6 |
| n40 | 660.map-reduce | 0.036 | 0.034 | 0.002 | 0.000 | 0.036 | 0.031 | 0.006 | 0.000 | 199.5 | 2.9 |
| n40 | 650.vid | 22.694 | 22.056 | 0.637 | 0.087 | 24.966 | 22.665 | 2.301 | 0.300 | 367.4 | 10.2 |
| n40 | 680.excamera | 12.194 | 10.929 | 1.265 | 1.023 | 14.823 | 9.920 | 4.903 | 1.704 | 290.8 | 21.6 |

### Cold-start durations

| Condition | App | F7 state | F7 same-host | F7 cross-host | F7 relocated | G/S state | G/S same-host | G/S cross-host | G/S relocated | Δ cross-host % | Δ state % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| measured-ref | 690.ml | 0.835 | 0.567 | 0.268 | 0.000 | 2.436 | 2.234 | 0.202 | 0.000 | -9.5 | 199.6 |
| measured-ref | 660.map-reduce | 0.023 | 0.019 | 0.004 | 0.000 | 0.032 | 0.022 | 0.010 | 0.000 | 226.3 | 37.9 |
| measured-ref | 650.vid | 13.630 | 9.233 | 4.398 | 0.138 | 24.722 | 5.956 | 18.766 | 0.857 | 371.2 | 83.9 |
| measured-ref | 680.excamera | 11.215 | 5.382 | 5.833 | 1.268 | 14.058 | 3.951 | 10.107 | 2.775 | 74.8 | 27.4 |
| 2 s | 690.ml | 0.835 | 0.567 | 0.268 | 0.000 | 2.438 | 2.233 | 0.205 | 0.000 | -8.9 | 199.8 |
| 2 s | 660.map-reduce | 0.023 | 0.019 | 0.004 | 0.000 | 0.032 | 0.022 | 0.010 | 0.000 | 226.4 | 37.9 |
| 2 s | 650.vid | 13.630 | 9.236 | 4.394 | 0.142 | 24.863 | 5.939 | 18.924 | 0.853 | 374.2 | 84.8 |
| 2 s | 680.excamera | 11.215 | 5.382 | 5.833 | 1.268 | 14.075 | 3.925 | 10.150 | 2.786 | 75.6 | 27.5 |
| 5 s | 690.ml | 0.835 | 0.567 | 0.268 | 0.000 | 2.440 | 2.230 | 0.210 | 0.001 | -7.8 | 200.1 |
| 5 s | 660.map-reduce | 0.023 | 0.019 | 0.004 | 0.000 | 0.032 | 0.022 | 0.010 | 0.000 | 226.7 | 37.8 |
| 5 s | 650.vid | 13.623 | 9.247 | 4.377 | 0.146 | 24.924 | 6.000 | 18.924 | 0.887 | 377.7 | 85.4 |
| 5 s | 680.excamera | 11.217 | 5.390 | 5.828 | 1.268 | 14.025 | 3.970 | 10.055 | 2.749 | 74.0 | 27.1 |
| 10 s | 690.ml | 0.835 | 0.567 | 0.268 | 0.000 | 2.444 | 2.226 | 0.218 | 0.001 | -6.0 | 200.5 |
| 10 s | 660.map-reduce | 0.023 | 0.019 | 0.004 | 0.000 | 0.032 | 0.022 | 0.010 | 0.000 | 226.9 | 37.8 |
| 10 s | 650.vid | 13.613 | 9.257 | 4.356 | 0.139 | 24.808 | 5.905 | 18.903 | 0.796 | 381.3 | 84.7 |
| 10 s | 680.excamera | 11.210 | 5.426 | 5.784 | 1.225 | 14.009 | 3.929 | 10.080 | 2.698 | 75.5 | 27.3 |

The complete per-condition CSVs include P50, per-seed paired deltas, transfer totals and per-request volumes, requests, and cold-start counts: load.csv, nodes.csv, cold-start.csv. The diagnostics are in diagnostics.json. Raw simulation outputs remain in the local results directory; analysis source is output/data-analysis/hsp_sensitivity_summary.py.
