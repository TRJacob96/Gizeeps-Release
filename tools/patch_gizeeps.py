#!/usr/bin/env python3
"""
Patch Blaze's Yeeps APK to point at the Gizeeps private server.

Usage:
    python3 patch_gizeeps.py <input.apk> <output.apk> <keystore.jks> <ks_pass>

Requirements:
    - Python 3.8+
    - zipalign   (Android SDK build-tools, e.g. ~/Android/Sdk/build-tools/34.0.0/zipalign)
    - apksigner  (same build-tools folder)

Example:
    python3 patch_gizeeps.py new.apk Gizeeps_2.32.0.apk my.keystore mypassword

If you don't have a keystore yet, generate one:
    keytool -genkeypair -v -keystore gizeeps.keystore -alias gizeeps \
            -keyalg RSA -keysize 2048 -validity 10000 \
            -dname "CN=Gizeeps, OU=Unknown, O=Unknown, L=Unknown, S=Unknown, C=US"
    Then use 'gizeeps' as the alias and whatever password you set.

NOTE: If Gizeeps is already installed on your Quest with a *different* signing cert,
      you must uninstall the old APK before installing this one.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

# ── server config ─────────────────────────────────────────────────────────────
SERVER       = "https://yeeps-buddy-apk-gizeeps.onrender.com"
SERVER_HOST  = "yeeps-buddy-apk-gizeeps.onrender.com"
PHOTON_RT    = "3a74b2c4-fc73-4864-a85c-547cc67c8817"
PHOTON_VO    = "b139ac76-ae38-4b31-bc55-8a2427fbfcd0"

REPLACEMENTS = {
    "_ZL9kSelfBase":        SERVER + "/xxxxxxxxxxxxxxxxxx",
    "_ZL11kDevlogHost":     SERVER_HOST,
    "_ZL8kCosHost":         SERVER_HOST,
    "_ZL15kOurPhotonAppId": PHOTON_RT,
    "_ZL14kOurVoiceAppId":  PHOTON_VO,
}

LIB_PATH = "lib/arm64-v8a/libBNMExplorer.so"
# ──────────────────────────────────────────────────────────────────────────────


def patch_lib(data: bytes) -> bytes:
    result = bytearray(data)

    phoff = struct.unpack_from("<Q", data, 32)[0]
    shoff = struct.unpack_from("<Q", data, 40)[0]
    phsize, phnum, shsize, shnum = struct.unpack_from("<4H", data, 54)
    programs = [struct.unpack_from("<II6Q", data, phoff + i * phsize) for i in range(phnum)]
    sections  = [struct.unpack_from("<II4QII2Q", data, shoff + i * shsize) for i in range(shnum)]

    def vaddr_to_file(va):
        for h in programs:
            if h[0] == 1 and h[3] <= va < h[3] + h[5]:
                return h[2] + va - h[3]
        return None

    symbols = {}
    relocations = {}
    for sec in sections:
        if sec[1] == 2:  # SHT_SYMTAB
            str_sec = sections[sec[6]]
            pool = data[str_sec[4]:str_sec[4] + str_sec[5]]
            for off in range(sec[4], sec[4] + sec[5], sec[9]):
                noff, _i, _o, _idx, value, size = struct.unpack_from("<IBBHQQ", data, off)
                name = pool[noff:pool.find(b"\x00", noff)].decode()
                if name:
                    symbols.setdefault(name, (value, size))
        if sec[1] == 4:  # SHT_RELA
            for off in range(sec[4], sec[4] + sec[5], sec[9]):
                target, info, addend = struct.unpack_from("<QQq", data, off)
                if info & 0xFFFFFFFF == 1027:  # R_AARCH64_RELATIVE
                    relocations[target] = (off, addend)

    load_segs = sorted(
        [(i, h) for i, h in enumerate(programs) if h[0] == 1],
        key=lambda x: x[1][3],
    )
    extra_idx, extra = load_segs[-1]
    extra_file_start  = extra[2]
    extra_vaddr_start = extra[3]
    extra_filesz      = extra[5]

    if extra_file_start + extra_filesz != len(data):
        append_at_vaddr = extra_vaddr_start + (len(data) - extra_file_start)
        append_at_file  = len(data)
    else:
        append_at_vaddr = extra_vaddr_start + extra_filesz
        append_at_file  = extra_file_start + extra_filesz

    new_strings = bytearray()

    for sym_name, new_value in REPLACEMENTS.items():
        if sym_name not in symbols:
            print(f"  SKIP {sym_name}: not in symbol table"); continue
        location, _ = symbols[sym_name]
        if location not in relocations:
            print(f"  SKIP {sym_name}: no RELA relocation"); continue
        reloc_off, old_addend = relocations[location]

        old_file_off = extra_file_start + (old_addend - extra_vaddr_start)
        old_end = data.index(b"\x00", old_file_off)
        old_value = data[old_file_off:old_end].decode(errors="replace")

        new_vaddr = append_at_vaddr + len(new_strings)
        new_strings += new_value.encode() + b"\x00"

        struct.pack_into("<q", result, reloc_off + 16, new_vaddr)
        struct.pack_into("<Q", result, vaddr_to_file(location), new_vaddr)

        print(f"  {sym_name}")
        print(f"    {old_value!r}  →  {new_value!r}")

    new_filesz = (len(data) - extra_file_start) + len(new_strings)
    upd = list(extra)
    upd[5] = new_filesz
    upd[6] = new_filesz
    struct.pack_into("<II6Q", result, phoff + extra_idx * phsize, *upd)

    result += new_strings
    print(f"  Extra LOAD: {extra_filesz:#x} → {new_filesz:#x}  (+{len(new_strings)} bytes)")
    return bytes(result)


def run(cmd, **kw):
    print(" $", " ".join(str(c) for c in cmd))
    r = subprocess.run(cmd, **kw)
    if r.returncode != 0:
        sys.exit(f"Command failed: {cmd[0]}")


def find_tool(name):
    p = shutil.which(name)
    if p:
        return p
    # Try common Android SDK locations
    home = os.path.expanduser("~")
    for root in [
        os.path.join(home, "Android", "Sdk", "build-tools"),
        os.path.join(home, "Library", "Android", "sdk", "build-tools"),
        "/opt/android-sdk/build-tools",
    ]:
        if os.path.isdir(root):
            for ver in sorted(os.listdir(root), reverse=True):
                candidate = os.path.join(root, ver, name)
                if os.path.isfile(candidate):
                    return candidate
    sys.exit(
        f"Cannot find '{name}'. Install Android SDK build-tools or add it to your PATH.\n"
        f"  On Ubuntu/Debian:  sudo apt install zipalign apksigner\n"
        f"  On macOS (brew):   brew install --cask android-sdk  (then sdkmanager build-tools)"
    )


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        sys.exit(1)

    apk_in, apk_out, keystore, ks_pass = sys.argv[1:]

    zipalign  = find_tool("zipalign")
    apksigner = find_tool("apksigner")

    with tempfile.TemporaryDirectory() as tmp:
        work_apk   = os.path.join(tmp, "work.apk")
        aligned_apk = os.path.join(tmp, "aligned.apk")

        # 1. Copy APK and strip old signatures
        print("\n[1/4] Stripping old META-INF signatures …")
        shutil.copy2(apk_in, work_apk)
        with zipfile.ZipFile(work_apk, "a") as z:
            names = z.namelist()
        import io
        with zipfile.ZipFile(apk_in, "r") as zin, \
             zipfile.ZipFile(work_apk, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zout:
            for item in zin.infolist():
                if item.filename.startswith("META-INF/"):
                    continue
                data = zin.read(item.filename)
                if item.filename == LIB_PATH:
                    print("\n[2/4] Patching libBNMExplorer.so …")
                    data = patch_lib(data)
                zout.writestr(item, data)

        # 3. zipalign
        print("\n[3/4] zipalign …")
        run([zipalign, "-f", "-p", "4", work_apk, aligned_apk])

        # 4. sign
        print("\n[4/4] Signing (v2+v3) …")
        abs_out = os.path.abspath(apk_out)
        run([
            apksigner, "sign",
            "--ks", os.path.abspath(keystore),
            "--ks-pass", f"pass:{ks_pass}",
            "--out", abs_out,
            aligned_apk,
        ])

    print(f"\nDone! Output: {apk_out}")
    print("Install on Quest with:  adb install -r", apk_out)


if __name__ == "__main__":
    main()
