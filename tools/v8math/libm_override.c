/* Override libm with V8's ieee754 (fdlibm, built without FMA contraction)
   so the Fortran oracle uses exactly the functions of engine/libm.js, the
   JavaScript port of the same file.  pow is V8's legacy::pow, as in
   libm.js: the platform libm's pow differs from machine to machine. */
double v8_sin(double),v8_cos(double),v8_tan(double),v8_asin(double),v8_acos(double),
       v8_atan(double),v8_atan2(double,double),v8_exp(double),v8_log(double),v8_log10(double),
       v8_pow(double,double);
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
double pow(double x,double y){return v8_pow(x,y);}
/* GCC folds sin(x),cos(x) pairs into cexpi(x) == cexp(0+ix) on Darwin
   (no sincos), which would bypass the overrides above.  Same formula as the
   JS engine: exp(re)*(cos(im) + i sin(im)); exp(0) == 1 exactly. */
#include <complex.h>
double complex cexp(double complex z){
  double e = v8_exp(creal(z));
  return CMPLX(e * v8_cos(cimag(z)), e * v8_sin(cimag(z)));
}
/* CABS / CSQRT: platform libm algorithms are unspecified; the exact oracle
   uses these plain definitions, implemented identically in engine/cplx.js. */
#include <math.h>
double cabs(double complex z){ double a = creal(z), b = cimag(z); return sqrt(a*a + b*b); }
double complex csqrt(double complex z){
  double a = creal(z), b = cimag(z);
  if (a == 0.0 && b == 0.0) return CMPLX(0.0, b);
  double t = sqrt((fabs(a) + cabs(z)) * 0.5);
  if (a >= 0.0) return CMPLX(t, b / (2.0 * t));
  return CMPLX(fabs(b) / (2.0 * t), copysign(t, b));
}
