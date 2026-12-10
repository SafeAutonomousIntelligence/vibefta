## results (1404 records)

### config `equal` (78 trees; 73 solved by every library: 49 small < 10 ms, 24 substantial)

| library | solved | wrong | timeout | memory | error | init median | build sum (common) | build sum small | build sum substantial | ratio to best: geo-mean [95 % CI] | median ratio | geo-mean substantial [95 % CI] | trees won (substantial) | peak RSS max | median spread of rounds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| adiar | 73 | 0 | 5 | 0 | 0 | 0.438 ms | 229.86 s | 38.15 s | 191.71 s | 415.05 [234.84, 722.11] | 763.14 | 21.64 [15.35, 30.14] | 0 (0) | 519 MB | 0.333 |
| buddy | 77 | 0 | 1 | 0 | 0 | 452 ms | 21.09 s | 880 ms | 20.21 s | 6.22 [4.89, 7.96] | 5.48 | 2.80 [2.15, 3.67] | 0 (0) | 2044 MB | 1.307 |
| cudd | 77 | 0 | 1 | 0 | 0 | 1.71 ms | 14.00 s | 34 ms | 13.97 s | 1.03 [1.01, 1.06] | 1.00 | 1.10 [1.03, 1.20] | 64 (15) | 967 MB | 0.265 |
| own | 78 | 0 | 0 | 0 | 0 | 0.468 ms | 27.32 s | 47 ms | 27.28 s | 1.78 [1.61, 2.04] | 1.68 | 1.93 [1.50, 2.79] | 2 (2) | 2252 MB | 0.240 |
| oxidd | 77 | 0 | 1 | 0 | 0 | 2.17 ms | 10.91 s | 88 ms | 10.82 s | 2.69 [2.21, 3.36] | 2.59 | 1.18 [1.08, 1.32] | 10 (10) | 1157 MB | 0.246 |
| sylvan | 77 | 0 | 1 | 0 | 0 | 3.94 ms | 25.02 s | 77 ms | 24.94 s | 3.36 [2.76, 4.17] | 2.58 | 2.11 [1.87, 2.38] | 0 (0) | 1422 MB | 0.308 |

### per tree: build time (median of rounds) or status

| tree | adiar equal | buddy equal | cudd equal | own equal | oxidd equal | sylvan equal |
|---|---|---|---|---|---|---|
| aralia-nc/cea9601 | 3.53 s | 828 ms | 1.15 s | 1.36 s | 737 ms | 1.70 s |
| aralia-nc/das9701 | timeout | timeout | timeout | 38.44 s | timeout | timeout |
| aralia/das9205 | 64 ms | 0.473 ms | 0.005 ms | 0.009 ms | 0.608 ms | 0.775 ms |
| aralia/das9207 | 456 ms | 199 ms | 2.44 ms | 3.04 ms | 8.57 ms | 6.28 ms |
| aralia/das9208 | 287 ms | 20 ms | 0.834 ms | 1.07 ms | 1.80 ms | 1.32 ms |
| aralia/edf9202 | 40.37 s | 3.21 s | 6.76 s | 4.94 s | 2.97 s | 10.70 s |
| aralia/edf9203 | 4.55 s | 1.07 s | 135 ms | 132 ms | 137 ms | 240 ms |
| aralia/edf9204 | 6.45 s | 1.53 s | 1.08 s | 1.06 s | 899 ms | 1.70 s |
| aralia/edf9206 | 317 ms | 61 ms | 3.67 ms | 5.86 ms | 7.48 ms | 6.97 ms |
| aralia/edfpa14o | 3.50 s | 214 ms | 201 ms | 257 ms | 174 ms | 345 ms |
| aralia/edfpa15b | 553 ms | 128 ms | 35 ms | 42 ms | 39 ms | 52 ms |
| aralia/edfpa15o | 1.33 s | 89 ms | 55 ms | 56 ms | 63 ms | 90 ms |
| aralia/edfpa15p | 235 ms | 46 ms | 16 ms | 18 ms | 17 ms | 23 ms |
| aralia/isp9601 | 94 ms | 0.812 ms | 0.077 ms | 0.109 ms | 0.255 ms | 0.261 ms |
| aralia/isp9603 | 110 ms | 1.17 ms | 0.207 ms | 0.338 ms | 0.571 ms | 0.435 ms |
| aralia/isp9606 | 65 ms | 0.079 ms | 0.012 ms | 0.044 ms | 0.100 ms | 0.170 ms |
| aralia/jbd9601 | 1.07 s | 73 ms | 45 ms | 58 ms | 53 ms | 70 ms |
| coyan_gen/coyan_random_1 | 133 ms | 1.42 ms | 0.023 ms | 0.043 ms | 0.116 ms | 0.214 ms |
| coyan_gen/coyan_random_2 | 97 ms | 0.056 ms | 0.018 ms | 0.042 ms | 0.098 ms | 0.188 ms |
| coyan_gen/coyan_random_21 | 10.02 s | 402 ms | 126 ms | 290 ms | 273 ms | 251 ms |
| coyan_gen/coyan_random_25 | 12.63 s | 1.71 s | 195 ms | 360 ms | 271 ms | 254 ms |
| coyan_gen/coyan_random_26 | 20.39 s | 1.90 s | 565 ms | 1.03 s | 1.11 s | 1.15 s |
| coyan_gen/coyan_random_27 | 20.93 s | 1.31 s | 384 ms | 776 ms | 822 ms | 903 ms |
| coyan_gen/coyan_random_28 | timeout | 1.30 s | 811 ms | 1.61 s | 1.32 s | 1.58 s |
| coyan_gen/coyan_random_29 | 1.66 s | 46 ms | 1.05 ms | 1.62 ms | 3.93 ms | 2.68 ms |
| coyan_gen/coyan_random_30 | 20.74 s | 590 ms | 273 ms | 563 ms | 482 ms | 500 ms |
| coyan_gen/coyan_random_31 | 2.22 s | 39 ms | 2.92 ms | 3.35 ms | 5.48 ms | 6.17 ms |
| coyan_gen/coyan_random_32 | 1.54 s | 42 ms | 0.852 ms | 1.02 ms | 1.87 ms | 1.54 ms |
| coyan_gen/coyan_random_33 | 1.66 s | 112 ms | 2.24 ms | 2.28 ms | 4.02 ms | 3.51 ms |
| coyan_gen/coyan_random_34 | 3.04 s | 163 ms | 1.81 ms | 2.33 ms | 13 ms | 4.27 ms |
| coyan_gen/coyan_random_35 | 1.87 s | 62 ms | 0.638 ms | 1.02 ms | 1.66 ms | 2.13 ms |
| coyan_gen/coyan_random_6 | 335 ms | 0.566 ms | 0.103 ms | 0.250 ms | 0.368 ms | 0.353 ms |
| coyan_gen/coyan_random_7 | 322 ms | 0.872 ms | 0.132 ms | 0.292 ms | 0.492 ms | 0.448 ms |
| ffort/lstf | 16 ms | 0.030 ms | 0.003 ms | 0.005 ms | 0.211 ms | 0.143 ms |
| ffort/sms_a4 | 15 ms | 0.007 ms | 0.002 ms | 0.007 ms | 0.070 ms | 0.147 ms |
| ffort/sms_a7 | 16 ms | 0.007 ms | 0.002 ms | 0.004 ms | 0.071 ms | 0.163 ms |
| openpra-1to50k/ft-openpsa-30000Gates | timeout | 3.28 ms | 1.64 ms | 1.93 ms | 6.05 ms | 5.52 ms |
| openpra-1to50k/ft-openpsa-40000Gates | timeout | 5.50 ms | 2.03 ms | 2.97 ms | 8.50 ms | 7.35 ms |
| openpra-1to50k/ft-openpsa-50000Gates | timeout | 3.94 ms | 2.55 ms | 8.47 ms | 9.82 ms | 9.18 ms |
| openpra-1to5k/ft-openpsa-3000Gates | 4.38 s | 0.626 ms | 0.161 ms | 0.194 ms | 0.921 ms | 0.648 ms |
| openpra-1to5k/ft-openpsa-4000Gates | 5.80 s | 0.451 ms | 0.205 ms | 0.236 ms | 1.07 ms | 1.47 ms |
| openpra-1to5k/ft-openpsa-5000Gates | 7.37 s | 0.488 ms | 0.268 ms | 0.315 ms | 1.34 ms | 1.20 ms |
| openpra-1to5k/ft-openpsa-900Gates | 1.42 s | 0.102 ms | 0.048 ms | 0.067 ms | 0.217 ms | 0.286 ms |
| openpra-ccf/BE_750_1 | 17.15 s | 279 ms | 206 ms | 11.62 s | 163 ms | 711 ms |
| random_scram/random_138 | 161 ms | 0.369 ms | 0.068 ms | 0.122 ms | 0.243 ms | 0.290 ms |
| random_scram/random_144 | 105 ms | 1.29 ms | 0.205 ms | 0.307 ms | 0.423 ms | 0.363 ms |
| random_scram/random_145 | 162 ms | 0.545 ms | 0.074 ms | 0.141 ms | 0.218 ms | 0.272 ms |
| random_scram/random_146 | 120 ms | 1.92 ms | 0.244 ms | 0.371 ms | 0.427 ms | 0.390 ms |
| random_scram/random_148 | 195 ms | 0.634 ms | 0.058 ms | 0.117 ms | 0.226 ms | 0.267 ms |
| random_scram/random_175 | 109 ms | 0.109 ms | 0.023 ms | 0.050 ms | 0.125 ms | 0.190 ms |
| random_scram/random_178 | 102 ms | 0.599 ms | 0.128 ms | 0.247 ms | 0.387 ms | 0.329 ms |
| random_scram/random_179 | 121 ms | 0.355 ms | 0.065 ms | 0.105 ms | 0.190 ms | 0.261 ms |
| random_scram/random_181 | 143 ms | 1.29 ms | 0.154 ms | 0.298 ms | 0.426 ms | 0.355 ms |
| random_scram/random_184 | 115 ms | 0.402 ms | 0.085 ms | 0.130 ms | 0.220 ms | 0.258 ms |
| random_scram/random_186 | 114 ms | 0.283 ms | 0.083 ms | 0.151 ms | 0.226 ms | 0.264 ms |
| random_scram/random_197 | 136 ms | 0.371 ms | 0.091 ms | 0.149 ms | 0.251 ms | 0.261 ms |
| random_scram/random_198 | 131 ms | 0.357 ms | 0.038 ms | 0.111 ms | 0.157 ms | 0.213 ms |
| random_scram/random_202 | 170 ms | 0.484 ms | 0.136 ms | 0.244 ms | 0.312 ms | 0.294 ms |
| random_scram/random_224 | 109 ms | 0.658 ms | 0.174 ms | 0.293 ms | 0.443 ms | 0.357 ms |
| random_scram/random_239 | 114 ms | 0.298 ms | 0.061 ms | 0.107 ms | 0.178 ms | 0.231 ms |
| random_scram/random_248 | 146 ms | 0.464 ms | 0.084 ms | 0.223 ms | 0.235 ms | 0.274 ms |
| random_scram_prob/random_127 | 862 ms | 130 ms | 19 ms | 58 ms | 24 ms | 48 ms |
| random_scram_prob/random_132 | 2.45 s | 445 ms | 366 ms | 1.13 s | 317 ms | 1.27 s |
| random_scram_prob/random_137 | 7.06 s | 1.80 s | 459 ms | 796 ms | 457 ms | 1.05 s |
| random_scram_prob/random_139 | 1.99 s | 966 ms | 149 ms | 275 ms | 165 ms | 300 ms |
| random_scram_prob/random_140 | 8.14 s | 1.10 s | 929 ms | 1.18 s | 929 ms | 1.72 s |
| random_scram_prob/random_144 | 1.17 s | 1.10 s | 132 ms | 181 ms | 137 ms | 265 ms |
| random_scram_prob/random_151 | 2.07 s | 424 ms | 96 ms | 148 ms | 88 ms | 237 ms |
| random_scram_prob/random_152 | 321 ms | 3.55 ms | 0.245 ms | 0.399 ms | 0.649 ms | 0.502 ms |
| scram_gen/random_scram_1 | 160 ms | 0.135 ms | 0.029 ms | 0.055 ms | 0.159 ms | 0.228 ms |
| scram_gen/random_scram_15 | 506 ms | 25 ms | 1.22 ms | 1.54 ms | 2.32 ms | 1.64 ms |
| scram_gen/random_scram_16 | 392 ms | 38 ms | 5.29 ms | 6.48 ms | 9.06 ms | 8.03 ms |
| scram_gen/random_scram_18 | 243 ms | 25 ms | 4.25 ms | 5.92 ms | 7.59 ms | 8.61 ms |
| scram_gen/random_scram_19 | 110 ms | 0.750 ms | 0.078 ms | 0.197 ms | 0.271 ms | 0.275 ms |
| scram_gen/random_scram_20 | 328 ms | 25 ms | 3.08 ms | 5.79 ms | 8.31 ms | 11 ms |
| scram_gen/random_scram_24 | 3.61 s | 750 ms | 560 ms | 898 ms | 471 ms | 1.32 s |
| scram_gen/random_scram_25 | 911 ms | 131 ms | 30 ms | 49 ms | 31 ms | 43 ms |
| wang/ft963 | 543 ms | 1.20 ms | 0.067 ms | 0.131 ms | 0.281 ms | 0.296 ms |
