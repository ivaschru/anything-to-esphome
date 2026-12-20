// Exercise the actual scheduler and returned-session decision with no
// device, timers, privileged system calls or real hardware ownership.
#include "core_reboot_flow.h"
#include <cassert>

using namespace cgs1_supervisor;
using Target=CoreRebootTarget;
enum class Phase {IDLE,QUEUED,WAIT_PREPARED,WAIT_ACQUIRED,NATIVE,WAIT_STOCK,REOPEN,RETURNED,REFUSED};
struct Coordinator {
  Phase state=Phase::RETURNED;
  bool owned=true,quiet=true;
  Phase phase() const{return state;}
  bool acquired() const{return owned;}
  bool quiescent_for_new_session() const{return quiet;}
};
struct Backend {
  Coordinator coordinator;
  std::string boot="abcd1234abcd1234",stage=boot,reset;
  bool saved=true,ota_idle=true,activate=false;
  unsigned restarts=0;
  Target target() const {
    if(!ota_idle)return Target::NONE;
    if(activate)return Target::ACTIVATE;
    return stock_reboot_target(coordinator,boot,stage,reset,saved);
  }
  void restart(){++restarts;}
};

int main() {
  // The old native job is still in memory when display handoff failed.
  // Waiting alone does nothing. Only an explicit request queues a restart.
  {
    Backend b;
    CoreRebootFlow<Backend> f(b);
    f.poll(600000);
    assert(!f.requested() && b.restarts==0);
    assert(!f.request(0) && f.request(600001) && !f.request(600002));
    f.poll(600500);
    assert(!f.consumed() && b.restarts==0);
    f.poll(600501);
    f.poll(900000);
    assert(f.consumed() && b.restarts==1 && !f.request(900001));
  }
  for(auto phase:{Phase::IDLE,Phase::QUEUED,Phase::WAIT_PREPARED,Phase::WAIT_ACQUIRED,
                  Phase::NATIVE,Phase::WAIT_STOCK,Phase::REOPEN,Phase::REFUSED}) {
    Backend b;
    b.coordinator.state=phase;
    CoreRebootFlow<Backend> f(b);
    assert(!f.request(1));
    f.poll(86400000);
    assert(!f.request(86400001) && !b.restarts);
  }
  {
    Backend b;
    b.saved=false;
    assert(b.target()==Target::NONE);
    b.saved=true;b.coordinator.owned=false;
    assert(b.target()==Target::NONE);
    b.coordinator.owned=true;b.coordinator.quiet=false;
    assert(b.target()==Target::NONE);
    b.coordinator.quiet=true;b.stage="1111111111111111";
    assert(b.target()==Target::NONE);
    b.stage.clear();b.boot.clear();
    assert(b.target()==Target::NONE);
  }
  // A session reset during the ACK window invalidates that request even
  // if both states independently allow recovery. No stale requests survive.
  {
    Backend b;
    CoreRebootFlow<Backend> f(b);
    assert(f.request(1));
    b.coordinator.state=Phase::IDLE;b.stage.clear();b.saved=false;
    b.reset="1111111111111111";
    assert(b.target()==Target::NONE);
    b.reset=b.boot;
    assert(b.target()==Target::RESET_STOCK);
    f.poll(501);
    assert(!f.requested() && !b.restarts);
    b.stage="2222222222222222";
    assert(!f.request(600));
    b.stage.clear();
    assert(f.request(700));
    f.poll(1200);
    assert(b.restarts==1);
  }
  {
    Backend b;
    CoreRebootFlow<Backend> f(b);
    b.ota_idle=false;
    assert(!f.request(1));
    b.ota_idle=true;
    assert(f.request(2));
    b.ota_idle=false;
    f.poll(502);
    b.ota_idle=true;
    f.poll(3600000);
    assert(!b.restarts && !f.requested());
    assert(f.request(3600001));
    b.activate=true;
    f.poll(3600501);
    assert(!b.restarts);
  }
  // Native activation retains its original admission and one-shot semantics.
  assert(core_reboot_scheduler_ready(FullBootState::DISABLED,""));
  assert(core_reboot_scheduler_ready(FullBootState::REFUSED,"boot_attempt_already_consumed"));
  assert(!core_reboot_scheduler_ready(FullBootState::QUEUED,""));
  assert(!core_reboot_scheduler_ready(FullBootState::STAGING,""));
  assert(!core_reboot_display_ready("display_handoff_refused"));
  for(bool changed:{false,true}) {
    Backend b;b.activate=true;
    CoreRebootFlow<Backend> f(b);
    assert(f.request(100));
    if(changed)b.activate=false;
    f.poll(600);
    assert(f.consumed() && b.restarts==(changed?0u:1u) && !f.request(601));
  }
}
