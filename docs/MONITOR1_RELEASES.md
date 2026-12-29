# Monitor 1 runtime releases

## Where to find Firmware in Home Assistant

With Anything to ESPHome 0.3.14 or later, open the Monitor 1 device under
**Settings → Devices & services → ESPHome**. Both S8 and SCD40 use that
device for the **Firmware** update entity. Allow up to one minute after
the monitor reconnects. Existing entity IDs and custom names are preserved.

## S8 runtime 6 and SCD40 runtime 5

Update Anything to ESPHome to 0.3.21 or later in HACS. Open the ESPHome
device and select **Update**. Leave the monitor powered on. For an existing
installation with the saved profile and current backup, Home Assistant
downloads the matching shared package and prepares it locally. No compilation,
vendor libraries or manual file transfers are needed. The initial USB setup
is still experimental. An older running version can still block the first
display handoff. These releases await physical validation.

The catalog is checked every six hours. Checking never starts an update.
During installation the integration verifies the version, profile and
digest of each ARM program, fills the empty identity fields locally,
then derives the guardian and native hashes required by the bridge.
Only the two ESPHome programs receive the API key. The installed PM helper
stays in place. Home Assistant saves the finished programs privately before
the first device change so the next update has a rollback copy. If the
original installation data is lost, restore the Home Assistant backup.

## Earlier releases

## S8 runtime 5 and SCD40 runtime 4

With [S8 5](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-s8-v5)
or [SCD40 4](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-scd40-v4)
and integration 0.3.20 or later, an inherited display descriptor in the
verified Xiaomi client can coexist with the factory interface during an
update. The installer can save inactive files without restarting the client.
The new boot still requires exclusive display access before the full UI
starts. An unknown owner still blocks the update. The old bridge controls
the first transition to this release. These builds await hardware testing.

Integration 0.3.20 also checks for missed installation receipts on earlier
firmware. Once ESPHome reconnects, the normal inventory checks the exact
target on a new Linux boot, including live display, sensors and two advancing
guardian counters. This works even if the catalog has moved on. It updates
the local journal without repeating installation or restarting the monitor.

## S8 runtime 4 and SCD40 runtime 3

The [S8 4](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-s8-v4)
and [SCD40 3](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-scd40-v3)
source kits add manual remote restart after return to the factory interface.
S8 retains the clock synchronization introduced in version 3. Neither kit
has been tested on hardware at this exact revision.

## S8 runtime 3

The full UI synchronizes the Linux clock through the encrypted ESPHome API
when Home Assistant connects and every hour thereafter. During an outage,
the clock runs locally until the next connection. The display stays on
Moscow time (UTC+3). Compare `wall_time_unix` in `full_native_status` with
the current Unix timestamp after HA reconnects. This reports the clock
used by the display, independently of the monotonic uptime counter.

For a manual update, prepare the exact [S8 version 2](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-s8-v2)
and [S8 version 3](https://github.com/ivaschru/anything-to-esphome/tree/firmware-monitor1-s8-v3)
builds under `2/` and `3/` on Home Assistant. Select **Install** on the
existing device's update entity to continue an interrupted 2 to 3 update.
A new installation uses the current release for its own hardware profile.

## Hardware profiles

Monitor 1 has separate `monitor1-s8` (CO2 type 2) and `monitor1-scd40` (type 3)
lines for RK3128 / ARMv7 / factory `4.1.8_0287`. Every tag contains
`monitor1-runtime-source.tar.gz`, `release.json` and instructions. Starting
with S8 6 and SCD40 5 the tag also contains three blank ARM templates.
Never execute these directly. Only existing interrupted installations on
older source kits still require their exact original target files.

The experimental install replaces the complete bridge/native/guardian bundle
over the authenticated device connection. It verifies the new Linux boot and
live native sensors before recording success. It can restore the previous
bundle when the exact stock-side bridge is reachable. Keep the original
private bundle for USB recovery when the bridge does not respond. See the
[preparation and installation steps](../ports/monitor1/README.md#обновление-установленного-monitor-1-из-home-assistant).

### Continuing after a display handoff refusal

On 0.3.17 a repeated refusal can leave **Update** available even though
the monitor has only reported the previous failure. Stop retrying. Keep
both private bundles and the installation history. Restarting Home Assistant
Core cannot clear the monitor's session.

**From 0.3.18**, a resumable update stopped before transfer keeps its
original target when the catalog advances. The installer reads the original
profile tag's release.json. If it cannot confirm that release, installation
stays unavailable. An interrupted S8 update from 2 to 3 still targets 3 even
when 4 is available. After completion, prepare the next build separately.

The installer can recognize the original stock bridge
after an owner restart. When the dialog specifically requests it, restart
the monitor once without resetting settings and wait for ESPHome to reconnect.
The factory interface can remain visible. The installer checks the idle
bridge and display without starting a transfer. If the check passes, open
**Firmware** and select **Update** once. A persistent refusal needs diagnosis.
Never clear the journal or repeatedly restart the monitor.

### Manual remote restart after return

The running bridge must already include the recovery change (S8 4 or
SCD40 3). Preparing one of those kits on Home Assistant cannot change
an older bridge. For example, a monitor still running S8 2 needs a local
restart if the display handoff stalls.

After the monitor has returned to the factory interface, read
`full_runtime_status` through its encrypted ESPHome connection. Use the
current `core_boot_id` as `expected_boot_id` for one explicit
`full_runtime_reboot_core_device` action. The monitor checks that the old
session has finished, the installed pair is set to stay off and no upload
is active. There is no time limit after which an active writer can be
interrupted. Restarting into the factory interface does not acquire the
display, clear the HA journal or start an update.

`queued` only acknowledges the request. Check for a different Linux
`boot_id` and a successful read-only `full_runtime_inspect_start` after
reconnection. If the result is uncertain, inspect the state before taking
any further action. The owner still starts installation manually.

### Continuing after a stock PM delay

Starting with Anything to ESPHome 0.3.16, the installer waits for **PM control
available** after returning to the factory display. The PM switch may stay
off. A slow Monitor 1 transfer continues while the bridge acknowledges data.

If a previous install stopped at this check, leave the monitor powered on.
Update the integration in HACS, restart Home Assistant Core and wait for
ESPHome to reconnect. Open **Firmware** on the monitor's existing ESPHome
device. **Install** becomes available when the original session still shows
the matching interruption. Select it once to continue. Only an administrator
can start the transfer. Discovery and Core restart do not start an update.

If the previous attempt still needs review, keep the private bundles and
update history intact. A different failure, an uncertain transfer or a
different target release requires separate diagnosis.

## Publication

Use the **Monitor 1 runtime publication** workflow or the isolated patched
SDK from the port with its pinned ARM OpenSSL build. From a clean checkout
of the reviewed commit, run the following commands in a temporary build area.

```sh
revision=$(git rev-parse HEAD)
output=$(mktemp -d)
for profile in monitor1-s8 monitor1-scd40; do
  ports/monitor1/.venv/bin/python tools/build_monitor1_templates.py --profile "$profile" --source-commit "$revision" --output "$output/$profile"
done
python tools/publish_monitor1.py --profile both --source-commit "$revision" --templates "$output"
# After checking the dry run and obtaining publication approval
python tools/publish_monitor1.py --profile both --source-commit "$revision" --templates "$output" --publish
```

Select one profile to release a single hardware line. Both profiles share one
atomic catalog push when released together. A published version is immutable.
Increase its counter in `ports/monitor1/release-versions.json` for any new
bytes. After an uncertain push check the original intent and remote refs
before taking further action. Clean up temporary builds after verification.

The catalog uses `runtime_releases` with `delivery=shared-templates-local-profile`.
The Lite map stays independent. HACS releases are published separately.

## External-MCU Lite is a different port

Missing fan-off is an acceptable version 1 limitation. The current 4.2.x MCU
experiment additionally has finite polling and a 300-second factory return,
raw/unqualified temperature and humidity, and no complete permanent ESPHome UI.
It is not a ready runtime source release. Do not publish its trial BIN as v1 or
reuse the direct-I2C Lite image. Runtime qualification must close those concrete
core gaps; the fan feature can follow independently.
