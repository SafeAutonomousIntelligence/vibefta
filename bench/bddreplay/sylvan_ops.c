/* Replay driver for Sylvan 1.9.4 / Lace 1.5.3: the part written in C (Lace task macros and
 * Sylvan's C API are C11). docs/BDD_TRACES.md. The whole operation loop runs inside one Lace task
 * (as in bdd-benchmark), so every Sylvan call is a direct call on the worker; references with
 * sylvan_ref / sylvan_deref (Sylvan's reference table, the roots of its garbage collection). */
#include <stdint.h>
#include <stdio.h>

#include "sylvan.h"
#include "sylvan_int.h" /* llmsset_get_size(nodes): final table size, reported only */

/* must match replay::Ins (trace.hpp): uint8 op, then four uint32 */
typedef struct {
  uint8_t op;
  uint32_t r, a, b, c;
} vb_ins;
enum { VAR, CONST, NOT, AND, OR, XOR, ITE, FREE };

void vb_sylvan_start(unsigned workers, size_t dqsize, int use_limits, size_t a, size_t b, size_t c, size_t d) {
  lace_start(workers, dqsize);
  if (use_limits) sylvan_set_limits(a, (int)b, (int)c); /* memory cap, table ratio, initial ratio */
  else sylvan_set_sizes(a, b, c, d);
  sylvan_init_package();
  sylvan_init_bdd();
}

void vb_sylvan_stop(void) {
  sylvan_quit();
  lace_stop();
}

TASK_3(int, vb_replay_task, const vb_ins*, ops, size_t, n, uint64_t*, val) {
  for (size_t i = 0; i < n; ++i) {
    const vb_ins* x = &ops[i];
    BDD r;
    switch (x->op) {
      case VAR: r = sylvan_ithvar(x->a); break;
      case CONST: r = x->a ? sylvan_true : sylvan_false; break;
      case NOT: r = sylvan_not(val[x->a]); break;
      case AND: r = sylvan_and(val[x->a], val[x->b]); break;
      case OR: r = sylvan_or(val[x->a], val[x->b]); break;
      case XOR: r = sylvan_xor(val[x->a], val[x->b]); break;
      case ITE: r = sylvan_ite(val[x->a], val[x->b], val[x->c]); break;
      default: sylvan_deref(val[x->a]); continue; /* FREE */
    }
    sylvan_ref(r);
    val[x->r] = r;
  }
  return 0;
}

void vb_sylvan_replay(const void* ops, size_t n, uint64_t* val) { RUN(vb_replay_task, (const vb_ins*)ops, n, val); }

/* node access for the (untimed) verification */
uint64_t vb_sylvan_true(void) { return sylvan_true; }
uint64_t vb_sylvan_false(void) { return sylvan_false; }
uint32_t vb_sylvan_var(uint64_t f) { return sylvan_var(f); }
uint64_t vb_sylvan_low(uint64_t f) { return sylvan_low(f); }
uint64_t vb_sylvan_high(uint64_t f) { return sylvan_high(f); }
uint64_t vb_sylvan_complement(void) { return sylvan_complement; }
size_t vb_sylvan_table_size(void) { return llmsset_get_size(nodes); }
