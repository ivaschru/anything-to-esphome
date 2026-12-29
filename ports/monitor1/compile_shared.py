"""Bind the generated ESPHome host to a local profile at program start.

Only the generated source for this public build is edited. The SDK itself,
private builds and the USB trial compiler never see these replacements.
"""
from pathlib import Path
import re
import sys


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected Monitor 1 SDK generation")
    return text.replace(old, new)


def bind_generated(src, role):
    main = src / "main.cpp"
    text = main.read_text()
    # The SDK emits literal byte lengths for these two StringRefs. Derive
    # both lengths from the actual fields, including multi-byte UTF-8 names.
    text = once(text, 'App.pre_setup("cgs1-public", 11, "CGS1 Public", 11);',
                'App.pre_setup(cgs1_update::settings.node, strlen(cgs1_update::settings.node), '
                'cgs1_update::settings.friendly, strlen(cgs1_update::settings.friendly));')
    # Neither API nor OTA may retain the generation-only dummy key. Both
    # consumers must point at the very same private bytes after installation.
    text, removed = re.subn(r"^static constexpr uint8_t noise_psk\[\] PROGMEM = \{[^}]+\};$",
                            "", text, flags=re.MULTILINE)
    if removed != 1 or text.count("->set_noise_psk(noise_psk);") != 2:
        raise ValueError("Expected one generated key and two encrypted transports")
    text = text.replace("->set_noise_psk(noise_psk);", "->set_noise_psk(cgs1_update::settings.noise_key);")
    if role == "native-program":
        # The generated YAML comment also contains early(), but retains the
        # YAML id() syntax. Bind only the actual compiled C++ invocation.
        text = once(text, 'cgs1_full::early("' + "a"*64 + '", *full_native_ota,',
                    'cgs1_full::early(cgs1_update::settings.guardian_sha, *full_native_ota,')
    elif role == "bridge-program":
        # Sizes remain compile-time limits. Only the two SHA values depend
        # on which device will use these fixed-size programs.
        for index, (marker, field) in enumerate((("b", "native_sha"), ("a", "guardian_sha"))):
            text, count = re.subn(r'(full_runtime->set_artifact\(' + str(index) + r', \d+, )"'
                                  + marker*64 + r'"\);', r'\1cgs1_update::settings.' + field + ');', text)
            if count != 1:
                raise ValueError("Missing compiled artifact pin")
    else:
        raise ValueError("Unknown ESPHome program")
    main.write_text('#include "shared_profile.h"\n' + text)
    helper = src / "esphome/components/host/helpers.cpp"
    mac = once(helper.read_text(),
               "  static const uint8_t esphome_host_mac_address[MAC_ADDRESS_SIZE] = USE_ESPHOME_HOST_MAC_ADDRESS;\n"
               "  memcpy(mac, esphome_host_mac_address, sizeof(esphome_host_mac_address));",
               "  memcpy(mac, cgs1_update::settings.api_mac, MAC_ADDRESS_SIZE);")
    helper.write_text('#include "shared_profile.h"\n' + mac)


def main():
    from esphome import __main__ as cli
    role, config = sys.argv[1:]
    compile_program = cli.compile_program

    def compile_bound(args, settings):
        # This hook runs after ESPHome finishes writing the entire tree
        # and before its host toolchain reads any of the generated files.
        bind_generated(Path(cli.CORE.build_path) / "src", role)
        return compile_program(args, settings)

    cli.compile_program = compile_bound
    return cli.run_esphome(["esphome", "compile", config])


if __name__ == "__main__":
    sys.exit(main())
