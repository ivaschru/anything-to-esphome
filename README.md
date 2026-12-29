# monitor1-scd40 – firmware runtime 4

## English

With integration 0.3.20, future updates can continue if the verified Xiaomi service retains display access.

This is the **source-built full ESPHome runtime** for CGS1 / CO2 type 3.
It is not an ESP32 BIN and cannot be uploaded through the Lite updater.

Source commit: `703ba39b97ab675ec3016fc4c78c46c4b289439b`. The source archive and release.json are immutable.
Do not boot public placeholders or publish locally compiled personalized programs.

## Build for an existing installation

Clone https://github.com/ivaschru/anything-to-esphome. Check out exactly
`703ba39b97ab675ec3016fc4c78c46c4b289439b`, then follow `ports/monitor1/BUILD_CANDIDATE.md` from that commit.
Use a private 0600 profile, the matching original private QtCore and the pinned SDK.
The builder generates the actual native/guardian/bridge hashes in dependency order.
Keep the existing API key, node name and API MAC. Its result stays private.

The downloadable source archive is an inspection copy of ports/monitor1 and its
license, not a standalone Git checkout or substitute for the exact source commit.
Neither downloading nor compiling performs an installation or contacts hardware.
For Home Assistant installation use `ports/monitor1/build_update_candidate.py` with the exact
`--source-ref` above. Prepare both private builds using the Monitor 1 README.
The source kit never starts an automatic build or installation.

Existing S8 and SCD40 private runtimes passed real sensor/UI/settings and software
reboot tests. That does not establish hardware QA for newly built release bytes.
See release.json for the exact compatibility, delivery and qualification boundary.

## Русский

С интеграцией 0.3.20 следующие обновления смогут продолжиться, если проверенная служба Xiaomi сохранила доступ к экрану.

Это исходники полной прошивки ESPHome для CGS1 с профилем monitor1-scd40.
Новая функция заработает после установки. Старый сеанс на версии без
этой функции может потребовать однократной перезагрузки прибора на месте.

Для сборки используйте исходники из коммита `703ba39b97ab675ec3016fc4c78c46c4b289439b`, личный профиль
прибора с правами 0600, штатную библиотеку QtCore и указанную версию SDK.
Сохраните прежние имя, API MAC и ключ API. Следуйте инструкции в
`ports/monitor1/BUILD_CANDIDATE.md`. Не публикуйте личные сборки.

Для ручной установки через Home Assistant подготовьте обе сборки по
`ports/monitor1/README.md` с помощью `build_update_candidate.py`.
Загрузка исходников и сборка не запускают обновление. Эту версию на
физическом устройстве ещё не проверяли.
