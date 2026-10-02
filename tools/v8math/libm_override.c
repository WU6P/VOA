/* Override libm with V8's ieee754 (fdlibm) so the Fortran oracle uses the
   same transcendental functions as node's Math.*.  pow is NOT overridden:
   node's Math.pow is the platform libm pow (verified bit-for-bit). */
double v8_sin(double),v8_cos(double),v8_tan(double),v8_asin(double),v8_acos(double),
       v8_atan(double),v8_atan2(double,double),v8_exp(double),v8_log(double),v8_log10(double);
double sin(double x){return v8_sin(x);}
double cos(double x){return v8_cos(x);}
double tan(double x){return v8_tan(x);}
double asin(double x){return v8_asin(x);}
double acos(double x){return v8_acos(x);}
double atan(double x){return v8_atan(x);}
double atan2(double y,double x){return v8_atan2(y,x);}
double exp(double x){return v8_exp(x);}
double log(double x){return v8_log(x);}
double log10(double x){return v8_log10(x);}
/* GCC folds sin(x),cos(x) pairs into cexpi(x) == cexp(0+ix) on Darwin
   (no sincos), which would bypass the overrides above.  Same formula as the
   JS engine: exp(re)*(cos(im) + i sin(im)); exp(0) == 1 exactly. */
#include <complex.h>
double complex cexp(double complex z){
  double e = v8_exp(creal(z));
  return CMPLX(e * v8_cos(cimag(z)), e * v8_sin(cimag(z)));
}
