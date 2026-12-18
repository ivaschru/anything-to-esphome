"""Release reuse guards: synthetic ZIP fixtures, no network/compiler/device."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch
import zipfile
from test_protocol import fixture, image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_template", ROOT / "tools/prepare_release_template.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTemplateTests(unittest.TestCase):
    def current_434_fixture(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        from tools import lite434_source
        for name in (*lite434_source.RECIPE_PATHS, "tools/lite434_source.py",
                     "custom_components/qingping_esphome/firmware_catalog.py"):
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((ROOT/name).read_bytes())
        path=root/"ports/lite/example.h";path.parent.mkdir(parents=True);path.write_text("// synthetic shared source")
        (root/"ports/lite-434").mkdir(parents=True)
        version="2026.11.10-ui25-434sources5"
        info={"version":version,"revision":8,"public_version":5,"backend":"esp32-noise-app-v1","minimum_integration":"0.2.9","summary":"Polling only"}
        (root/"firmware/lite434-release.json").write_text(json.dumps({"lite-434":info}))
        binary=fixture(version.encode())
        manifest=json.dumps({"model":"CGDN1","format":"esp32-app-fixed-slots-v1","ui":version,
            "profile":"lite-434","hardware":"0001","source_stock_version":"4.3.4","pm_policy":lite434_source.POLICY,
            "public_version":5,"size":len(binary),"sha256":hashlib.sha256(binary).hexdigest(),
            "slots":{k:binary.count(v) for k,v in image.SLOTS.items()},"release_source_sha256":lite434_source.source_digest(root)}).encode()
        prefix="https://raw.githubusercontent.com/ivaschru/anything-to-esphome/firmware-lite-434-v5/"
        asset=lambda name,data:{"url":prefix+name,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        index={"format":"qingping-esphome-firmware-catalog-v1","releases":{},"hardware_releases":{"lite-434":{**info,
            "image":asset("lite-434-template.bin",binary),"manifest":asset("lite-434-template.json",manifest),
            "release_url":"https://github.com/ivaschru/anything-to-esphome/tree/firmware-lite-434-v5"}}}
        mapping={"https://raw.githubusercontent.com/ivaschru/anything-to-esphome/firmware-catalog/firmware-catalog.json":json.dumps(index).encode(),prefix+"lite-434-template.bin":binary,prefix+"lite-434-template.json":manifest}
        return root,binary,manifest,lambda url,maximum:mapping[url]

    def test_434_reuses_own_immutable_pair_and_preserves_standard_lite_output(self):
        root,binary,manifest,opener=self.current_434_fixture()
        output=root/"custom_components/qingping_esphome/firmware";output.mkdir(parents=True)
        (output/"lite-template.bin").write_bytes(b"preserve independent Lite")
        with patch.object(release,"git_read",return_value=""):
            self.assertTrue(release.reuse_current(root,opener,profile="lite-434"))
        self.assertEqual((output/"lite-434-template.bin").read_bytes(),binary)
        self.assertEqual((output/"lite-434-template.json").read_bytes(),manifest)
        self.assertEqual((output/"lite-template.bin").read_bytes(),b"preserve independent Lite")

    def test_434_changed_source_cannot_rebuild_same_published_version(self):
        root,_,_,opener=self.current_434_fixture()
        (root/"ports/lite-434/changed.h").write_text("// changed source")
        with patch.object(release,"git_read",return_value=""),self.assertRaises(RuntimeError):
            release.reuse_current(root,opener,profile="lite-434")

    def advanced_434_catalog(self):
        """Model a v5 installer reading a v6 OTA catalog without live downloads."""
        root, binary, manifest, original = self.current_434_fixture()
        url = "https://raw.githubusercontent.com/ivaschru/anything-to-esphome/firmware-catalog/firmware-catalog.json"
        index = json.loads(original(url, 65536))
        latest = index["hardware_releases"]["lite-434"]
        key = ("lite-434", latest["version"], latest["revision"], latest["public_version"])
        self.assertIn(key, release.HACS_TEMPLATES)
        # Use the fixture's asset hashes. Only the v5 URLs exist in the
        # fixture, so accidentally following a v6 URL also fails this test.
        pins = {field: (latest[field]["size"], latest[field]["sha256"])
                for field in ("manifest", "image")}
        self.enterContext(patch.dict(release.HACS_TEMPLATES, {key: pins}))
        latest.update(version="2026.11.24-ui25-434charge6", revision=9, public_version=6)
        latest["release_url"] = latest["release_url"].replace("-v5", "-v6")
        for field in ("manifest", "image"):
            latest[field]["url"] = latest[field]["url"].replace("-v5/", "-v6/")
        self.enterContext(patch.object(release, "git_read", return_value=""))

        def read(path, maximum):
            return json.dumps(index).encode() if path == url else original(path, maximum)

        return root, binary, manifest, read

    def test_newer_ota_catalog_keeps_the_exact_installer_pair(self):
        root, binary, manifest, read = self.advanced_434_catalog()
        self.assertTrue(release.reuse_current(root, read, profile="lite-434"))
        output = root / "custom_components/qingping_esphome/firmware"
        self.assertEqual((output / "lite-434-template.bin").read_bytes(), binary)
        self.assertEqual((output / "lite-434-template.json").read_bytes(), manifest)

    def test_damaged_historical_asset_never_falls_through_to_compilation(self):
        root, _, _, read = self.advanced_434_catalog()

        def damaged(path, maximum):
            data = read(path, maximum)
            return bytes([data[0] ^ 1]) + data[1:] if path.endswith(".bin") else data

        with self.assertRaisesRegex(RuntimeError, "Published firmware image differs"):
            release.reuse_current(root, damaged, profile="lite-434")
        self.assertFalse((root / "custom_components/qingping_esphome/firmware").exists())

    def current_fixture(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        version="2026.11.07-ui25-profile1"
        for name in ("custom_components/qingping_esphome/image.py","custom_components/qingping_esphome/firmware_catalog.py","tools/firmware_source.py","tools/pm_policy.py","tools/native_update_build.py"):
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((ROOT/name).read_bytes())
        path=root/"ports/lite/source.h";path.parent.mkdir(parents=True);path.write_text("// public synthetic source\n")
        (root/"tools/build_lite.py").write_text("# synthetic compiler recipe\n")
        info={"version":version,"revision":2,"backend":"esp32-noise-app-v1","minimum_integration":"0.1.9","summary":"Public test release"}
        path=root/"firmware/releases.json";path.parent.mkdir();path.write_text(json.dumps({"lite":info}))
        binary=fixture(version.encode())
        manifest=json.dumps({"model":"CGDN1","format":"esp32-app-fixed-slots-v1","ui":version,"size":len(binary),"sha256":hashlib.sha256(binary).hexdigest(),"slots":{k:binary.count(v) for k,v in image.SLOTS.items()},"release_source_sha256":release.source_digest(root)}).encode()
        prefix="https://github.com/ivaschru/qingping-esphome/releases/download/v0.1.9/"
        def asset(n,data):return {"url":prefix+n,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        index={"format":"qingping-esphome-firmware-catalog-v1","releases":{"lite":{**info,"image":asset("lite-template.bin",binary),"manifest":asset("lite-template.json",manifest),"release_url":"https://github.com/ivaschru/qingping-esphome/releases/tag/v0.1.9"}}}
        mapping={"https://raw.githubusercontent.com/ivaschru/anything-to-esphome/firmware-catalog/firmware-catalog.json":json.dumps(index).encode(),prefix+"lite-template.bin":binary,prefix+"lite-template.json":manifest}
        calls=[]
        def opener(url,maximum):calls.append(url);return mapping[url]
        return root,binary,manifest,opener,calls,mapping

    def test_current_firmware_reuses_exact_published_pair_without_rebuild(self):
        root,binary,manifest,opener,calls,_=self.current_fixture()
        with patch.object(release,"git_read",return_value=""):
            self.assertTrue(release.reuse_current(root,opener))
        output=root/"custom_components/qingping_esphome/firmware"
        self.assertEqual((output/"lite-template.bin").read_bytes(),binary)
        self.assertEqual((output/"lite-template.json").read_bytes(),manifest)
        self.assertEqual(len(calls),3)

    def test_only_absent_new_channel_uses_legacy_build_bootstrap(self):
        root,binary,manifest,opener,calls,mapping=self.current_fixture()
        primary=next(iter(mapping));legacy="https://github.com/ivaschru/anything-to-esphome/releases/latest/download/firmware-catalog.json"
        mapping[legacy]=mapping[primary];mapping[primary]=None
        with patch.object(release,"git_read",return_value=""):
            self.assertTrue(release.reuse_current(root,opener))
        self.assertEqual(calls[:2],[primary,legacy])

    def test_same_version_with_changed_source_refuses_before_any_image_write(self):
        root,_,_,opener,_,_=self.current_fixture()
        (root/"ports/lite/source.h").write_text("// different committed source\n")
        with patch.object(release,"git_read",return_value=""),self.assertRaises(RuntimeError):
            release.reuse_current(root,opener)
        self.assertFalse((root/"custom_components/qingping_esphome/firmware").exists())

    def test_existing_current_output_never_downloads_or_overwrites(self):
        root,_,_,opener,calls,_=self.current_fixture()
        out=root/"custom_components/qingping_esphome/firmware";out.mkdir()
        (out/"lite-template.bin").write_bytes(b"preserve")
        with self.assertRaises(RuntimeError):release.reuse_current(root,opener)
        self.assertEqual(calls,[])
        self.assertEqual((out/"lite-template.bin").read_bytes(),b"preserve")

    def test_current_asset_digest_failure_is_not_permission_to_compile(self):
        root,_,_,opener,_,mapping=self.current_fixture()
        url=next(k for k in mapping if k.endswith("lite-template.bin"));mapping[url]+=b"tamper"
        with patch.object(release,"git_read",return_value=""),self.assertRaises(RuntimeError):
            release.reuse_current(root,opener)
        self.assertFalse((root/"custom_components/qingping_esphome/firmware").exists())

    def fixture(self):
        binary = b"explicit synthetic test image, never firmware"
        digest = hashlib.sha256(binary).hexdigest()
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("firmware/lite-template.bin", binary)
            archive.writestr("firmware/lite-template.json", json.dumps({"sha256": digest}).encode())
            archive.writestr("../../do-not-extract", b"not an output")
            archive.writestr("manifest.json", b"not an output")
        raw = data.getvalue()
        self.enterContext(patch.multiple(release, ARCHIVE_SHA=hashlib.sha256(raw).hexdigest(),
                                         IMAGE_SHA=digest, IMAGE_SIZE=len(binary)))
        return raw

    def test_only_the_fixed_matched_pair_is_written_and_unknown_members_are_not_extracted(self):
        raw = self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve();parent = root / "custom_components/qingping_esphome";parent.mkdir(parents=True)
            opener = lambda url, timeout: io.BytesIO(raw)
            release.reuse(root, opener=opener)
            output = parent / "firmware"
            self.assertEqual(sorted(path.name for path in output.iterdir()), ["lite-template.bin","lite-template.json"])
            self.assertFalse((root / "do-not-extract").exists())
            self.assertTrue(all(path.stat().st_mode & 0o777 == 0o600 for path in output.iterdir()))

    def test_tampered_archive_or_mismatched_manifest_never_produces_a_pair(self):
        raw = self.fixture()
        with self.assertRaises(RuntimeError):
            release.verified_files(raw + b"tampered")
        with patch.object(release, "IMAGE_SHA", "f"*64):
            with self.assertRaises(RuntimeError):
                release.verified_files(raw)

    def test_existing_outputs_are_preserved_before_any_download(self):
        self.fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve();output = root / "custom_components/qingping_esphome/firmware";output.mkdir(parents=True)
            file = output / "lite-template.bin";file.write_bytes(b"another build must be preserved")
            with patch.object(release.urllib.request, "urlopen") as opener:
                with self.assertRaises(RuntimeError):
                    release.reuse(root, opener=opener)
                opener.assert_not_called()
            self.assertEqual(file.read_bytes(), b"another build must be preserved")

    def test_unavailable_or_dirty_source_never_becomes_permission_to_rebuild(self):
        for evidence in (RuntimeError("Git unavailable"), " M ports/lite/cgdn1.yaml"):
            with self.subTest(evidence=type(evidence).__name__):
                kwargs = {"side_effect":evidence} if isinstance(evidence, Exception) else {"return_value":evidence}
                with patch.object(release, "git_read", **kwargs), patch.object(release, "reuse") as reused, \
                        patch.object(release.subprocess, "run") as compiled:
                    with self.assertRaises(RuntimeError):
                        release.main()
                    reused.assert_not_called();compiled.assert_not_called()

    def test_real_committed_source_matches_but_dirty_or_changed_firmware_cannot_reuse(self):
        # Exercise actual Git evidence, not a fabricated tree string. This is
        # a new local fixture repository with no remote, credentials or image.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            contents = {"ports/lite/example.yaml": b"explicit compile fixture\n",
                        "tools/build_lite.py": b"# synthetic recipe\n",
                        "custom_components/qingping_esphome/image.py": b"# synthetic personalizer\n"}
            for name, data in contents.items():
                path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Release fixture",
                    "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
                    cwd=root, stderr=subprocess.DEVNULL).decode().strip()
            git("init", "-q"); git("add", "--", *contents); git("commit", "-qm", "synthetic source")
            hashes = {name: hashlib.sha256(contents[name]).hexdigest() for name in release.SOURCE_SHAS}
            with patch.object(release, "LITE_TREE", git("rev-parse", "HEAD:ports/lite")), \
                    patch.object(release, "SOURCE_SHAS", hashes):
                self.assertTrue(release.compatible(root))
                changed = root / "ports/lite/example.yaml"; changed.write_bytes(b"new compile fixture\n")
                with self.assertRaises(RuntimeError):
                    release.compatible(root)
                git("add", "--", "ports/lite/example.yaml"); git("commit", "-qm", "new synthetic source")
                self.assertFalse(release.compatible(root))
