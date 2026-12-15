#include "corridor_geometry.hpp"
#include <cassert>
int main(){using namespace corridor_centering; Corridor c{};
assert(detect({.25,.25,.25,.25,.25},{-.45,-.45,-.45,-.45,-.45},c));
assert(std::abs(c.b+.1)<1e-8); assert(std::abs(c.width-.7)<1e-8);
assert(!detect({.25,.25,.25,.25,.25},{-.85,-.85,-.85,-.85,-.85},c));
assert(!detect({.25,.25,.5,.25,.25},{-.45,-.45,-.45,-.45,-.45},c));
assert(!detect({.25,.25,.25,.25,.25},{-.55,-.5,-.45,-.4,-.35},c));
assert(detect({.26,.305,.35,.395,.44},{-.44,-.395,-.35,-.305,-.26},c));
assert(std::abs(error(c,0,0))<1e-8);
}
