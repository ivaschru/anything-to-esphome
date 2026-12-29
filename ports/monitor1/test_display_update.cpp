#include "display_handoff_settle.h"
#include <cassert>
#include <vector>

// Exercise the same decision used on /proc snapshots without touching DRM
// or signalling a real process. Even a verified client must block takeover.
struct Process { std::string executable; };
struct Owner { Process process; };
int main() {
  using namespace cgs1_net_trial;
  const Owner stock{{"stock"}}, publisher{{"publisher"}}, client{{"miio"}}, unknown{{"other"}};
  auto classify=[](std::vector<Owner> owners) {
    return classify_display_owners(owners,[](const Process &p) {
      return p.executable=="stock" || p.executable=="publisher";
    },"miio");
  };
  int checks=0;
  auto verified=[&](){++checks;return true;};
  assert(stock_display_ready(classify({stock,publisher}),verified));
  assert(checks==0);
  const auto inherited=classify({stock,client,publisher});
  assert(inherited=="inherited_miio_drm_cleanup_required");
  assert(stock_display_ready(inherited,verified));
  assert(!stock_display_ready(inherited,[](){return false;}));
  for(const auto &failure:{classify({stock,client,unknown}),classify({stock,unknown,client}),
                           classify({stock,client,client}),std::string("display_inventory_incomplete"),
                           std::string("stock_changed_during_display_inspection")})
    assert(!stock_display_ready(failure,verified));
  assert(checks==1);
  // A brief unknown child can exit, but the new inventory still exposes
  // the surviving inherited descriptor to the strict launch path.
  unsigned reads=0;
  const auto settled=settle_display_handoff([&](){
    return ++reads==1?classify({stock,client,unknown}):classify({stock,client});
  },[](){return true;},[](){return 100u;},[](){});
  assert(reads==2 && settled==inherited);
}
