#!/usr/bin/env python3
"""Fail-closed six-timeframe OHLC identity and completed-bar preflight.

This tool never creates a forecast and never decides structural eligibility.
Freshness thresholds are accepted only when explicitly declared in the input manifest.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = ("Timestamp", "Open", "High", "Low", "Close")
TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")


def parse_ts(value: str) -> datetime:
    raw = str(value).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        from zoneinfo import ZoneInfo
        dt = dt.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    return dt.astimezone(timezone.utc)


def inspect_csv(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = tuple(reader.fieldnames or ())
        if not set(REQUIRED_COLUMNS).issubset(fields):
            raise ValueError(f"{path.name}: required columns missing: {REQUIRED_COLUMNS}")
        rows = list(reader)
    parsed, errors = [], []
    for index, row in enumerate(rows, start=2):
        try:
            ts = parse_ts(row["Timestamp"])
            o, h, low, c = (float(row[k]) for k in ("Open", "High", "Low", "Close"))
            if not all(math.isfinite(x) for x in (o,h,low,c)):
                raise ValueError("non-finite OHLC value")
            if h < max(o, low, c) or low > min(o, h, c) or h < low:
                raise ValueError("OHLC high/low invariant violated")
            parsed.append((ts,o,h,low,c))
        except Exception as exc:
            errors.append({"line": index, "error": str(exc)})
    monotonic = bool(parsed) and all(parsed[i][0] < parsed[i+1][0] for i in range(len(parsed)-1))
    return {
        "filename": path.name, "bytes": len(raw), "sha256": digest,
        "row_count": len(rows), "parsed_row_count": len(parsed),
        "first_timestamp_utc": parsed[0][0].isoformat() if parsed else None,
        "last_timestamp_utc": parsed[-1][0].isoformat() if parsed else None,
        "unique_ohlc_rows": len(set(parsed)) if parsed else 0,
        "strictly_increasing_timestamps": monotonic,
        "validation_errors": errors,
        "ohlc_status": "PASS" if parsed and len(parsed)==len(rows) and not errors and monotonic else "FAIL",
    }


def _resolve_inside(base_dir: Path, filename: str) -> Path:
    base = base_dir.resolve()
    candidate = (base / filename).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError("manifest filename escapes base directory")
    return candidate


def run(manifest_path: Path, base_dir: Path, as_of: datetime) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    uploaded_rows = manifest.get("uploaded", [])
    uploaded = {str(x.get("timeframe", "")).upper(): x for x in uploaded_rows if isinstance(x, dict)}
    duplicate_tfs = sorted({tf for tf in uploaded if sum(1 for x in uploaded_rows if str((x or {}).get("timeframe", "")).upper()==tf)>1})
    tf_results: dict[str, Any] = {}
    for tf in TIMEFRAMES:
        record = uploaded.get(tf)
        if not record or tf in duplicate_tfs:
            tf_results[tf] = {"integrity_status": "FAIL", "status": "MISSING" if not record else "DUPLICATE_TIMEFRAME_RECORD"}
            continue
        filename = str(record.get("filename") or "")
        resolved_by_hash = False
        try:
            file_path = _resolve_inside(base_dir, filename)
        except Exception as exc:
            tf_results[tf] = {"integrity_status":"FAIL", "status":"UNSAFE_FILENAME", "error":str(exc)}
            continue
        if not file_path.is_file():
            expected_digest = str(record.get("sha256") or "")
            matches = []
            for candidate in sorted(base_dir.resolve().glob("*.csv")):
                if hashlib.sha256(candidate.read_bytes()).hexdigest() == expected_digest and expected_digest:
                    matches.append(candidate)
            if len(matches) != 1:
                tf_results[tf] = {"integrity_status":"FAIL", "status":"FILE_MISSING_OR_HASH_AMBIGUOUS", "expected_filename":filename, "hash_matches":[x.name for x in matches]}
                continue
            file_path, resolved_by_hash = matches[0], True
        item = inspect_csv(file_path)
        item.update({"timeframe":tf, "manifest_filename":filename, "stored_filename":file_path.name, "resolved_by_exact_sha256":resolved_by_hash})
        expected_hash = str(record.get("sha256") or "")
        expected_count = record.get("row_count")
        item["manifest_hash_match"] = bool(expected_hash) and item["sha256"] == expected_hash
        item["manifest_row_count_match"] = isinstance(expected_count, int) and item["row_count"] == expected_count
        last = datetime.fromisoformat(item["last_timestamp_utc"]) if item.get("last_timestamp_utc") else None
        now = as_of.astimezone(timezone.utc)
        item["age_minutes_at_as_of"] = round((now-last).total_seconds()/60, 2) if last else None
        item["not_future_relative_to_as_of"] = bool(last and last <= now)
        declared_end = record.get("latest_completed_bar_end")
        complete_flag = record.get("latest_completed_bar_is_complete") is True
        declared_end_parsed = parse_ts(declared_end) if declared_end else None
        item["latest_completed_bar_end_matches_csv"] = bool(last and declared_end_parsed and last == declared_end_parsed)
        item["latest_completed_bar_attestation"] = "PASS" if complete_flag and item["latest_completed_bar_end_matches_csv"] else "UNRESOLVED"
        # No implicit freshness limits: only a source/consumer-supplied manifest threshold is enforceable here.
        max_age = record.get("max_age_minutes")
        if max_age is not None:
            try:
                max_age = float(max_age)
                if not math.isfinite(max_age) or max_age < 0: raise ValueError()
                item["freshness_status"] = "PASS" if item["age_minutes_at_as_of"] is not None and 0 <= item["age_minutes_at_as_of"] <= max_age else "FAIL"
                item["declared_max_age_minutes"] = max_age
            except Exception:
                item["freshness_status"] = "INVALID_MANIFEST_THRESHOLD"
        else:
            item["freshness_status"] = "FRESHNESS_UNRESOLVED_NO_DECLARED_MAX_AGE"
        integrity_checks = (item["ohlc_status"] == "PASS" and item["manifest_hash_match"] and item["manifest_row_count_match"] and item["not_future_relative_to_as_of"])
        item["integrity_status"] = "PASS" if integrity_checks else "FAIL"
        tf_results[tf] = item
    missing = [tf for tf in TIMEFRAMES if tf not in uploaded]
    integrity_failures = [tf for tf,row in tf_results.items() if row.get("integrity_status") != "PASS"]
    freshness_unresolved = [tf for tf,row in tf_results.items() if row.get("freshness_status", "UNRESOLVED") != "PASS"]
    completed_unresolved = [tf for tf,row in tf_results.items() if row.get("latest_completed_bar_attestation") != "PASS"]
    all_integrity = not missing and not duplicate_tfs and not integrity_failures
    return {
        "schema":"NEOWAVE-OHLC-PREFLIGHT-2.0", "exchange":manifest.get("exchange"), "symbol":manifest.get("symbol"),
        "as_of":as_of.isoformat(), "source":manifest.get("source"), "manifest_uploaded_at":manifest.get("updated_at"),
        "timeframes":tf_results, "missing_timeframes":missing, "duplicate_timeframe_records":duplicate_tfs,
        "integrity_failures":integrity_failures, "freshness_unresolved_or_failed":freshness_unresolved,
        "latest_completed_bar_unresolved":completed_unresolved,
        "freshness_policy":"ONLY_EXPLICIT_PER_TIMEFRAME_MAX_AGE_MINUTES_IS_EVALUATED; NO_IMPLICIT_THRESHOLD",
        "integrity_status":"PASS" if all_integrity else "FAIL",
        "freshness_status":"PASS" if not freshness_unresolved else "UNRESOLVED_OR_FAIL",
        "latest_completed_bar_status":"PASS" if not completed_unresolved else "UNRESOLVED",
        "forecast_eligibility":"NOT_AUTHORIZED_BY_PREFLIGHT; RUNTIME_CANONICAL_COMPLETED_BAR_TEMPORAL_SOURCE_AND_STRUCTURAL_GATES_REQUIRED",
        "structural_mutation_allowed":False, "canonical_selection_allowed":False, "certification_authority":"NONE", "final_lock_permitted":False, "forecast_created":False,
    }


def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--manifest",type=Path,required=True)
    ap.add_argument("--base-dir",type=Path,required=True)
    ap.add_argument("--as-of",required=True,help="Offset-aware ISO timestamp")
    ap.add_argument("--output",type=Path)
    args=ap.parse_args()
    try:
        as_of=datetime.fromisoformat(args.as_of.replace("Z","+00:00"))
        if as_of.tzinfo is None: raise ValueError("--as-of must include a timezone offset")
        result=run(args.manifest,args.base_dir,as_of)
        rendered=json.dumps(result,indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True); args.output.write_text(rendered+"\n",encoding="utf-8")
        print(rendered)
        return 0 if result["integrity_status"]=="PASS" else 2
    except Exception as exc:
        print(json.dumps({"status":"ERROR","error":str(exc)},indent=2),file=sys.stderr); return 3

if __name__=="__main__": raise SystemExit(main())
