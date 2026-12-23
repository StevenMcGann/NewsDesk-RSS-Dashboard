"""Verify release manifests with the Windows CNG RSA/SHA-256 implementation."""
import ctypes
import hashlib
import json
import os
import re
import struct

import config
from update_package import parse_version

# Public modulus of the owner's dedicated RSA-3072 release signing key.
# Private key material stays with the owner. No test key or remote key is trusted.
PUBLIC_MODULUS_HEX = "c1f64fe831c9909ecbae0894e697bb0ce328a57d61b25ffa09ed71189057a946d78100d95833fb76c2c4cd9a1e1bd6a00434a10ce6554ccdc6835cd6bfc00d6da9bacd53169f030dc3c040d8f1f34ea0868208fe796b676575e14fe4070a9a5c3bdfc506df334562ca6da100c8207dfeb89157182136f79973f19c3f92cc51fcd36b3d9a7c5d7a97edea270c32287d907e2f6d4b3883ae1fceb3d4821ad635e1b2d0f7e0be50221dc2d74f2eb8d45d7eadfd474275b809e2462eb38188c3faa70d418638ce983c714f19b5e5f08b99450b59776c9909e656ff4a4d20849966eb427af3a825e0038316402d6561bed23a971abc9f55f9b792bec74daafc0a0095fd5e2094d24de6adda2b0e9c24295f17eccb40b231598d8abd356d6fb02e1f7a6c26056fbcae99841fc090d00de9ea687dc898bf2b23fc04a9d3a0368b35a3d2259eb023e8215d5f3ba7dbe602f8fb4fe447943f519f8f9259f5f8d390627755e234ceb0c17e949ba8ad865b3f1719a74ce8b4b6e26f9abe473fffa265cd6af9"
PUBLIC_EXPONENT = 65537
MANIFEST_LIMIT = 4096
SIGNATURE_LIMIT = 1024


def signing_ready():
    return os.name == "nt" and bool(re.fullmatch(r"[0-9a-fA-F]{768}", PUBLIC_MODULUS_HEX))


def _cng_verify(message, signature, modulus_hex):
    """Use the OS crypto provider, not a Python RSA implementation."""
    if os.name != "nt" or not re.fullmatch(r"[0-9a-fA-F]{768}", modulus_hex):
        return False
    modulus = bytes.fromhex(modulus_hex)
    exponent = PUBLIC_EXPONENT.to_bytes(3, "big")
    if len(signature) != len(modulus) or modulus[0] < 128 or not modulus[-1] & 1:
        return False

    class Padding(ctypes.Structure):
        _fields_ = [("pszAlgId", ctypes.c_wchar_p)]

    dll = ctypes.WinDLL("bcrypt.dll", winmode=0x00000800)  # system32 only
    handle = ctypes.c_void_p
    ulong = ctypes.c_ulong
    byte_pointer = ctypes.c_void_p
    dll.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(handle), ctypes.c_wchar_p, ctypes.c_wchar_p, ulong]
    dll.BCryptImportKeyPair.argtypes = [handle, handle, ctypes.c_wchar_p, ctypes.POINTER(handle), byte_pointer, ulong, ulong]
    dll.BCryptVerifySignature.argtypes = [handle, ctypes.POINTER(Padding), byte_pointer, ulong, byte_pointer, ulong, ulong]
    dll.BCryptDestroyKey.argtypes = [handle]
    dll.BCryptCloseAlgorithmProvider.argtypes = [handle, ulong]
    for name in ("BCryptOpenAlgorithmProvider", "BCryptImportKeyPair", "BCryptVerifySignature",
                 "BCryptDestroyKey", "BCryptCloseAlgorithmProvider"):
        getattr(dll, name).restype = ctypes.c_long
    algorithm, key = handle(), handle()
    # BCRYPT_RSAKEY_BLOB header followed by big-endian public exponent and modulus.
    blob = struct.pack("<6I", 0x31415352, 3072, len(exponent), len(modulus), 0, 0) + exponent + modulus
    blob_buffer = ctypes.create_string_buffer(blob)
    digest = ctypes.create_string_buffer(hashlib.sha256(message).digest())
    sig_buffer = ctypes.create_string_buffer(signature)
    if dll.BCryptOpenAlgorithmProvider(ctypes.byref(algorithm), "RSA", None, 0) != 0:
        return False
    try:
        if dll.BCryptImportKeyPair(algorithm, None, "RSAPUBLICBLOB", ctypes.byref(key),
                                   blob_buffer, len(blob), 0) != 0:
            return False
        padding = Padding("SHA256")
        return dll.BCryptVerifySignature(key, ctypes.byref(padding), digest, 32,
                                         sig_buffer, len(signature), 0x00000002) == 0
    finally:
        if key:
            dll.BCryptDestroyKey(key)
        dll.BCryptCloseAlgorithmProvider(algorithm, 0)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in signed release manifest")
        result[key] = value
    return result


def verify_manifest(message, signature, candidate):
    """Authenticate signed classification and bind it to the exact ZIP."""
    if not signing_ready() or not 0 < len(message) <= MANIFEST_LIMIT or len(signature) > SIGNATURE_LIMIT:
        raise ValueError("No trusted signed release is available for automatic installation")
    if not _cng_verify(message, signature, PUBLIC_MODULUS_HEX):
        raise ValueError("The release signature is invalid; nothing was installed")
    try:
        manifest = json.loads(message.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("The signed release manifest is invalid") from exc
    archive = candidate["archive"]
    if not isinstance(manifest, dict) or manifest.keys() != {
            "format", "repository", "version", "archive", "sha256", "size", "kind", "security_floor"}:
        raise ValueError("The signed release manifest has unexpected fields")
    if (type(manifest["format"]) is not int or manifest["format"] != 1
            or manifest["repository"] != config.GITHUB_REPO
            or manifest["version"] != candidate["version"]
            or manifest["archive"] != archive["name"] or manifest["sha256"] != archive["sha256"]
            or type(manifest["size"]) is not int or manifest["size"] != archive["size"]
            or manifest["kind"] not in ("security", "regular")):
        raise ValueError("The signed release manifest does not match the selected update")
    floor = manifest["security_floor"]
    parsed_floor = parse_version(floor) if isinstance(floor, str) and re.fullmatch(r"\d+\.\d+\.\d+", floor) else None
    version = parse_version(candidate["version"])
    if ((floor is not None and (parsed_floor is None or parsed_floor > version))
            or (manifest["kind"] == "security" and parsed_floor != version)):
        raise ValueError("The signed release has an invalid security version")
    # A later regular release may include a security fix that this installation
    # missed. Treat it as a security update only for versions below the floor.
    return "security" if parsed_floor and parse_version(config.VERSION) < parsed_floor else "regular"
