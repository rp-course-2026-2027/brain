#pragma once
#include <array>
#include <algorithm>
#include <cmath>
namespace corridor_centering {
struct Line { double a, b; };
constexpr std::array<double,5> xs{-0.45,-0.225,0.0,0.225,0.45};
inline bool fit(const std::array<double,5>& ys, Line& l) {
  double xy=0, xx=0, y=0;
  for (size_t i=0;i<xs.size();++i) {xy+=xs[i]*ys[i]; xx+=xs[i]*xs[i]; y+=ys[i];}
  l={xy/xx,y/xs.size()};
  if(std::abs(l.a)>0.45) return false;
  for(size_t i=0;i<xs.size();++i) if(std::abs(ys[i]-l.a*xs[i]-l.b)>0.065) return false;
  return true;
}
struct Corridor {double a,b,width;};
inline bool detect(const std::array<double,5>& left,const std::array<double,5>& right,Corridor& out) {
  Line l{},r{};
  if(!fit(left,l)||!fit(right,r)||std::abs(l.a-r.a)>0.16) return false;
  const double a=(l.a+r.a)*0.5, b=(l.b+r.b)*0.5;
  const double width=(l.b-r.b)/std::hypot(1.0,a);
  if(width<0.56||width>1.0||l.b<=0||r.b>=0) return false;
  out={a,b,width}; return true;
}
inline double error(const Corridor& c,double x,double y) {return (y-c.a*x-c.b)/std::hypot(1.0,c.a);}
}
