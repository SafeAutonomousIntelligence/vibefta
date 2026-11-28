/* mpq2dec: reads a rational "p/q" (or an integer "p") from stdin, as printed by Ganak on its
 * "c s exact arb frac" line, and prints it as a decimal with 20 significant digits.
 * The rational is exact; it is rounded once (to nearest) to a 256-bit MPFR float and then
 * printed with mpfr_printf (round to nearest), so the printed value is the exact rational
 * correctly rounded to 20 digits -- more than enough for Coyan, which parses it as an f64. */
#include <stdio.h>
#include <gmp.h>
#include <mpfr.h>

int main(void) {
  mpq_t q;
  mpfr_t r;
  mpq_init(q);
  if (mpq_inp_str(q, stdin, 10) == 0) { fprintf(stderr, "mpq2dec: cannot parse a rational\n"); return 1; }
  mpq_canonicalize(q);
  mpfr_init2(r, 256);
  mpfr_set_q(r, q, MPFR_RNDN);
  mpfr_printf("%.19Re\n", r);
  mpfr_clear(r);
  mpq_clear(q);
  return 0;
}
