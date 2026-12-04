#include <stdio.h>
#include <string.h>
#include <stdint.h>
double v8_sin(double),v8_cos(double),v8_tan(double),v8_asin(double),v8_acos(double),v8_atan(double),
 v8_atan2(double,double),v8_exp(double),v8_log(double),v8_log10(double),v8_pow(double,double);
/* V8 ieee754 (built by build.sh) as a filter, for tools/v8math/libm_golden.py:
   stdin: "fn xbits ybits" (hex), stdout: result bits (hex) */
int main(void){ char fn[16]; unsigned long long a,b,c; double x,y,r;
 while(scanf("%15s %llx %llx",fn,&a,&b)==3){ memcpy(&x,&a,8); memcpy(&y,&b,8);
  if(!strcmp(fn,"sin"))r=v8_sin(x); else if(!strcmp(fn,"cos"))r=v8_cos(x); else if(!strcmp(fn,"tan"))r=v8_tan(x);
  else if(!strcmp(fn,"asin"))r=v8_asin(x); else if(!strcmp(fn,"acos"))r=v8_acos(x); else if(!strcmp(fn,"atan"))r=v8_atan(x);
  else if(!strcmp(fn,"atan2"))r=v8_atan2(x,y); else if(!strcmp(fn,"exp"))r=v8_exp(x); else if(!strcmp(fn,"log"))r=v8_log(x);
  else if(!strcmp(fn,"log10"))r=v8_log10(x); else r=v8_pow(x,y);
  memcpy(&c,&r,8); printf("%016llx\n",c);} return 0; }
