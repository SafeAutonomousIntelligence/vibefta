## results (4000 records)

### config `defaults` (80 trees; 74 solved by every library: 49 small < 10 ms, 25 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buddy | 74 | 0 | 6 | 0 | 0 | 4.24 ms | 88.78 s | 73 ms | 88.71 s | 1.85 [1.48, 2.41] | 1.41 | 2.93 [1.59, 5.90] | 9 (8) | 103 MB | 0.302 |
| cudd | 80 | 0 | 0 | 0 | 0 | 0.703 ms | 16.85 s | 57 ms | 16.79 s | 1.04 [1.02, 1.06] | 1.00 | 1.13 [1.08, 1.18] | 58 (10) | 441 MB | 0.475 |
| own | 80 | 0 | 0 | 0 | 0 | 0.471 ms | 19.33 s | 85 ms | 19.24 s | 1.73 [1.64, 1.84] | 1.74 | 1.81 [1.61, 2.03] | 0 (0) | 628 MB | 0.397 |
| oxidd | 80 | 0 | 0 | 0 | 0 | 2.38 ms | 16.56 s | 126 ms | 16.43 s | 2.77 [2.35, 3.32] | 2.50 | 1.47 [1.29, 1.67] | 8 (8) | 634 MB | 0.525 |
| sylvan | 80 | 0 | 0 | 0 | 0 | 4.00 ms | 26.79 s | 1.19 s | 25.60 s | 25.11 [16.37, 39.42] | 15.98 | 2.85 [2.39, 3.51] | 0 (0) | 912 MB | 0.921 |

### config `equal` (80 trees; 80 solved by every library: 47 small < 10 ms, 33 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| buddy | 80 | 0 | 0 | 0 | 0 | 741 ms | 45.42 s | 1.45 s | 43.97 s | 10.48 [7.94, 14.13] | 8.19 | 4.96 [3.49, 7.28] | 0 (0) | 1994 MB | 2.247 |
| cudd | 80 | 0 | 0 | 0 | 0 | 1.85 ms | 23.05 s | 39 ms | 23.01 s | 1.04 [1.02, 1.06] | 1.00 | 1.09 [1.04, 1.15] | 68 (21) | 1151 MB | 0.530 |
| own | 80 | 0 | 0 | 0 | 0 | 0.512 ms | 31.35 s | 58 ms | 31.29 s | 1.68 [1.59, 1.77] | 1.72 | 1.72 [1.57, 1.90] | 1 (1) | 628 MB | 0.414 |
| oxidd | 80 | 0 | 0 | 0 | 0 | 2.65 ms | 22.25 s | 93 ms | 22.16 s | 2.51 [2.10, 3.01] | 2.09 | 1.26 [1.17, 1.37] | 12 (12) | 632 MB | 0.528 |
| sylvan | 80 | 0 | 0 | 0 | 0 | 4.07 ms | 36.97 s | 93 ms | 36.87 s | 3.23 [2.69, 3.93] | 2.58 | 1.97 [1.82, 2.17] | 0 (0) | 592 MB | 0.571 |

### per tree: build time (median of rounds) or status

| tree | buddy defaults | cudd defaults | own defaults | oxidd defaults | sylvan defaults | buddy equal | cudd equal | own equal | oxidd equal | sylvan equal |
|---|---|---|---|---|---|---|---|---|---|---|
| aralia-nc/cea9601 | timeout | 1.04 s | 1.33 s | 725 ms | 2.18 s | 2.34 s | 1.24 s | 1.52 s | 765 ms | 2.00 s |
| aralia-nc/das9701 | 10.26 s | 9.86 s | 7.29 s | 6.25 s | 9.02 s | 6.49 s | 8.90 s | 7.87 s | 5.74 s | 8.50 s |
| aralia/das9205 | 0.007 ms | 0.005 ms | 0.009 ms | 0.096 ms | 12 ms | 0.236 ms | 0.005 ms | 0.009 ms | 0.095 ms | 0.148 ms |
| aralia/das9207 | 3.25 ms | 2.28 ms | 2.95 ms | 4.29 ms | 67 ms | 98 ms | 1.97 ms | 3.03 ms | 3.98 ms | 3.09 ms |
| aralia/das9208 | 1.13 ms | 0.690 ms | 0.881 ms | 1.85 ms | 41 ms | 48 ms | 0.929 ms | 1.16 ms | 1.90 ms | 1.44 ms |
| aralia/edf9202 | 2.13 ms | 1.71 ms | 2.05 ms | 3.94 ms | 57 ms | 113 ms | 1.79 ms | 2.41 ms | 3.26 ms | 2.85 ms |
| aralia/edf9203 | 249 ms | 147 ms | 145 ms | 130 ms | 256 ms | 560 ms | 161 ms | 156 ms | 120 ms | 233 ms |
| aralia/edf9204 | 5.64 s | 994 ms | 956 ms | 875 ms | 1.06 s | 2.05 s | 1.04 s | 1.05 s | 825 ms | 1.39 s |
| aralia/edf9206 | 5.24 ms | 3.86 ms | 6.52 ms | 9.87 ms | 69 ms | 269 ms | 4.45 ms | 6.64 ms | 9.30 ms | 8.33 ms |
| aralia/edfpa14o | 579 ms | 218 ms | 283 ms | 198 ms | 325 ms | 1.94 s | 213 ms | 273 ms | 184 ms | 366 ms |
| aralia/edfpa15b | 12 ms | 8.23 ms | 13 ms | 15 ms | 80 ms | 449 ms | 11 ms | 13 ms | 14 ms | 18 ms |
| aralia/edfpa15o | 41 ms | 19 ms | 28 ms | 23 ms | 87 ms | 248 ms | 16 ms | 23 ms | 21 ms | 28 ms |
| aralia/edfpa15p | 26 ms | 27 ms | 25 ms | 20 ms | 94 ms | 467 ms | 24 ms | 23 ms | 23 ms | 30 ms |
| aralia/isp9601 | 0.150 ms | 0.092 ms | 0.141 ms | 0.290 ms | 27 ms | 8.31 ms | 0.102 ms | 0.143 ms | 0.341 ms | 0.372 ms |
| aralia/isp9603 | 0.417 ms | 0.252 ms | 0.375 ms | 0.681 ms | 30 ms | 16 ms | 0.237 ms | 0.462 ms | 0.726 ms | 0.763 ms |
| aralia/isp9606 | 0.028 ms | 0.013 ms | 0.033 ms | 0.104 ms | 15 ms | 0.264 ms | 0.015 ms | 0.032 ms | 0.144 ms | 0.222 ms |
| aralia/jbd9601 | 59 ms | 54 ms | 69 ms | 66 ms | 132 ms | 269 ms | 55 ms | 76 ms | 67 ms | 114 ms |
| coyan_gen/coyan_random_1 | 0.039 ms | 0.024 ms | 0.046 ms | 0.118 ms | 8.33 ms | 4.00 ms | 0.025 ms | 0.044 ms | 0.146 ms | 0.324 ms |
| coyan_gen/coyan_random_2 | 0.034 ms | 0.018 ms | 0.038 ms | 0.104 ms | 23 ms | 1.39 ms | 0.018 ms | 0.036 ms | 0.477 ms | 0.249 ms |
| coyan_gen/coyan_random_21 | 34 ms | 32 ms | 67 ms | 69 ms | 193 ms | 889 ms | 38 ms | 55 ms | 67 ms | 58 ms |
| coyan_gen/coyan_random_25 | 140 ms | 141 ms | 269 ms | 264 ms | 450 ms | 1.67 s | 207 ms | 364 ms | 288 ms | 321 ms |
| coyan_gen/coyan_random_26 | 170 ms | 163 ms | 313 ms | 288 ms | 453 ms | 985 ms | 203 ms | 333 ms | 316 ms | 303 ms |
| coyan_gen/coyan_random_27 | 169 ms | 164 ms | 339 ms | 284 ms | 433 ms | 1.12 s | 137 ms | 359 ms | 320 ms | 310 ms |
| coyan_gen/coyan_random_28 | 159 ms | 138 ms | 374 ms | 294 ms | 453 ms | 1.54 s | 194 ms | 441 ms | 345 ms | 368 ms |
| coyan_gen/coyan_random_29 | 150 ms | 161 ms | 344 ms | 285 ms | 452 ms | 616 ms | 183 ms | 361 ms | 282 ms | 327 ms |
| coyan_gen/coyan_random_30 | 255 ms | 316 ms | 651 ms | 517 ms | 770 ms | 563 ms | 281 ms | 554 ms | 476 ms | 513 ms |
| coyan_gen/coyan_random_31 | 670 ms | 838 ms | 1.69 s | 1.53 s | 2.53 s | 1.96 s | 901 ms | 1.55 s | 1.45 s | 1.82 s |
| coyan_gen/coyan_random_32 | 331 ms | 438 ms | 827 ms | 687 ms | 1.11 s | 1.66 s | 477 ms | 894 ms | 619 ms | 790 ms |
| coyan_gen/coyan_random_33 | 815 ms | 946 ms | 1.43 s | 1.36 s | 2.67 s | 1.73 s | 1.01 s | 1.70 s | 1.42 s | 1.88 s |
| coyan_gen/coyan_random_34 | 664 ms | 823 ms | 1.48 s | 1.74 s | 2.45 s | 2.37 s | 1.02 s | 1.56 s | 1.57 s | 2.04 s |
| coyan_gen/coyan_random_35 | 417 ms | 475 ms | 841 ms | 768 ms | 1.14 s | 781 ms | 444 ms | 883 ms | 815 ms | 959 ms |
| coyan_gen/coyan_random_6 | 0.173 ms | 0.126 ms | 0.318 ms | 0.386 ms | 22 ms | 3.99 ms | 0.147 ms | 0.327 ms | 0.450 ms | 0.408 ms |
| coyan_gen/coyan_random_7 | 0.189 ms | 0.134 ms | 0.311 ms | 0.402 ms | 19 ms | 8.27 ms | 0.162 ms | 0.279 ms | 0.848 ms | 0.449 ms |
| ffort/lstf | 0.005 ms | 0.003 ms | 0.006 ms | 0.067 ms | 1.17 ms | 0.021 ms | 0.003 ms | 0.005 ms | 0.077 ms | 0.218 ms |
| ffort/sms_a4 | 0.004 ms | 0.002 ms | 0.004 ms | 0.072 ms | 0.686 ms | 0.007 ms | 0.002 ms | 0.004 ms | 0.067 ms | 0.157 ms |
| ffort/sms_a7 | 0.003 ms | 0.002 ms | 0.004 ms | 0.076 ms | 0.633 ms | 0.006 ms | 0.002 ms | 0.005 ms | 0.070 ms | 0.172 ms |
| openpra-1to50k/ft-openpsa-30000Gates | 2.17 ms | 1.56 ms | 1.85 ms | 6.42 ms | 5.65 ms | 2.83 ms | 1.57 ms | 1.96 ms | 6.99 ms | 6.26 ms |
| openpra-1to50k/ft-openpsa-40000Gates | 2.91 ms | 2.09 ms | 2.54 ms | 8.55 ms | 7.64 ms | 3.81 ms | 2.06 ms | 2.49 ms | 8.76 ms | 7.97 ms |
| openpra-1to50k/ft-openpsa-50000Gates | 3.64 ms | 2.69 ms | 3.07 ms | 10 ms | 9.49 ms | 4.58 ms | 2.56 ms | 3.09 ms | 10 ms | 9.14 ms |
| openpra-1to5k/ft-openpsa-3000Gates | 0.258 ms | 0.160 ms | 0.210 ms | 1.43 ms | 2.37 ms | 0.460 ms | 0.188 ms | 0.197 ms | 0.960 ms | 1.57 ms |
| openpra-1to5k/ft-openpsa-4000Gates | 0.296 ms | 0.216 ms | 0.256 ms | 1.46 ms | 2.32 ms | 0.761 ms | 0.238 ms | 0.299 ms | 1.41 ms | 1.40 ms |
| openpra-1to5k/ft-openpsa-5000Gates | 0.415 ms | 0.270 ms | 0.338 ms | 2.09 ms | 4.21 ms | 0.503 ms | 0.298 ms | 0.330 ms | 1.85 ms | 1.76 ms |
| openpra-1to5k/ft-openpsa-900Gates | 0.067 ms | 0.047 ms | 0.054 ms | 0.280 ms | 0.546 ms | 0.135 ms | 0.048 ms | 0.054 ms | 0.615 ms | 0.926 ms |
| openpra-ccf/BE_750_1 | 6.14 s | 14 ms | 24 ms | 29 ms | 177 ms | 677 ms | 23 ms | 31 ms | 30 ms | 40 ms |
| openpra-ccf/BE_750_1_CCF | timeout | 2.06 s | 3.29 s | 2.64 s | 3.48 s | 1.98 s | 1.63 s | 2.99 s | 2.84 s | 4.15 s |
| random_scram/random_138 | 0.127 ms | 0.067 ms | 0.132 ms | 0.220 ms | 8.92 ms | 0.428 ms | 0.072 ms | 0.123 ms | 0.251 ms | 0.280 ms |
| random_scram/random_144 | 0.232 ms | 0.171 ms | 0.277 ms | 0.413 ms | 15 ms | 1.30 ms | 0.169 ms | 0.281 ms | 0.394 ms | 0.342 ms |
| random_scram/random_145 | 0.103 ms | 0.069 ms | 0.120 ms | 0.212 ms | 8.26 ms | 0.351 ms | 0.073 ms | 0.150 ms | 0.214 ms | 0.264 ms |
| random_scram/random_146 | 0.259 ms | 0.178 ms | 0.298 ms | 0.435 ms | 15 ms | 1.53 ms | 0.169 ms | 0.251 ms | 0.425 ms | 0.374 ms |
| random_scram/random_148 | 0.083 ms | 0.062 ms | 0.118 ms | 0.192 ms | 6.66 ms | 0.519 ms | 0.073 ms | 0.137 ms | 0.215 ms | 0.234 ms |
| random_scram/random_175 | 0.037 ms | 0.023 ms | 0.055 ms | 0.132 ms | 3.88 ms | 0.101 ms | 0.027 ms | 0.050 ms | 0.118 ms | 0.201 ms |
| random_scram/random_178 | 0.189 ms | 0.126 ms | 0.253 ms | 0.390 ms | 13 ms | 1.04 ms | 0.148 ms | 0.269 ms | 0.373 ms | 0.346 ms |
| random_scram/random_179 | 0.089 ms | 0.071 ms | 0.131 ms | 0.230 ms | 7.37 ms | 0.623 ms | 0.063 ms | 0.108 ms | 0.214 ms | 0.277 ms |
| random_scram/random_181 | 0.212 ms | 0.150 ms | 0.260 ms | 0.398 ms | 15 ms | 3.90 ms | 0.144 ms | 0.272 ms | 0.422 ms | 0.395 ms |
| random_scram/random_184 | 0.113 ms | 0.099 ms | 0.137 ms | 0.218 ms | 8.80 ms | 1.17 ms | 0.083 ms | 0.140 ms | 0.231 ms | 0.276 ms |
| random_scram/random_186 | 0.122 ms | 0.088 ms | 0.172 ms | 0.253 ms | 10 ms | 0.525 ms | 0.090 ms | 0.172 ms | 0.266 ms | 0.257 ms |
| random_scram/random_197 | 0.163 ms | 0.104 ms | 0.223 ms | 0.289 ms | 21 ms | 4.56 ms | 0.118 ms | 0.206 ms | 0.309 ms | 0.326 ms |
| random_scram/random_198 | 0.067 ms | 0.047 ms | 0.117 ms | 0.168 ms | 13 ms | 1.78 ms | 0.043 ms | 0.102 ms | 0.189 ms | 0.252 ms |
| random_scram/random_202 | 0.183 ms | 0.117 ms | 0.198 ms | 0.361 ms | 13 ms | 4.76 ms | 0.131 ms | 0.191 ms | 0.336 ms | 0.351 ms |
| random_scram/random_224 | 0.233 ms | 0.194 ms | 0.286 ms | 0.463 ms | 20 ms | 14 ms | 0.214 ms | 0.388 ms | 0.475 ms | 0.526 ms |
| random_scram/random_239 | 0.077 ms | 0.058 ms | 0.125 ms | 0.202 ms | 18 ms | 3.39 ms | 0.067 ms | 0.121 ms | 0.188 ms | 0.262 ms |
| random_scram/random_248 | 0.149 ms | 0.106 ms | 0.184 ms | 0.275 ms | 11 ms | 8.48 ms | 0.096 ms | 0.193 ms | 0.400 ms | 0.338 ms |
| random_scram_prob/random_127 | 6.91 ms | 4.30 ms | 7.24 ms | 6.90 ms | 55 ms | 238 ms | 4.21 ms | 7.30 ms | 8.75 ms | 12 ms |
| random_scram_prob/random_132 | 48.39 s | 407 ms | 1.15 s | 328 ms | 582 ms | 1.25 s | 416 ms | 1.21 s | 367 ms | 1.40 s |
| random_scram_prob/random_137 | timeout | 457 ms | 816 ms | 391 ms | 547 ms | 1.16 s | 460 ms | 900 ms | 423 ms | 879 ms |
| random_scram_prob/random_139 | 2.53 s | 126 ms | 268 ms | 153 ms | 230 ms | 352 ms | 143 ms | 249 ms | 143 ms | 247 ms |
| random_scram_prob/random_140 | timeout | 1.61 s | 2.51 s | 1.32 s | 2.53 s | 3.49 s | 1.93 s | 2.50 s | 1.27 s | 4.09 s |
| random_scram_prob/random_144 | 513 ms | 112 ms | 171 ms | 123 ms | 185 ms | 323 ms | 98 ms | 193 ms | 112 ms | 236 ms |
| random_scram_prob/random_151 | 10.18 s | 136 ms | 146 ms | 115 ms | 245 ms | 1.12 s | 114 ms | 151 ms | 105 ms | 249 ms |
| random_scram_prob/random_152 | 11 ms | 9.15 ms | 16 ms | 17 ms | 96 ms | 476 ms | 11 ms | 15 ms | 13 ms | 14 ms |
| scram_gen/random_scram_1 | 0.046 ms | 0.036 ms | 0.070 ms | 0.178 ms | 29 ms | 1.99 ms | 0.039 ms | 0.067 ms | 0.150 ms | 0.224 ms |
| scram_gen/random_scram_15 | 1.34 ms | 1.17 ms | 1.74 ms | 2.16 ms | 47 ms | 51 ms | 1.25 ms | 1.64 ms | 2.00 ms | 1.31 ms |
| scram_gen/random_scram_16 | 6.36 ms | 5.77 ms | 8.56 ms | 10 ms | 85 ms | 368 ms | 6.24 ms | 8.68 ms | 8.27 ms | 7.61 ms |
| scram_gen/random_scram_18 | 4.87 ms | 5.26 ms | 7.04 ms | 8.87 ms | 79 ms | 75 ms | 4.30 ms | 7.42 ms | 8.25 ms | 8.18 ms |
| scram_gen/random_scram_19 | 0.139 ms | 0.071 ms | 0.159 ms | 0.288 ms | 13 ms | 9.78 ms | 0.098 ms | 0.163 ms | 0.272 ms | 0.322 ms |
| scram_gen/random_scram_20 | 5.06 ms | 4.70 ms | 6.70 ms | 7.15 ms | 59 ms | 64 ms | 4.08 ms | 6.66 ms | 7.21 ms | 8.80 ms |
| scram_gen/random_scram_24 | timeout | 650 ms | 810 ms | 483 ms | 695 ms | 700 ms | 590 ms | 850 ms | 459 ms | 1.45 s |
| scram_gen/random_scram_25 | 125 ms | 44 ms | 68 ms | 35 ms | 102 ms | 839 ms | 40 ms | 64 ms | 43 ms | 69 ms |
| wang/ft69 | timeout | 1.03 s | 2.33 s | 761 ms | 967 ms | 918 ms | 800 ms | 2.09 s | 624 ms | 1.68 s |
| wang/ft963 | 0.117 ms | 0.062 ms | 0.110 ms | 0.242 ms | 9.64 ms | 9.39 ms | 0.072 ms | 0.114 ms | 0.307 ms | 0.449 ms |
