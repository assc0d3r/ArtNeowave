"""MDA-2.2 admission, steps 4-9. Standalone, read-only, fail-closed.

Sessions come only from a signed calendar (Muhurat and other special sessions are just
entries with their own window). Mismatches are retained as unresolved branches, never merged.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

_spec = importlib.util.spec_from_file_location("mda_admission_for_checks", Path(__file__).with_name("mda_admission.py"))
_adm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_adm)

CALENDAR_SCHEMA = "MDA-2.2-CALENDAR-1.0"
TF_MINUTES = {"15M": 15, "1H": 60, "3H": 180}
STALENESS_CHECKED = ("15M", "1H", "3H", "1D")  # 1W/1M only get the future-bar check
OHLC = ("Open", "High", "Low", "Close")


def _ts(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, format="ISO8601")


def verify_calendar(calendar: Mapping[str, Any] | None, trust_roots: Mapping[str, Mapping[str, Any]]) -> list[str]:
    if not isinstance(calendar, Mapping):
        return ["CALENDAR_MISSING"]
    if calendar.get("schema") != CALENDAR_SCHEMA or not isinstance(calendar.get("sessions"), Mapping):
        return ["CALENDAR_SCHEMA_INVALID"]
    if not calendar.get("signature") or not calendar.get("trust_root_id"):
        return ["CALENDAR_UNSIGNED"]
    return ["CALENDAR_" + r for r in _adm._verify_signature(calendar, trust_roots)]


# --- MDA-04 ---------------------------------------------------------------
def partial_bars(df: pd.DataFrame, approved_policy: bool = False) -> dict[str, Any]:
    flag = df["IsPartialBar"].astype(str).str.lower().eq("true")
    rows = df.loc[flag, "CandleEnd"].tolist()
    return {"partial_rows": len(rows), "partial_candle_ends": rows,
            "admitted": approved_policy, "status": "OK" if not rows or approved_policy else "BLOCKED_PARTIAL_BARS"}


# --- MDA-05 / MDA-09 ------------------------------------------------------
def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def session_completeness(df: pd.DataFrame, tf: str, calendar: Mapping[str, Any] | None,
                         trust_roots: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    bad = verify_calendar(calendar, trust_roots)
    if bad:
        return {"status": "BLOCKED", "reasons": bad}
    step = TF_MINUTES[tf]
    actual = df["CandleStart"].str[:10].value_counts().to_dict()
    lo, hi = min(actual), max(actual)
    missing, short, extra = [], {}, sorted(d for d in actual if d not in calendar["sessions"])
    for day, (o, c) in sorted(calendar["sessions"].items()):
        if not lo <= day <= hi:
            continue
        expected = math.ceil((_minutes(c) - _minutes(o)) / step)
        n = actual.get(day, 0)
        if n == 0:
            missing.append(day)
        elif n < expected:
            short[day] = [n, expected]
    ok = not (missing or short or extra)
    return {"status": "COMPLETE" if ok else "INCOMPLETE", "missing_days": missing,
            "short_days": short, "days_not_in_calendar": extra}


# --- MDA-06 / MDA-07 ------------------------------------------------------
def reconcile(parent: pd.DataFrame, child: pd.DataFrame, tol: float = 1e-6,
              child_step_minutes: int | None = None) -> dict[str, Any]:
    """child_step_minutes (intraday children only) enables the child-completeness check."""
    ps, pe = _ts(parent["CandleStart"]), _ts(parent["CandleEnd"])
    cs = _ts(child["CandleStart"])
    first_child = cs.min()
    records = []
    for i in range(len(parent)):
        row = parent.iloc[i]
        if ps.iloc[i] < first_child.normalize():
            status, derived, diffs = "OUTSIDE_CHILD_COVERAGE", None, None
        else:
            kids = child[(cs >= ps.iloc[i]) & (cs < pe.iloc[i])]
            if kids.empty:
                status, derived, diffs = "NO_CHILDREN", None, None
            else:
                derived = {"Open": float(kids["Open"].iloc[0]), "High": float(kids["High"].max()),
                           "Low": float(kids["Low"].min()), "Close": float(kids["Close"].iloc[-1])}
                diffs = {k: float(row[k]) - derived[k] for k in OHLC}
                status = "MATCH" if all(abs(v) <= tol for v in diffs.values()) else "UNRESOLVED_BRANCH"
                if child_step_minutes:
                    expected = math.ceil((pe.iloc[i] - ps.iloc[i]).total_seconds() / 60 / child_step_minutes)
                    if len(kids) < expected:
                        status = "INCOMPLETE_CHILDREN"
        records.append({"parent_end": row["CandleEnd"], "status": status,
                        "parent": {k: float(row[k]) for k in OHLC}, "derived": derived, "diffs": diffs})
    summary: dict[str, int] = {}
    for r in records:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    return {"summary": summary, "records": records}


def duplicate_timestamps(df: pd.DataFrame) -> list[str]:
    return sorted(set(df.loc[df.duplicated(["CandleStart", "CandleEnd"], keep=False), "CandleEnd"]))


def short_unflagged_bars(df: pd.DataFrame, tf: str) -> list[str]:
    """Bars narrower than the nominal timeframe that are not flagged partial (possible substitution)."""
    width = (_ts(df["CandleEnd"]) - _ts(df["CandleStart"])).dt.total_seconds() / 60
    unflagged = ~df["IsPartialBar"].astype(str).str.lower().eq("true")
    return df.loc[(width < TF_MINUTES[tf]) & unflagged, "CandleEnd"].tolist() if tf in TF_MINUTES else []


# --- MDA-08 ---------------------------------------------------------------
def volume_state(df: pd.DataFrame, signed_semantics: str | None = None) -> dict[str, Any]:
    if "Volume" not in df or df["Volume"].isna().all():
        state, authority = "UNAVAILABLE", "NONE"
        return {"state": state, "authority": authority, "zero_rows": 0, "positive_rows": 0}
    v = pd.to_numeric(df["Volume"], errors="coerce")
    zero, pos = int((v == 0).sum()), int((v > 0).sum())
    if signed_semantics in ("TRADED", "ZERO_PLACEHOLDER", "UNAVAILABLE"):
        state, authority = signed_semantics, "SIGNED"
    else:
        authority = "NONE"
        state = "UNRESOLVED_ALL_ZERO" if pos == 0 else "POSITIVE_UNAUTHENTICATED" if zero == 0 else "MIXED_UNRESOLVED"
    return {"state": state, "authority": authority, "zero_rows": zero, "positive_rows": pos}


# --- MDA-10 ---------------------------------------------------------------
def build_ledger(paths: list[str | Path], external_anchor: str | None = None) -> dict[str, Any]:
    files = {}
    for p in sorted(map(Path, paths)):
        raw = p.read_bytes()
        rows = [hashlib.sha256(line).hexdigest() for line in raw.splitlines(keepends=True)]
        files[p.name] = {"file_sha256": hashlib.sha256(raw).hexdigest(), "row_count": len(rows),
                         "row_root_sha256": hashlib.sha256("".join(rows).encode()).hexdigest()}
    manifest = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"files": files, "manifest_sha256": manifest,
            "external_anchor": external_anchor or "NOT_EVIDENCED"}


def verify_ledger(ledger: Mapping[str, Any], paths: list[str | Path]) -> list[str]:
    fresh = build_ledger(paths, None)
    reasons = []
    for name, rec in ledger["files"].items():
        got = fresh["files"].get(name)
        if got is None:
            reasons.append(f"LEDGER_FILE_ABSENT:{name}")
        elif got != rec:
            reasons.append(f"LEDGER_FILE_CHANGED:{name}")
    if fresh["manifest_sha256"] != ledger.get("manifest_sha256"):
        reasons.append("LEDGER_MANIFEST_MISMATCH")
    return reasons


# --- MDA-11 ---------------------------------------------------------------
def check_cutoff(frames: Mapping[str, pd.DataFrame], cutoff_iso: str, calendar: Mapping[str, Any] | None,
                 trust_roots: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    bad = verify_calendar(calendar, trust_roots)
    if bad:
        return {"status": "BLOCKED", "reasons": bad}
    cutoff = pd.Timestamp(cutoff_iso).tz_convert("UTC")
    last_session = max((d for d in calendar["sessions"] if d <= cutoff_iso[:10]), default=None)
    reasons = []
    for tf, df in frames.items():
        ends = _ts(df["CandleEnd"])
        future = int((ends > cutoff).sum())
        if future:
            reasons.append(f"FUTURE_BAR:{tf}:{future}")
        if tf in STALENESS_CHECKED and last_session and ends.max() < pd.Timestamp(last_session + "T00:00:00+05:30"):
            reasons.append(f"STALE:{tf}:last_end={df['CandleEnd'].iloc[-1]}:last_session={last_session}")
    return {"status": "PASS" if not reasons else "BLOCKED", "reasons": reasons}


# --- no silent fallback to raw OHLC ----------------------------------------
class MdaBlocked(Exception):
    pass


def load_admitted(paths: Mapping[str, str | Path], receipts: Mapping[str, Any],
                  trust_roots: Mapping[str, Mapping[str, Any]]) -> dict[str, pd.DataFrame]:
    """All-or-nothing: any non-admitted frame raises; raw frames are never returned."""
    blocked = {}
    for tf, path in paths.items():
        res = _adm.admit_frame(path, receipts.get(tf), trust_roots)
        if res["status"] != "ADMITTED":
            blocked[tf] = res["reasons"]
    if blocked:
        raise MdaBlocked(blocked)
    return {tf: pd.read_csv(p) for tf, p in paths.items()}


def signed_volume_semantics(receipt: Mapping[str, Any] | None, trust_roots: Mapping[str, Mapping[str, Any]]) -> str | None:
    """Volume meaning is honoured only when the receipt carrying it verifies."""
    if not isinstance(receipt, Mapping) or _adm._verify_signature(receipt, trust_roots):
        return None
    return receipt.get("volume_semantics")


def policy_fingerprint() -> str:
    """Hash of every policy constant; both distributions must pin the same value."""
    policy = {"receipt_schema": _adm.RECEIPT_SCHEMA, "allowed_mapping": _adm.ALLOWED_MAPPING,
              "required_fields": _adm.REQUIRED_FIELDS, "timestamp_candidates": _adm.TIMESTAMP_CANDIDATES,
              "calendar_schema": CALENDAR_SCHEMA, "tf_minutes": TF_MINUTES, "staleness_checked": STALENESS_CHECKED}
    return hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
