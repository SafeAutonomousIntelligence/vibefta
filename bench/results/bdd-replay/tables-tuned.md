## results (3975 records)

### config `defaults` (53 trees; 50 solved by every library: 33 small < 10 ms, 17 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buddy | 50 | 0 | 3 | 0 | 0 | 4.21 ms | 38.44 s | 44 ms | 38.40 s | 1.91 [1.47, 2.65] | 1.41 | 3.20 [1.55, 7.93] | 6 (5) | 58 MB | 0.303 |
| cudd | 53 | 0 | 0 | 0 | 0 | 0.699 ms | 14.79 s | 32 ms | 14.76 s | 1.04 [1.01, 1.07] | 1.00 | 1.11 [1.05, 1.18] | 41 (9) | 441 MB | 0.496 |
| own | 53 | 0 | 0 | 0 | 0 | 0.473 ms | 15.36 s | 48 ms | 15.31 s | 1.73 [1.61, 1.84] | 1.74 | 1.78 [1.55, 2.03] | 0 (0) | 628 MB | 0.446 |
| oxidd | 53 | 0 | 0 | 0 | 0 | 2.25 ms | 13.80 s | 77 ms | 13.73 s | 2.81 [2.30, 3.54] | 2.61 | 1.52 [1.31, 1.77] | 4 (4) | 634 MB | 0.540 |
| sylvan | 53 | 0 | 0 | 0 | 0 | 4.00 ms | 21.94 s | 755 ms | 21.19 s | 26.25 [14.88, 46.10] | 25.52 | 2.97 [2.33, 3.90] | 0 (0) | 912 MB | 0.973 |

### config `equal` (53 trees; 53 solved by every library: 32 small < 10 ms, 21 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buddy | 53 | 0 | 0 | 0 | 0 | 717 ms | 29.40 s | 905 ms | 28.50 s | 11.64 [7.74, 17.07] | 9.86 | 5.00 [3.16, 7.95] | 0 (0) | 1994 MB | 2.118 |
| cudd | 53 | 0 | 0 | 0 | 0 | 1.84 ms | 16.93 s | 24 ms | 16.91 s | 1.02 [1.00, 1.05] | 1.00 | 1.05 [1.01, 1.11] | 48 (16) | 1151 MB | 0.551 |
| own | 53 | 0 | 0 | 0 | 0 | 0.529 ms | 21.07 s | 37 ms | 21.04 s | 1.65 [1.57, 1.74] | 1.72 | 1.66 [1.52, 1.81] | 0 (0) | 628 MB | 0.409 |
| oxidd | 53 | 0 | 0 | 0 | 0 | 2.65 ms | 16.82 s | 62 ms | 16.76 s | 2.51 [2.06, 3.13] | 2.22 | 1.32 [1.20, 1.46] | 6 (6) | 632 MB | 0.690 |
| sylvan | 53 | 0 | 0 | 0 | 0 | 4.06 ms | 24.75 s | 62 ms | 24.69 s | 3.11 [2.52, 4.01] | 2.55 | 1.93 [1.79, 2.09] | 0 (0) | 592 MB | 0.560 |

### config `tuned` (53 trees; 53 solved by every library: 32 small < 10 ms, 21 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buddy:nodes=8388608;ratio=4 | 53 | 0 | 0 | 0 | 0 | 53 ms | 12.59 s | 43 ms | 12.55 s | 1.49 [1.39, 1.60] | 1.46 | 1.17 [1.11, 1.25] | 7 (7) | 655 MB | 0.231 |
| cudd:unique=4096;cache=1048576 | 53 | 0 | 0 | 0 | 0 | 2.50 ms | 16.49 s | 30 ms | 16.45 s | 1.14 [1.09, 1.19] | 1.04 | 1.08 [1.02, 1.16] | 26 (14) | 594 MB | 0.215 |
| own:and_div=1;ite_div=8 | 53 | 0 | 0 | 0 | 0 | 0.443 ms | 19.41 s | 35 ms | 19.37 s | 1.31 [1.21, 1.43] | 1.18 | 1.79 [1.59, 2.01] | 20 (0) | 757 MB | 0.313 |
| oxidd:cache_ratio=64 | 53 | 0 | 0 | 0 | 0 | 1.87 ms | 15.51 s | 52 ms | 15.46 s | 1.86 [1.61, 2.22] | 1.61 | 1.37 [1.25, 1.51] | 0 (0) | 639 MB | 0.203 |
| sylvan:ratio=1;initial=4 | 53 | 0 | 0 | 0 | 0 | 3.91 ms | 22.00 s | 206 ms | 21.79 s | 8.20 [5.73, 11.87] | 4.42 | 2.12 [1.93, 2.32] | 0 (0) | 602 MB | 0.210 |

### per tree: build time (median of rounds) or status

| tree | buddy defaults | cudd defaults | own defaults | oxidd defaults | sylvan defaults | buddy equal | cudd equal | own equal | oxidd equal | sylvan equal | buddy tuned nodes=8388608;ratio=4 | cudd tuned unique=4096;cache=1048576 | own tuned and_div=1;ite_div=8 | oxidd tuned cache_ratio=64 | sylvan tuned ratio=1;initial=4 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| aralia-nc/das9701 | 10.26 s | 9.86 s | 7.29 s | 6.25 s | 9.02 s | 6.49 s | 8.90 s | 7.87 s | 5.74 s | 8.50 s | 5.50 s | 9.38 s | 7.02 s | 5.72 s | 7.77 s |
| aralia/das9205 | 0.007 ms | 0.005 ms | 0.009 ms | 0.096 ms | 12 ms | 0.236 ms | 0.005 ms | 0.009 ms | 0.095 ms | 0.148 ms | 0.015 ms | 0.010 ms | 0.008 ms | 0.081 ms | 0.856 ms |
| aralia/das9208 | 1.13 ms | 0.690 ms | 0.881 ms | 1.85 ms | 41 ms | 48 ms | 0.929 ms | 1.16 ms | 1.90 ms | 1.44 ms | 1.80 ms | 1.29 ms | 0.992 ms | 1.62 ms | 12 ms |
| aralia/edf9202 | 2.13 ms | 1.71 ms | 2.05 ms | 3.94 ms | 57 ms | 113 ms | 1.79 ms | 2.41 ms | 3.26 ms | 2.85 ms | 3.58 ms | 2.75 ms | 2.07 ms | 3.48 ms | 14 ms |
| aralia/edf9204 | 5.64 s | 994 ms | 956 ms | 875 ms | 1.06 s | 2.05 s | 1.04 s | 1.05 s | 825 ms | 1.39 s | 683 ms | 760 ms | 880 ms | 712 ms | 1.00 s |
| aralia/edf9206 | 5.24 ms | 3.86 ms | 6.52 ms | 9.87 ms | 69 ms | 269 ms | 4.45 ms | 6.64 ms | 9.30 ms | 8.33 ms | 7.31 ms | 5.25 ms | 6.34 ms | 7.63 ms | 21 ms |
| aralia/edfpa15b | 12 ms | 8.23 ms | 13 ms | 15 ms | 80 ms | 449 ms | 11 ms | 13 ms | 14 ms | 18 ms | 16 ms | 11 ms | 13 ms | 13 ms | 29 ms |
| aralia/edfpa15o | 41 ms | 19 ms | 28 ms | 23 ms | 87 ms | 248 ms | 16 ms | 23 ms | 21 ms | 28 ms | 20 ms | 15 ms | 21 ms | 19 ms | 39 ms |
| aralia/isp9601 | 0.150 ms | 0.092 ms | 0.141 ms | 0.290 ms | 27 ms | 8.31 ms | 0.102 ms | 0.143 ms | 0.341 ms | 0.372 ms | 0.334 ms | 0.201 ms | 0.121 ms | 0.253 ms | 4.99 ms |
| aralia/isp9603 | 0.417 ms | 0.252 ms | 0.375 ms | 0.681 ms | 30 ms | 16 ms | 0.237 ms | 0.462 ms | 0.726 ms | 0.763 ms | 0.674 ms | 0.466 ms | 0.380 ms | 0.527 ms | 7.53 ms |
| aralia/jbd9601 | 59 ms | 54 ms | 69 ms | 66 ms | 132 ms | 269 ms | 55 ms | 76 ms | 67 ms | 114 ms | 60 ms | 52 ms | 58 ms | 53 ms | 82 ms |
| coyan_gen/coyan_random_1 | 0.039 ms | 0.024 ms | 0.046 ms | 0.118 ms | 8.33 ms | 4.00 ms | 0.025 ms | 0.044 ms | 0.146 ms | 0.324 ms | 0.075 ms | 0.049 ms | 0.039 ms | 0.115 ms | 1.80 ms |
| coyan_gen/coyan_random_21 | 34 ms | 32 ms | 67 ms | 69 ms | 193 ms | 889 ms | 38 ms | 55 ms | 67 ms | 58 ms | 41 ms | 34 ms | 44 ms | 49 ms | 79 ms |
| coyan_gen/coyan_random_25 | 140 ms | 141 ms | 269 ms | 264 ms | 450 ms | 1.67 s | 207 ms | 364 ms | 288 ms | 321 ms | 168 ms | 117 ms | 297 ms | 235 ms | 307 ms |
| coyan_gen/coyan_random_27 | 169 ms | 164 ms | 339 ms | 284 ms | 433 ms | 1.12 s | 137 ms | 359 ms | 320 ms | 310 ms | 181 ms | 132 ms | 295 ms | 234 ms | 306 ms |
| coyan_gen/coyan_random_28 | 159 ms | 138 ms | 374 ms | 294 ms | 453 ms | 1.54 s | 194 ms | 441 ms | 345 ms | 368 ms | 198 ms | 151 ms | 412 ms | 259 ms | 323 ms |
| coyan_gen/coyan_random_30 | 255 ms | 316 ms | 651 ms | 517 ms | 770 ms | 563 ms | 281 ms | 554 ms | 476 ms | 513 ms | 342 ms | 243 ms | 570 ms | 432 ms | 587 ms |
| coyan_gen/coyan_random_31 | 670 ms | 838 ms | 1.69 s | 1.53 s | 2.53 s | 1.96 s | 901 ms | 1.55 s | 1.45 s | 1.82 s | 1.02 s | 847 ms | 1.51 s | 1.34 s | 1.92 s |
| coyan_gen/coyan_random_33 | 815 ms | 946 ms | 1.43 s | 1.36 s | 2.67 s | 1.73 s | 1.01 s | 1.70 s | 1.42 s | 1.88 s | 909 ms | 745 ms | 1.35 s | 1.28 s | 1.73 s |
| coyan_gen/coyan_random_34 | 664 ms | 823 ms | 1.48 s | 1.74 s | 2.45 s | 2.37 s | 1.02 s | 1.56 s | 1.57 s | 2.04 s | 987 ms | 766 ms | 1.44 s | 1.32 s | 1.83 s |
| coyan_gen/coyan_random_6 | 0.173 ms | 0.126 ms | 0.318 ms | 0.386 ms | 22 ms | 3.99 ms | 0.147 ms | 0.327 ms | 0.450 ms | 0.408 ms | 0.402 ms | 0.207 ms | 0.245 ms | 0.346 ms | 5.10 ms |
| coyan_gen/coyan_random_7 | 0.189 ms | 0.134 ms | 0.311 ms | 0.402 ms | 19 ms | 8.27 ms | 0.162 ms | 0.279 ms | 0.848 ms | 0.449 ms | 0.441 ms | 0.266 ms | 0.276 ms | 0.378 ms | 5.46 ms |
| ffort/sms_a4 | 0.004 ms | 0.002 ms | 0.004 ms | 0.072 ms | 0.686 ms | 0.007 ms | 0.002 ms | 0.004 ms | 0.067 ms | 0.157 ms | 0.006 ms | 0.004 ms | 0.004 ms | 0.064 ms | 0.520 ms |
| ffort/sms_a7 | 0.003 ms | 0.002 ms | 0.004 ms | 0.076 ms | 0.633 ms | 0.006 ms | 0.002 ms | 0.005 ms | 0.070 ms | 0.172 ms | 0.006 ms | 0.004 ms | 0.004 ms | 0.063 ms | 0.517 ms |
| openpra-1to50k/ft-openpsa-40000Gates | 2.91 ms | 2.09 ms | 2.54 ms | 8.55 ms | 7.64 ms | 3.81 ms | 2.06 ms | 2.49 ms | 8.76 ms | 7.97 ms | 3.14 ms | 2.04 ms | 2.52 ms | 7.34 ms | 7.56 ms |
| openpra-1to50k/ft-openpsa-50000Gates | 3.64 ms | 2.69 ms | 3.07 ms | 10 ms | 9.49 ms | 4.58 ms | 2.56 ms | 3.09 ms | 10 ms | 9.14 ms | 3.59 ms | 2.59 ms | 3.21 ms | 9.64 ms | 9.93 ms |
| openpra-1to5k/ft-openpsa-4000Gates | 0.296 ms | 0.216 ms | 0.256 ms | 1.46 ms | 2.32 ms | 0.761 ms | 0.238 ms | 0.299 ms | 1.41 ms | 1.40 ms | 0.339 ms | 0.219 ms | 0.250 ms | 0.902 ms | 1.08 ms |
| openpra-1to5k/ft-openpsa-5000Gates | 0.415 ms | 0.270 ms | 0.338 ms | 2.09 ms | 4.21 ms | 0.503 ms | 0.298 ms | 0.330 ms | 1.85 ms | 1.76 ms | 0.384 ms | 0.264 ms | 0.314 ms | 1.00 ms | 1.17 ms |
| openpra-ccf/BE_750_1 | 6.14 s | 14 ms | 24 ms | 29 ms | 177 ms | 677 ms | 23 ms | 31 ms | 30 ms | 40 ms | 18 ms | 17 ms | 21 ms | 21 ms | 40 ms |
| openpra-ccf/BE_750_1_CCF | timeout | 2.06 s | 3.29 s | 2.64 s | 3.48 s | 1.98 s | 1.63 s | 2.99 s | 2.84 s | 4.15 s | 1.39 s | 1.93 s | 3.14 s | 2.60 s | 3.48 s |
| random_scram/random_144 | 0.232 ms | 0.171 ms | 0.277 ms | 0.413 ms | 15 ms | 1.30 ms | 0.169 ms | 0.281 ms | 0.394 ms | 0.342 ms | 0.454 ms | 0.334 ms | 0.266 ms | 0.382 ms | 6.50 ms |
| random_scram/random_145 | 0.103 ms | 0.069 ms | 0.120 ms | 0.212 ms | 8.26 ms | 0.351 ms | 0.073 ms | 0.150 ms | 0.214 ms | 0.264 ms | 0.237 ms | 0.155 ms | 0.115 ms | 0.192 ms | 3.74 ms |
| random_scram/random_148 | 0.083 ms | 0.062 ms | 0.118 ms | 0.192 ms | 6.66 ms | 0.519 ms | 0.073 ms | 0.137 ms | 0.215 ms | 0.234 ms | 0.184 ms | 0.139 ms | 0.153 ms | 0.193 ms | 4.07 ms |
| random_scram/random_175 | 0.037 ms | 0.023 ms | 0.055 ms | 0.132 ms | 3.88 ms | 0.101 ms | 0.027 ms | 0.050 ms | 0.118 ms | 0.201 ms | 0.089 ms | 0.061 ms | 0.046 ms | 0.129 ms | 2.08 ms |
| random_scram/random_179 | 0.089 ms | 0.071 ms | 0.131 ms | 0.230 ms | 7.37 ms | 0.623 ms | 0.063 ms | 0.108 ms | 0.214 ms | 0.277 ms | 0.183 ms | 0.141 ms | 0.096 ms | 0.182 ms | 4.08 ms |
| random_scram/random_181 | 0.212 ms | 0.150 ms | 0.260 ms | 0.398 ms | 15 ms | 3.90 ms | 0.144 ms | 0.272 ms | 0.422 ms | 0.395 ms | 0.424 ms | 0.276 ms | 0.214 ms | 0.328 ms | 5.69 ms |
| random_scram/random_186 | 0.122 ms | 0.088 ms | 0.172 ms | 0.253 ms | 10 ms | 0.525 ms | 0.090 ms | 0.172 ms | 0.266 ms | 0.257 ms | 0.258 ms | 0.181 ms | 0.136 ms | 0.235 ms | 4.35 ms |
| random_scram/random_197 | 0.163 ms | 0.104 ms | 0.223 ms | 0.289 ms | 21 ms | 4.56 ms | 0.118 ms | 0.206 ms | 0.309 ms | 0.326 ms | 0.317 ms | 0.203 ms | 0.160 ms | 0.260 ms | 4.93 ms |
| random_scram/random_202 | 0.183 ms | 0.117 ms | 0.198 ms | 0.361 ms | 13 ms | 4.76 ms | 0.131 ms | 0.191 ms | 0.336 ms | 0.351 ms | 0.432 ms | 0.275 ms | 0.185 ms | 0.292 ms | 5.37 ms |
| random_scram/random_224 | 0.233 ms | 0.194 ms | 0.286 ms | 0.463 ms | 20 ms | 14 ms | 0.214 ms | 0.388 ms | 0.475 ms | 0.526 ms | 0.507 ms | 0.355 ms | 0.323 ms | 0.457 ms | 6.47 ms |
| random_scram/random_248 | 0.149 ms | 0.106 ms | 0.184 ms | 0.275 ms | 11 ms | 8.48 ms | 0.096 ms | 0.193 ms | 0.400 ms | 0.338 ms | 0.245 ms | 0.188 ms | 0.169 ms | 0.252 ms | 4.37 ms |
| random_scram_prob/random_127 | 6.91 ms | 4.30 ms | 7.24 ms | 6.90 ms | 55 ms | 238 ms | 4.21 ms | 7.30 ms | 8.75 ms | 12 ms | 7.22 ms | 5.42 ms | 7.76 ms | 6.02 ms | 19 ms |
| random_scram_prob/random_137 | timeout | 457 ms | 816 ms | 391 ms | 547 ms | 1.16 s | 460 ms | 900 ms | 423 ms | 879 ms | 296 ms | 355 ms | 795 ms | 397 ms | 841 ms |
| random_scram_prob/random_139 | 2.53 s | 126 ms | 268 ms | 153 ms | 230 ms | 352 ms | 143 ms | 249 ms | 143 ms | 247 ms | 116 ms | 124 ms | 262 ms | 136 ms | 183 ms |
| random_scram_prob/random_144 | 513 ms | 112 ms | 171 ms | 123 ms | 185 ms | 323 ms | 98 ms | 193 ms | 112 ms | 236 ms | 98 ms | 92 ms | 168 ms | 110 ms | 153 ms |
| random_scram_prob/random_151 | 10.18 s | 136 ms | 146 ms | 115 ms | 245 ms | 1.12 s | 114 ms | 151 ms | 105 ms | 249 ms | 81 ms | 84 ms | 136 ms | 84 ms | 122 ms |
| scram_gen/random_scram_1 | 0.046 ms | 0.036 ms | 0.070 ms | 0.178 ms | 29 ms | 1.99 ms | 0.039 ms | 0.067 ms | 0.150 ms | 0.224 ms | 0.102 ms | 0.052 ms | 0.057 ms | 0.128 ms | 1.79 ms |
| scram_gen/random_scram_15 | 1.34 ms | 1.17 ms | 1.74 ms | 2.16 ms | 47 ms | 51 ms | 1.25 ms | 1.64 ms | 2.00 ms | 1.31 ms | 1.99 ms | 1.54 ms | 1.29 ms | 1.92 ms | 11 ms |
| scram_gen/random_scram_18 | 4.87 ms | 5.26 ms | 7.04 ms | 8.87 ms | 79 ms | 75 ms | 4.30 ms | 7.42 ms | 8.25 ms | 8.18 ms | 7.36 ms | 5.05 ms | 7.07 ms | 7.41 ms | 21 ms |
| scram_gen/random_scram_19 | 0.139 ms | 0.071 ms | 0.159 ms | 0.288 ms | 13 ms | 9.78 ms | 0.098 ms | 0.163 ms | 0.272 ms | 0.322 ms | 0.271 ms | 0.186 ms | 0.145 ms | 0.233 ms | 4.35 ms |
| scram_gen/random_scram_24 | timeout | 650 ms | 810 ms | 483 ms | 695 ms | 700 ms | 590 ms | 850 ms | 459 ms | 1.45 s | 390 ms | 570 ms | 885 ms | 429 ms | 898 ms |
| scram_gen/random_scram_25 | 125 ms | 44 ms | 68 ms | 35 ms | 102 ms | 839 ms | 40 ms | 64 ms | 43 ms | 69 ms | 30 ms | 25 ms | 45 ms | 30 ms | 53 ms |
| wang/ft963 | 0.117 ms | 0.062 ms | 0.110 ms | 0.242 ms | 9.64 ms | 9.39 ms | 0.072 ms | 0.114 ms | 0.307 ms | 0.449 ms | 0.217 ms | 0.158 ms | 0.100 ms | 0.231 ms | 4.39 ms |
