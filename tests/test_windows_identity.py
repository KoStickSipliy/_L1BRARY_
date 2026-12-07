"""SID текущего пользователя: настоящий Windows API и отказоустойчивая очистка."""

import csv
import io
import re
import subprocess
import ctypes
from ctypes import wintypes
from types import SimpleNamespace

import pytest


def test_current_user_sid_matches_independent_windows_whoami():
    from mylibrary.windows_identity import current_user_sid

    result = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"],
                            check=True, capture_output=True, text=True)
    expected = next(csv.reader(io.StringIO(result.stdout)))[-1]
    actual = current_user_sid()
    assert re.fullmatch(r"S-1-\d+(?:-\d+)+", actual)
    assert actual == expected


class Function:
    def __init__(self, callback):
        self.callback = callback

    def __call__(self, *args):
        return self.callback(*args)


@pytest.fixture
def native(monkeypatch):
    """Подмена DLL не подменяет ctypes-структуры и запись через указатели."""
    import mylibrary.windows_identity as identity

    state = SimpleNamespace(failure=None, closed=[], freed=[], opened=[], information=[],
                            sid=0x12345678ABCDEF, text=ctypes.create_unicode_buffer("S-1-5-21-123"))

    def open_token(process, access, output):
        state.opened.append((process, access))
        ctypes.cast(output, ctypes.POINTER(wintypes.HANDLE))[0] = 0x123456789
        ctypes.set_last_error(5)
        return state.failure != "open"

    def token_information(token, information_class, buffer, length, output):
        state.information.append((token.value, information_class, buffer is None))
        ctypes.cast(output, ctypes.POINTER(wintypes.DWORD))[0] = ctypes.sizeof(identity._TokenUser)
        if buffer is None:
            ctypes.set_last_error(5 if state.failure == "size" else 122)
            return False
        ctypes.cast(buffer, ctypes.POINTER(identity._TokenUser)).contents.User.Sid = state.sid
        ctypes.set_last_error(5)
        return state.failure != "information"

    def string_sid(sid, output):
        assert sid == state.sid
        ctypes.cast(output, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(state.text)
        ctypes.set_last_error(5)
        return state.failure != "convert"

    state.kernel = SimpleNamespace(
        GetCurrentProcess=Function(lambda: 0xFFFFFFFFFFFFFFFF),
        CloseHandle=Function(lambda token: state.closed.append(token.value) or True),
        LocalFree=Function(lambda pointer: state.freed.append(pointer.value) or None))
    state.security = SimpleNamespace(
        OpenProcessToken=Function(open_token), GetTokenInformation=Function(token_information),
        ConvertSidToStringSidW=Function(string_sid))

    def library(name, *, use_last_error):
        assert use_last_error is True
        return {"kernel32": state.kernel, "advapi32": state.security}[name]

    monkeypatch.setattr(identity.ctypes, "WinDLL", library)
    return state


def test_open_token_failure_has_russian_error_without_using_or_closing_token(native):
    from mylibrary.windows_identity import IdentityError, current_user_sid

    native.failure = "open"
    with pytest.raises(IdentityError, match="пользователя Windows.*5"):
        current_user_sid()
    assert native.opened == [(0xFFFFFFFFFFFFFFFF, 8)]
    assert native.information == native.closed == native.freed == []


def test_token_size_failure_closes_open_handle_and_reports_error(native):
    from mylibrary.windows_identity import IdentityError, current_user_sid

    native.failure = "size"
    with pytest.raises(IdentityError, match="пользователя Windows.*5"):
        current_user_sid()
    assert native.information == [(0x123456789, 1, True)]
    assert native.closed == [0x123456789]
    assert native.freed == []


def test_token_read_failure_closes_handle_without_converting_sid(native):
    from mylibrary.windows_identity import IdentityError, current_user_sid

    native.failure = "information"
    with pytest.raises(IdentityError, match="пользователя Windows.*5"):
        current_user_sid()
    assert native.information == [(0x123456789, 1, True), (0x123456789, 1, False)]
    assert native.closed == [0x123456789]
    assert native.freed == []


def test_sid_conversion_failure_closes_token_without_freeing_unallocated_output(native):
    from mylibrary.windows_identity import IdentityError, current_user_sid

    native.failure = "convert"
    with pytest.raises(IdentityError, match="пользователя Windows.*5"):
        current_user_sid()
    assert native.closed == [0x123456789]
    assert native.freed == []


def test_success_closes_exact_native_resources_and_preserves_64bit_pointers_supplementary(native):
    """Дополнительная проверка существующей очистки, не новый TDD-цикл."""
    from mylibrary.windows_identity import current_user_sid

    assert current_user_sid() == "S-1-5-21-123"
    assert native.closed == [0x123456789]
    assert native.freed == [ctypes.addressof(native.text)]
    assert native.opened == [(0xFFFFFFFFFFFFFFFF, 8)]
    assert native.information == [(0x123456789, 1, True), (0x123456789, 1, False)]


def test_every_windows_function_has_explicit_x64_prototype_supplementary(native):
    """Дополнительная проверка уже написанных сигнатур ctypes, не TDD."""
    from mylibrary.windows_identity import current_user_sid

    current_user_sid()
    assert native.kernel.GetCurrentProcess.argtypes == []
    assert native.kernel.GetCurrentProcess.restype is wintypes.HANDLE
    assert native.kernel.CloseHandle.argtypes == [wintypes.HANDLE]
    assert native.kernel.CloseHandle.restype is wintypes.BOOL
    assert native.kernel.LocalFree.argtypes == [ctypes.c_void_p]
    assert native.kernel.LocalFree.restype is ctypes.c_void_p
    assert native.security.OpenProcessToken.argtypes == [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    assert native.security.OpenProcessToken.restype is wintypes.BOOL
    assert native.security.GetTokenInformation.argtypes == [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    assert native.security.GetTokenInformation.restype is wintypes.BOOL
    assert native.security.ConvertSidToStringSidW.argtypes == [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    assert native.security.ConvertSidToStringSidW.restype is wintypes.BOOL
