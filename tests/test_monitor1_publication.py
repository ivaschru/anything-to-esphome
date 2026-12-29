"""Real Git source/tag/CAS tests; no private program, profile or device access."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT/'tools'), *sys.path]):
    spec = importlib.util.spec_from_file_location('monitor1_publication', ROOT/'tools/publish_monitor1.py')
    publisher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publisher)
git = publisher.channel.git


class RuntimePublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'source'
        self.remote = Path(self.temp.name)/'remote.git'
        self.root.mkdir()
        git(self.root, 'init', '--bare', str(self.remote))
        git(self.root, 'init')
        git(self.root, 'config', 'user.name', 'Fixture')
        git(self.root, 'config', 'user.email', 'fixture@example.invalid')
        git(self.root, 'remote', 'add', 'origin', str(self.remote))
        port = self.root/'ports/monitor1'
        port.mkdir(parents=True)
        # These historical cases intentionally reconstruct the last immutable
        # pair of source kits, even when later hardware versions are added.
        lines = json.loads((ROOT/'ports/monitor1/release-versions.json').read_text())
        for name, first in publisher.channel.catalog.MONITOR1_SHARED.items():
            lines["profiles"][name]["public_version"] = first - 1
        (port/'release-versions.json').write_text(json.dumps(lines))
        (port/'runtime.cpp').write_text('// Synthetic source, not a sensor program\n')
        (port/'build_update_candidate.py').write_text('# Synthetic builder fixture\n')
        (self.root/'LICENSE').write_text('Synthetic license fixture')
        (self.root/'NOTICE.md').write_text('Synthetic third-party notice fixture')
        self.source = self.commit()
        self.package = publisher.public_source(self.root, self.source)
        self.values = [publisher.manifest(self.root, self.source, profile, self.package) for profile in publisher.PROFILES]
        self.previous = {'format':publisher.channel.catalog.CATALOG_FORMAT, 'releases':{}}

    def commit(self):
        git(self.root, 'add', 'ports', 'LICENSE', 'NOTICE.md')
        git(self.root, 'commit', '-m', 'Synthetic public source')
        return git(self.root, 'rev-parse', 'HEAD').decode().strip()

    def publish(self, head=None, previous=None, values=None, intent='intent.json'):
        return publisher.publish(self.root, values or self.values, self.package, head,
                                 previous or self.previous, self.source, self.root/intent)

    def test_source_archive_is_reproducible_and_ignores_dirty_and_untracked_inputs(self):
        (self.root/'ports/monitor1/runtime.cpp').write_text('DIRTY NOT PUBLISHED')
        (self.root/'ports/monitor1/secrets.yaml').write_text('PRIVATE FIXTURE NOT PUBLISHED')
        package = publisher.public_source(self.root, self.source)
        self.assertEqual(package, self.package)
        with tarfile.open(fileobj=io.BytesIO(package), mode='r:gz') as source:
            self.assertEqual(source.extractfile('ports/monitor1/runtime.cpp').read(), b'// Synthetic source, not a sensor program\n')
            self.assertNotIn('ports/monitor1/secrets.yaml',source.getnames())

    def test_nested_snapshot_uses_root_relative_committed_paths(self):
        nested = self.root/'.build/isolated-source'
        nested.mkdir(parents=True)
        self.assertEqual(publisher.public_source(nested,self.source),self.package)

    def test_tracked_generated_and_symlink_payloads_are_refused(self):
        for name in ('secrets.yaml','program.elf','library.so','archive.zip','build/result.json'):
            p = self.root/'ports/monitor1'/name
            p.parent.mkdir(exist_ok=True)
            p.write_text('synthetic private-looking fixture')
            source = self.commit()
            with self.subTest(name=name), self.assertRaises(ValueError):
                publisher.public_source(self.root, source)
            p.unlink()
        p = self.root/'ports/monitor1/link'
        p.symlink_to('runtime.cpp')
        source = self.commit()
        with self.assertRaises(ValueError):publisher.public_source(self.root,source)

    def test_distinct_hardware_and_explicit_delivery_never_enable_an_ota(self):
        self.assertEqual([v['hardware']['co2_type'] for v in self.values],[2,3])
        value = publisher.next_index(self.previous,self.values)
        self.assertEqual(publisher.channel.catalog.parse_catalog(value),{})
        for item in value['runtime_releases'].values():
            self.assertFalse(item['qualification']['automatic_update_ready'])
            self.assertFalse(item['qualification']['initial_installation_ready'])
            self.assertNotIn('image',item)
            self.assertEqual(item['build']['entry'], 'ports/monitor1/build_update_candidate.py')
        with self.assertRaises(ValueError):publisher.manifest(self.root,self.source,'lite-mcu421',self.package)

    def test_clock_feature_is_specific_to_the_s8_release(self):
        for item in self.values:
            advertised = any("clock sync" in feature for feature in item["features"])
            self.assertEqual(advertised, item["profile"] == "monitor1-s8")
        # A previous build reconstructed from its own archived version file
        # must retain its old feature list even when the publisher is newer.
        path = self.root / "ports/monitor1/release-versions.json"
        lines = json.loads(path.read_text())
        lines["profiles"]["monitor1-s8"]["public_version"] = 2
        path.write_text(json.dumps(lines))
        previous = self.commit()
        old = publisher.manifest(self.root, previous, "monitor1-s8", publisher.public_source(self.root, previous))
        self.assertFalse(any("clock sync" in feature for feature in old["features"]))

    def test_remote_restart_is_not_advertised_on_earlier_bridges(self):
        path = self.root / "ports/monitor1/release-versions.json"
        lines = json.loads(path.read_text())
        for item in self.values:
            self.assertTrue(any("Stock display" in feature for feature in item["features"]))
            readme = publisher.release_files(item, self.package)["README.md"].decode()
            for text in (readme, item["summary"]):
                self.assertLess(text.index("verified Xiaomi service"), text.index("проверенная служба Xiaomi"))
            self.assertLessEqual(len(item["summary"]), 255)
        # Reconstruct the two generations that predate update-specific
        # inspection. Never claim the new behavior for an older bridge.
        for profile, version in (("monitor1-s8", 4), ("monitor1-scd40", 3)):
            lines["profiles"][profile]["public_version"] = version
        path.write_text(json.dumps(lines))
        previous = self.commit()
        package = publisher.public_source(self.root, previous)
        for profile in lines["profiles"]:
            item = publisher.manifest(self.root, previous, profile, package)
            self.assertFalse(any("Stock display" in feature for feature in item["features"]))
            self.assertTrue(any("remote restart" in feature for feature in item["features"]))
            readme = publisher.release_files(item, package)["README.md"].decode()
            for text in (readme, item["summary"]):
                self.assertLess(text.index("Manual remote restart"), text.index("удалённая перезагрузка"))
        for profile, version in (("monitor1-s8", 3), ("monitor1-scd40", 2)):
            lines["profiles"][profile]["public_version"] = version
        path.write_text(json.dumps(lines))
        previous = self.commit()
        package = publisher.public_source(self.root, previous)
        for profile in lines["profiles"]:
            old = publisher.manifest(self.root, previous, profile, package)
            self.assertFalse(any("remote restart" in feature for feature in old["features"]))
            self.assertNotIn("summary", old)

    def test_shared_tags_require_matched_blank_programs_and_exact_pins(self):
        from test_monitor1_install import arm
        t = publisher.template
        versions = self.root/'ports/monitor1/release-versions.json'
        versions.write_bytes((ROOT/'ports/monitor1/release-versions.json').read_bytes())
        revision = self.commit()
        package = publisher.public_source(self.root, revision)
        sets, values = {}, []
        for line, row in json.loads(versions.read_bytes())["profiles"].items():
            version = row["public_version"]
            programs = {role: arm(1) + t.identity(line, version, role).encode().ljust(72, b"\0") + bytes(t.FIELDS.size)
                        for role in t.ROLES}
            for invalid in (None, {**programs, t.ROLES[0]: programs[t.ROLES[1]]},
                            {**programs, t.ROLES[0]: programs[t.ROLES[0]][:-1] + b"x"}):
                with self.assertRaises(ValueError):
                    publisher.manifest(self.root, revision, line, package, invalid)
            item = publisher.manifest(self.root, revision, line, package, programs)
            sets[line] = programs
            values.append(item)
            files = publisher.release_files(item, package, programs)
            self.assertIn("Нажмите «Обновить»", files["README.md"].decode())
            self.assertFalse(item["build"]["private_stock_qt_required"])
            for key in ("url", "size", "sha256"):
                broken = copy.deepcopy(item)
                broken["update"]["programs"][t.ROLES[0]][key] = None
                with self.assertRaises(ValueError):
                    publisher.channel.catalog.Monitor1Release.parse(line, broken)
            with self.assertRaises(ValueError):
                publisher.release_files(item, package, {**programs, t.ROLES[0]: programs[t.ROLES[0]] + b"x"})
        result = publisher.publish(self.root, values, package, None, self.previous, revision, self.root/'intent.json', sets)
        index = json.loads(publisher.channel.read_object(self.root, result["catalog_head"], "firmware-catalog.json"))
        releases = publisher.channel.catalog.parse_monitor1_releases(index)
        self.assertEqual(set(releases), set(sets))
        for line, release in releases.items():
            tag = publisher.channel.catalog.firmware_tag(line, release.public_version)
            head = result["refs"]["refs/tags/" + tag]
            self.assertEqual(len(release.templates), 3)
            for asset, role in zip(release.templates, t.ROLES):
                data = publisher.channel.read_object(self.root, head, role + ".template")
                self.assertEqual(data, sets[line][role])
                self.assertEqual(asset.sha256, publisher.channel.sha(data))

    def test_atomic_two_profile_publication_and_idempotent_readback(self):
        result = self.publish()
        self.assertEqual(result['state'],'published')
        for ref, head in result['refs'].items():
            self.assertEqual(publisher.channel.remote_ref(self.root,ref),head)
            self.assertEqual(publisher.channel.read_object(self.root,head,'monitor1-runtime-source.tar.gz'),self.package)
        previous = json.loads(publisher.channel.read_object(self.root,result['catalog_head'],'firmware-catalog.json'))
        again = self.publish(result['catalog_head'],previous)
        self.assertEqual(again['state'],'already_published')
        self.assertEqual(again['catalog_head'],result['catalog_head'])

    def test_existing_versions_and_tags_cannot_be_relabelled(self):
        result = self.publish()
        old = publisher.next_index(self.previous,self.values)
        changed = copy.deepcopy(self.values)
        changed[0]['source_commit'] = '1'*40
        with self.assertRaises(ValueError):publisher.next_index(old,changed)
        with self.assertRaises(ValueError):self.publish(result['catalog_head'],values=changed,intent='changed.json')
        self.assertFalse((self.root/'changed.json').exists())

    def test_catalog_race_leaves_no_partial_tags(self):
        original = publisher.channel.save_intent
        def race(path,value):
            original(path,value)
            competing=publisher.channel.commit(self.root,{'firmware-catalog.json':publisher.encoded(self.previous)},None,'Competing index')
            git(self.root,'push','origin',competing+':'+publisher.channel.BRANCH)
        with patch.object(publisher.channel,'save_intent',side_effect=race),self.assertRaises(RuntimeError):
            self.publish()
        for row in self.values:
            tag = publisher.channel.catalog.firmware_tag(row['profile'], row['public_version'])
            self.assertIsNone(publisher.channel.remote_ref(self.root, 'refs/tags/' + tag))
        self.assertTrue((self.root/'intent.json').exists())


if __name__ == '__main__':unittest.main()
