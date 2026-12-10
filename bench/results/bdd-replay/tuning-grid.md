| library | grid point | build sum over 27 training trees | failed |
|---|---|---|---|
| buddy | nodes=8388608;ratio=4 **(chosen)** | 4.01 s | 0 |
| buddy | nodes=8388608;ratio=1 | 4.35 s | 0 |
| buddy | nodes=8388608;ratio=16 | 5.45 s | 0 |
| buddy | nodes=1048576;ratio=16 | 481.22 s | 4 |
| buddy | nodes=1048576;ratio=4 | 481.42 s | 4 |
| buddy | nodes=1048576;ratio=1 | 481.62 s | 4 |
| cudd | unique=4096;cache=1048576 **(chosen)** | 4.39 s | 0 |
| cudd | unique=4096;cache=262144 | 4.57 s | 0 |
| cudd | unique=4096;cache=4194304 | 4.75 s | 0 |
| cudd | unique=256;cache=1048576 | 4.86 s | 0 |
| cudd | unique=256;cache=4194304 | 4.91 s | 0 |
| cudd | unique=256;cache=262144 | 5.02 s | 0 |
| own | and_div=1;ite_div=8 **(chosen)** | 7.72 s | 0 |
| own | and_div=1;ite_div=4 | 7.91 s | 0 |
| own | and_div=2;ite_div=4 | 8.14 s | 0 |
| own | and_div=2;ite_div=8 | 8.29 s | 0 |
| own | and_div=2;ite_div=16 | 8.76 s | 0 |
| own | and_div=4;ite_div=8 | 126.39 s | 1 |
| oxidd | cache_ratio=64 **(chosen)** | 4.60 s | 0 |
| oxidd | cache_ratio=4 | 4.83 s | 0 |
| oxidd | cache_ratio=16 | 4.87 s | 0 |
| oxidd | cache_ratio=2 | 5.85 s | 0 |
| sylvan | ratio=1;initial=4 **(chosen)** | 8.99 s | 0 |
| sylvan | ratio=2;initial=4 | 9.03 s | 0 |
| sylvan | ratio=0;initial=4 | 9.52 s | 0 |
| sylvan | ratio=1;initial=10 | 10.25 s | 0 |
| sylvan | ratio=0;initial=10 | 10.84 s | 0 |
| sylvan | ratio=2;initial=10 | 128.10 s | 1 |
