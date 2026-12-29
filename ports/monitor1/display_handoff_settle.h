#pragma once

// A stock QProcess child can briefly inherit the open DRM descriptor before
// exec/exit. Waiting is not permission to use, close or signal that descriptor.
// Always obtain a NEW complete inventory, and retain the exact stock birth.
// Persistent unknown owners, incomplete reads, clock faults or changed stock
// still refuse the handoff. The fixed 750 ms / sixteen-read bound stays far below
// the existing guardian lease; no hardware action or launch is retried here.
#include <cstdint>
#include <string>

namespace cgs1_net_trial {
// A stock child may inherit SnowApp's card fd. Scan the entire snapshot:
// a known child must never hide another owner later in /proc enumeration.
// Only a *single* miio owner can enter the existing one-shot repair path.
template<class Owners, class Allowed>
std::string classify_display_owners(const Owners &owners, Allowed allowed, const char *client) {
  bool inherited=false;
  for(const auto &owner:owners) {
    if(allowed(owner.process))continue;
    if(inherited || owner.process.executable!=client)return "unexpected_drm_owner_blocks_trial";
    inherited=true;
  }
  return inherited?"inherited_miio_drm_cleanup_required":"";
}

// Reopening the stock API or writing inactive firmware never takes the
// display. Only those operations may proceed with a verified inherited fd.
// Native launch always uses the unmodified handoff objection instead.
template<class Verify>
bool stock_display_ready(const std::string &objection, Verify verify) {
  return objection.empty() || (objection=="inherited_miio_drm_cleanup_required" && verify());
}

template<class Read, class Identity, class Clock, class Pause>
std::string settle_display_handoff(Read read, Identity current, Clock clock, Pause pause) {
  const uint64_t began=clock();
  if(!began)return "display_settle_clock_unavailable";
  // Sixteen reads paced at 50 ms can use the full 750 ms observation
  // window. Five fast reads used only ~80 ms of waiting and could reject a
  // naturally exiting child long before the deadline. A complete late read
  // still fails below; this never extends the permission deadline.
  for(unsigned attempt=0;attempt<16;++attempt) {
    const uint64_t now=clock();
    if(now<began || now-began>750)return "display_settle_deadline";
    if(!current())return "stock_changed_during_display_inspection";
    const auto objection=read();
    const uint64_t finished=clock();
    if(finished<now || finished-began>750)return "display_settle_deadline";
    // Revalidate the same GUI after the read as well: a clean inventory of a
    // replacement GUI does not authorize the original sealed plan.
    if(!current())return "stock_changed_during_display_inspection";
    if(objection!="unexpected_drm_owner_blocks_trial" || attempt==15)return objection;
    pause();
  }
  return "unexpected_drm_owner_blocks_trial";
}
}  // namespace cgs1_net_trial
