import hashlib
import importlib.machinery
import importlib.util
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
HELPER_PATH = REPOSITORY_ROOT / "helper" / "chromium-widevine"
CRX_PATH = REPOSITORY_ROOT / "Packaging" / "rpm" / "chromium-widevine.crx"
DESCRIPTOR_PATH = (
    REPOSITORY_ROOT
    / "Packaging"
    / "rpm"
    / "mkgjnlllemldgamnbcgemcecicgmeaid.json"
)
EXPECTED_EXTENSION_ID = "mkgjnlllemldgamnbcgemcecicgmeaid"
EXPECTED_CRX_SHA256 = "d818523ce1928ebd797a4b0afb7caea9d63fbf5496e7eeb6052e332911d3741a"


def _load_helper_module():
    loader = importlib.machinery.SourceFileLoader("chromium_widevine_helper", str(HELPER_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
    raise ValueError("truncated protobuf varint")


def _protobuf_bytes_fields(data: bytes):
    offset = 0
    while offset < len(data):
        tag, offset = _read_varint(data, offset)
        field_number = tag >> 3
        wire_type = tag & 7
        if wire_type == 0:
            _value, offset = _read_varint(data, offset)
        elif wire_type == 1:
            offset += 8
        elif wire_type == 2:
            length, offset = _read_varint(data, offset)
            end = offset + length
            if end > len(data):
                raise ValueError("truncated protobuf bytes field")
            yield field_number, data[offset:end]
            offset = end
        elif wire_type == 5:
            offset += 4
        else:
            raise ValueError(f"unsupported protobuf wire type: {wire_type}")


def _extension_id_from_crx3(path: Path) -> str:
    data = path.read_bytes()
    if data[:4] != b"Cr24" or struct.unpack_from("<I", data, 4)[0] != 3:
        raise ValueError("not a CRX3 package")
    header_size = struct.unpack_from("<I", data, 8)[0]
    header = data[12:12 + header_size]
    signed_header = next(value for field, value in _protobuf_bytes_fields(header) if field == 10000)
    crx_id = next(value for field, value in _protobuf_bytes_fields(signed_header) if field == 1)
    if len(crx_id) != 16:
        raise ValueError("invalid CRX ID length")
    return "".join(chr(ord("a") + int(nibble, 16)) for nibble in crx_id.hex())


class PackagedExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helper = _load_helper_module()

    def test_crx_identity_checksum_and_version_match_descriptor(self):
        descriptor = json.loads(DESCRIPTOR_PATH.read_text(encoding="utf-8"))
        self.assertEqual(_extension_id_from_crx3(CRX_PATH), EXPECTED_EXTENSION_ID)
        self.assertEqual(hashlib.sha256(CRX_PATH.read_bytes()).hexdigest(), EXPECTED_CRX_SHA256)
        self.assertEqual(
            descriptor,
            {
                "external_crx": "/usr/share/chromium-widevine/chromium-widevine.crx",
                "external_version": "1.0.8",
            },
        )
        with zipfile.ZipFile(CRX_PATH) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        self.assertEqual(manifest["version"], descriptor["external_version"])

    def test_native_host_allows_packaged_and_unpacked_ids(self):
        expected_origins = {
            f"chrome-extension://{extension_id}/"
            for extension_id in self.helper.KNOWN_EXTENSION_IDS
        }
        static_manifest = json.loads(
            (REPOSITORY_ROOT / "helper" / "chromium-widevine-native-host.json").read_text(
                encoding="utf-8"
            )
        )
        generated_manifest = self.helper._native_host_manifest(Path("/usr/libexec/test-helper"))
        self.assertEqual(set(static_manifest["allowed_origins"]), expected_origins)
        self.assertEqual(set(generated_manifest["allowed_origins"]), expected_origins)

    def test_packaged_extension_prevents_duplicate_unpacked_injection(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            user_data_dir = Path(temporary_directory)
            preferences_path = user_data_dir / "Default" / "Preferences"
            preferences_path.parent.mkdir(parents=True)
            preferences_path.write_text(
                json.dumps(
                    {
                        "extensions": {
                            "settings": {
                                EXPECTED_EXTENSION_ID: {"state": 1},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(self.helper, "EXTENSION_PATH", REPOSITORY_ROOT / "extension"):
                args = self.helper._inject_extension_arg(["--restore-last-session"], user_data_dir)
            self.assertEqual(args, ["--restore-last-session"])

    def test_unpacked_extension_remains_a_fallback(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            user_data_dir = Path(temporary_directory)
            with mock.patch.object(self.helper, "EXTENSION_PATH", REPOSITORY_ROOT / "extension"):
                args = self.helper._inject_extension_arg([], user_data_dir)
            self.assertEqual(args, [f"--load-extension={REPOSITORY_ROOT / 'extension'}"])


if __name__ == "__main__":
    unittest.main()
