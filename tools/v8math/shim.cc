#include "src/base/ieee754.h"
namespace I = v8::base::ieee754;
extern "C" {
double v8_sin(double x){return I::sin(x);}
double v8_cos(double x){return I::cos(x);}
double v8_tan(double x){return I::tan(x);}
double v8_asin(double x){return I::asin(x);}
double v8_acos(double x){return I::acos(x);}
double v8_atan(double x){return I::atan(x);}
double v8_atan2(double y,double x){return I::atan2(y,x);}
double v8_exp(double x){return I::exp(x);}
double v8_log(double x){return I::log(x);}
double v8_log10(double x){return I::log10(x);}
double v8_pow(double x,double y){return I::legacy::pow(x,y);}
}
