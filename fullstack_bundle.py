"""FULLSTACK evidence-bundle ingestion helpers for NEOWAVE Intelligence Terminal.

This module never creates or mutates canonical NEOWAVE structure. It only:
- safely unpacks user-supplied bundles,
- identifies LOCKED_ANALYSIS V2.2 records,
- verifies subordinate runtime/research/DCF artifacts against the lock,
- parses presentation/supporting artifacts for read-only display.
"""
from __future__ import annotations

import hashlib
import io
import json
import csv
import math
import mimetypes
import re
import zipfile
from pathlib import PurePosixPath
from typing import Any


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(data: bytes) -> Any:
    text = data.decode("utf-8-sig")
    return json.loads(text)




def infer_ohlc_timeframe(filename: str) -> str:
    """Infer an OHLC timeframe from common filename tokens, including optional 15M."""
    name = PurePosixPath(filename or "").name.upper().replace("-", "_").replace(" ", "_")
    patterns = [
        ("15M", r"(?:^|[_\.])(?:15M|15MIN|15_MIN|15MINUTE)(?:[_\.]|$)"),
        ("1H", r"(?:^|[_\.])(?:1H|60M|60MIN|1_HOUR|1HR|HOURLY)(?:[_\.]|$)"),
        ("3H", r"(?:^|[_\.])(?:3H|180M|180MIN|3_HOUR|3HR)(?:[_\. ]|$)"),
        ("1D", r"(?:^|[_\.])(?:1D|1DAY|DAY|DAILY)(?:[_\. ]|$)"),
        ("1W", r"(?:^|[_\.])(?:1W|1WK|1WEEK|WEEK|WEEKLY)(?:[_\. ]|$)"),
        ("1M", r"(?:^|[_\.])(?:1M|1MO|1MONTH|1_MONTH|MONTH|MONTHLY)(?:[_\. ]|$)"),
    ]
    for tf, pat in patterns:
        if re.search(pat, name):
            return tf
    return "UNKNOWN"

def parse_ohlc_csv(data: bytes, filename: str = "CANONICAL_OHLC.csv", *, max_rows: int = 20000) -> dict:
    """Parse canonical OHLCV CSV bytes for read-only chart rendering.

    The parser is deliberately conservative: malformed rows are skipped, OHLC geometry
    is validated, and no missing market values are synthesized. Returned bars are sorted
    by the source timestamp string, which is ISO-like in the canonical engine outputs.
    """
    result = {
        "status": "INVALID",
        "filename": PurePosixPath(filename or "CANONICAL_OHLC.csv").name,
        "timeframe": infer_ohlc_timeframe(filename),
        "sha256": sha256_bytes(data),
        "bars": [],
        "row_count": 0,
        "skipped_rows": 0,
        "columns": [],
    }
    text = None
    decode_error = None
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError as exc:
            decode_error = str(exc)
    if text is None:
        result["reason"] = f"CSV decode failed: {decode_error or 'unknown encoding'}"
        return result

    try:
        reader = csv.DictReader(io.StringIO(text))
    except Exception as exc:
        result["reason"] = f"CSV reader failed: {str(exc)[:240]}"
        return result
    if not reader.fieldnames:
        result["reason"] = "CSV has no header row."
        return result

    result["columns"] = [str(x or "") for x in reader.fieldnames]
    norm = {re.sub(r"[^a-z0-9]", "", str(x or "").lower()): x for x in reader.fieldnames}

    def col(*names):
        for n in names:
            k = re.sub(r"[^a-z0-9]", "", n.lower())
            if k in norm:
                return norm[k]
        return None

    tcol = col("candleend", "candle_end", "timestamp_utc", "timestamp_ist", "timestamp", "datetime", "date", "time", "candlestart", "candle_start", "tradedate", "trade_date", "index")
    if not tcol:
        # Accept vendor-decorated timestamp headers such as "Timestamp [UTC]"
        # or "Datetime (IST)" without treating arbitrary columns as dates.
        decorated = []
        for raw in reader.fieldnames:
            nk = re.sub(r"[^a-z0-9]", "", str(raw or "").lower())
            if any(nk.startswith(x) or nk.endswith(x) for x in ("timestamp", "datetime", "date", "candleend", "candlestart", "tradedate")):
                decorated.append((0 if "candleend" in nk else 1 if "timestamp" in nk else 2, raw))
        if decorated:
            tcol = sorted(decorated, key=lambda item: item[0])[0][1]
    ocol = col("open", "o")
    hcol = col("high", "h")
    lcol = col("low", "l")
    ccol = col("close", "adj close", "adjclose", "c")
    vcol = col("volume", "vol", "v")
    missing = [name for name, value in (("timestamp/date", tcol), ("open", ocol), ("high", hcol), ("low", lcol), ("close", ccol)) if not value]
    if missing:
        result["reason"] = "CSV missing required column(s): " + ", ".join(missing)
        return result

    bars = []
    skipped = 0
    for i, row in enumerate(reader):
        if i >= max_rows:
            result["truncated"] = True
            break
        try:
            ts = str(row.get(tcol) or "").strip()
            if not ts:
                raise ValueError("empty timestamp")
            o = float(row.get(ocol))
            h = float(row.get(hcol))
            lo = float(row.get(lcol))
            c = float(row.get(ccol))
            if not all(math.isfinite(x) for x in (o, h, lo, c)):
                raise ValueError("non-finite OHLC")
            # Reject corrupt candles; do not repair or infer them.
            if h < max(o, c, lo) or lo > min(o, c, h):
                raise ValueError("invalid OHLC geometry")
            vol = None
            if vcol and row.get(vcol) not in (None, ""):
                vv = float(row.get(vcol))
                if math.isfinite(vv) and vv >= 0:
                    vol = vv
            bars.append({"timestamp": ts, "open": o, "high": h, "low": lo, "close": c, "volume": vol})
        except Exception:
            skipped += 1

    bars.sort(key=lambda x: x["timestamp"])
    # Preserve the final occurrence of duplicate timestamps.
    dedup = {}
    for bar in bars:
        dedup[bar["timestamp"]] = bar
    bars = list(dedup.values())
    result["bars"] = bars
    result["row_count"] = len(bars)
    result["skipped_rows"] = skipped
    if len(bars) >= 3:
        result["status"] = "PARSED_VALID"
        result["first_timestamp"] = bars[0]["timestamp"]
        result["last_timestamp"] = bars[-1]["timestamp"]
    else:
        result["reason"] = f"Only {len(bars)} valid OHLC rows were found; at least 3 are required for chart rendering."
    return result


def safe_archive_name(name: str) -> str:
    name = (name or "").replace("\\", "/")
    p = PurePosixPath(name)
    if p.is_absolute() or any(part in ("", ".", "..") for part in p.parts):
        raise ValueError(f"Unsafe archive path: {name!r}")
    clean = "/".join(p.parts)
    if len(clean) > 240:
        raise ValueError(f"Archive path too long: {clean[:80]!r}")
    return clean


def is_locked_analysis(obj: Any, required_keys: list[str]) -> bool:
    return isinstance(obj, dict) and str(obj.get("schema_version")) == "2.2" and all(k in obj for k in required_keys)


def classify_member(name: str, parsed: Any, required_keys: list[str]) -> str:
    upper = PurePosixPath(name).name.upper()
    suffix = PurePosixPath(name).suffix.lower()
    if is_locked_analysis(parsed, required_keys):
        return "LOCKED_ANALYSIS_V2_2"
    if upper == "NEOWAVE_V3_2_1_FULLSTACK_RUNTIME.JSON" or (
        isinstance(parsed, dict) and (
            ("metric_runtime" in parsed and "runtime_version" in parsed)
            or isinstance(parsed.get("artifact_projection"), dict)
            and parsed.get("artifact_projection", {}).get("schema") == "NEOWAVE_V4_14_FULLSTACK_RUNTIME_PROJECTION"
        )
    ):
        return "FULLSTACK_RUNTIME"
    if upper == "METRIC_RUNTIME_STATES.JSON" or (isinstance(parsed, dict) and parsed and all(isinstance(v, dict) and "metric_id" in v for v in list(parsed.values())[:8])):
        return "METRIC_RUNTIME_STATES"
    if upper == "INFOGRAPHIC_RENDER_PAYLOAD.JSON" or (isinstance(parsed, dict) and parsed.get("payload_name") == "INFOGRAPHIC_RENDER_PAYLOAD"):
        return "INFOGRAPHIC_RENDER_PAYLOAD"
    if upper == "INFOGRAPHIC_PAGE_PLAN.JSON" or (isinstance(parsed, dict) and "estimated_page_count" in parsed and "page_plan" in parsed and "eligible_panels" in parsed):
        return "INFOGRAPHIC_PAGE_PLAN"
    if suffix == ".xlsx" and ("DCF" in upper or "VALUATION" in upper):
        return "DCF_WORKBOOK"
    if suffix == ".csv" and any(x in upper for x in ("15M", "1M", "1W", "1D", "3H", "1H", "OHLC", "CANONICAL")):
        return "CANONICAL_OHLC"
    if isinstance(parsed, dict) and any(k.startswith("financial") for k in parsed.keys()):
        return "FINANCIAL_INPUT"
    if isinstance(parsed, dict) and any(k.startswith("research") for k in parsed.keys()):
        return "RESEARCH_INPUT"
    if suffix in (".png", ".jpg", ".jpeg", ".webp"):
        return "EVIDENCE_IMAGE"
    if suffix == ".pdf":
        return "EVIDENCE_PDF"
    if suffix in (".md", ".txt"):
        return "REPORT_TEXT"
    if suffix == ".json":
        return "JSON_SUPPORT"
    return "OTHER"


def inspect_bundle(blob: bytes, filename: str, required_keys: list[str], *, max_files: int = 250,
                   max_uncompressed_bytes: int = 256 * 1024 * 1024, max_member_bytes: int = 64 * 1024 * 1024) -> dict:
    """Return parsed members and candidate locks. Raw bytes are retained in-memory for storage.

    Oversized JSON members are warning-only because runtime evidence can legitimately
    exceed the historical per-member ceiling. The hard ceiling remains enforced for
    non-JSON members, and the aggregate uncompressed bundle ceiling remains enforced.
    """
    filename = filename or "upload.bin"
    members: list[dict] = []
    is_zip = blob[:4] in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08") or filename.lower().endswith(".zip")
    if is_zip:
        try:
            zf = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile as exc:
            raise ValueError("Uploaded file is not a valid ZIP archive.") from exc
        infos = [i for i in zf.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
        if not infos:
            raise ValueError("ZIP archive contains no files.")
        if len(infos) > max_files:
            raise ValueError(f"ZIP contains {len(infos)} files; limit is {max_files}.")
        total = 0
        warnings = []
        for info in infos:
            safe_archive_name(info.filename)
            if info.flag_bits & 0x1:
                raise ValueError(f"Encrypted ZIP member is not supported: {info.filename}")
            is_json = info.filename.lower().endswith(".json")
            if info.file_size > 1000 and is_json:
                warnings.append(
                    f"JSON_MEMBER_GT_1000_CHARS_WARN_ONLY:{info.filename}:{info.file_size} bytes"
                )
            if info.file_size > max_member_bytes and not is_json:
                raise ValueError(
                    f"ZIP member exceeds per-file limit: {info.filename} "
                    f"({info.file_size} bytes > {max_member_bytes} bytes)"
                )
            if info.file_size > max_member_bytes and is_json:
                warnings.append(
                    f"JSON_MEMBER_LIMIT_EXCEEDED_BUT_INCLUDED:{info.filename}:"
                    f"{info.file_size} bytes > {max_member_bytes} bytes"
                )
            total += info.file_size
            if total > max_uncompressed_bytes:
                raise ValueError(
                    "ZIP exceeds the uncompressed bundle-size limit "
                    f"(running total {total} bytes > configured maximum {max_uncompressed_bytes} bytes "
                    f"at member {info.filename!r})."
                )
            if info.compress_size and info.file_size / max(info.compress_size, 1) > 500:
                ratio = info.file_size / max(info.compress_size, 1)
                if is_json:
                    warnings.append(
                        f"JSON_COMPRESSION_RATIO_WARN_ONLY:{info.filename}:{ratio:.1f}x"
                    )
                else:
                    raise ValueError(f"Suspicious compression ratio rejected: {info.filename}")
        for info in infos:
            data = zf.read(info)
            members.append(_member_record(info.filename, data, required_keys))
    else:
        warnings = []
        safe_archive_name(PurePosixPath(filename).name)
        members.append(_member_record(PurePosixPath(filename).name, blob, required_keys))

    locks = [m for m in members if m["artifact_type"] == "LOCKED_ANALYSIS_V2_2"]
    locks.sort(key=lambda m: str((m.get("parsed") or {}).get("analysis_cutoff") or ""))
    return {"filename": filename, "members": members, "locks": locks, "is_zip": is_zip, "warnings": warnings}


def _member_record(name: str, data: bytes, required_keys: list[str]) -> dict:
    clean = safe_archive_name(name)
    parsed = None
    parse_error = None
    if clean.lower().endswith(".json"):
        try:
            parsed = json_bytes(data)
        except Exception as exc:
            parse_error = str(exc)[:300]
    return {
        "name": clean,
        "basename": PurePosixPath(clean).name,
        "data": data,
        "sha256": sha256_bytes(data),
        "size_bytes": len(data),
        "mime_type": mimetypes.guess_type(clean)[0] or "application/octet-stream",
        "parsed": parsed,
        "parse_error": parse_error,
        "artifact_type": classify_member(clean, parsed, required_keys),
    }


def recursive_true_mutation_flags(obj: Any, path: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if k in ("structural_mutation_allowed", "structural_mutation_allowed_from_supporting_layers") and v is True:
                hits.append(p)
            hits.extend(recursive_true_mutation_flags(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(recursive_true_mutation_flags(v, f"{path}[{i}]"))
    return hits


def _deep_get(obj: Any, path: str, default=None):
    cur = obj
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def _all_numbers(obj: Any) -> list[float]:
    out: list[float] = []
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float)) and math.isfinite(float(obj)):
        return [float(obj)]
    if isinstance(obj, dict):
        for v in obj.values(): out.extend(_all_numbers(v))
    elif isinstance(obj, list):
        for v in obj: out.extend(_all_numbers(v))
    return out


def _find(members: list[dict], artifact_type: str) -> dict | None:
    return next((m for m in members if m["artifact_type"] == artifact_type), None)


def validate_supporting_artifacts(authority_lock: dict, members: list[dict]) -> dict:
    """Cross-check subordinate artifacts against the newest canonical lock before storage."""
    checks: list[dict] = []
    errors: list[str] = []
    warnings: list[str] = []
    inst = authority_lock.get("instrument") or {}
    expected_symbol = str(inst.get("symbol") or "").upper()
    expected_exchange = str(inst.get("exchange") or "").upper()

    def check(name: str, ok: bool, detail: str, fatal: bool = True):
        checks.append({"check": name, "status": "PASS" if ok else ("FAIL" if fatal else "WARN"), "detail": detail})
        if not ok:
            (errors if fatal else warnings).append(detail)

    for m in members:
        if m.get("parse_error") and m["name"].lower().endswith(".json"):
            check("JSON_PARSE", False, f"Invalid JSON artifact {m['name']}: {m['parse_error']}", True)
        if m["artifact_type"] != "LOCKED_ANALYSIS_V2_2" and m.get("parsed") is not None:
            flags = recursive_true_mutation_flags(m["parsed"])
            check("SUPPORTING_STRUCTURAL_FIREWALL", not flags,
                  f"Supporting artifact {m['name']} contains forbidden true structural-mutation flag(s): {', '.join(flags[:5])}" if flags else f"{m['name']} cannot mutate canonical structure.", True)

    core_types=("FULLSTACK_RUNTIME","METRIC_RUNTIME_STATES","INFOGRAPHIC_RENDER_PAYLOAD","INFOGRAPHIC_PAGE_PLAN","DCF_WORKBOOK")
    for t in core_types:
        matches=[m for m in members if m["artifact_type"]==t]
        check(f"UNIQUE_{t}",len(matches)<=1,f"{t}: {len(matches)} artifact(s) supplied." if len(matches)<=1 else f"Ambiguous bundle: {len(matches)} artifacts classified as {t}.",True)

    runtime_m = _find(members, "FULLSTACK_RUNTIME")
    states_m = _find(members, "METRIC_RUNTIME_STATES")
    render_m = _find(members, "INFOGRAPHIC_RENDER_PAYLOAD")
    plan_m = _find(members, "INFOGRAPHIC_PAGE_PLAN")
    dcf_m = _find(members, "DCF_WORKBOOK")
    runtime = runtime_m.get("parsed") if runtime_m else None

    # Reconcile every supplied source whose hash is declared in the canonical source manifest.
    manifest=authority_lock.get("source_manifest") or {}
    declared_sources=[]
    for key in ("canonical_sources","derived_sources","visual_sources"):
        vals=manifest.get(key) or []
        if isinstance(vals,list): declared_sources.extend(x for x in vals if isinstance(x,dict))
    by_basename={str(m.get("basename") or ""):m for m in members}
    for src in declared_sources:
        source_name=str(src.get("source_name") or "")
        declared_hash=str(src.get("sha256") or "").lower()
        supplied=by_basename.get(PurePosixPath(source_name).name)
        if supplied and declared_hash:
            ok=supplied["sha256"].lower()==declared_hash
            check(f"SOURCE_SHA256:{PurePosixPath(source_name).name}",ok,f"Source hash matches canonical manifest for {source_name}." if ok else f"Supplied source {source_name} fails canonical-manifest SHA-256 reconciliation.",True)

    # Canonical OHLC is optional for structural ingestion but required for the website chart.
    declared_ohlc=[x for x in declared_sources if str(x.get("source_name") or "").lower().endswith(".csv")]
    supplied_ohlc=[m for m in members if m.get("artifact_type")=="CANONICAL_OHLC"]
    for m in supplied_ohlc:
        parsed_ohlc=parse_ohlc_csv(m["data"],m["name"])
        check(f"OHLC_PARSE:{m['basename']}",parsed_ohlc.get("status")=="PARSED_VALID",
              f"{m['basename']}: {parsed_ohlc.get('row_count',0)} canonical OHLC rows are chart-renderable." if parsed_ohlc.get("status")=="PARSED_VALID" else f"{m['basename']} is not a valid chart-renderable OHLC CSV: {parsed_ohlc.get('reason')}",True)
    if declared_ohlc and not supplied_ohlc:
        warnings.append("Canonical OHLC CSV files are declared by the lock but are absent from this upload. Structural analysis can be stored, but the Overview chart will remain empty until a declared canonical CSV is attached.")

    declared = authority_lock.get("fullstack_runtime") or {}
    if runtime_m and declared.get("runtime_artifact_sha256"):
        ok = runtime_m["sha256"].lower() == str(declared["runtime_artifact_sha256"]).lower()
        check("RUNTIME_SHA256", ok, "Runtime SHA-256 matches canonical lock." if ok else "FULLSTACK runtime SHA-256 does not match canonical lock declaration.", True)
    elif declared.get("runtime_artifact_sha256"):
        warnings.append("Canonical lock declares a FULLSTACK runtime artifact, but it is absent from this upload.")

    if dcf_m and declared.get("dcf_workbook_sha256"):
        ok = dcf_m["sha256"].lower() == str(declared["dcf_workbook_sha256"]).lower()
        check("DCF_SHA256", ok, "DCF workbook SHA-256 matches canonical lock." if ok else "DCF workbook SHA-256 does not match canonical lock declaration.", True)
    elif declared.get("dcf_workbook_sha256"):
        warnings.append("Canonical lock declares a DCF workbook, but it is absent from this upload.")

    if isinstance(runtime, dict):
        ri = runtime.get("instrument") or {}
        ok = str(ri.get("symbol") or "").upper() == expected_symbol and str(ri.get("exchange") or "").upper() == expected_exchange
        check("RUNTIME_INSTRUMENT", ok, f"Runtime instrument matches {expected_exchange}:{expected_symbol}." if ok else "Runtime instrument does not match canonical lock instrument.", True)
        lock_state = _deep_get(authority_lock, "level_state_machine.current_state")
        runtime_state = _deep_get(runtime, "families.structural.structural_state")
        if lock_state is not None and runtime_state is not None:
            check("STRUCTURAL_STATE_RECONCILIATION", str(lock_state) == str(runtime_state),
                  "Runtime structural state matches canonical lock." if str(lock_state) == str(runtime_state) else f"Runtime structural state {runtime_state!r} conflicts with canonical lock {lock_state!r}.", True)
        canonical_nums = _all_numbers(authority_lock.get("level_state_machine") or {})
        final = _deep_get(runtime, "families.structural.finalized_structural_levels", {}) or {}
        for key, val in final.items() if isinstance(final, dict) else []:
            if isinstance(val, (int, float)) and math.isfinite(float(val)):
                ok = any(abs(float(val)-x) <= max(0.01, abs(float(val))*1e-8) for x in canonical_nums)
                check(f"LEVEL_RECONCILIATION:{key}", ok,
                      f"Runtime {key}={val} is present in canonical level state machine." if ok else f"Runtime {key}={val} is not found in canonical finalized-level state.", True)

        projected_runtime = isinstance(runtime.get("artifact_projection"), dict) and runtime.get("artifact_projection", {}).get("schema") == "NEOWAVE_V4_14_FULLSTACK_RUNTIME_PROJECTION"
        if states_m and isinstance(states_m.get("parsed"), dict):
            if projected_runtime:
                expected_sha = str(runtime.get("metric_runtime_sha256") or "").lower()
                ok = bool(expected_sha) and states_m["sha256"].lower() == expected_sha
                check("METRIC_STATES_RECONCILIATION", ok, "Metric runtime states match the projected runtime SHA-256 declaration." if ok else "METRIC_RUNTIME_STATES does not match projected runtime metric_runtime SHA-256 declaration.", True)
            else:
                ok = states_m["parsed"] == (runtime.get("metric_runtime") or {})
                check("METRIC_STATES_RECONCILIATION", ok, "Metric runtime states are byte-semantically consistent with runtime.metric_runtime." if ok else "METRIC_RUNTIME_STATES does not match runtime.metric_runtime.", True)
        if render_m and isinstance(render_m.get("parsed"), dict):
            if projected_runtime:
                expected_sha = str(runtime.get("render_payload_sha256") or "").lower()
                ok = bool(expected_sha) and render_m["sha256"].lower() == expected_sha
                check("RENDER_PAYLOAD_RECONCILIATION", ok, "Render payload matches the projected runtime SHA-256 declaration." if ok else "INFOGRAPHIC_RENDER_PAYLOAD does not match projected runtime render_payload SHA-256 declaration.", True)
            else:
                ok = render_m["parsed"] == (runtime.get("render_payload") or {})
                check("RENDER_PAYLOAD_RECONCILIATION", ok, "Render payload matches runtime.render_payload." if ok else "INFOGRAPHIC_RENDER_PAYLOAD does not match runtime.render_payload.", True)
        if plan_m and isinstance(plan_m.get("parsed"), dict):
            ok = plan_m["parsed"] == (runtime.get("infographic_plan") or {})
            check("PAGE_PLAN_RECONCILIATION", ok, "Page plan matches runtime.infographic_plan." if ok else "INFOGRAPHIC_PAGE_PLAN does not match runtime.infographic_plan.", True)

        coverage = runtime.get("coverage") or {}
        total = coverage.get("total_runtime_metrics")
        eligible = coverage.get("render_eligible_metrics")
        if isinstance(states_m.get("parsed") if states_m else None, dict) and total is not None:
            check("METRIC_COUNT", len(states_m["parsed"]) == int(total),
                  f"Metric state count {len(states_m['parsed'])} matches declared total {total}." if len(states_m["parsed"]) == int(total) else f"Metric state count {len(states_m['parsed'])} differs from declared total {total}.", True)
        if isinstance(render_m.get("parsed") if render_m else None, dict) and eligible is not None:
            vals = render_m["parsed"].get("eligible_metric_values") or {}
            check("RENDER_ELIGIBLE_COUNT", len(vals) == int(eligible),
                  f"Render-eligible metric count {len(vals)} matches declared {eligible}." if len(vals) == int(eligible) else f"Render-eligible metric count {len(vals)} differs from declared {eligible}.", True)

    status = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    return {"status": status, "errors": errors, "warnings": warnings, "checks": checks}


def parse_dcf_workbook(data: bytes) -> dict:
    """Parse formula-solved workbook values for local read-only rendering."""
    result = {"status": "STORED_UNPARSED", "sha256": sha256_bytes(data), "sheets": [], "key_outputs": {}}
    try:
        import openpyxl
    except ModuleNotFoundError:
        result["reason"] = "openpyxl is not installed. Workbook is still stored intact."
        return result
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=False)
        wanted = {
            "reference price": "reference_price",
            "dcf fair value / share": "dcf_fair_value_per_share",
            "dcf upside / (downside)": "dcf_upside_downside",
            "market cap (₹ cr)": "market_cap_cr",
            "net debt (₹ cr)": "net_debt_cr",
            "fy26 ev / ebitda": "fy26_ev_ebitda",
            "wacc": "wacc",
            "terminal growth": "terminal_growth",
            "terminal value / ev": "terminal_value_over_ev",
            "reverse-dcf implied fy31 ebitda margin": "reverse_dcf_implied_fy31_ebitda_margin",
            "implied fy31 margin": "reverse_dcf_implied_fy31_ebitda_margin",
            "current stance": "current_stance",
            "model risk": "model_risk",
        }
        for ws in wb.worksheets:
            max_row = min(int(ws.max_row or 0), 220)
            max_col = min(int(ws.max_column or 0), 40)
            rows = []
            for row in ws.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col, values_only=True):
                vals = [v.isoformat() if hasattr(v, "isoformat") else v for v in row]
                while vals and vals[-1] is None: vals.pop()
                rows.append(vals)
                if vals and isinstance(vals[0], str):
                    label = re.sub(r"\s+", " ", vals[0].strip().lower())
                    for match, key in wanted.items():
                        if label == match or label.startswith(match):
                            value = next((v for v in vals[1:] if v not in (None, "")), None)
                            if value is not None: result["key_outputs"].setdefault(key, value)
            while rows and not rows[-1]: rows.pop()
            result["sheets"].append({"title": ws.title, "rows": rows})
        result["status"] = "PARSED_VALID"
        result["sheet_count"] = len(result["sheets"])
        return result
    except Exception as exc:
        result["reason"] = str(exc)[:500]
        return result


def assemble_fullstack_record(authority_lock: dict, members: list[dict], validation: dict) -> dict:
    runtime_m = _find(members, "FULLSTACK_RUNTIME")
    states_m = _find(members, "METRIC_RUNTIME_STATES")
    render_m = _find(members, "INFOGRAPHIC_RENDER_PAYLOAD")
    plan_m = _find(members, "INFOGRAPHIC_PAGE_PLAN")
    dcf_m = _find(members, "DCF_WORKBOOK")
    runtime = runtime_m.get("parsed") if runtime_m else {}
    metric_states = states_m.get("parsed") if states_m else ((runtime or {}).get("metric_runtime") or {})
    render_payload = render_m.get("parsed") if render_m else ((runtime or {}).get("render_payload") or {})
    page_plan = plan_m.get("parsed") if plan_m else ((runtime or {}).get("infographic_plan") or {})
    dcf = parse_dcf_workbook(dcf_m["data"]) if dcf_m else {"status":"NOT_SUPPLIED","sheets":[],"key_outputs":{}}
    if not dcf.get("key_outputs") and isinstance(render_payload, dict):
        vals = render_payload.get("eligible_metric_values") or {}
        mapping = {
            "research_valuation.cmp":"reference_price",
            "research_valuation.dcf.base_fair_value_per_share":"dcf_fair_value_per_share",
            "research_valuation.dcf.wacc_pct":"wacc_pct",
            "research_valuation.dcf.terminal_growth_pct":"terminal_growth_pct",
            "research_valuation.reverse_dcf.implied_fy31_ebitda_margin_pct":"reverse_dcf_implied_fy31_ebitda_margin_pct",
        }
        for src, dst in mapping.items():
            if src in vals: dcf.setdefault("key_outputs", {})[dst] = vals[src]
    coverage = ((runtime or {}).get("coverage") or authority_lock.get("fullstack_runtime",{}).get("coverage") or {})
    return {
        "runtime": runtime or {},
        "metric_states": metric_states or {},
        "render_payload": render_payload or {},
        "page_plan": page_plan or {},
        "dcf": dcf,
        "coverage": coverage,
        "limitations": {
            "unavailable_families": (runtime or {}).get("unavailable_families") or authority_lock.get("fullstack_runtime",{}).get("unavailable_families") or {},
            "not_applicable_families": (runtime or {}).get("not_applicable_families") or authority_lock.get("fullstack_runtime",{}).get("not_applicable_families") or [],
        },
        "bundle_validation": validation,
    }
