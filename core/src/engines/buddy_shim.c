/* VibeFTA — thin C layer over BuDDy's documented C API (bdd.h), so that the C++ adapter does not
 * see BuDDy's C++ wrapper classes. docs/ENGINES.md. */
#include <setjmp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

#include "bdd.h"

static int vb_error = 0;
static int vb_running = 0;

/* An error (e.g. BDD_NODENUM, the node budget) leaves the operation by longjmp: BuDDy would
 * otherwise continue the recursion with node 0 for every new node and without useful cache entries,
 * which can take exponential time. The manager is re-initialised (bdd_done/bdd_init) afterwards. */
static jmp_buf vb_jmp;
static int vb_in_op = 0;
static void vb_errhandler(int e) {
  if (!vb_error) vb_error = e;
  if (vb_in_op) {
    vb_in_op = 0;
    longjmp(vb_jmp, 1);
  }
}
#define VB_OP(expr)                  \
  do {                               \
    if (setjmp(vb_jmp)) return 0;    \
    vb_in_op = 1;                    \
    int vb_r = (expr);               \
    vb_in_op = 0;                    \
    return vb_r;                     \
  } while (0)

static void vb_gbc_debug(int pre, bddGbcStat* st) {
  if (!pre) fprintf(stderr, "buddy gc #%d: %d nodes, %d free\n", st->num, st->nodes, st->freenodes);
}

int vibefta_buddy_init(int nodes, int cache, int maxnodes, int nvars) {
  if (vb_running) bdd_done();
  vb_error = 0;
  int rc = bdd_init(nodes, cache);
  if (rc != 0) return rc;
  vb_running = 1;
  bdd_error_hook(vb_errhandler);
  bdd_gbc_hook(getenv("VIBEFTA_BUDDY_DEBUG") ? vb_gbc_debug : NULL); /* silent unless debugging */
  bdd_setmaxnodenum(maxnodes);
  bdd_setmaxincrease(maxnodes); /* plain doubling up to the maximum */
  /* operator caches as large as the node table (as the own package: AND cache ~ nodes); with
   * BuDDy's small fixed caches (or ratio 4) cea9601 does not finish in 10 minutes (4 s with 1) */
  bdd_setcacheratio(getenv("VIBEFTA_BUDDY_CACHERATIO") ? atoi(getenv("VIBEFTA_BUDDY_CACHERATIO")) : 1);
  bdd_autoreorder(BDD_REORDER_NONE);
  bdd_setvarnum(nvars > 0 ? nvars : 1); /* bdd_done() after zero variables frees twice */
  rc = vb_error;
  vb_error = 0;
  return rc;
}
void vibefta_buddy_done(void) {
  if (vb_running) bdd_done();
  vb_running = 0;
}
int vibefta_buddy_error(void) { return vb_error; }
const char* vibefta_buddy_errstring(int e) { return bdd_errstring(e); }
int vibefta_buddy_true(void) { return bddtrue; }
int vibefta_buddy_false(void) { return bddfalse; }
int vibefta_buddy_ithvar(int v) { VB_OP(bdd_ithvar(v)); }
int vibefta_buddy_not(int f) { VB_OP(bdd_not(f)); }
int vibefta_buddy_and(int f, int g) { VB_OP(bdd_apply(f, g, bddop_and)); }
int vibefta_buddy_or(int f, int g) { VB_OP(bdd_apply(f, g, bddop_or)); }
int vibefta_buddy_xor(int f, int g) { VB_OP(bdd_apply(f, g, bddop_xor)); }
int vibefta_buddy_ite(int f, int g, int h) { VB_OP(bdd_ite(f, g, h)); }
void vibefta_buddy_addref(int f) { bdd_addref(f); }
void vibefta_buddy_delref(int f) { bdd_delref(f); }
int vibefta_buddy_level(int f) { return bdd_var2level(bdd_var(f)); }
int vibefta_buddy_low(int f) { return bdd_low(f); }
int vibefta_buddy_high(int f) { return bdd_high(f); }
int vibefta_buddy_nodenum(void) { return bdd_getnodenum(); }
