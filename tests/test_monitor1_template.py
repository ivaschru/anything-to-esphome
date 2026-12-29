"""Verify the public blank ABI against the firmware's compiled C++ reader."""
import base64
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("template", ROOT/"custom_components/qingping_esphome/monitor1_template.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)


def values(line):
    return dict(model="CGS1", stock_version="4.1.8_0287", co2_type=t.PROFILES[line],
                wlan_mac="00:11:22:33:44:55", api_mac="02:11:22:33:44:55",
                node_name="example", friendly_name="Датчик", api_encryption_key=base64.b64encode(bytes(range(32))))


class SharedProfileTests(unittest.TestCase):
    def test_blank_marker_key_isolation_and_hash_order(self):
        for line in t.PROFILES:
            profile = values(line)
            public = {r: t.identity(line, 10, r).encode().ljust(72, b"\0") + bytes(t.FIELDS.size) for r in t.ROLES}
            images = t.personalize(public, line, 10, profile, "d"*64)
            for role in t.ROLES:
                self.assertEqual(len(public[role]), len(images[role]))
                for invalid in (images[role], public[role] * 2, public[role][:-1]):
                    with self.assertRaises(ValueError):
                        t.field_offset(invalid, line, 10, role)
                with self.assertRaises(ValueError):
                    t.field_offset(public[role], line, 11, role)
            guardian, native, bridge = (images[k] for k in t.ROLES)
            self.assertNotIn(bytes(range(32)), guardian)
            for program in native, bridge:
                self.assertIn(bytes(range(32)), program)
                self.assertIn(hashlib.sha256(guardian).hexdigest().encode(), program)
            self.assertIn(hashlib.sha256(native).hexdigest().encode(), bridge)
            for override in (dict(co2_type=1), dict(friendly_name="Я"*61),
                             dict(api_mac=profile["wlan_mac"]), dict(api_encryption_key="")):
                with self.assertRaises(ValueError):
                    t.personalize(public, line, 10, {**profile, **override}, "d"*64)

    @unittest.skipUnless(sys.platform.startswith("linux"), "ELF reader runs on Linux")
    def test_optimized_program_reads_local_fields_and_refuses_empty_template(self):
        # An optimizer folding a zero-valued initializer would always exit
        # even after a correct binary patch. Execute the optimized reader.
        source = r'''
#include "device_profile.h"
#include <cstdio>
int main() {
  const auto &s = cgs1_update::settings;
  std::printf("%s%s|%s|%s|%s|%u|%u|%s|%s", cgs1_device_profile::WLAN_MAC_LINE,
              cgs1_device_profile::SDK_PREFS_FILE, cgs1_device_profile::PM_HELPER_SHA,
              s.node, s.friendly, unsigned(s.api_mac[5]), unsigned(s.noise_key[31]),
              s.guardian_sha, s.native_sha);
}'''
        with tempfile.TemporaryDirectory() as tmp:
            file, binary = Path(tmp)/"fixture.cpp", Path(tmp)/"reader"
            file.write_text(source)
            line = "monitor1-s8"
            public = {}
            for role in t.ROLES:
                tag = t.identity(line, 6, role)
                subprocess.run(["g++", "-O3", "-std=c++17", "-I", str(ROOT/"ports/monitor1"),
                                '-DCGS1_TEMPLATE_ID="' + tag + '"', str(file), "-o", str(binary)], check=True)
                public[role] = binary.read_bytes()
                self.assertEqual(subprocess.run([binary]).returncode, 78)
            result = t.personalize(public, line, 6, values(line), "d"*64)
            binary.write_bytes(result["bridge-program"])
            hashes = [hashlib.sha256(result[role]).hexdigest() for role in t.ROLES[:2]]
            self.assertEqual(subprocess.check_output([binary]).decode(),
                             "00:11:22:33:44:55\nexample.prefs|" + "d"*64 +
                             "|example|Датчик|85|31|" + "|".join(hashes))
