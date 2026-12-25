# Benchmark results

Written by `bench/run.sh` on 2026-12-25; rerun it rather than editing
this file. `bench/README.md` explains the workloads, the method and how to
read these numbers.

- **Machine:** Intel(R) Core(TM) i7 CPU 920 @ 2.67GHz, 4 cores, in a VMware virtual machine, Ubuntu 22.04.5 LTS, Linux 6.8.0-149-generic
- **C compilers for `cobc`:** `gcc-15`: gcc-15 (GCC) 15.2.0; `clang-21`: Ubuntu clang version 21.1.8 (++20251221032842+2078da43e25a-1~exp1~20251221153008.77)
- **Rust:** rustc 1.98.1 (48a229cea 2026-09-01)
- **Runs:** 9 per program. Times are the median, with the fastest and slowest in brackets.

## Against Rust with overflow checks

D-0309: a decided program (every workload here is one) is to be as fast as Rust
with comparable runtime checks, or faster. Each `cobc` build divided by
"Rust, overflow checks": 1.00 or less meets the goal.

| Workload | `cobc` (gcc-15), time | `cobc` (gcc-15), instructions | `cobc` (clang-21), time | `cobc` (clang-21), instructions |
|---|---|---|---|---|
| `bench` | 0.99 | 0.89 | 0.99 | 0.91 |
| `sieve` | 0.97 | 0.97 | 0.97 | 1.00 |
| `sieve_fn` | 1.00 | 1.07 | 0.97 | 1.00 |
| `collatz` | 0.81 | 0.80 | 0.84 | 0.80 |
| `collatz_wrapping` | 1.43 | 0.52 | 1.11 | 1.00 |
| `strings` | 0.43 | 0.40 | 0.42 | 0.41 |
| `records` | 1.02 | 1.12 | 0.96 | 1.00 |
| `tree` | 0.90 | 0.56 | 0.90 | 0.63 |
| `hashcount` | 0.44 | 0.25 | 0.41 | 0.28 |
| `hashmap` | 0.80 | 0.45 | 0.79 | 0.42 |

## Time

| Workload | `cobc` (gcc-15) | `cobc` (clang-21) | Rust | Rust, overflow checks |
|---|---|---|---|---|
| `bench` | 1.953 s (1.861–2.019) | 1.958 s (1.848–2.032) | 1.624 s (1.575–1.686) | 1.974 s (1.949–2.114) |
| `sieve` | 1.479 s (1.419–1.527) | 1.467 s (1.391–1.486) | 1.398 s (1.302–1.439) | 1.519 s (1.402–1.564) |
| `sieve_fn` | 1.622 s (1.544–1.716) | 1.582 s (1.526–1.695) | 1.474 s (1.408–1.615) | 1.626 s (1.560–1.687) |
| `collatz` | 0.450 s (0.449–0.453) | 0.466 s (0.461–0.468) | 0.256 s (0.255–0.259) | 0.557 s (0.556–0.561) |
| `collatz_wrapping` | 0.368 s (0.366–0.369) | 0.285 s (0.283–0.287) | 0.257 s (0.256–0.259) | 0.257 s (0.255–0.259) |
| `strings` | 0.204 s (0.202–0.207) | 0.202 s (0.201–0.207) | 0.461 s (0.455–0.485) | 0.478 s (0.458–0.499) |
| `records` | 0.511 s (0.507–0.513) | 0.484 s (0.482–0.489) | 0.496 s (0.492–0.499) | 0.502 s (0.500–0.504) |
| `tree` | 0.195 s (0.193–0.204) | 0.195 s (0.191–0.201) | 0.209 s (0.204–0.221) | 0.217 s (0.212–0.225) |
| `hashcount` | 0.164 s (0.161–0.167) | 0.151 s (0.149–0.156) | 0.369 s (0.367–0.374) | 0.369 s (0.362–0.494) |
| `hashmap` | 0.963 s (0.901–0.975) | 0.944 s (0.892–0.971) | 1.343 s (1.318–1.361) | 1.200 s (1.175–1.217) |

## Instructions executed

User space, counted by `perf`.

| Workload | `cobc` (gcc-15) | `cobc` (clang-21) | Rust | Rust, overflow checks |
|---|---|---|---|---|
| `bench` | 2,554,960,244 | 2,597,487,860 | 2,606,615,967 | 2,867,200,776 |
| `sieve` | 1,493,095,863 | 1,535,623,561 | 1,411,702,422 | 1,541,468,769 |
| `sieve_fn` | 2,282,191,694 | 2,132,190,747 | 2,200,809,294 | 2,138,022,647 |
| `collatz` | 1,061,071,040 | 1,061,073,579 | 1,194,206,578 | 1,325,030,910 |
| `collatz_wrapping` | 621,382,010 | 1,195,118,720 | 1,194,206,956 | 1,194,207,185 |
| `strings` | 492,439,723 | 493,936,586 | 1,212,505,579 | 1,216,761,868 |
| `records` | 3,801,095,538 | 3,401,363,901 | 3,001,058,247 | 3,401,137,866 |
| `tree` | 134,453,965 | 149,161,411 | 235,799,286 | 238,238,394 |
| `hashcount` | 545,936,776 | 593,978,462 | 2,139,229,488 | 2,143,146,351 |
| `hashmap` | 1,061,459,945 | 981,856,062 | 2,539,406,223 | 2,342,425,226 |

## Branch mispredictions

User space, counted by `perf`.

| Workload | `cobc` (gcc-15) | `cobc` (clang-21) | Rust | Rust, overflow checks |
|---|---|---|---|---|
| `bench` | 48,596,117 | 49,582,946 | 1,230,720 | 56,811,914 |
| `sieve` | 7,220,087 | 7,829,326 | 172,643 | 6,951,912 |
| `sieve_fn` | 7,357,713 | 7,916,513 | 163,309 | 6,984,949 |
| `collatz` | 39,736,641 | 41,605,462 | 1,067,166 | 49,869,972 |
| `collatz_wrapping` | 40,393,806 | 1,071,282 | 1,065,788 | 1,067,465 |
| `strings` | 1,564,614 | 1,514,688 | 788,831 | 773,001 |
| `records` | 168,912 | 168,542 | 168,547 | 170,413 |
| `tree` | 7,787,828 | 7,807,245 | 7,676,637 | 7,650,117 |
| `hashcount` | 1,986,461 | 1,981,768 | 1,094,261 | 1,088,913 |
| `hashmap` | 8,443,936 | 8,583,576 | 2,633,403 | 2,664,922 |
