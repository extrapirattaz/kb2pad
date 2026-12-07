"""ViGEmBus driver: detection and verified install of the official signed release.

The installer is pinned by SHA-256: a different file (tampered mirror, other version) is refused.
Checked 2026-12-06: Authenticode signer Nefarius Software Solutions e.U. (DigiCert), Windows Defender clean,
installed ViGEmBus.sys signed by Microsoft Windows Hardware Compatibility Publisher.
"""
import ctypes
import ctypes.wintypes as wt
import hashlib
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

URL = "https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe"
SHA256 = "89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a"
MAX_SIZE = 16 * 1024 * 1024  # the real file is 6 278 576 bytes
REFUSED = "Le fichier téléchargé ne correspond pas à la version vérifiée : installation refusée."

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING = 0x80000000, 0x1, 3


def installed():
    r = subprocess.run(["sc", "query", "ViGEmBus"], capture_output=True, text=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return r.returncode == 0 and "RUNNING" in r.stdout


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch():
    """Download the installer into a fresh private temp folder; refuse anything but the pinned file."""
    with urllib.request.urlopen(URL, timeout=60) as r:
        data = r.read(MAX_SIZE + 1)
    if len(data) > MAX_SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError(REFUSED)
    exe = Path(tempfile.mkdtemp(prefix="kb2pad-")) / URL.rsplit("/", 1)[1]
    exe.write_bytes(data)
    return exe


def lock_readonly(path):
    """Open the file denying writes and deletes to everyone until the handle is closed."""
    h = k32.CreateFileW(str(path), GENERIC_READ, FILE_SHARE_READ, None, OPEN_EXISTING, 0, None)
    if h == wt.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "cannot lock " + str(path))
    return h


class SHELLEXECUTEINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p), ("lpParameters", ctypes.c_wchar_p),
                ("lpDirectory", ctypes.c_wchar_p), ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p),
                ("lpIDList", ctypes.c_void_p), ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                ("dwHotKey", ctypes.c_ulong), ("hIcon", ctypes.c_void_p), ("hProcess", ctypes.c_void_p)]


def install():
    """Download (verified), then run the installer elevated: Windows shows its admin prompt. Returns exit code.
    The file stays locked read-only from the final hash check until the installer has exited,
    so no other process can swap it before the elevated launch."""
    exe = fetch()
    lock = lock_readonly(exe)
    try:
        if _sha256(exe) != SHA256:
            raise RuntimeError(REFUSED)
        sei = SHELLEXECUTEINFO(cbSize=ctypes.sizeof(SHELLEXECUTEINFO), fMask=0x40, lpVerb="runas", lpFile=str(exe),
                               lpParameters="/passive /norestart", nShow=1)  # 0x40 = SEE_MASK_NOCLOSEPROCESS
        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
            raise RuntimeError("Installation annulée (autorisation administrateur refusée).")
        k32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
        code = wt.DWORD()
        k32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
        k32.CloseHandle(sei.hProcess)
        return code.value
    finally:
        k32.CloseHandle(lock)
        shutil.rmtree(exe.parent, ignore_errors=True)
