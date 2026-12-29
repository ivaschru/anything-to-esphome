#pragma once

// ABI shared with HA's monitor1_template.py. Only the public update build
// includes this file. Existing private builds still use device_profile.h's
// compile-time constants. The data is fixed width and contains no pointers,
// native integers, alignment padding or caller-supplied offsets.
#include <cstdint>
#include <unistd.h>

namespace cgs1_update {
struct Fields {
  char wlan_line[19];   // Kernel spelling, including the final newline.
  char prefs[70];       // The existing ESPHome node name followed by .prefs.
  char pm_sha[65];      // The PM helper already installed on this monitor.
  char node[64];
  char friendly[121];   // UTF-8 bytes, independent of the node's length.
  uint8_t api_mac[6];
  uint8_t noise_key[32];
  char guardian_sha[65];
  char native_sha[65];
};
struct Record { char identity[72]; Fields fields; };
static_assert(sizeof(Record)==579,"Monitor 1 update layout changed");

// Retain exactly one patchable record across translation units. Reading it
// through volatile prevents the optimizer from substituting public zeroes
// for the identity, key or hashes during the release build.
inline const volatile Record image __attribute__((section(".cgs1_update"))) =
    {CGS1_TEMPLATE_ID, {}};

inline Fields read_fields() {
  Fields result{};
  const auto *src=reinterpret_cast<const volatile unsigned char *>(&image.fields);
  auto *dst=reinterpret_cast<unsigned char *>(&result);
  for(unsigned i=0;i<sizeof(result);++i)dst[i]=src[i];
  // An untouched template must exit before opening any ESPHome listener.
  // HA fills these fields in every program, even the keyless guardian.
  if(!result.wlan_line[0] || !result.pm_sha[0])::_exit(78);
  return result;
}
inline const Fields settings=read_fields();
}  // namespace cgs1_update
