"""CGS1 public template wire format. No HA dependencies or device IO.

Build tooling and Home Assistant both verify the same blank record. No
downloaded metadata can choose offsets, field widths or a write program.
"""
import base64
import hashlib
import re
import struct

# Keep the format byte-for-byte identical to ports/monitor1/shared_profile.h.
# Plain byte arrays avoid endian or host pointer-size dependencies.
FIELDS = struct.Struct("19s70s65s64s121s6s32s65s65s")
ROLES = ("guardian-program", "native-program", "bridge-program")
PROFILES = {"monitor1-s8": 2, "monitor1-scd40": 3}
FORMAT = "cgs1-local-profile-v1"


def identity(profile, version, role):
    if profile not in PROFILES or role not in ROLES:
        raise ValueError("Unknown Monitor 1 template")
    return f"CGS1-TEMPLATE/1/{profile}/{version}/{role}"


def field_offset(body, profile, version, role):
    # A personalized or partly written record is never publishable or
    # reusable as a blank image. In particular, a guardian receives no key.
    tag = identity(profile, version, role).encode().ljust(72, b"\0")
    pos = body.find(tag)
    if (pos < 0 or body.count(b"CGS1-TEMPLATE/1/") != 1
            or body[pos+72:pos+72+FIELDS.size] != bytes(FIELDS.size)):
        raise ValueError("Missing, duplicate or nonempty Monitor 1 record")
    return pos + 72


def mac_bytes(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}", value):
        raise ValueError("Invalid hardware identity")
    addr = bytes.fromhex(value.replace(":", ""))
    if addr[0] & 1 or not any(addr):
        raise ValueError("Expected a unicast hardware identity")
    return addr


def personalize(templates, profile, version, values, pm_sha):
    """Derive each hash after personalization, before filling its consumer.

    Stock PM is not upgraded over this path. The trusted installed build
    supplies its digest. The bridge consumes the two exact finished hashes
    and the same byte counts compiled into its staging limits.
    """
    wlan, api = values["wlan_mac"], values["api_mac"]
    node, friendly = values["node_name"], values["friendly_name"]
    key = base64.b64decode(values["api_encryption_key"], validate=True)
    mac = mac_bytes(api)
    if (values["model"] != "CGS1" or values["stock_version"] != "4.1.8_0287"
            or values["co2_type"] != PROFILES[profile] or mac_bytes(wlan) == mac
            or not mac[0] & 2 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", node)
            or not friendly or not friendly.isprintable() or len(friendly.encode()) > 120 or "/" in friendly
            or len(key) != 32 or not any(key) or not re.fullmatch("[a-f0-9]{64}", pm_sha)):
        raise ValueError("Incompatible Monitor 1 profile")
    result, hashes = {}, {}
    for role in ROLES:
        public = templates[role]
        start = field_offset(public, profile, version, role)
        # The independent guardian needs only the board check. Never give
        # its process a copy of HA's Noise secret or API identity.
        host = role != "guardian-program"
        data = FIELDS.pack((wlan + "\n").encode(), (node + ".prefs").encode(), pm_sha.encode(),
                           node.encode() if host else b"", friendly.encode() if host else b"",
                           mac if host else b"", key if host else b"",
                           hashes.get("guardian-program", b""), hashes.get("native-program", b""))
        result[role] = public[:start] + data + public[start+len(data):]
        hashes[role] = hashlib.sha256(result[role]).hexdigest().encode()
    return result
