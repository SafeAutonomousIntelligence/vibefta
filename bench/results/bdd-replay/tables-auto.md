## results (4800 records)

### config `defaults` (80 trees; 66 solved by every library: 46 small < 10 ms, 20 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| adiar | 71 | 0 | 9 | 0 | 0 | 0.488 ms | 239.17 s | 38.38 s | 200.79 s | 515.39 [304.91, 889.67] | 759.28 | 41.59 [25.43, 70.48] | 0 (0) | 412 MB | 0.727 |
| buddy | 74 | 0 | 6 | 0 | 0 | 4.24 ms | 76.43 s | 64 ms | 76.37 s | 1.94 [1.53, 2.59] | 1.44 | 3.73 [1.78, 8.79] | 5 (4) | 103 MB | 0.305 |
| cudd | 80 | 0 | 0 | 0 | 0 | 0.703 ms | 4.41 s | 50 ms | 4.36 s | 1.03 [1.01, 1.04] | 1.00 | 1.09 [1.05, 1.14] | 55 (10) | 441 MB | 0.483 |
| own | 80 | 0 | 0 | 0 | 0 | 0.471 ms | 7.20 s | 78 ms | 7.12 s | 1.75 [1.65, 1.85] | 1.74 | 1.77 [1.54, 2.02] | 0 (0) | 628 MB | 0.437 |
| oxidd | 80 | 0 | 0 | 0 | 0 | 2.38 ms | 5.55 s | 101 ms | 5.45 s | 2.81 [2.36, 3.45] | 2.50 | 1.39 [1.22, 1.59] | 7 (7) | 634 MB | 0.581 |
| sylvan | 80 | 0 | 0 | 0 | 0 | 4.00 ms | 10.51 s | 1.16 s | 9.35 s | 32.35 [20.06, 52.08] | 36.72 | 2.85 [2.33, 3.61] | 0 (0) | 912 MB | 1.093 |

### config `equal` (80 trees; 71 solved by every library: 44 small < 10 ms, 27 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| adiar | 71 | 0 | 9 | 0 | 0 | 0.480 ms | 245.32 s | 35.97 s | 209.35 s | 349.34 [194.18, 624.66] | 393.24 | 27.29 [17.50, 42.19] | 0 (0) | 410 MB | 0.709 |
| buddy | 80 | 0 | 0 | 0 | 0 | 741 ms | 30.39 s | 1.44 s | 28.96 s | 13.11 [9.66, 17.63] | 10.71 | 6.22 [4.32, 9.17] | 0 (0) | 1994 MB | 2.299 |
| cudd | 80 | 0 | 0 | 0 | 0 | 1.85 ms | 9.57 s | 33 ms | 9.54 s | 1.03 [1.01, 1.06] | 1.00 | 1.09 [1.04, 1.15] | 60 (16) | 1151 MB | 0.555 |
| own | 80 | 0 | 0 | 0 | 0 | 0.512 ms | 15.45 s | 51 ms | 15.40 s | 1.70 [1.61, 1.79] | 1.73 | 1.72 [1.55, 1.93] | 1 (1) | 628 MB | 0.415 |
| oxidd | 80 | 0 | 0 | 0 | 0 | 2.65 ms | 9.22 s | 67 ms | 9.15 s | 2.57 [2.09, 3.16] | 2.22 | 1.23 [1.13, 1.35] | 11 (11) | 632 MB | 0.721 |
| sylvan | 80 | 0 | 0 | 0 | 0 | 4.07 ms | 18.62 s | 69 ms | 18.55 s | 3.35 [2.73, 4.22] | 2.67 | 1.99 [1.80, 2.20] | 0 (0) | 592 MB | 0.626 |

### per tree: build time (median of rounds) or status

| tree | adiar defaults | buddy defaults | cudd defaults | own defaults | oxidd defaults | sylvan defaults | adiar equal | buddy equal | cudd equal | own equal | oxidd equal | sylvan equal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| aralia-nc/cea9601 | 3.23 s | timeout | 1.04 s | 1.33 s | 725 ms | 2.18 s | 3.44 s | 2.34 s | 1.24 s | 1.52 s | 765 ms | 2.00 s |
| aralia-nc/das9701 | timeout | 10.26 s | 9.86 s | 7.29 s | 6.25 s | 9.02 s | timeout | 6.49 s | 8.90 s | 7.87 s | 5.74 s | 8.50 s |
| aralia/das9205 | 45 ms | 0.007 ms | 0.005 ms | 0.009 ms | 0.096 ms | 12 ms | 29 ms | 0.236 ms | 0.005 ms | 0.009 ms | 0.095 ms | 0.148 ms |
| aralia/das9207 | 473 ms | 3.25 ms | 2.28 ms | 2.95 ms | 4.29 ms | 67 ms | 328 ms | 98 ms | 1.97 ms | 3.03 ms | 3.98 ms | 3.09 ms |
| aralia/das9208 | 245 ms | 1.13 ms | 0.690 ms | 0.881 ms | 1.85 ms | 41 ms | 202 ms | 48 ms | 0.929 ms | 1.16 ms | 1.90 ms | 1.44 ms |
| aralia/edf9202 | 516 ms | 2.13 ms | 1.71 ms | 2.05 ms | 3.94 ms | 57 ms | 509 ms | 113 ms | 1.79 ms | 2.41 ms | 3.26 ms | 2.85 ms |
| aralia/edf9203 | 4.15 s | 249 ms | 147 ms | 145 ms | 130 ms | 256 ms | 4.46 s | 560 ms | 161 ms | 156 ms | 120 ms | 233 ms |
| aralia/edf9204 | 6.06 s | 5.64 s | 994 ms | 956 ms | 875 ms | 1.06 s | 7.33 s | 2.05 s | 1.04 s | 1.05 s | 825 ms | 1.39 s |
| aralia/edf9206 | 272 ms | 5.24 ms | 3.86 ms | 6.52 ms | 9.87 ms | 69 ms | 317 ms | 269 ms | 4.45 ms | 6.64 ms | 9.30 ms | 8.33 ms |
| aralia/edfpa14o | 3.59 s | 579 ms | 218 ms | 283 ms | 198 ms | 325 ms | 3.80 s | 1.94 s | 213 ms | 273 ms | 184 ms | 366 ms |
| aralia/edfpa15b | 735 ms | 12 ms | 8.23 ms | 13 ms | 15 ms | 80 ms | 770 ms | 449 ms | 11 ms | 13 ms | 14 ms | 18 ms |
| aralia/edfpa15o | 502 ms | 41 ms | 19 ms | 28 ms | 23 ms | 87 ms | 595 ms | 248 ms | 16 ms | 23 ms | 21 ms | 28 ms |
| aralia/edfpa15p | 397 ms | 26 ms | 27 ms | 25 ms | 20 ms | 94 ms | 340 ms | 467 ms | 24 ms | 23 ms | 23 ms | 30 ms |
| aralia/isp9601 | 204 ms | 0.150 ms | 0.092 ms | 0.141 ms | 0.290 ms | 27 ms | 209 ms | 8.31 ms | 0.102 ms | 0.143 ms | 0.341 ms | 0.372 ms |
| aralia/isp9603 | 171 ms | 0.417 ms | 0.252 ms | 0.375 ms | 0.681 ms | 30 ms | 121 ms | 16 ms | 0.237 ms | 0.462 ms | 0.726 ms | 0.763 ms |
| aralia/isp9606 | 61 ms | 0.028 ms | 0.013 ms | 0.033 ms | 0.104 ms | 15 ms | 77 ms | 0.264 ms | 0.015 ms | 0.032 ms | 0.144 ms | 0.222 ms |
| aralia/jbd9601 | 1.20 s | 59 ms | 54 ms | 69 ms | 66 ms | 132 ms | 1.32 s | 269 ms | 55 ms | 76 ms | 67 ms | 114 ms |
| coyan_gen/coyan_random_1 | 145 ms | 0.039 ms | 0.024 ms | 0.046 ms | 0.118 ms | 8.33 ms | 208 ms | 4.00 ms | 0.025 ms | 0.044 ms | 0.146 ms | 0.324 ms |
| coyan_gen/coyan_random_2 | 117 ms | 0.034 ms | 0.018 ms | 0.038 ms | 0.104 ms | 23 ms | 175 ms | 1.39 ms | 0.018 ms | 0.036 ms | 0.477 ms | 0.249 ms |
| coyan_gen/coyan_random_21 | 6.31 s | 34 ms | 32 ms | 67 ms | 69 ms | 193 ms | 4.58 s | 889 ms | 38 ms | 55 ms | 67 ms | 58 ms |
| coyan_gen/coyan_random_25 | 26.74 s | 140 ms | 141 ms | 269 ms | 264 ms | 450 ms | 14.43 s | 1.67 s | 207 ms | 364 ms | 288 ms | 321 ms |
| coyan_gen/coyan_random_26 | 17.29 s | 170 ms | 163 ms | 313 ms | 288 ms | 453 ms | 14.78 s | 985 ms | 203 ms | 333 ms | 316 ms | 303 ms |
| coyan_gen/coyan_random_27 | 13.72 s | 169 ms | 164 ms | 339 ms | 284 ms | 433 ms | 14.96 s | 1.12 s | 137 ms | 359 ms | 320 ms | 310 ms |
| coyan_gen/coyan_random_28 | 14.63 s | 159 ms | 138 ms | 374 ms | 294 ms | 453 ms | 17.90 s | 1.54 s | 194 ms | 441 ms | 345 ms | 368 ms |
| coyan_gen/coyan_random_29 | 12.99 s | 150 ms | 161 ms | 344 ms | 285 ms | 452 ms | 15.85 s | 616 ms | 183 ms | 361 ms | 282 ms | 327 ms |
| coyan_gen/coyan_random_30 | 31.64 s | 255 ms | 316 ms | 651 ms | 517 ms | 770 ms | 24.69 s | 563 ms | 281 ms | 554 ms | 476 ms | 513 ms |
| coyan_gen/coyan_random_31 | timeout | 670 ms | 838 ms | 1.69 s | 1.53 s | 2.53 s | 49.06 s | 1.96 s | 901 ms | 1.55 s | 1.45 s | 1.82 s |
| coyan_gen/coyan_random_32 | timeout | 331 ms | 438 ms | 827 ms | 687 ms | 1.11 s | timeout | 1.66 s | 477 ms | 894 ms | 619 ms | 790 ms |
| coyan_gen/coyan_random_33 | 47.06 s | 815 ms | 946 ms | 1.43 s | 1.36 s | 2.67 s | timeout | 1.73 s | 1.01 s | 1.70 s | 1.42 s | 1.88 s |
| coyan_gen/coyan_random_34 | timeout | 664 ms | 823 ms | 1.48 s | 1.74 s | 2.45 s | timeout | 2.37 s | 1.02 s | 1.56 s | 1.57 s | 2.04 s |
| coyan_gen/coyan_random_35 | timeout | 417 ms | 475 ms | 841 ms | 768 ms | 1.14 s | timeout | 781 ms | 444 ms | 883 ms | 815 ms | 959 ms |
| coyan_gen/coyan_random_6 | 428 ms | 0.173 ms | 0.126 ms | 0.318 ms | 0.386 ms | 22 ms | 339 ms | 3.99 ms | 0.147 ms | 0.327 ms | 0.450 ms | 0.408 ms |
| coyan_gen/coyan_random_7 | 318 ms | 0.189 ms | 0.134 ms | 0.311 ms | 0.402 ms | 19 ms | 496 ms | 8.27 ms | 0.162 ms | 0.279 ms | 0.848 ms | 0.449 ms |
| ffort/lstf | 16 ms | 0.005 ms | 0.003 ms | 0.006 ms | 0.067 ms | 1.17 ms | 22 ms | 0.021 ms | 0.003 ms | 0.005 ms | 0.077 ms | 0.218 ms |
| ffort/sms_a4 | 15 ms | 0.004 ms | 0.002 ms | 0.004 ms | 0.072 ms | 0.686 ms | 14 ms | 0.007 ms | 0.002 ms | 0.004 ms | 0.067 ms | 0.157 ms |
| ffort/sms_a7 | 12 ms | 0.003 ms | 0.002 ms | 0.004 ms | 0.076 ms | 0.633 ms | 13 ms | 0.006 ms | 0.002 ms | 0.005 ms | 0.070 ms | 0.172 ms |
| openpra-1to50k/ft-openpsa-30000Gates | timeout | 2.17 ms | 1.56 ms | 1.85 ms | 6.42 ms | 5.65 ms | timeout | 2.83 ms | 1.57 ms | 1.96 ms | 6.99 ms | 6.26 ms |
| openpra-1to50k/ft-openpsa-40000Gates | timeout | 2.91 ms | 2.09 ms | 2.54 ms | 8.55 ms | 7.64 ms | timeout | 3.81 ms | 2.06 ms | 2.49 ms | 8.76 ms | 7.97 ms |
| openpra-1to50k/ft-openpsa-50000Gates | timeout | 3.64 ms | 2.69 ms | 3.07 ms | 10 ms | 9.49 ms | timeout | 4.58 ms | 2.56 ms | 3.09 ms | 10 ms | 9.14 ms |
| openpra-1to5k/ft-openpsa-3000Gates | 7.19 s | 0.258 ms | 0.160 ms | 0.210 ms | 1.43 ms | 2.37 ms | 4.98 s | 0.460 ms | 0.188 ms | 0.197 ms | 0.960 ms | 1.57 ms |
| openpra-1to5k/ft-openpsa-4000Gates | 7.33 s | 0.296 ms | 0.216 ms | 0.256 ms | 1.46 ms | 2.32 ms | 8.90 s | 0.761 ms | 0.238 ms | 0.299 ms | 1.41 ms | 1.40 ms |
| openpra-1to5k/ft-openpsa-5000Gates | 12.81 s | 0.415 ms | 0.270 ms | 0.338 ms | 2.09 ms | 4.21 ms | 12.27 s | 0.503 ms | 0.298 ms | 0.330 ms | 1.85 ms | 1.76 ms |
| openpra-1to5k/ft-openpsa-900Gates | 1.46 s | 0.067 ms | 0.047 ms | 0.054 ms | 0.280 ms | 0.546 ms | 1.54 s | 0.135 ms | 0.048 ms | 0.054 ms | 0.615 ms | 0.926 ms |
| openpra-ccf/BE_750_1 | 5.62 s | 6.14 s | 14 ms | 24 ms | 29 ms | 177 ms | 5.63 s | 677 ms | 23 ms | 31 ms | 30 ms | 40 ms |
| openpra-ccf/BE_750_1_CCF | timeout | timeout | 2.06 s | 3.29 s | 2.64 s | 3.48 s | timeout | 1.98 s | 1.63 s | 2.99 s | 2.84 s | 4.15 s |
| random_scram/random_138 | 139 ms | 0.127 ms | 0.067 ms | 0.132 ms | 0.220 ms | 8.92 ms | 151 ms | 0.428 ms | 0.072 ms | 0.123 ms | 0.251 ms | 0.280 ms |
| random_scram/random_144 | 182 ms | 0.232 ms | 0.171 ms | 0.277 ms | 0.413 ms | 15 ms | 133 ms | 1.30 ms | 0.169 ms | 0.281 ms | 0.394 ms | 0.342 ms |
| random_scram/random_145 | 140 ms | 0.103 ms | 0.069 ms | 0.120 ms | 0.212 ms | 8.26 ms | 143 ms | 0.351 ms | 0.073 ms | 0.150 ms | 0.214 ms | 0.264 ms |
| random_scram/random_146 | 127 ms | 0.259 ms | 0.178 ms | 0.298 ms | 0.435 ms | 15 ms | 124 ms | 1.53 ms | 0.169 ms | 0.251 ms | 0.425 ms | 0.374 ms |
| random_scram/random_148 | 148 ms | 0.083 ms | 0.062 ms | 0.118 ms | 0.192 ms | 6.66 ms | 148 ms | 0.519 ms | 0.073 ms | 0.137 ms | 0.215 ms | 0.234 ms |
| random_scram/random_175 | 108 ms | 0.037 ms | 0.023 ms | 0.055 ms | 0.132 ms | 3.88 ms | 104 ms | 0.101 ms | 0.027 ms | 0.050 ms | 0.118 ms | 0.201 ms |
| random_scram/random_178 | 161 ms | 0.189 ms | 0.126 ms | 0.253 ms | 0.390 ms | 13 ms | 137 ms | 1.04 ms | 0.148 ms | 0.269 ms | 0.373 ms | 0.346 ms |
| random_scram/random_179 | 119 ms | 0.089 ms | 0.071 ms | 0.131 ms | 0.230 ms | 7.37 ms | 152 ms | 0.623 ms | 0.063 ms | 0.108 ms | 0.214 ms | 0.277 ms |
| random_scram/random_181 | 128 ms | 0.212 ms | 0.150 ms | 0.260 ms | 0.398 ms | 15 ms | 156 ms | 3.90 ms | 0.144 ms | 0.272 ms | 0.422 ms | 0.395 ms |
| random_scram/random_184 | 142 ms | 0.113 ms | 0.099 ms | 0.137 ms | 0.218 ms | 8.80 ms | 136 ms | 1.17 ms | 0.083 ms | 0.140 ms | 0.231 ms | 0.276 ms |
| random_scram/random_186 | 210 ms | 0.122 ms | 0.088 ms | 0.172 ms | 0.253 ms | 10 ms | 135 ms | 0.525 ms | 0.090 ms | 0.172 ms | 0.266 ms | 0.257 ms |
| random_scram/random_197 | 172 ms | 0.163 ms | 0.104 ms | 0.223 ms | 0.289 ms | 21 ms | 152 ms | 4.56 ms | 0.118 ms | 0.206 ms | 0.309 ms | 0.326 ms |
| random_scram/random_198 | 139 ms | 0.067 ms | 0.047 ms | 0.117 ms | 0.168 ms | 13 ms | 149 ms | 1.78 ms | 0.043 ms | 0.102 ms | 0.189 ms | 0.252 ms |
| random_scram/random_202 | 149 ms | 0.183 ms | 0.117 ms | 0.198 ms | 0.361 ms | 13 ms | 201 ms | 4.76 ms | 0.131 ms | 0.191 ms | 0.336 ms | 0.351 ms |
| random_scram/random_224 | 157 ms | 0.233 ms | 0.194 ms | 0.286 ms | 0.463 ms | 20 ms | 151 ms | 14 ms | 0.214 ms | 0.388 ms | 0.475 ms | 0.526 ms |
| random_scram/random_239 | 131 ms | 0.077 ms | 0.058 ms | 0.125 ms | 0.202 ms | 18 ms | 126 ms | 3.39 ms | 0.067 ms | 0.121 ms | 0.188 ms | 0.262 ms |
| random_scram/random_248 | 175 ms | 0.149 ms | 0.106 ms | 0.184 ms | 0.275 ms | 11 ms | 204 ms | 8.48 ms | 0.096 ms | 0.193 ms | 0.400 ms | 0.338 ms |
| random_scram_prob/random_127 | 417 ms | 6.91 ms | 4.30 ms | 7.24 ms | 6.90 ms | 55 ms | 522 ms | 238 ms | 4.21 ms | 7.30 ms | 8.75 ms | 12 ms |
| random_scram_prob/random_132 | 2.52 s | 48.39 s | 407 ms | 1.15 s | 328 ms | 582 ms | 2.49 s | 1.25 s | 416 ms | 1.21 s | 367 ms | 1.40 s |
| random_scram_prob/random_137 | 6.62 s | timeout | 457 ms | 816 ms | 391 ms | 547 ms | 6.58 s | 1.16 s | 460 ms | 900 ms | 423 ms | 879 ms |
| random_scram_prob/random_139 | 1.71 s | 2.53 s | 126 ms | 268 ms | 153 ms | 230 ms | 1.85 s | 352 ms | 143 ms | 249 ms | 143 ms | 247 ms |
| random_scram_prob/random_140 | 4.21 s | timeout | 1.61 s | 2.51 s | 1.32 s | 2.53 s | 4.07 s | 3.49 s | 1.93 s | 2.50 s | 1.27 s | 4.09 s |
| random_scram_prob/random_144 | 747 ms | 513 ms | 112 ms | 171 ms | 123 ms | 185 ms | 755 ms | 323 ms | 98 ms | 193 ms | 112 ms | 236 ms |
| random_scram_prob/random_151 | 2.67 s | 10.18 s | 136 ms | 146 ms | 115 ms | 245 ms | 2.45 s | 1.12 s | 114 ms | 151 ms | 105 ms | 249 ms |
| random_scram_prob/random_152 | 609 ms | 11 ms | 9.15 ms | 16 ms | 17 ms | 96 ms | 652 ms | 476 ms | 11 ms | 15 ms | 13 ms | 14 ms |
| scram_gen/random_scram_1 | 173 ms | 0.046 ms | 0.036 ms | 0.070 ms | 0.178 ms | 29 ms | 145 ms | 1.99 ms | 0.039 ms | 0.067 ms | 0.150 ms | 0.224 ms |
| scram_gen/random_scram_15 | 488 ms | 1.34 ms | 1.17 ms | 1.74 ms | 2.16 ms | 47 ms | 492 ms | 51 ms | 1.25 ms | 1.64 ms | 2.00 ms | 1.31 ms |
| scram_gen/random_scram_16 | 494 ms | 6.36 ms | 5.77 ms | 8.56 ms | 10 ms | 85 ms | 444 ms | 368 ms | 6.24 ms | 8.68 ms | 8.27 ms | 7.61 ms |
| scram_gen/random_scram_18 | 295 ms | 4.87 ms | 5.26 ms | 7.04 ms | 8.87 ms | 79 ms | 314 ms | 75 ms | 4.30 ms | 7.42 ms | 8.25 ms | 8.18 ms |
| scram_gen/random_scram_19 | 119 ms | 0.139 ms | 0.071 ms | 0.159 ms | 0.288 ms | 13 ms | 110 ms | 9.78 ms | 0.098 ms | 0.163 ms | 0.272 ms | 0.322 ms |
| scram_gen/random_scram_20 | 370 ms | 5.06 ms | 4.70 ms | 6.70 ms | 7.15 ms | 59 ms | 295 ms | 64 ms | 4.08 ms | 6.66 ms | 7.21 ms | 8.80 ms |
| scram_gen/random_scram_24 | 3.35 s | timeout | 650 ms | 810 ms | 483 ms | 695 ms | 3.12 s | 700 ms | 590 ms | 850 ms | 459 ms | 1.45 s |
| scram_gen/random_scram_25 | 1.26 s | 125 ms | 44 ms | 68 ms | 35 ms | 102 ms | 1.14 s | 839 ms | 40 ms | 64 ms | 43 ms | 69 ms |
| wang/ft69 | 2.38 s | timeout | 1.03 s | 2.33 s | 761 ms | 967 ms | 2.31 s | 918 ms | 800 ms | 2.09 s | 624 ms | 1.68 s |
| wang/ft963 | 316 ms | 0.117 ms | 0.062 ms | 0.110 ms | 0.242 ms | 9.64 ms | 398 ms | 9.39 ms | 0.072 ms | 0.114 ms | 0.307 ms | 0.449 ms |
