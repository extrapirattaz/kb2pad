"""Minimal Windows raw HID access (hid.dll + setupapi via ctypes), no dependency."""
import ctypes
import ctypes.wintypes as wt

setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
hid = ctypes.WinDLL("hid", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_RW = 0xC0000000
SHARE_RW = 0x3
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
INVALID_HANDLE = wt.HANDLE(-1).value
DIGCF_PRESENT_INTERFACE = 0x12
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0


class GUID(ctypes.Structure):
    _fields_ = [("d1", wt.DWORD), ("d2", wt.WORD), ("d3", wt.WORD), ("d4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("guid", GUID), ("flags", wt.DWORD), ("rsv", ctypes.c_void_p)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT), ("ProductID", wt.USHORT), ("Version", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT), ("InLen", wt.USHORT), ("OutLen", wt.USHORT),
                ("FeatLen", wt.USHORT), ("rsv", wt.USHORT * 17), ("rest", wt.USHORT * 10)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", wt.DWORD),
                ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
                                                 ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wt.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                      ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.CreateEventW.restype = wt.HANDLE
k32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
k32.GetOverlappedResult.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.CancelIo.argtypes = [wt.HANDLE]
k32.CloseHandle.argtypes = [wt.HANDLE]
hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidD_GetProductString.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
hid.HidD_FlushQueue.argtypes = [wt.HANDLE]


def enumerate_devices():
    """Yield dicts: path, vid, pid, usage_page, usage, in_len, out_len, product."""
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, DIGCF_PRESENT_INTERFACE)
    try:
        i = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA(cbSize=ctypes.sizeof(SP_DEVICE_INTERFACE_DATA))
            if not setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(ifd)):
                return
            i += 1
            need = wt.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            # cbSize of SP_DEVICE_INTERFACE_DETAIL_DATA_W: 8 on 64-bit, 6 on 32-bit
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), buf, need, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            h = k32.CreateFileW(path, 0, SHARE_RW, None, OPEN_EXISTING, 0, None)  # 0 access: query only
            if h == INVALID_HANDLE:
                continue
            try:
                attr = HIDD_ATTRIBUTES(Size=ctypes.sizeof(HIDD_ATTRIBUTES))
                caps = HIDP_CAPS()
                pp = ctypes.c_void_p()
                if not (hid.HidD_GetAttributes(h, ctypes.byref(attr)) and hid.HidD_GetPreparsedData(h, ctypes.byref(pp))):
                    continue
                hid.HidP_GetCaps(pp, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(pp)
                name = ctypes.create_unicode_buffer(128)
                hid.HidD_GetProductString(h, name, ctypes.sizeof(name))
                yield dict(path=path, vid=attr.VendorID, pid=attr.ProductID, usage_page=caps.UsagePage,
                           usage=caps.Usage, in_len=caps.InLen, out_len=caps.OutLen, product=name.value)
            finally:
                k32.CloseHandle(h)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)


class HidDevice:
    """One HID collection opened for overlapped read/write of fixed-size reports (report id 0)."""

    def __init__(self, info):
        self.info = info
        self.h = k32.CreateFileW(info["path"], GENERIC_RW, SHARE_RW, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if self.h == INVALID_HANDLE:
            raise OSError(ctypes.get_last_error(), "cannot open HID device " + info["path"])
        self.ev = k32.CreateEventW(None, True, False, None)

    def _io(self, fn, buf, timeout_ms):
        ov = OVERLAPPED(hEvent=self.ev)
        n = wt.DWORD()
        if not fn(self.h, buf, len(buf), ctypes.byref(n), ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != ERROR_IO_PENDING:
                raise OSError(err, "HID I/O failed")
            if k32.WaitForSingleObject(self.ev, timeout_ms) != WAIT_OBJECT_0:
                k32.CancelIo(self.h)
                k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), True)
                return None
            if not k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), False):
                raise OSError(ctypes.get_last_error(), "HID I/O failed")
        return n.value

    def write(self, data, timeout_ms=200):
        buf = (ctypes.c_ubyte * self.info["out_len"])()  # byte 0 = report id 0
        for i, b in enumerate(data[: self.info["out_len"] - 1]):
            buf[i + 1] = b
        return self._io(k32.WriteFile, buf, timeout_ms)

    def read(self, timeout_ms=200):
        """Return the report payload (without report id) or None on timeout."""
        buf = (ctypes.c_ubyte * self.info["in_len"])()
        n = self._io(k32.ReadFile, buf, timeout_ms)
        return None if not n else bytes(buf[1:n])

    def flush(self):
        """Drop input reports already queued (stale replies of an earlier, timed-out batch)."""
        hid.HidD_FlushQueue(self.h)

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
            k32.CloseHandle(self.ev)
            self.h = None
