"""Hue Bridge discovery, pinned local HTTPS, and Hue Entertainment streaming."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import ssl
from dataclasses import asdict, dataclass
from uuid import UUID


@dataclass(frozen=True)
class Channel:
    id: int
    target: str
    name: str


@dataclass(frozen=True)
class Area:
    id: str
    name: str
    channels: tuple[Channel, ...]


def saved_areas(cache, bridge):
    if not bridge or cache.get("bridge") != bridge:
        return []
    try:
        return [Area(row["id"], row["name"], tuple(Channel(**ch) for ch in row["channels"]))
                for row in cache.get("areas", [])]
    except (TypeError, KeyError):
        return []


def cache_areas(bridge, areas):
    return {"bridge": bridge, "areas": [asdict(area) for area in areas]}


class Bridge:
    def __init__(self, host: str, pairing: dict):
        self.host = str(ipaddress.IPv4Address(host.strip()))
        self.pairing = pairing

    def request(self, path, method="GET", body=None, *, pairing=False):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        connection = http.client.HTTPSConnection(self.host, timeout=5, context=context)
        try:
            connection.connect()
            cert = connection.sock.getpeercert(binary_form=True)
            fingerprint = "cert:" + hashlib.sha256(cert).hexdigest()
            if self.pairing.get("pin", "").startswith("spki:"):
                from cryptography import x509
                from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
                key = x509.load_der_x509_certificate(cert).public_key()
                fingerprint = "spki:" + hashlib.sha256(
                    key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).hexdigest()
            # Check the bridge pin before transmitting the stored application key.
            if not pairing and self.pairing.get("pin") != fingerprint:
                raise ValueError("The bridge certificate changed. Check the bridge IP and pair again.")
            headers = {"Content-Type": "application/json"}
            if self.pairing.get("username"):
                headers["hue-application-key"] = self.pairing["username"]
            connection.request(method, path, None if body is None else json.dumps(body), headers)
            response = connection.getresponse()
            raw = response.read()
            if response.status >= 400:
                raise RuntimeError(f"Hue Bridge returned HTTP {response.status}. Check the pairing.")
            if path == "/auth/v1":
                return response.getheader("hue-application-id")
            data = json.loads(raw)
            if isinstance(data, list):
                for result in data:
                    if "error" in result:
                        raise RuntimeError(result["error"]["description"])
            elif data.get("errors"):
                raise RuntimeError(data["errors"][0]["description"])
            return (data, fingerprint) if pairing else data["data"]
        finally:
            connection.close()

    @classmethod
    def pair(cls, host):
        bridge = cls(host, {})
        data, fingerprint = bridge.request(
            "/api", "POST", {"devicetype": "ddr_hue#python", "generateclientkey": True},
            pairing=True,
        )
        return dict(data[0]["success"], pin=fingerprint, host=bridge.host)

    def resource(self, kind):
        return self.request(f"/clip/v2/resource/{kind}")

    def areas(self):
        areas = self.resource("entertainment_configuration")
        services = {row["id"]: row["owner"]["rid"] for row in self.resource("entertainment")}
        lights = {row["owner"]["rid"]: row["metadata"]["name"] for row in self.resource("light")}
        devices = {row["id"]: row["metadata"]["name"] for row in self.resource("device")}
        return [Area(row["id"], row.get("metadata", {}).get("name", row["id"]),
                     area_channels(row, services, lights, devices)) for row in areas]

    def health(self):
        services = {row["id"]: row["owner"]["rid"] for row in self.resource("entertainment")}
        links = {row["owner"]["rid"]: row["status"] for row in self.resource("zigbee_connectivity")}
        return {key: links.get(device, "unknown") for key, device in services.items()}


def area_channels(area, services, lights, devices):
    channels = []
    for channel in area["channels"]:
        members = sorted((m["service"]["rid"], m.get("index", 0)) for m in channel["members"])
        key = "+".join(f"{rid}:{index}" for rid, index in members)
        names = " + ".join(lights.get(services.get(rid), devices.get(services.get(rid), "Light"))
                           for rid, _ in members)
        channels.append(Channel(channel["channel_id"], key, f"{names} (channel {channel['channel_id']})"))
    return tuple(channels)


class Stream:
    def __init__(self, bridge: Bridge, area_id: str, targets: set[str]):
        from hue_entertainment import HueDtlsStreamer

        self.bridge = bridge
        self.path = f"/clip/v2/resource/entertainment_configuration/{UUID(area_id)}"
        area, = bridge.request(self.path)
        if area["status"] != "inactive":
            raise RuntimeError("The area already has a stream. Stop Hue Sync or the other controller.")
        self.channels = {ch.target: ch.id for ch in area_channels(area, {}, {}, {})}
        if not targets or not targets <= self.channels.keys():
            raise ValueError("Refresh areas and assign each light to a channel in the selected area.")
        self.transport = HueDtlsStreamer()
        identity = bridge.request("/auth/v1")
        if not identity:
            raise RuntimeError("The bridge did not return an Entertainment application ID.")
        bridge.request(self.path, "PUT", {"action": "start"})
        try:
            self.transport.connect(bridge.host, identity, bridge.pairing["clientkey"], area_id)
        except Exception:
            try:
                self.stop()
            except Exception:
                pass
            raise

    @property
    def connected(self):
        return self.transport.is_connected

    def send(self, colors):
        from hue_entertainment import LightColorCommand

        self.transport.send_colors([
            LightColorCommand(self.channels[key], *(component * 257 for component in rgb))
            for key, rgb in colors.items() if key in self.channels
        ])

    def stop(self):
        try:
            self.transport.disconnect()
        finally:
            self.bridge.request(self.path, "PUT", {"action": "stop"})


def import_legacy(executable, host, legacy_settings=None):
    """Read the old Windows user's DPAPI-protected pairing without PowerShell."""
    import ctypes as c
    from pathlib import Path

    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key
    from defusedxml import ElementTree

    class Blob(c.Structure):
        _fields_ = [("size", c.c_uint32), ("data", c.POINTER(c.c_ubyte))]

    def decrypt(text):
        data = bytes.fromhex(text)
        source = (c.c_ubyte * len(data)).from_buffer_copy(data)
        result = Blob()
        api = c.WinDLL("crypt32", use_last_error=True).CryptUnprotectData
        api.argtypes = [c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                        c.c_void_p, c.c_uint32, c.POINTER(Blob)]
        if not api(c.byref(Blob(len(data), source)), None, None, None, None, 1, c.byref(result)):
            raise c.WinError(c.get_last_error())
        free = c.WinDLL("kernel32").LocalFree
        free.argtypes = [c.c_void_p]
        free.restype = c.c_void_p
        try:
            return c.string_at(result.data, result.size).decode("utf-16-le")
        finally:
            free(result.data)

    folder = Path(executable).parent / "Litra Glow"
    keys_path = folder / "bridge-keys.xml"
    if legacy_settings and legacy_settings.is_file():
        keys_path = legacy_settings
    xml = ElementTree.parse(keys_path)
    ns = {"p": "http://schemas.microsoft.com/powershell/2004/04"}
    keys = {
        item.attrib["N"]: decrypt(item.text)
        for item in xml.findall(".//p:MS/p:SS", ns) if "N" in item.attrib
    }
    for entry in xml.findall(".//p:En", ns):
        key = entry.find("p:S", ns)
        if key is not None:
            encrypted = entry.find("p:SS", ns)
            keys[key.text] = decrypt(encrypted.text) if encrypted is not None else (
                next((item.text for item in entry if item is not key), None))
    if not keys.get("App") or not keys.get("Client"):
        raise ValueError("Missing prior Hue pairing. Use the Windows account that paired DDR Hue.")
    pin = keys.get("Pin")
    if pin and pin.startswith("sha256//"):
        import base64
        pin = base64.b64decode(pin.removeprefix("sha256//")).hex()
    else:
        public_key = load_pem_public_key((folder / "bridge-pubkey.pem").read_bytes())
        pin = hashlib.sha256(public_key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    pairing = dict(host=host, username=keys["App"], clientkey=keys["Client"], pin="spki:" + pin)
    Bridge(host, pairing).resource("entertainment_configuration")
    return pairing
