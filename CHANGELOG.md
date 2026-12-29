## 0.3.21 – Monitor 1 updates in Home Assistant

### English

- For Monitor 1 S8 6 and SCD40 5, open the ESPHome device in Home Assistant
  and select **Update**. Home Assistant downloads the shared package for
  your hardware, checks all three programs and applies your settings locally.
  Your keys stay private. No manual compilation or file copying is needed.
- Keep the saved installation profile and current firmware backup in Home
  Assistant. The update uses them for verification and recovery. An older
  running version can still block the first display handoff. These releases
  have been tested in software and await testing on physical monitors.
- Updating the integration leaves the running firmware unchanged.

### Русский

- Для Monitor 1 S8 6 и SCD40 5 откройте устройство ESPHome в Home Assistant
  и нажмите «Обновить». Home Assistant скачает общий пакет для вашей модели,
  проверит три программы и применит настройки локально. Ключи останутся у вас.
  Собирать прошивку или копировать файлы вручную не нужно.
- Сохраните в Home Assistant профиль установки и резервную копию текущей
  прошивки. Они нужны для проверки и восстановления. При первом переходе
  старая версия ещё может заблокировать передачу экрана. Проверки на
  программной модели пройдены. Испытания на физических мониторах впереди.
- Обновление интеграции само по себе не запускает установку прошивки.

## 0.3.20 – Monitor 1 display and firmware version

### English

- If Home Assistant missed the final confirmation after a Monitor 1
  restart, the Firmware card now checks the running version automatically.
  It confirms the new boot, firmware files, display, sensors and both
  guardian processes before allowing another installation. Keep the
  monitor powered on and connected. There is no need to repeat the update.
- With S8 5 or SCD40 4 already installed, future updates can continue
  when the verified Xiaomi service inherits display access from the
  factory interface. The installer leaves the service running. Unknown
  owners still block the update. An older running version can still
  block the first upgrade.
- This integration update does not install firmware. The new Monitor 1
  source kits require private builds and manual installation.

### Русский

- Если Home Assistant потерял подтверждение после перезагрузки Monitor 1,
  карточка «Прошивка» автоматически сверит версию с прибором. Перед следующей
  установкой интеграция проверит новую загрузку, файлы прошивки, экран,
  датчики и оба служебных процесса. Оставьте монитор включённым и на связи.
  Повторять установку не нужно.
- На S8 5 и SCD40 4 следующие обновления смогут продолжиться, если
  проверенная служба Xiaomi унаследовала доступ к экрану от заводской
  программы. Установщик оставит службу работать. Неизвестная программа
  с доступом к экрану по-прежнему остановит обновление. При переходе
  со старой версии прежняя блокировка ещё возможна.
- Обновление интеграции не устанавливает прошивку. Для новых версий
  Monitor 1 нужны персональные сборки и ручная установка.

## 0.3.19 – Lite update availability

### English

- Home Assistant now stops listing a Lite firmware update when ESPHome
  is offline and the installer needs the device to supply its profile or
  has an incomplete record. The existing device, entity and history stay
  in place. Allow up to a minute after reconnection for the list to refresh.
- For older installations that need a profile, the firmware dialog now
  points to the setup option in Anything to ESPHome. Direct updates with a
  complete local profile and checks of interrupted updates remain available.
- This release changes the integration only. It does not install firmware
  or reset an interrupted Monitor 1 update.

### Русский

- Если Lite отключён от ESPHome, а установщику нужно получить профиль
  с прибора или дополнить старую запись, Home Assistant убирает обновление
  из списка. Карточка устройства, сущность и история сохраняются. После
  подключения список обновится в течение минуты.
- Если старой установке нужен профиль, в окне «Прошивка» теперь видно,
  какой пункт выбрать в настройках Anything to ESPHome. По-прежнему можно
  обновить прибор напрямую с полным локальным профилем и проверить
  результат прерванной установки.
- Выпуск меняет только интеграцию. Прошивка не устанавливается, прерванное
  обновление Monitor 1 сохраняется.

## 0.3.18 – Monitor 1 display recovery and interrupted updates

### English

- If a Monitor 1 update stopped before transfer, the installer keeps the
  original target even after a newer release appears. For example, finish
  the interrupted S8 update from 2 to 3 before starting 4. Keep both
  private builds and the update history. After updating this integration
  in HACS, restart Home Assistant Core and wait for ESPHome to reconnect.
- The separate Monitor 1 S8 4 and SCD40 3 firmware kits allow a manual remote
  restart after the factory interface takes control again, even if the
  next display check fails. An active upload still blocks restart.
  Older firmware needs a local restart in this situation.
- A previous display refusal no longer makes the Update button reappear.
  When the monitor cannot check the display until it restarts, the dialog
  explains how to restart it once without resetting settings. Installation
  remains manual after a successful check.

### Русский

- Если обновление Monitor 1 прервалось до передачи прошивки, установщик
  сохраняет выбранную версию даже после выхода следующей. Например,
  можно завершить переход S8 с 2 на 3, а затем отдельно перейти на 4.
  Сохраните обе персональные сборки и историю обновления. После обновления
  интеграции через HACS перезапустите Home Assistant Core и дождитесь
  подключения ESPHome.
- В отдельных прошивках Monitor 1 для S8 (4) и SCD40 (3) после
  возврата к заводскому интерфейсу можно удалённо перезагрузить монитор,
  даже если следующая проверка экрана не прошла. Во время передачи прошивки
  перезагрузка заблокирована. На прежних версиях в этой ситуации нужно
  перезапустить сам прибор на месте.
- После повторного отказа экрана кнопка «Обновить» остаётся недоступной.
  Если для новой проверки нужен перезапуск монитора, в окне обновления
  появится подсказка. После успешной проверки установку запускает владелец.

## 0.3.17 – Monitor 1 display handoff and Lite firmware cards

### English

- Monitor 1 now waits for the display check after returning to the factory
  screen. If 0.3.16 stopped here, keep the monitor powered on. Update this
  integration in HACS, restart Home Assistant Core and wait for ESPHome to
  reconnect. Once the saved session is confirmed, open **Firmware** on the
  monitor and select **Update** once. A persistent refusal stops the transfer.
- Both Lite profiles now show installer updates on the existing ESPHome
  device. Renamed update entities keep their names and IDs.
- Lite and Monitor 1 firmware dialogs include English and Russian text.
  Prepared Monitor 1 updates show installation instructions.
- Refreshed the verified Alpine dependencies for the Monitor 1 USB wizard
  on x86_64 and aarch64.
- This release updates the integration only. Firmware installation is manual.

### Русский

- Monitor 1 теперь ждёт подтверждения готовности экрана после возврата
  к заводскому интерфейсу. Если на 0.3.16 установка остановилась здесь,
  оставьте монитор включённым. Обновите интеграцию через HACS, перезапустите
  Home Assistant Core и дождитесь подключения ESPHome. После проверки
  сохранённого сеанса откройте **Прошивку** в карточке монитора и один раз
  нажмите **Обновить**. При стойком отказе передача не начнётся.
- На обоих вариантах Lite обновление появится в существующей карточке
  ESPHome. У сущности сохранятся имя и идентификатор.
- В окне обновления Lite и Monitor 1 есть текст на английском и русском.
  Если прошивка Monitor 1 готова, окно подскажет, как её установить.
- Обновлён список проверенных пакетов Alpine для USB-мастера Monitor 1
  на x86_64 и aarch64.
- Этот выпуск обновляет только интеграцию. Установку прошивки вы запускаете сами.

## 0.3.16 – Resume Monitor 1 updates after a delayed PM startup

### English

- Monitor 1 waits for the factory app to regain control of the particle
  sensor. You can leave particle measurement off.
- If an earlier update stopped at this check, keep the monitor powered on.
  Update the integration, restart Home Assistant and open **Firmware** on
  the ESPHome device. Once the interruption is confirmed, select **Install**
  to continue. The firmware update starts only on your request.
- Slow Monitor 1 transfers can run longer than five minutes while the
  device keeps acknowledging data.

### Русский

- Теперь установщик Monitor 1 ждёт, пока заводское приложение получит
  управление датчиком частиц. Включать измерение частиц не нужно.
- Если обновление остановилось на этом этапе, оставьте монитор включённым.
  Обновите интеграцию, перезапустите Home Assistant и откройте **Прошивку**
  в карточке ESPHome. Когда интеграция подтвердит причину остановки,
  нажмите **Установить**. Прошивка обновится только по вашей команде.
- Передача прошивки Monitor 1 может длиться дольше пяти минут, пока
  устройство подтверждает приём данных.

## 0.3.15 – Monitor 1 device updates and Lite template packaging

### English

- Monitor 1 (S8 and SCD40) keeps **Firmware** on the existing ESPHome
  device. The old, empty device disappears after the monitor connects.
- The installer again includes the original published Lite 4.3.4 version 5
  template. The 0.3.14 build recompiled it from the same source when the
  OTA catalog moved to version 6. Updating the integration leaves device
  firmware unchanged.

### Русский

- У Monitor 1 (S8 и SCD40) строка **Прошивка** остаётся в карточке
  ESPHome. После подключения датчика прежняя пустая карточка исчезает.
- В установщике снова используется опубликованный шаблон версии 5
  для Lite 4.3.4. При сборке 0.3.14 он был заново скомпилирован из тех же
  исходников, поскольку в каталоге уже была версия 6. Обновление
  интеграции не меняет прошивку устройств.

## 0.3.14 – Monitor 1 firmware on the ESPHome device

### English

- For Qingping Air Monitor 1 (S8 and SCD40), open the existing ESPHome
  device to find **Firmware** alongside the sensors. The integration waits
  for ESPHome to register the device instead of adding a second one.
- On reconnect, the existing update entity keeps its ID and custom name.
  The integration removes its old device once it is empty. Installing
  this integration update leaves the monitor firmware unchanged.

### Русский

- У Qingping Air Monitor 1 (S8 и SCD40) строка **Прошивка** теперь находится
  в карточке ESPHome вместе с показаниями. Интеграция ждёт регистрации
  датчика в ESPHome и больше не создаёт вторую карточку.
- При подключении датчика сущность обновления сохраняет идентификатор
  и заданное вами имя. Интеграция удаляет прежнюю карточку, если она
  опустела. Версия прошивки самого датчика при этом не меняется.

## Monitor 1 S8 – runtime 3

### English

- The panel now gets the time from Home Assistant on API connection and
  every hour. While offline the clock keeps running locally. The existing
  Moscow display zone is unchanged. Install from version 2 using the
  [two private builds](docs/MONITOR1_RELEASES.md).
- Home Assistant can verify both live guardian channels after the reboot.
  The status now reports their heartbeat progress separately from session IDs.

### Русский

- Часы на экране сверяются с Home Assistant при подключении и каждый час.
  Без связи они продолжают идти по местным часам прибора. Московское
  время сохранено. Для обновления с версии 2 нужны
  [обе частные сборки](ports/monitor1/README.md#обновление-установленного-monitor-1-из-home-assistant).
- После перезагрузки Home Assistant проверяет работу двух процессов
  наблюдения по счётчикам сигналов. Номера сеансов передаются отдельно.

## 0.3.13 – Monitor 1 USB diagnostics

### English

- Explain when the browser detects the monitor but cannot claim its USB interface.
  The connection check, original-file capture and USB wizard show how to release
  the interface if another tab or a local ADB server is using it.
- Give USB connection, ADB authorization and USB read timeouts their own messages
  in English and Russian.

### Русский

- Проверка подключения, сохранение исходных файлов и USB-мастер показывают
  отдельное сообщение, если браузер видит монитор, но не может открыть его
  USB-интерфейс. Подсказка объясняет, как освободить интерфейс, если его
  использует другая вкладка или локальный сервер ADB.
- У тайм-аутов открытия USB, авторизации ADB и чтения данных теперь отдельные
  сообщения на английском и русском.

## 0.3.12 – Responsive USB checks and installer language

- Read and verify Monitor 1 USB package files in Home Assistant's executor so
  slow storage does not stall other integrations during setup and review.
- Keep fresh source checks and reject expired or replaced operations after
  each background check. Cancellation never retries a device write.
- Apply the selected language to the first Monitor 1 screen, its open USB
  wizard and the Sonoff installer without reloading forms or restarting a session.
- Translate Sonoff regions, saved enrollment results and generic errors.
- Load the embedded Monitor 1 wizard from the same versioned assets as the panel.

## 0.3.11 – Monitor 1 USB setup

- Show how to enable ADB and connect a USB-C data cable on the first Air
  Monitor 1 screen in English and Russian. If the USB picker is empty, the
  wizard points back to those checks.

## 0.3.10 – Lite installation result

- Give ESPHome two full minutes to start and report readings after the stock firmware confirms the transfer.
- Check again without reflashing from the result card. A successful check replaces the old error and links to the device in Home Assistant.

## 0.3.9 – Lite installation recovery

- Let administrators reuse their last confirmed Wi-Fi network in Home Assistant Bluetooth mode.
- Show the fallback Wi-Fi password on request and keep a per-monitor firmware history.
- Check for ESPHome and sensor readings for up to two minutes. Show where verification stopped and let users check again without flashing.

## 0.3.8 – Lite firmware details and Bluetooth hint

- Show the bundled ESPHome firmware version and the PM2.5 and fan behavior for each Lite profile before installation. Explain why Lite 4.2.1 has no installation image.
- Show the pairing-mode instructions when Home Assistant receives no MAC reply from the monitor.
- Update the installer tagline in English and Russian.

## 0.3.6 – Areas in Lite Bluetooth discovery

- Show the Home Assistant area first when a discovered Lite matches the device
  registry by exact MAC. Keep the names and MAC visible for identification.
- Load the installer panel and its relative imports from a versioned URL so
  a cached panel from an earlier release cannot hide the new labels.

## 0.3.5 – Marketplace icon

- Ship the Anything to ESPHome icon with the Home Assistant integration so
  Marketplace and restart notifications can display it.

## 0.3.4 – Installer panel URL

- Open the installer at `/anything-to-esphome`. The sidebar and existing
  installer device both point to the new URL.

## 0.3.3 – Lite Bluetooth search feedback

- Show when the Home Assistant Bluetooth search finishes and how many
  monitors it found. Highlight a nonempty result in green.
- Show the existing Home Assistant device name when the advertised address
  matches the device registry. Keep the advertised name and address visible.

## 0.3.2 – Monitor 1 updates from Home Assistant

- Show available Monitor 1 source releases in Home Assistant for connected S8
  and SCD40 runtimes. Use the matching project and version reported by ESPHome.
- Install a prepared private Monitor 1 bundle from the HA update entity.
  Verify the exact active bundle, replace its bridge through Noise OTA, and
  check the native program after a new Linux boot. Restore the previous bundle
  if the exact idle stock bridge remains reachable. Keep private USB recovery.
- Add a read-only USB inventory for Monitor 2 with PX30 device-tree, application
  ABI and fixed I²C driver checks. Record the stock 4.2.1 APP's T/RH scale
  separately from the external MCU receiver's unqualified raw readings.

## 0.3.1 – recovery, native Lite sources and factory 4.3.4

- Keep native Lite URLs compatible with the original repository name compiled
  into installed firmware. Repair only the mutable catalog's known URL alias,
  preserving immutable app/tag bytes and independent Sonoff endpoints.
- Port PR #43 onto current native OTA: six persistent HA display-source
  settings, independent local fallback and temporary 30-second night wake.
  Add independent Lite6/revision7 and lite-434v5/revision8 without changing
  previous immutable releases or erasing the retained combined-feed slot.
- Add experimental factory4.3.4 Bluetooth/MQTT routing to its own polling-only
  template, with independent server admission, no 4.5.8 fallback and exact
  encrypted native project/version/physical-reading verification.
  Require its independent image in the release ZIP and reuse the exact
  source-matched immutable pair, preserving the existing Lite/Sonoff pairs.
- Add the external-MCU UART receiver, strict raw telemetry decoder and finite
  research polling source. Preserve the blocked factory installer while core
  startup/scales/power/display lifecycle remain unqualified.
- Add owner-scoped Sonoff installation history, older backup access, bounded
  diagnostics and read-only recovery through the original encrypted API key.
  Preserve consumed attempts; a verified app is reconciled only after the
  original worker/children have settled. Uncertain legacy attempts stay fenced.
  A historical verified-app label cannot bypass missing/live worker proof.
- Track original worker completion without PIDs or replay, avoid stale Store
  writes after integration reload, and unblock unrelated plugs only with
  positive completion evidence. Accept the renamed root of the unchanged,
  SHA-pinned upstream archive without relaxing extraction checks.
- Fix an intermittent release-CI failure in the composed Monitor 1 Noise
  fixture: its simulated positive END now falls strictly after sixty seconds
  for every floating-point clock origin. Keep production timing and freshness
  limits unchanged, with a deterministic encrypted-protocol regression.
  Drive the browser guardian's missing-response test deadlines only after
  its sealed write, avoiding a second pre-OPEN/WebCrypto timing race in CI.

## 0.3.0 – Anything to ESPHome and Sonoff S60TPF

- Rename the repository and installer to Anything to ESPHome. Preserve the
  historical HA domain, entries, private journals and ZIP name, plus exact old
  Qingping firmware URLs and immutable assets.
- Add a brand selector and an experimental S60TPF stock1.2.0 wizard: HA mDNS
  discovery, optional manual IP, detached device/session reuse from SonoffLAN
  and private eWeLink sign-in when no compatible session is available.
- Bind installation to fresh owned/cloud/encrypted-LAN identity, two explicit
  initial-write/load acknowledgements and a durable one-use request. Keep the
  pinned original conversion engine, private complete backup and meter
  calibration. Reconcile lost responses through read-only owned job status.
- Add an independently built ESP32-C3 app with encrypted ESPHome enrollment,
  optional Bluetooth Proxy and native firmware update entity. Preserve private
  configuration and calendar/DST rules through inactive-slot, SHA-verified OTA.
- Add separate public-template build/reuse and atomic native-channel tooling.
  Preserve Qingping endpoints and independent version counters. Full physical
  qualification of the new wizard and its OTA transition remains outstanding.

## 0.2.11 – experimental browser USB installation

- Connect the Monitor 1 computer WebUSB installer inside the single HACS
  package: disabled staging and commit, guarded60-second bridge trial,
  bridge/PM next-boot preparation, Full UI trial, separate permanent startup
  and standard Home Assistant ESPHome enrollment. Server USB and the
  alternative computer ADB installer retain their existing guarded engines.
- Offer eight explicit steps, fresh original-click USB selection, EN/RU
  progress, separate screen/touch and permanent-start confirmations, and
  clear power-off/on instructions. Preserve forms when changing language.
- Keep keys/private images on the actor/Core pipe. Verify exact original
  source/profile/boot/pair, fresh encrypted readings and independent
  API/USB/channel closure. Check capacity before permanent intent; enrollment
  independently verifies LAN before HA's native user/encryption_key flow.
- Preserve consumed attempts and recovery files. Lost replies only reconcile
  history/entries; no automatic reboot, repeat, rollback, LAN scan or overwrite.
- Use the public forced-disconnect API shared by the pinned compiler client
  and supported HA SDKs; preserve independent transport-close proof.
- Fix actual SDK byte-response parsing, the browser Noise pre-OPEN timing
  budget and the parent frame-ID ceiling for separately selected Full UI.
- This is an available experimental software path. First installation on an
  untouched CGS1 remains physically unverified; no Monitor2 or CGS1 Bluetooth
  proxy support is claimed. Lite/native-update changes from main are preserved.

## 0.2.10

- Fix Monitor 1 browser USB discovery and original-file capture rejecting
  normal BusyBox/GNU sha256sum output with two spaces before the filename.
  Keep exact file paths, SHA-256 values, sizes, link counts and line counts.
- Preserve the separate Lite 4.3.4 support from 0.2.9 and existing firmware
  releases. No new browser write route, device update or hardware support
  follows from this installer compatibility fix.

## 0.2.9

- Support the separate Lite original-stock 4.3.4 / HW0001 firmware line
  `lite-434`, starting at public version 1. Standard HA updates and sealed
  automatic adoption preserve exact stock provenance, private credentials,
  forward internal OTA order and all existing install guards.
- Version 1 stops PM polling only; fan shutdown is explicitly unsupported.
  The sensor rail remains HIGH. The existing 4.5.8 Lite 2 release is unchanged.
- Publish independent immutable firmware assets through the backward-compatible
  `hardware_releases` catalog extension. Firmware-only updates remain separate
  from HACS releases. Factory Bluetooth admission for 4.3.4 stays disabled.
- Pinned SDK build, actual PM lifecycle, sealed C++/Python interoperability,
  HA routing and atomic Git publication tests are software evidence; this
  release is not a newly performed hardware installation.

## 0.2.8

- Add a separate “Add to Home Assistant” step to Monitor 1's integrated USB
  wizard after verified permanent Full UI startup. The private key stays on
  Core's worker pipe; exact USB and fresh encrypted LAN checks precede the
  standard native ESPHome flow. Existing conflicts require manual review.
- Preserve one-use enrollment intent and status-only reconciliation across
  lost responses/restarts. No device flash, reboot, automatic retry or private
  payload in browser status. This remains an experimental initial-install
  path; software tests do not qualify an untouched physical monitor.


## 0.2.7 – initial PM transition for Full UI

- Prepare a separate owner/plan-bound PM transition through the fixed SDK
  child. Before removing the persistent opt-out, inhibit stock restarts for
  the remainder of the current boot. Preserve backups, consumed history and
  an AFTER-effects marker; lost ACK permits only read reconciliation.
- Connect the shared engine to the authenticated server wizard and private
  computer CLI, with EN/RU progress, separate review and local-only status.
  Recognize the initial disabled-stock prerequisite only after a positive
  independent scope; after PM preparation require another boot and fresh
  Full UI preflight before the screen trial.
- Production-path commands and hardware have not been executed. Rewritten
  Linux/root interruption fixtures pass independently of device qualification.
  Browser-only writing, CGS1 BLE and Monitor 2 remain unfinished
  or unverified.

## 0.2.6 – separate permanent Full UI startup

- After a successful fixed screen trial, offer a separately reviewed permanent
  step on server USB and the private computer CLI. Save only the exact pair,
  enable startup and observe a new native session without a reboot.
- Bind the consumed intent to original plan/source/trial/boot, measure storage
  before copying and preserve all ambiguous history. A lost response cannot
  repeat the writer; status omits private session identities and keys.
- Add EN/RU screen/touch and permanent-start confirmations, progress feedback
  and local-only computer result reading. Fresh-device qualification, the
  initial PM-extension transition, browser-only writing, automatic enrollment,
  CGS1 Bluetooth and Monitor 2 remain unverified or unfinished.

## 0.2.5 – Monitor 1 first Full UI trial

- Add a distinct fixed 60-second Full UI launch mode using the existing
  device guardians. Its immutable plan carries the limit independently of
  the host connection; permanent plans retain their existing encoding.
  Initial-install hardware qualification and PM-extension admission remain
  required. This source change does not publish or install a new firmware.
- Connect the fixed RAM screen trial to the owner-scoped HA USB wizard and
  downloaded computer CLI, using one durable plan-bound intent. Observe the
  native physical-readiness signal and stock return without enabling boot.
  Add EN/RU progress, status-only recovery and independent transport cleanup.
  Older source jobs are preserved and refuse the new action; fresh physical
  first-install, PM-extension transition and permanent UI remain separate.

## Monitor 1 runtime version 1 (independent firmware channel)

- Publish separate immutable S8 and SCD40 full-runtime source kits, with exact
  source, private-build recipe, hardware identity and explicit qualification.
- Keep installable Lite firmware unchanged. Monitor 1 requires local private
  compilation; no generic ELF, automatic HA updater or initial USB readiness
  is claimed. External-MCU Lite remains research beyond a missing fan switch.

## 0.2.4 – fix integrated Monitor 1 HTTP access

- Fix the administrator wizard endpoint to use Home Assistant's typed
  application key. In 0.2.3, valid admin requests could fail with HTTP 500
  before reaching the integrated worker.
- Exercise real HTTP page/jobs requests and unloaded/non-admin responses
  against the supported HA SDKs and packaged actor, without USB or tools.
  Firmware versions and installation qualification are unchanged.

## 0.2.3 – integrated Monitor 1 USB worker

- Official Core2026.11 native amd64/aarch64 CI now verifies isolated SDK,
  synthetic ARM32 compilation and signed native ADB/Perl/Make relocation.
  This is software environment evidence without USB or hardware qualification.

- Prepare Monitor 1 workers for HA-owned storage: child controllers verify
  their creator-selected private job directory instead of assuming /data.
  Core child configuration binds the private tool directory and loopback
  ADB context, without inheriting HA credentials or changing legacy defaults.
  Existing app jobs stay in place. The same engines and offline wizard are
  now packaged inside the HACS integration with actual HA administrator auth,
  a private stdio actor, immutable per-job toolsets and explicit native tool
  preparation. No separate Supervisor app is required for new Core jobs.
  Native server tools currently require Alpine3.24 x86_64/ARM64; device and
  full-UI first-install qualification remain unchanged.
- Monitor 1 USB app 0.0.10 adds computer `local-status`: recover the recorded
  plan SHA and inspect historical receipts without USB, ADB or engine imports.
  Partial history stays unverified, preserved and without retry authority;
  live status/boot observation still needs the separate USB commands.
- Monitor 1 USB app 0.0.9 uses the cross-built `0de9c99e` source for new
  private builds while retaining historical `e09440f9` jobs and plans.
  Status, planning and computer export bind each payload to its original
  source; two reviewed revisions cannot be mixed or relabelled. Incomplete
  history stays consumed and blocks new workers. No device action or
  installation-readiness change follows from updating the app.
- Monitor 1 adds read-only runtime mode and fresh core-sensor readiness for
  native and internal bridge mode. PM OFF/warm-up is independent; the existing
  stock-only response-age diagnostic stays unavailable in native mode.
- Monitor 1 PM helper builds now reject incompatible EABI/float calling
  conventions on the stock Qt input and generated artifacts, including
  soft-float or missing float flags. This is static build admission; existing
  firmware, loader qualification and installation readiness are unchanged.

## 0.2.2 – independent firmware publication

- Move live firmware discovery off the latest HACS Release to a dedicated
  catalog branch and immutable profile tags in the same repository.
- Add a preview/publish workflow with source pins, public-placeholder checks,
  monotonic per-profile versions, create-only tags and one atomic CAS push.
- Preserve the original Lite 2 bytes and old combined release URLs. A frozen
  legacy catalog remains available to pre-0.2.2 readers during migration.
- Keep plugin-only releases from advancing firmware versions; firmware-only
  releases neither package nor bump the plugin. No automatic device OTA.
- Protect restored ESPHome time settings and allow earlier public firmware
  without the new design/motion selectors to retain its existing controls.

## 0.2.1 / Lite firmware 2

- Port guarded quiet PM operation for the qualified direct-I2C profile.
- Implement the reviewed Lite design, clock layouts, shared local/HA settings,
  slide transitions and two-step other-slot confirmation.
- Preserve original stock provenance and optional HA display feed during native
  updates and sealed profile adoption; no initial-installer expansion to MCU.
- Disable no-client/no-Wi-Fi reboot timers for standalone operation.

# Изменения

## 0.2.0 — 2026-11-07

- Подготовлены короткие версии прошивок 1, 2, 3… независимо для аппаратных
  профилей. Lite 1 показывает номер на экране и через HA, сохраняя
  точный build ID и отдельный OTA revision. Версия интеграции HACS — 0.2.0
- Monitor 1: S8 и SCD40 имеют отдельные исходные счётчики версии, общие для
  полного native/внутреннего bridge комплекта. Готовность первого установщика
  и автоматического updater от этого не меняется
- Продуктовая схема: только полный ESPHome для Lite/Monitor 1/Monitor 2;
  урезанные stock editions исключены. Fan-off допустимо отложить до версии 2;
  MCU-профили с неготовыми основными функциями остаются в разработке

- Lite: автоматический подхват прошивки с API профиля среди уже подключённых
  ESPHome-устройств HA. При переносе на другой сервер файл профиля не нужен:
  используется сохранённый в новом HA API-ключ, остальные настройки читаются
  с прибора в зашифрованном ответе. Установка остаётся отдельным действием
- Автоподхват сохраняет подтверждённый хеш только для прежней точной сборки.
  После изменения версии или времени компиляции прежние доказательства
  остаются в истории и не приписываются новому образу
- Lite 1: один тестовый прибор прошёл зашифрованное обновление от аккумулятора,
  проверку живых CO₂/T/RH, сохранения настроек/ключей и автоматического подхвата HA.
  Старым прошивкам нужно однократное обновление. PM OFF останавливает только
  опрос; выключения вентилятора в этой публичной версии пока нет
- Релизы: шаблон повторно используется по SHA входных исходников; изменение
  прошивки под прежней версией блокируется. Добавлена проверка совместимости
  C++ mbedTLS и Python AES-GCM на настоящем SDK

- Monitor 1: в мастере и компьютерном установщике добавлена отдельная
  read-only проверка условий Full UI. Сверяются native USB, текущая загрузка,
  bridge и точная пара программ; штатный PM prerequisite отделён от неизвестного
  состояния. Запуск, preload, загрузка файлов и повышение готовности не выполняются

- Monitor 1 BLE: повторно проверены первичные сведения о выводах RTL8723DS.
  Ошибочная AI-подсказка про pin24/RTS не принята; точная разводка Bluetooth
  платы всё ещё не подтверждена, аппаратные ограничения сохранены

- Monitor 1 USB компьютера: готовую приватную сборку можно скачать из мастера
  вместе с ADB-установщиком для macOS/Linux. Компиляция остаётся на HA, VM на
  компьютере не нужна. Заново читается реальный native USB и создаётся план;
  установка однократная, результат проверяется отдельно. Это терминальный
  экспериментальный путь; browser-only WebUSB writer и physical QA ещё впереди

- Monitor 1 USB сервера: отдельная экспериментальная установка stock bridge
  через мастер – прежние stage/commit/trial/arm, явная проверка прибора,
  сохранённая попытка без повторов и отдельное чтение после ручной загрузки.
  Добавлено приватное скачивание профиля и сохранённых исходных файлов.
  Первая установка на штатном CGS1 ещё не проверена; полный UI и компьютерный
  WebUSB writer остаются в работе, обычный HACS admission не расширен

- Monitor 1 USB сервера: готовую приватную сборку можно объединить со штатными
  файлами в проверенный установочный набор прямо в мастере. Повторная сборка
  не нужна. Это локальная подготовка без записи на прибор; browser writer
  и пробная установка через GUI ещё подключаются

- Monitor 1 USB: добавлена приватная фоновая сборка из закреплённых исходников
  на HA-сервере для обоих вариантов USB. Одно ядро, пониженный приоритет,
  контроль места и восстановление статуса без повторного запуска. На прибор
  этот этап ничего не записывает; USB writer/trial GUI остаётся в работе


- Monitor 1 USB: приватный профиль можно подготовить в мастере для обоих
  вариантов подключения. Сохранённое задание доступно после перезагрузки
  страницы; потерянный ответ проверяется без повторного создания ключа.
  Сборка и установка этим этапом не запускаются
- Monitor 1 USB: в мастере добавлено сохранение девяти исходных файлов
  через WebUSB компьютера или USB сервера HA. Проверяются размер/SHA и
  повторный источник; приватный архив скачивается без установки прошивки

- Monitor 1: отдельное read-only наблюдение bridge после обычной новой
  загрузки, с current kernel/API identity и двумя свежими wire samples.
  Без запуска, reboot, device writes или повышения готовности установщика

- Monitor 1: отдельное экспериментальное arm/disarm автозапуска bridge для
  следующей загрузки после успешного trial. Сохраняется recovery-флаг, PM
  остаётся выключен; без запуска, reboot, PID signals или заявления готовности

- Monitor 1: подготовленный USB plan можно провести одной экспериментальной
  командой через disabled stage, commit и ограниченный trial. Используются
  прежние проверки и receipts, без повторов, постоянной активации или GUI write

- Monitor 1 USB trial: ошибка завершения локального ADB больше не пропускает
  очистку собственного проверенного проброса и не подменяет результат trial.
  Неопределённая очистка сохраняется отдельно, без повторного запуска

- Monitor 1: уточнено исследование Bluetooth – pinout RTL8723DS, ограничения
  доступных PCB/FCC материалов и собранный Linux ARMv7 кандидат btproxy с
  Noise/active GATT. Аппаратная разводка и работа на CGS1 не подтверждены;
  установка и переключатель BLE остаются недоступны

## 0.1.8 — 2026-11-07

- Настройка бокового меню перенесена из отдельной карточки в компактное меню
  рядом с выбором языка; добавлены закрытие снаружи и по Escape

## 0.1.7 — 2026-11-07

- Имя разработчика в English теперь отображается как Vladislav Ivaschenko;
  при смене языка переключаются и подпись, и имя

## 0.1.6 — 2026-11-07

- В футер установщика добавлена отдельная строка «Разработка – Владислав
  Иващенко» со ссылкой на ivasch.ru. Публичная прошивка Lite не меняется

## 0.1.5 — 2026-11-07

- Переключатель показа пункта в боковом меню добавлен на страницу установщика.
  Он использует ту же настройку HA, сохраняется и действует без перезапуска

- Прошивки: стандартные HA UpdateEntity и каталог GitHub-релизов по аппаратным
  профилям. Первый backend — проверенный Lite direct-I2C; отдельные версия и
  ревизия прошивки, проверка раз в шесть часов, установка администратором.
  Персонализация внутри HA с прежними ключами и Wi-Fi/AP, USB/preflight,
  зашифрованная app-only OTA и проверка настроек/реальных источников после
  запуска. Старым установкам нужна явная подготовка профиля в HA; потерянный
  старый AP-пароль не восстанавливается автоматически. Неопределённая попытка
  переживает restart и никогда не отправляется повторно автоматически
- Первый каталог использует прежний проверенный public Lite ui25-polling1.
  Сам образ не изменён, приватные firmware в релиз не входят. Установка
  интеграции не запускает OTA приборов автоматически

## 0.1.4 – 2026-11-06

- HACS: для Monitor 1 добавлена экспериментальная проверка USB через
  компьютер (WebUSB) или HA-сервер (companion). Пока это чтение устройства;
  полный цикл первой прошивки ещё не подключён
- Образ Lite и его manifest сохранены без изменений из проверенного v0.1.3.
  Незавершённые Lite firmware изменения в этот релиз не включены
- Изменения native UI Monitor 1 ниже опубликованы как исходники. Обновление
  HACS само по себе не перепрошивает существующие Monitor 1

- Monitor 1: общий сохраняемый English / Русский для локального интерфейса
  и HA; переведены меню, заставки, даты и Wi-Fi feedback без смены entity IDs,
  control options или введённого текста

- Monitor 1: минимум дневной/ночной подсветки 2%; старые значения 1%/0,5%
  локально исправляются при запуске. Выключенный экран по-прежнему явно
  выбирается отдельно и пробуждается касанием без HA

- Monitor 1: отдельная экспериментальная проверка подключения через USB
  компьютера (WebUSB) или HA-сервера (companion). Оба пути читают одинаковые
  штатные отпечатки; полный GUI-цикл прошивки пока не подключён. Нет CDN,
  открытого ADB в LAN или записи на прибор на этом шаге

- Monitor 1: исполняемый экспериментальный USB trial соединяет готовые
  проверки, однократный запуск и независимую остановку; host проверяет
  kernel child/API и сохраняет неповторяемый receipt. Постоянная активация,
  WebUSB компьютера и USB companion HA ещё не готовы


- Monitor 1: разделены обновление уже установленного runtime и незавершённый
  первый USB/ADB-путь; публикация проверенных исходников не ждёт нового
  установщика, дополнительный initial guardian не требуется обычной OTA

- Monitor 1: actual guardian self-image/birth evidence и live reader join
  со stock scanner только для actual caller, без copied-image/PID whitelist;
  native fixtures отдельно, запуск guardian и hardware qualification не готовы

- Monitor 1: joined read-only pre-start scope связывает actual device/vendor/
  filesystem/stock/RAM/image/resource readers и creator intent с exact boot/RAM;
  full guardian, host authentication и hardware launch остаются отдельными

- Monitor 1: named pre-existing RAM scope и positive absence boot-lock check;
  stock collector также отказывает known RAM executables/maps, без создания
  каталогов, очистки истории, запуска или изменения hardware readiness

- Monitor 1: read-only stock/watchdog collector связывает process birth/parent
  и actual exe inode с fixed vendor scope; complete scans/maps/cmdline
  отказывают неполным данным, без signal/launch или hardware admission

- Monitor 1: read-only device identity reader для exact WLAN/boot/CO2/stock
  с fixed filesystem scope и отказом подменённым/неполным данным;
  INI не экспортируется, initial guardian и hardware install ещё не готовы

- Monitor 1: read-only fd-проверка девяти штатных файлов после disabled commit,
  связанная с host pins; подмена пути/байтов/metadata закрывает проверку,
  запуск и аппаратная квалификация остаются отдельными этапами

- Monitor 1: read-only pre-start kernel resource reader и portable parsers:
  conservative MemFree, обе TCP tables и отказ stale/malformed данным;
  без port reservation, cache credit или включения guardian/HACS installer

- Monitor 1: filesystem reader связывает новый trial marker только с actual
  creator-owned intent и повторной проверкой всех прежних pins; нет
  ignore-marker switch, повторного claim или автоматического запуска

- Monitor 1: read-only pre-intent filesystem scope связывает named root,
  payload/flags/plan/commit markers и отказывает неизвестной истории;
  full device collector/guardian и аппаратная установка ещё не готовы

- Monitor 1: отдельный admitted child-entry source с RAM cwd/preferences,
  фиксированными argv/env и очисткой унаследованных fd; hosted exec только
  собственного fixture, standalone guardian и hardware install ещё не готовы

- Monitor 1: device-side one-shot marker primitive с exact boot/root/creator,
  fixed O_EXCL, fsync/readback и единственным parent fork grant; нет
  adoption/retry/cleanup или включения standalone guardian/HACS

- Monitor 1: read-only joined review перед trial, точная RAM identity и
  обязательный device fd proof в policy; host report не разрешает запуск,
  память проверяется консервативно через MemFree для старого kernel

- Monitor 1: child-only no_new_privs до entry, обязательный policy ACK и
  проверка сохранения OOM/PDEATHSIG/NNP через fd-exec самого Linux fixture;
  parent/stock не меняются, device post-exec QA остаётся обязательной

- Monitor 1: read-only primitives для exact ARM image fd/hash/xattr и пустого
  private tmpfs; подмена/неполное чтение закрывают admission, execution и
  post-exec protection остаются отдельными неподтверждёнными этапами

- Monitor 1: Linux one-shot child primitive с preparation gate, child-only
  OOM/PDEATHSIG и bounded TERM/KILL; отдельный kernel fixture без запуска
  firmware, transport/ELF admission и standalone guardian ещё не подключены

- Monitor 1: pure policy первого ограниченного stock-bridge trial с обоими
  opt-out, проверкой owned child, fixed deadline и свежих Noise-показаний;
  execution adapter/guardian и физическая квалификация ещё не выполнены

- Monitor 1: отдельный experimental disabled script writer/rollback с новым
  consumed intent, marker и независимым whole-scope readback; оба opt-out
  сохраняются, activation и аппаратная квалификация ещё не выполнены

- Monitor 1: pure disabled commit/rollback policy и read-only review staged
  scope/процессов, отказ неизвестным/неполным состояниям и повторным writes;
  они подготавливают отдельный experimental writer, не дают write authority

- Monitor 1: экспериментальный USB staging только в новый disabled private
  каталог, consumed intent до записи, проверка ext4/места и read-only status;
  vendor scripts/процессы не меняются, аппаратная проверка ещё не выполнена

- Monitor 1: offline install plan связывает private capture/profile/source и
  настоящие ELF/helper/bootstrap pins, сохраняет recoverable payload и явные
  границы будущего live CAS; это ещё не запись или активация на приборе

- Monitor 1: read-only USB/ADB preflight с точной идентификацией и частным
  копированием фиксированных recovery-файлов; исходный startup hook восстановлен,
  обе полные startup/watchdog SHA воспроизводятся локально без записи на прибор

- Monitor 1: сквозные private source-сборки SCD40 и S8 прошли отдельно;
  добавлены инструкция candidate build и SHA-связанные bootstrap launchers,
  без включения installation/HACS admission

- Monitor 1: экспериментальный private candidate builder с отдельным SDK,
  явным профилем S8/SCD40 и production bridge без legacy trial API;
  installation admission остаётся закрытым до проверки

- Monitor 1: публичный исходник и проверяемая ARM-сборка штатного PM helper;
  Qt headers закреплены checksum, stock QtCore остаётся приватным input,
  build-only не запускает программу и не включает CGS1 installer

- Monitor 1: общие stock/full battery/charging/voltage entities; kernel gauge
  вместо расчёта процента из напряжения, корректный unknown/unavailable
- Monitor 1: отдельный sealed offline manual Wi-Fi, сохранение других сетей,
  no-SELECT rollback и DEFERRED boot для ручного editor
- Monitor 1: малый Noise recovery с inventory и защищённым удалением старых
  executable pairs; исправлено раннее startup admission перед поздним miio
- Добавлены portable C++ regression checks и описание реальных границ QA;
  CGS1 universal installer и Bluetooth proxy этим изменением не включаются

## 0.1.3 — 2026-11-06

- Lite: PM OFF больше не опускает GPIO13, что могло обрывать связь с CO₂.
  Выключатель останавливает только чтение PM и делает его показания unavailable;
  физическая остановка вентилятора этим выпуском не обещается.
- Сохранены восстановление настройки, отмена прогрева при OFF и новый прогрев
  при ON. Остальные GPIO и штатное выключение всего прибора не изменены.
- Публичный template пересобран; упаковка отвергает старый binary, даже если
  его собственная контрольная сумма правильная. UI и HACS-функции 0.1.2 сохранены.

## 0.1.2 — 2026-11-06

- Lite: выбор Bluetooth компьютера/телефона или Home Assistant; серверный путь
  использует локальные адаптеры и прокси с активными GATT-подключениями.
  В режиме HA браузеру Bluetooth не нужен; повторная сверка идентификатора,
  привязка к администратору и однократные BLE-настройка/OTA сохранены.
  Полная аппаратная проверка нового пути пока не выполнена.

- English по умолчанию в мастере, переключатель English / Русский; выбор
  сохраняется в браузере, форма и активная установка не пересоздаются
- Переведены подписи, Bluetooth-сообщения, статусы и ошибки сервера
- В параметрах интеграции добавлен переключатель бокового меню; он не
  перезапускает MQTT/HTTP и не прерывает сессии
- Служебная карточка установщика открывает мастер через «Перейти», даже
  когда пункт меню скрыт; права администратора сохранены
- Основной GitHub README переведён на английский, русская версия доступна
  через ссылку Русский в README.ru.md

- Stock 4.2.1 / HW 0001 выделен в отдельный MCU-профиль в разработке;
  готовой прошивки для него пока нет, установка остаётся заблокированной
- Добавлены переносимый receive-only CG/TLV parser, проверки границ под
  ASan/UBSan и перечень недостающих сведений для нового ESPHome backend
- Мастер выбирает профиль по каталогу и объясняет ограничение 4.2.1;
  повторный выбор неподдержанного прибора скрывает прежнюю форму установки

## 0.1.1 — 2026-11-06

- Обычное добавление интеграции больше не спрашивает IP и порты: адрес
  определяется через сетевые настройки HA, порты берутся по умолчанию
- При неудачном автоопределении спрашивается только локальный IP
- Ручная настройка адреса/портов вынесена в отдельные параметры интеграции
- Ранее заданные вручную значения сохранены; автоматический адрес обновляется
  при следующем запуске интеграции, в том числе после DHCP-изменения
- Первое полное аппаратное испытание браузерного мастера успешно: CGDN1,
  stock 4.5.8 / HW 0001, запуск ESPHome и живые CO₂/T/RH в HA

## 0.1.0 — 2026-11-06

- Исправлена обычная установка через HACS / Marketplace: опубликован release
  ZIP без обязательного включения предварительных версий
- Ветка `main` скрыта из списка загрузки: для zip_release нужен именно release
- Workflow различает обычные и предварительные теги
- Аппаратная готовность мастера не изменилась: он остаётся экспериментальным

## 0.1.0-beta.1 — 2026-11-06

- Единый публичный проект Lite, Monitor 1 и Monitor 2 с честной матрицей поддержки
- HACS-панель Lite: Web Bluetooth setup, локальный MQTT/HTTP, уникальные ключи
- Публичный UI25-шаблон с Inter/OFL и проверкой checksum/SHA/CRC
- Однократная OTA-команда с приватным журналом и проверкой native API
- Общие исходники CGS1 S8/SCD40; Monitor 2 остаётся unverified
- Новый мастер ещё требует полного испытания установки на реальном приборе
