# Absolute sensitivity comparison: graph/set and prior methods

Graph/set rows use HOST-1 and seeds 447–448. Earlier F5/F6, Heu, B*, RL and CLU rows use HOP-1 and seeds 1–3. These are the same factor settings where available, but are not paired or directly causal comparisons; network model and seeds differ. Each value below is the arithmetic mean of available seed-specific run metrics. The run-level CSV retains every seed and all available transfer/cold-start fields.

## Load sensitivity

| Setting | App | Method | Network | Seeds | Mean s | P50 s | P99 s |
|---|---|---|---|---|---:|---:|---:|
| cap05 | 650.vid | F7 | HOST-1 | 447,448 | 23.055 | 22.101 | 27.388 |
| cap05 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.288 | 22.331 | 27.457 |
| cap05 | 660.map-reduce | F7 | HOST-1 | 447,448 | 0.988 | 0.984 | 1.252 |
| cap05 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 0.967 | 0.966 | 1.165 |
| cap05 | 680.excamera | F7 | HOST-1 | 447,448 | 74.436 | 74.514 | 82.614 |
| cap05 | 680.excamera | Graph/set | HOST-1 | 447,448 | 75.045 | 75.171 | 82.914 |
| cap05 | 690.ml | F7 | HOST-1 | 447,448 | 0.617 | 0.611 | 0.772 |
| cap05 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.617 | 0.611 | 0.770 |
| rho0.5-uncapped | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 25.275 | 23.841 | 41.137 |
| rho0.5-uncapped | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 3.784 | 1.104 | 23.602 |
| rho0.5-uncapped | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 5.477 | 4.080 | 19.130 |
| rho0.5-uncapped | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 8.707 | 3.158 | 37.214 |
| rho0.5-uncapped | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 3.682 | 2.270 | 23.361 |
| rho0.5-uncapped | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 2.701 | 2.296 | 10.333 |
| rho0.5-uncapped | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 117.648 | 119.659 | 170.660 |
| rho0.5-uncapped | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 1.022 | 0.674 | 4.812 |
| rho0.5-uncapped | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 5.418 | 3.833 | 20.349 |
| rho0.5-uncapped | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 1.255 | 0.715 | 5.289 |
| rho0.5-uncapped | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 2.884 | 1.525 | 21.930 |
| rho0.5-uncapped | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 39.460 | 2.571 | 158.688 |
| rho0.7 | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 40.572 | 30.831 | 79.213 |
| rho0.7 | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 94.446 | 86.720 | 259.801 |
| rho0.7 | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 38.489 | 28.489 | 130.636 |
| rho0.7 | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 36.602 | 25.424 | 186.592 |
| rho0.7 | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 39.693 | 31.926 | 93.742 |
| rho0.7 | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 18.639 | 4.857 | 57.088 |
| rho0.7 | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 26.173 | 20.501 | 99.822 |
| rho0.7 | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 66.032 | 64.429 | 186.104 |
| rho0.7 | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 19.253 | 7.456 | 128.233 |
| rho0.7 | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 46.229 | 3.301 | 475.215 |
| rho0.7 | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 143.278 | 127.991 | 247.766 |
| rho0.7 | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 202.662 | 190.600 | 392.149 |
| rho0.7 | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 193.431 | 197.927 | 338.421 |
| rho0.7 | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 177.002 | 145.706 | 482.417 |
| rho0.7 | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 159.649 | 158.611 | 242.174 |
| rho0.7 | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 12.897 | 4.556 | 38.481 |
| rho0.7 | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 29.984 | 21.750 | 119.262 |
| rho0.7 | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 14.913 | 7.411 | 48.140 |
| rho0.7 | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 20.087 | 7.830 | 135.767 |
| rho0.7 | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 124.566 | 4.383 | 487.282 |
| rho0.9 | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 82.188 | 85.892 | 128.991 |
| rho0.9 | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 255.031 | 226.235 | 650.010 |
| rho0.9 | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 82.741 | 64.787 | 262.463 |
| rho0.9 | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 80.075 | 51.241 | 327.017 |
| rho0.9 | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 71.714 | 72.841 | 145.248 |
| rho0.9 | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 64.553 | 69.524 | 115.926 |
| rho0.9 | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 76.007 | 75.526 | 192.525 |
| rho0.9 | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 243.422 | 229.731 | 473.234 |
| rho0.9 | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 73.385 | 47.807 | 385.184 |
| rho0.9 | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 359.619 | 7.070 | 1500.327 |
| rho0.9 | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 231.421 | 231.126 | 355.151 |
| rho0.9 | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 339.704 | 333.401 | 638.600 |
| rho0.9 | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 301.731 | 293.182 | 495.747 |
| rho0.9 | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 306.938 | 215.900 | 982.354 |
| rho0.9 | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 251.093 | 245.027 | 398.194 |
| rho0.9 | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 54.986 | 60.042 | 98.636 |
| rho0.9 | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 132.874 | 112.691 | 392.740 |
| rho0.9 | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 69.661 | 71.565 | 223.470 |
| rho0.9 | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 78.588 | 51.750 | 435.581 |
| rho0.9 | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 207.424 | 160.683 | 647.261 |
| rho07 | 650.vid | F7 | HOST-1 | 447,448 | 36.195 | 31.443 | 66.369 |
| rho07 | 650.vid | Graph/set | HOST-1 | 447,448 | 31.323 | 27.354 | 53.108 |
| rho07 | 660.map-reduce | F7 | HOST-1 | 447,448 | 8.137 | 4.641 | 24.184 |
| rho07 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 7.879 | 4.038 | 23.879 |
| rho07 | 680.excamera | F7 | HOST-1 | 447,448 | 96.276 | 93.520 | 141.534 |
| rho07 | 680.excamera | Graph/set | HOST-1 | 447,448 | 93.936 | 87.055 | 135.248 |
| rho07 | 690.ml | F7 | HOST-1 | 447,448 | 6.665 | 3.024 | 20.881 |
| rho07 | 690.ml | Graph/set | HOST-1 | 447,448 | 5.659 | 1.135 | 19.116 |
| rho09 | 650.vid | F7 | HOST-1 | 447,448 | 89.912 | 87.821 | 165.070 |
| rho09 | 650.vid | Graph/set | HOST-1 | 447,448 | 77.068 | 75.672 | 141.471 |
| rho09 | 660.map-reduce | F7 | HOST-1 | 447,448 | 53.528 | 53.578 | 113.970 |
| rho09 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 52.687 | 52.407 | 112.810 |
| rho09 | 680.excamera | F7 | HOST-1 | 447,448 | 166.662 | 176.499 | 248.763 |
| rho09 | 680.excamera | Graph/set | HOST-1 | 447,448 | 160.740 | 169.833 | 233.071 |
| rho09 | 690.ml | F7 | HOST-1 | 447,448 | 53.020 | 52.853 | 113.339 |
| rho09 | 690.ml | Graph/set | HOST-1 | 447,448 | 50.114 | 49.818 | 108.676 |
| uncap05 | 650.vid | F7 | HOST-1 | 447,448 | 23.055 | 22.101 | 27.388 |
| uncap05 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.288 | 22.331 | 27.457 |
| uncap05 | 660.map-reduce | F7 | HOST-1 | 447,448 | 1.196 | 1.053 | 2.311 |
| uncap05 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 0.990 | 0.980 | 1.427 |
| uncap05 | 680.excamera | F7 | HOST-1 | 447,448 | 74.436 | 74.514 | 82.614 |
| uncap05 | 680.excamera | Graph/set | HOST-1 | 447,448 | 75.045 | 75.171 | 82.914 |
| uncap05 | 690.ml | F7 | HOST-1 | 447,448 | 0.621 | 0.615 | 0.795 |
| uncap05 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.624 | 0.616 | 0.808 |

## Nodes sensitivity

| Setting | App | Method | Network | Seeds | Mean s | P50 s | P99 s |
|---|---|---|---|---|---:|---:|---:|
| n20 | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 25.249 | 23.859 | 40.536 |
| n20 | 650.vid | F6 | HOP-1 (legacy) | 1,2,3 | 23.980 | 23.238 | 30.682 |
| n20 | 650.vid | F7 | HOST-1 | 447,448 | 23.052 | 22.089 | 27.207 |
| n20 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.461 | 22.459 | 28.793 |
| n20 | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 40.027 | 35.163 | 91.252 |
| n20 | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 26.603 | 25.211 | 45.561 |
| n20 | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 23.603 | 22.250 | 34.714 |
| n20 | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 33.133 | 25.928 | 88.651 |
| n20 | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 3.458 | 1.174 | 22.314 |
| n20 | 660.map-reduce | F6 | HOP-1 (legacy) | 1,2,3 | 1.390 | 1.114 | 3.604 |
| n20 | 660.map-reduce | F7 | HOST-1 | 447,448 | 1.122 | 1.028 | 2.135 |
| n20 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 1.277 | 1.029 | 3.142 |
| n20 | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 7.179 | 5.555 | 27.004 |
| n20 | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 8.073 | 1.656 | 38.719 |
| n20 | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 3.642 | 2.256 | 21.364 |
| n20 | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 2.662 | 2.311 | 11.259 |
| n20 | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 96.261 | 90.465 | 159.498 |
| n20 | 680.excamera | F6 | HOP-1 (legacy) | 1,2,3 | 86.695 | 86.554 | 110.129 |
| n20 | 680.excamera | F7 | HOST-1 | 447,448 | 74.509 | 74.375 | 86.886 |
| n20 | 680.excamera | Graph/set | HOST-1 | 447,448 | 74.939 | 74.817 | 85.908 |
| n20 | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 127.365 | 117.579 | 244.908 |
| n20 | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 111.798 | 113.037 | 175.740 |
| n20 | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 104.586 | 100.152 | 201.603 |
| n20 | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 106.406 | 105.766 | 157.055 |
| n20 | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 1.098 | 0.697 | 4.632 |
| n20 | 690.ml | F6 | HOP-1 (legacy) | 1,2,3 | 0.958 | 0.685 | 3.099 |
| n20 | 690.ml | F7 | HOST-1 | 447,448 | 0.622 | 0.614 | 0.804 |
| n20 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.627 | 0.618 | 0.839 |
| n20 | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 5.186 | 3.465 | 20.986 |
| n20 | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 1.268 | 0.725 | 5.557 |
| n20 | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 2.732 | 1.492 | 18.271 |
| n20 | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 43.802 | 2.673 | 537.369 |
| n40 | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 25.061 | 23.621 | 41.688 |
| n40 | 650.vid | F6 | HOP-1 (legacy) | 1,2,3 | 23.871 | 23.178 | 29.778 |
| n40 | 650.vid | F7 | HOST-1 | 447,448 | 22.999 | 22.037 | 26.777 |
| n40 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.024 | 22.051 | 26.750 |
| n40 | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 47.871 | 41.253 | 119.371 |
| n40 | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 31.798 | 26.906 | 91.214 |
| n40 | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 23.601 | 22.286 | 35.886 |
| n40 | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 44.008 | 31.833 | 108.459 |
| n40 | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 3.443 | 1.229 | 21.714 |
| n40 | 660.map-reduce | F6 | HOP-1 (legacy) | 1,2,3 | 1.461 | 1.154 | 3.899 |
| n40 | 660.map-reduce | F7 | HOST-1 | 447,448 | 1.105 | 1.018 | 2.337 |
| n40 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 1.233 | 1.007 | 3.691 |
| n40 | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 12.171 | 8.702 | 49.739 |
| n40 | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 7.584 | 1.383 | 38.563 |
| n40 | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 3.852 | 2.308 | 25.013 |
| n40 | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 2.678 | 2.364 | 5.027 |
| n40 | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 92.336 | 87.452 | 146.116 |
| n40 | 680.excamera | F6 | HOP-1 (legacy) | 1,2,3 | 85.227 | 85.366 | 105.944 |
| n40 | 680.excamera | F7 | HOST-1 | 447,448 | 73.726 | 73.726 | 80.479 |
| n40 | 680.excamera | Graph/set | HOST-1 | 447,448 | 74.032 | 74.034 | 81.260 |
| n40 | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 156.212 | 144.729 | 288.944 |
| n40 | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 112.821 | 113.327 | 174.801 |
| n40 | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 106.782 | 89.692 | 429.303 |
| n40 | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 95.996 | 93.572 | 148.717 |
| n40 | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 1.191 | 0.702 | 5.820 |
| n40 | 690.ml | F6 | HOP-1 (legacy) | 1,2,3 | 0.945 | 0.691 | 2.939 |
| n40 | 690.ml | F7 | HOST-1 | 447,448 | 0.618 | 0.612 | 0.777 |
| n40 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.620 | 0.613 | 0.793 |
| n40 | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 7.659 | 4.588 | 36.281 |
| n40 | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 1.056 | 0.695 | 4.480 |
| n40 | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 2.821 | 1.519 | 20.453 |
| n40 | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 44.270 | 3.024 | 633.472 |

## Cold sensitivity

| Setting | App | Method | Network | Seeds | Mean s | P50 s | P99 s |
|---|---|---|---|---|---:|---:|---:|
| 10 s | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 26.639 | 24.277 | 48.642 |
| 10 s | 650.vid | F6 | HOP-1 (legacy) | 1,2,3 | 23.995 | 23.414 | 29.862 |
| 10 s | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 79.160 | 69.409 | 224.612 |
| 10 s | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 44.670 | 27.771 | 201.372 |
| 10 s | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 50.361 | 42.554 | 146.451 |
| 10 s | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 37.859 | 29.257 | 95.219 |
| 10 s | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 1.012 | 0.992 | 1.534 |
| 10 s | 660.map-reduce | F6 | HOP-1 (legacy) | 1,2,3 | 1.010 | 0.991 | 1.501 |
| 10 s | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 5.973 | 5.206 | 18.992 |
| 10 s | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 904.585 | 896.045 | 1634.118 |
| 10 s | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 71.851 | 63.283 | 180.052 |
| 10 s | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 248.780 | 270.681 | 492.755 |
| 10 s | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 96.252 | 90.937 | 160.712 |
| 10 s | 680.excamera | F6 | HOP-1 (legacy) | 1,2,3 | 85.945 | 87.949 | 102.560 |
| 10 s | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 153.775 | 139.286 | 303.150 |
| 10 s | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 160.469 | 153.179 | 292.912 |
| 10 s | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 206.546 | 165.161 | 431.532 |
| 10 s | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 146.033 | 145.863 | 215.481 |
| 10 s | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.722 |
| 10 s | 690.ml | F6 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.721 |
| 10 s | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 3.305 | 1.215 | 20.454 |
| 10 s | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 1.365 | 0.677 | 14.440 |
| 10 s | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 41.364 | 34.721 | 147.170 |
| 10 s | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 58.539 | 16.379 | 314.189 |
| 2 s | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 25.867 | 24.107 | 44.884 |
| 2 s | 650.vid | F6 | HOP-1 (legacy) | 1,2,3 | 23.981 | 23.409 | 29.650 |
| 2 s | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 41.278 | 33.985 | 111.197 |
| 2 s | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 26.749 | 25.261 | 46.987 |
| 2 s | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 25.653 | 25.067 | 42.773 |
| 2 s | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 27.281 | 26.052 | 57.002 |
| 2 s | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 1.008 | 0.991 | 1.485 |
| 2 s | 660.map-reduce | F6 | HOP-1 (legacy) | 1,2,3 | 1.008 | 0.991 | 1.486 |
| 2 s | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 2.900 | 2.401 | 8.732 |
| 2 s | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 32.530 | 17.092 | 119.986 |
| 2 s | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 13.324 | 11.927 | 34.523 |
| 2 s | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 9.063 | 8.912 | 16.343 |
| 2 s | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 94.769 | 89.809 | 154.180 |
| 2 s | 680.excamera | F6 | HOP-1 (legacy) | 1,2,3 | 85.660 | 87.246 | 101.834 |
| 2 s | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 122.007 | 114.683 | 206.089 |
| 2 s | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 136.268 | 138.208 | 203.588 |
| 2 s | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 119.150 | 106.024 | 256.913 |
| 2 s | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 121.383 | 121.826 | 169.112 |
| 2 s | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.722 |
| 2 s | 690.ml | F6 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.721 |
| 2 s | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 1.723 | 0.904 | 8.642 |
| 2 s | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 0.685 | 0.671 | 0.961 |
| 2 s | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 6.724 | 5.789 | 21.006 |
| 2 s | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 3.210 | 3.141 | 6.647 |
| 5 s | 650.vid | F5 | HOP-1 (legacy) | 1,2,3 | 26.155 | 24.174 | 46.481 |
| 5 s | 650.vid | F6 | HOP-1 (legacy) | 1,2,3 | 23.979 | 23.408 | 29.663 |
| 5 s | 650.vid | bstar | HOP-1 (legacy) | 1,2,3 | 50.211 | 41.972 | 138.462 |
| 5 s | 650.vid | clu | HOP-1 (legacy) | 1,2,3 | 33.081 | 26.882 | 86.831 |
| 5 s | 650.vid | heu | HOP-1 (legacy) | 1,2,3 | 32.387 | 29.679 | 75.666 |
| 5 s | 650.vid | rl | HOP-1 (legacy) | 1,2,3 | 28.611 | 26.858 | 58.999 |
| 5 s | 660.map-reduce | F5 | HOP-1 (legacy) | 1,2,3 | 1.010 | 0.992 | 1.501 |
| 5 s | 660.map-reduce | F6 | HOP-1 (legacy) | 1,2,3 | 1.009 | 0.991 | 1.489 |
| 5 s | 660.map-reduce | bstar | HOP-1 (legacy) | 1,2,3 | 4.079 | 3.637 | 12.069 |
| 5 s | 660.map-reduce | clu | HOP-1 (legacy) | 1,2,3 | 334.663 | 330.459 | 577.906 |
| 5 s | 660.map-reduce | heu | HOP-1 (legacy) | 1,2,3 | 36.439 | 31.888 | 88.157 |
| 5 s | 660.map-reduce | rl | HOP-1 (legacy) | 1,2,3 | 147.211 | 38.417 | 677.352 |
| 5 s | 680.excamera | F5 | HOP-1 (legacy) | 1,2,3 | 95.661 | 91.165 | 154.568 |
| 5 s | 680.excamera | F6 | HOP-1 (legacy) | 1,2,3 | 85.746 | 87.079 | 103.733 |
| 5 s | 680.excamera | bstar | HOP-1 (legacy) | 1,2,3 | 128.520 | 116.742 | 238.798 |
| 5 s | 680.excamera | clu | HOP-1 (legacy) | 1,2,3 | 150.161 | 150.870 | 232.469 |
| 5 s | 680.excamera | heu | HOP-1 (legacy) | 1,2,3 | 141.948 | 134.839 | 271.901 |
| 5 s | 680.excamera | rl | HOP-1 (legacy) | 1,2,3 | 129.717 | 130.765 | 183.968 |
| 5 s | 690.ml | F5 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.722 |
| 5 s | 690.ml | F6 | HOP-1 (legacy) | 1,2,3 | 0.692 | 0.630 | 1.721 |
| 5 s | 690.ml | bstar | HOP-1 (legacy) | 1,2,3 | 2.046 | 0.981 | 11.511 |
| 5 s | 690.ml | clu | HOP-1 (legacy) | 1,2,3 | 0.819 | 0.684 | 4.860 |
| 5 s | 690.ml | heu | HOP-1 (legacy) | 1,2,3 | 19.582 | 16.623 | 62.583 |
| 5 s | 690.ml | rl | HOP-1 (legacy) | 1,2,3 | 10.287 | 7.746 | 74.402 |
| cs10 | 650.vid | F7 | HOST-1 | 447,448 | 23.054 | 22.102 | 27.388 |
| cs10 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.287 | 22.316 | 27.655 |
| cs10 | 660.map-reduce | F7 | HOST-1 | 447,448 | 0.991 | 0.984 | 1.264 |
| cs10 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 0.970 | 0.966 | 1.172 |
| cs10 | 680.excamera | F7 | HOST-1 | 447,448 | 74.416 | 74.479 | 82.563 |
| cs10 | 680.excamera | Graph/set | HOST-1 | 447,448 | 75.045 | 75.113 | 82.724 |
| cs10 | 690.ml | F7 | HOST-1 | 447,448 | 0.617 | 0.611 | 0.772 |
| cs10 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.617 | 0.612 | 0.774 |
| cs2 | 650.vid | F7 | HOST-1 | 447,448 | 23.055 | 22.101 | 27.388 |
| cs2 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.292 | 22.333 | 27.551 |
| cs2 | 660.map-reduce | F7 | HOST-1 | 447,448 | 0.988 | 0.984 | 1.253 |
| cs2 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 0.967 | 0.966 | 1.165 |
| cs2 | 680.excamera | F7 | HOST-1 | 447,448 | 74.436 | 74.514 | 82.614 |
| cs2 | 680.excamera | Graph/set | HOST-1 | 447,448 | 75.079 | 75.096 | 82.917 |
| cs2 | 690.ml | F7 | HOST-1 | 447,448 | 0.617 | 0.611 | 0.772 |
| cs2 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.617 | 0.612 | 0.771 |
| cs5 | 650.vid | F7 | HOST-1 | 447,448 | 23.055 | 22.101 | 27.388 |
| cs5 | 650.vid | Graph/set | HOST-1 | 447,448 | 23.286 | 22.315 | 27.675 |
| cs5 | 660.map-reduce | F7 | HOST-1 | 447,448 | 0.989 | 0.984 | 1.255 |
| cs5 | 660.map-reduce | Graph/set | HOST-1 | 447,448 | 0.968 | 0.966 | 1.167 |
| cs5 | 680.excamera | F7 | HOST-1 | 447,448 | 74.436 | 74.514 | 82.614 |
| cs5 | 680.excamera | Graph/set | HOST-1 | 447,448 | 75.084 | 75.203 | 83.105 |
| cs5 | 690.ml | F7 | HOST-1 | 447,448 | 0.617 | 0.611 | 0.772 |
| cs5 | 690.ml | Graph/set | HOST-1 | 447,448 | 0.617 | 0.612 | 0.772 |
