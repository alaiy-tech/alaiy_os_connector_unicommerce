# Copyright (c) 2026, Alaiy and contributors
# For license information, please see license.txt
"""
Self-check for logging a standing condition once per record.

Runs standalone (no frappe, no site):

    python unicommerce/test_log_known_state.py

The rule under test: a return whose order was never invoiced locally is found
again by every sweep, so it must be written to the Error Log once per record
per KNOWN_STATE_WINDOW_SECONDS, not once per sweep, and a new record must
still be logged.
"""

import importlib.util
import pathlib
import sys
import types


class _Cache:
    def __init__(self):
        self.store = {}
        self.windows = []

    def get_value(self, key):
        return self.store.get(key)

    def set_value(self, key, value, expires_in_sec=None):
        self.store[key] = value
        self.windows.append(expires_in_sec)


class _BrokenCache:
    def get_value(self, key):
        raise ConnectionError("cache down")

    def set_value(self, key, value, expires_in_sec=None):
        raise ConnectionError("cache down")


def _load_log(cache):
    rows = []
    frappe = types.ModuleType("frappe")
    frappe.cache = lambda: cache
    frappe.log_error = lambda title=None, message=None: rows.append((title, message))
    sys.modules["frappe"] = frappe
    path = pathlib.Path(__file__).with_name("log.py")
    spec = importlib.util.spec_from_file_location("_log_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, rows


def _sweep(log, package_code):
    return log.log_once(
        title="Unicommerce: RTO package has no local Sales Invoice",
        message=f"Shipping package {package_code} has no local Sales Invoice.",
        key=f"rto-no-invoice:{package_code}",
        window=log.KNOWN_STATE_WINDOW_SECONDS,
    )


def run():
    cache = _Cache()
    log, rows = _load_log(cache)

    # Ten sweeps over the same package write one row.
    results = [_sweep(log, "PKG-1") for _ in range(10)]
    assert results == [True] + [False] * 9, results
    assert len(rows) == 1, rows

    # A different package is still logged.
    assert _sweep(log, "PKG-2") is True
    assert len(rows) == 2, rows

    # The suppression window is a week.
    assert set(cache.windows) == {7 * 24 * 60 * 60}, cache.windows

    # If the cache is down the error is logged, not lost.
    log, rows = _load_log(_BrokenCache())
    assert [_sweep(log, "PKG-1") for _ in range(3)] == [True, True, True]
    assert len(rows) == 3, rows

    print("ok: one row per record per window, new records still logged, cache failure logs")


if __name__ == "__main__":
    run()
