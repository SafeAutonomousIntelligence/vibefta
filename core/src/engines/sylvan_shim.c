/* VibeFTA — thin C layer over Sylvan 1.9.4 / Lace 1.5.3 (documented API: sylvan.h, sylvan_common.h,
 * plus the table and cache size accessors of sylvan_int.h used by Sylvan's own resize hooks).
 * docs/ENGINES.md.
 *
 * - The whole module build runs inside one Lace task (vibefta_sylvan_run), so that every Sylvan
 *   operation is a direct call on worker 0 (RUN from a worker does not hand the task over).
 * - Roots for garbage collection come from the C++ adapter's handle table (mark callback).
 * - The main GC hook is Sylvan's "normal resize" heuristic (double the table and the cache when more
 *   than half of the table is marked), extended to record the number of live (marked) nodes, which
 *   the adapter compares with the node budget, and to resize the tables on reset. */
#include <stdint.h>

#include "sylvan.h"
#include "sylvan_int.h"

/* implemented by the C++ adapter (sylvan.cpp) */
const uint64_t* vibefta_sylvan_roots(size_t* n);

static size_t vb_live_after_gc = 0;
static uint64_t vb_gc_count = 0;
static size_t vb_target_table = 0, vb_target_cache = 0; /* != 0: set these sizes in the next GC */

VOID_TASK_0(vibefta_mark) {
  size_t n = 0;
  const uint64_t* r = vibefta_sylvan_roots(&n);
  for (size_t i = 0; i < n; ++i) CALL(mtbdd_gc_mark_rec, r[i]);
}

VOID_TASK_0(vibefta_main_hook) {
  size_t size = llmsset_get_size(nodes);
  size_t marked = CALL(llmsset_count_marked, nodes);
  vb_live_after_gc = marked;
  vb_gc_count++;
  if (vb_target_table) {
    size_t t = vb_target_table, c = vb_target_cache;
    if (t > llmsset_get_max_size(nodes)) t = llmsset_get_max_size(nodes);
    if (c > cache_getmaxsize()) c = cache_getmaxsize();
    llmsset_set_size(nodes, t);
    cache_setsize(c);
    vb_target_table = vb_target_cache = 0;
    return;
  }
  /* sylvan_gc_normal_resize */
  size_t max = llmsset_get_max_size(nodes);
  if (size < max && marked * 2 > size) {
    size_t ns = size * 2;
    if (ns > max) ns = max;
    llmsset_set_size(nodes, ns);
    size_t cs = cache_getsize(), cmax = cache_getmaxsize();
    if (cs < cmax) {
      cs *= 2;
      if (cs > cmax) cs = cmax;
      cache_setsize(cs);
    }
  }
}

void vibefta_sylvan_start(unsigned workers, size_t table_min, size_t table_max, size_t cache_min, size_t cache_max) {
  lace_start(workers, 0);
  sylvan_set_sizes(table_min, table_max, cache_min, cache_max);
  sylvan_init_package();
  sylvan_init_bdd();
  sylvan_gc_add_mark(TASK(vibefta_mark));
  sylvan_gc_hook_main(TASK(vibefta_main_hook));
}

void vibefta_sylvan_stop(void) {
  sylvan_quit();
  lace_stop();
}

typedef void (*vibefta_fn)(void*);
VOID_TASK_2(vibefta_call, vibefta_fn, fn, void*, ctx) { fn(ctx); }
void vibefta_sylvan_run(vibefta_fn fn, void* ctx) { RUN(vibefta_call, fn, ctx); }

/* GC with new table and cache sizes (call from inside vibefta_sylvan_run) */
void vibefta_sylvan_resize(size_t table, size_t cache) {
  vb_target_table = table;
  vb_target_cache = cache;
  sylvan_gc();
  vb_target_table = vb_target_cache = 0;
}
size_t vibefta_sylvan_live_after_gc(void) { return vb_live_after_gc; }
uint64_t vibefta_sylvan_gc_count(void) { return vb_gc_count; }
size_t vibefta_sylvan_table_size(void) { return llmsset_get_size(nodes); }

uint64_t vibefta_sylvan_true(void) { return sylvan_true; }
uint64_t vibefta_sylvan_false(void) { return sylvan_false; }
uint64_t vibefta_sylvan_ithvar(uint32_t v) { return sylvan_ithvar(v); }
uint64_t vibefta_sylvan_not(uint64_t f) { return sylvan_not(f); }
uint64_t vibefta_sylvan_and(uint64_t f, uint64_t g) { return sylvan_and(f, g); }
uint64_t vibefta_sylvan_or(uint64_t f, uint64_t g) { return sylvan_or(f, g); }
uint64_t vibefta_sylvan_xor(uint64_t f, uint64_t g) { return sylvan_xor(f, g); }
uint64_t vibefta_sylvan_ite(uint64_t f, uint64_t g, uint64_t h) { return sylvan_ite(f, g, h); }
uint32_t vibefta_sylvan_var(uint64_t f) { return sylvan_var(f); }
uint64_t vibefta_sylvan_low(uint64_t f) { return sylvan_low(f); }
uint64_t vibefta_sylvan_high(uint64_t f) { return sylvan_high(f); }
size_t vibefta_sylvan_filled(void) { return llmsset_count_marked(nodes); }
