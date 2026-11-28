/* Link-time stub for PaToH (closed-source, x86-64-only binary library that d4v2 expects in
 * 3rdParty/patoh/libpatoh.a but does not ship). d4 calls PaToH only with
 * --partialOrder-heuristic-tree-decomposition tree-partition; the default (tree-width via FlowCutter)
 * never calls it. If it is ever called, d4 aborts loudly instead of computing anything. */
#include <stdio.h>
#include <stdlib.h>
#include "patoh.h"
static void die(void) { fputs("PaToH stub called: PaToH is not available in this build\n", stderr); abort(); }
int PaToH_Initialize_Parameters(PPaToH_Parameters a, int b, int c) { die(); return 0; }
int PaToH_Alloc(PPaToH_Parameters a, int b, int c, int d, int *e, int *f, int *g, int *h) { die(); return 0; }
int PaToH_Free(void) { die(); return 0; }
int PaToH_Part(PPaToH_Parameters a, int b, int c, int d, int e, int *f, int *g, int *h, int *i, float *j,
               int *k, int *l, int *m) { die(); return 0; }
