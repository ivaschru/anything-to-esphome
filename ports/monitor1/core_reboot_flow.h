#pragma once

// A fixed appliance restart, queued after the API response. No command,
// executable, pathname, reboot flags or environment comes from the caller.
// An activation boots a verified enabled pair. A manual recovery after a
// completed return boots stock with that pair still disabled. Never change
// the destination between acknowledging the request and the Linux syscall.
#include <cstdint>
#include <string>
#include "full_boot_flow.h"
namespace cgs1_supervisor {
enum class CoreRebootTarget {NONE, ACTIVATE, RETURNED_STOCK, RESET_STOCK};

// The automatic launcher stays QUEUED for the rest of this Linux boot.
// Only its own completed return can turn that historical job into evidence
// for a restart. A timeout cannot tell us whether anyone still owns hardware.
template<class Coordinator>
CoreRebootTarget stock_reboot_target(const Coordinator &coordinator,const std::string &boot_job,
                                    const std::string &stage_job,const std::string &last_reset_job,
                                    bool return_saved) {
  using Phase=decltype(coordinator.phase());
  if(boot_job.empty())return CoreRebootTarget::NONE;
  if(coordinator.phase()==Phase::RETURNED && return_saved && stage_job==boot_job &&
      coordinator.acquired() && coordinator.quiescent_for_new_session())
    return CoreRebootTarget::RETURNED_STOCK;
  // new_session can also succeed before the following screen check fails.
  // Its receipt replaces the in-memory coordinator. A new upload, however,
  // owns its RAM until it finishes and must never be interrupted here.
  if(coordinator.phase()==Phase::IDLE && stage_job.empty() && last_reset_job==boot_job)
    return CoreRebootTarget::RESET_STOCK;
  return CoreRebootTarget::NONE;
}

inline bool core_reboot_scheduler_ready(FullBootState state,const std::string &error) {
  // After a bridge OTA the same Linux boot may already have consumed its
  // automatic native attempt. An explicit appliance restart is the recovery
  // path; it never reuses that native attempt within the current boot.
  return state==FullBootState::DISABLED ||
    (state==FullBootState::REFUSED && error=="boot_attempt_already_consumed");
}
inline bool core_reboot_display_ready(const std::string &objection) {
  // Reboot closes processes through the OS. This does NOT authorize taking
  // over an occupied display: ordinary/native/guardian capture stays strict.
  return objection.empty() || objection=="inherited_miio_drm_cleanup_required";
}
template<class Backend> class CoreRebootFlow {
 public:
  explicit CoreRebootFlow(Backend &backend):backend_(backend){}
  bool request(uint64_t now) {
    if(requested() || !now)return false;
    target_=backend_.target();
    if(!requested())return false;
    queued_at_=now;return true;
  }
  void poll(uint64_t now) {
    if(!requested() || consumed_)return;
    if(!now || now<queued_at_){consumed_=true;return;}
    if(now-queued_at_<500)return;
    if(backend_.target()!=target_) {
      // A concurrent upload can start during the response delay. We know
      // no syscall ran. Drop this manual request instead of restarting
      // later on its own. Keep the installer activation's one-shot receipt.
      if(target_==CoreRebootTarget::ACTIVATE)consumed_=true;
      else target_=CoreRebootTarget::NONE;
      return;
    }
    consumed_=true;  // Even a failed/ambiguous syscall must never replay.
    backend_.restart();
  }
  bool requested()const{return target_!=CoreRebootTarget::NONE;}
  bool consumed()const{return consumed_;}
 private:
  Backend &backend_;CoreRebootTarget target_{CoreRebootTarget::NONE};
  bool consumed_{false};uint64_t queued_at_{0};
};
} // namespace cgs1_supervisor
