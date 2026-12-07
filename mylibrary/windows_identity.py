"""SID текущего пользователя Windows без дополнительных библиотек."""

import ctypes
from ctypes import wintypes


class IdentityError(RuntimeError):
    """Не удалось определить пользователя Windows."""


class _SidAndAttributes(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


class _TokenUser(ctypes.Structure):
    _fields_ = [("User", _SidAndAttributes)]


def _libraries():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    security.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE)]
    security.OpenProcessToken.restype = wintypes.BOOL
    security.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                            ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.DWORD)]
    security.GetTokenInformation.restype = wintypes.BOOL
    security.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p,
                                               ctypes.POINTER(wintypes.LPWSTR)]
    security.ConvertSidToStringSidW.restype = wintypes.BOOL
    return kernel, security


def current_user_sid() -> str:
    """Получить SID процесса; HANDLE и выделенная Windows строка освобождаются."""
    kernel, security = _libraries()
    token = wintypes.HANDLE()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise IdentityError(f"Не удалось определить пользователя Windows (код {ctypes.get_last_error()})")
    try:
        length = wintypes.DWORD()
        security.GetTokenInformation(token, 1, None, 0, ctypes.byref(length))
        if ctypes.get_last_error() != 122:
            raise IdentityError(f"Не удалось определить пользователя Windows (код {ctypes.get_last_error()})")
        buffer = ctypes.create_string_buffer(length.value)
        if not security.GetTokenInformation(token, 1, buffer, length.value, ctypes.byref(length)):
            raise IdentityError(f"Не удалось определить пользователя Windows (код {ctypes.get_last_error()})")
        user = ctypes.cast(buffer, ctypes.POINTER(_TokenUser)).contents
        string = wintypes.LPWSTR()
        if not security.ConvertSidToStringSidW(user.User.Sid, ctypes.byref(string)):
            raise IdentityError(f"Не удалось определить пользователя Windows (код {ctypes.get_last_error()})")
        try:
            return string.value
        finally:
            kernel.LocalFree(ctypes.cast(string, ctypes.c_void_p))
    finally:
        kernel.CloseHandle(token)
