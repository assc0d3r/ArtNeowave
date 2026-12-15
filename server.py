#!/usr/bin/env python3
"""NEOWAVE Intelligence Terminal — production web/archive layer.

The server intentionally does not calculate or mutate canonical NEOWAVE structure.
It validates, stores, versions and renders locked-analysis records, and can delegate
new analysis runs to an external canonical engine command configured by environment.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import mimetypes
import io
import shutil
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import threading
import traceback

import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import uuid
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from pathlib import PurePosixPath
from urllib.parse import parse_qs, unquote, urlparse, quote

from dna_lock import DNA_VERSION, CONNECTOR_MODULES, STATUS_ENUM, EXECUTION_FLOW, verify_lock, normalize_connector_state

from fullstack_bundle import (
    inspect_bundle, validate_supporting_artifacts, assemble_fullstack_record,
    sha256_bytes, parse_ohlc_csv,
)
from engine.milestone3.current_layer.ier_research_ingress import ingest as ingest_ier_canonical, status as ier_ingress_status

ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
DATA_DIR = Path(os.environ.get("NEOWAVE_DATA_DIR", ROOT / "data")).resolve()
DB_PATH = Path(os.environ.get("NEOWAVE_DB_PATH", DATA_DIR / "neowave.db")).resolve()
LOCKS_DIR = DATA_DIR / "locks"
JOBS_DIR = DATA_DIR / "jobs"
ARTIFACTS_DIR = DATA_DIR / "artifacts"
UPLOADED_OHLC_DIR = DATA_DIR / "uploaded_ohlc"
SCHEMA_PATH = ROOT / "engine" / "contracts" / "NEOWAVE_LOCKED_ANALYSIS_SCHEMA_V2_2.json"
RELEASE_DIR = ROOT / "engine" / "milestone3"
V417_DIR = ROOT / "engine" / "milestone3"
V417_CONTROLLER = V417_DIR / "neowave_v417_controller.py"
V417_RELEASE_SHA256 = "EXTERNAL_FINAL_PACKAGE_SHA256"
RUNTIME_ARCHIVE_SHA256 = V417_RELEASE_SHA256
DNA_LOCK_PATH = ROOT / "DNA_LOCK.json"
DNA_LOCK_ENFORCE = os.environ.get("NEOWAVE_DNA_LOCK_ENFORCE", "1").strip().lower() not in {"0", "false", "no"}
DNA_LOCK_STATE = verify_lock(ROOT, DNA_LOCK_PATH)
if DNA_LOCK_ENFORCE and DNA_LOCK_STATE.get("status") == "FAIL":
    raise RuntimeError("NEOWAVE DNA LOCK verification failed; refusing to start a drifted runtime")
M3_DIR = ROOT / "engine" / "milestone3"
M3_LAYER_DIR = M3_DIR / "current_layer"
INTELLIGENCE_REGISTRY_PATH = M3_LAYER_DIR / "INTELLIGENCE_PROVIDER_REGISTRY.json"
INTELLIGENCE_UI_CONTRACT_PATH = M3_LAYER_DIR / "DATA_SOURCES_INTELLIGENCE_CONNECTORS.json"
INTELLIGENCE_DATA_DIR = DATA_DIR / "intelligence_connectors"
IER_RESEARCH_DATA_DIR = DATA_DIR / "institutional_research"
RELEASE_CERT_PATH = RELEASE_DIR / "NEOWAVE_V4_17_M3_CLEAN_RELEASE_MANIFEST.json"
CONTRACT_PATH = ROOT / "engine" / "contracts" / "NEOWAVE_LOCKED_ANALYSIS_SCHEMA_V2_2.json"
MAX_BODY = int(os.environ.get("NEOWAVE_MAX_BODY_BYTES", str(12 * 1024 * 1024)))
MAX_BUNDLE_BYTES = int(os.environ.get("NEOWAVE_MAX_BUNDLE_BYTES", str(96 * 1024 * 1024)))
MAX_BUNDLE_FILES = int(os.environ.get("NEOWAVE_MAX_BUNDLE_FILES", "250"))
MAX_BUNDLE_UNCOMPRESSED_BYTES = int(os.environ.get("NEOWAVE_MAX_BUNDLE_UNCOMPRESSED_BYTES", str(256 * 1024 * 1024)))
ADMIN_TOKEN = os.environ.get("NEOWAVE_ADMIN_TOKEN", "").strip()
LOCAL_BRIDGE_PATH = ROOT / "engine" / "local_canonical_bridge.py"
_DEFAULT_LOCAL_ENGINE_COMMAND = f'"{sys.executable}" "{LOCAL_BRIDGE_PATH}" --exchange {{exchange}} --symbol {{symbol}} --output-dir "{{output_dir}}" --canonical-dir "{{canonical_dir}}"' if LOCAL_BRIDGE_PATH.exists() else ""
ENGINE_COMMAND = os.environ.get("NEOWAVE_ENGINE_COMMAND", "").strip() or _DEFAULT_LOCAL_ENGINE_COMMAND
ENGINE_COMMAND_SOURCE = "ENVIRONMENT_OVERRIDE" if os.environ.get("NEOWAVE_ENGINE_COMMAND", "").strip() else ("BUNDLED_LOCAL_BRIDGE" if _DEFAULT_LOCAL_ENGINE_COMMAND else "NONE")
BUNDLED_CSEA_PATH = ROOT / "engine" / "milestone3" / "NEOWAVE_CANONICAL_STRUCTURAL_ADJUDICATOR_V1.py"
EXTERNAL_STRUCTURAL_ENGINE_CONFIGURED = bool(os.environ.get("NEOWAVE_STRUCTURAL_ENGINE_COMMAND", "").strip() or os.environ.get("NEOWAVE_STRUCTURAL_STATE_FILE", "").strip())
BUNDLED_CSEA_AVAILABLE = BUNDLED_CSEA_PATH.exists()
STRUCTURAL_ENGINE_CONFIGURED = bool(EXTERNAL_STRUCTURAL_ENGINE_CONFIGURED or BUNDLED_CSEA_AVAILABLE)
HOST = os.environ.get("NEOWAVE_HOST", "127.0.0.1")
PORT = int(os.environ.get("NEOWAVE_PORT", "8080"))

REQUIRED_V22 = [
    "schema_version", "engine", "instrument", "analysis_cutoff", "source_manifest",
    "completed_bar_manifest", "market_snapshot", "scenario_registry", "rule_ledger",
    "level_state_machine", "next_evidence", "participation_evidence", "confidence_card",
    "forecast_record", "versioning", "validation", "lock", "data_acquisition", "chart_generation"
]

DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
LOCKS_DIR.mkdir(parents=True, exist_ok=True)
JOBS_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
UPLOADED_OHLC_DIR.mkdir(parents=True, exist_ok=True)
INTELLIGENCE_DATA_DIR.mkdir(parents=True, exist_ok=True)
IER_RESEARCH_DATA_DIR.mkdir(parents=True, exist_ok=True)


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


_WORKSPACE_SCHEMA_LOCK = threading.Lock()
_WORKSPACE_SCHEMA_READY_DB_PATH: str | None = None


def _ensure_workspace_upload_tables(db: sqlite3.Connection) -> None:
    """Idempotently bootstrap upload tables even if a runtime opens an old/empty DB.

    The full schema is still applied by init_db(). This narrow bootstrap prevents a
    clean workspace upload from failing with `no such table` before/without that
    migration and is safe for existing databases because it never drops data.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS ohlc_uploads (
      id INTEGER PRIMARY KEY AUTOINCREMENT, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
      timeframe TEXT NOT NULL CHECK(timeframe IN ('1H','3H','1D','1W','1M','15M')),
      filename TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
      row_count INTEGER NOT NULL DEFAULT 0, first_timestamp TEXT, last_timestamp TEXT,
      uploaded_at TEXT NOT NULL, storage_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VALID',
      metadata_json TEXT NOT NULL DEFAULT '{}', UNIQUE(exchange,symbol,timeframe)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_ohlc_uploads_symbol ON ohlc_uploads(exchange,symbol,timeframe)")
    db.execute("""CREATE TABLE IF NOT EXISTS chart_uploads (
      id INTEGER PRIMARY KEY AUTOINCREMENT, exchange TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
      filename TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, uploaded_at TEXT NOT NULL,
      storage_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VALID', metadata_json TEXT NOT NULL DEFAULT '{}',
      UNIQUE(exchange,symbol,timeframe)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_chart_uploads_symbol ON chart_uploads(exchange,symbol,timeframe)")
    db.commit()


def db_connect() -> sqlite3.Connection:
    global _WORKSPACE_SCHEMA_READY_DB_PATH
    db = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=5000")
    db_key = str(DB_PATH.resolve())
    try:
        # Check the actual opened database, not just a process-local flag. This also
        # recovers if a database file was restored/replaced while the server was alive.
        present = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ohlc_uploads','chart_uploads')"
        ).fetchall()}
        if _WORKSPACE_SCHEMA_READY_DB_PATH != db_key or present != {"ohlc_uploads", "chart_uploads"}:
            with _WORKSPACE_SCHEMA_LOCK:
                present = {r[0] for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ohlc_uploads','chart_uploads')"
                ).fetchall()}
                if _WORKSPACE_SCHEMA_READY_DB_PATH != db_key or present != {"ohlc_uploads", "chart_uploads"}:
                    _ensure_workspace_upload_tables(db)
                    _WORKSPACE_SCHEMA_READY_DB_PATH = db_key
    except Exception:
        db.close()
        raise
    return db


def runtime_health() -> dict:
    """Versioned health contract used by start_local.bat to reject stale servers."""
    with db_session() as db:
        names = {r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    upload_tables = {"ohlc_uploads", "chart_uploads"}
    core_tables = {"securities", "analyses", "jobs", "watchlists"}
    return {
        "status": "ok" if upload_tables.issubset(names) else "degraded",
        "runtime_version": (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "UNKNOWN",
        "runtime_release_id": _read_json_file(ROOT / "RELEASE_IDENTITY.json", {}).get("release_id", "UNKNOWN"),
        "workspace_schema_status": "READY" if upload_tables.issubset(names) else "MISSING",
        "core_schema_status": "READY" if core_tables.issubset(names) else "MISSING",
        "database_path": str(DB_PATH),
        "workspace_upload_tables": sorted(upload_tables.intersection(names)),
    }


@contextmanager
def db_session():
    db = db_connect()
    try:
        yield db
    finally:
        db.close()


ALLOWED_OHLC_TIMEFRAMES = ("1H", "3H", "1D", "1W", "1M")
OPTIONAL_OHLC_TIMEFRAMES = ("15M",)
ALLOWED_CHART_TIMEFRAMES = ("15M", "1M", "6M", "1W", "1D", "3H", "1H")
WORKSPACE_AUTO_CHART_ORDER = ("15M", "1M", "6M", "1W", "1D", "3H", "1H")
CHARTS_DIR = DATA_DIR / "uploaded_charts"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)
MARKET_CACHE = {}
MARKET_CACHE_TTL = int(os.environ.get("NEOWAVE_MARKET_CACHE_SECONDS", "20"))
MARKET_SESSION = requests.Session()
MARKET_SESSION.headers.update({"User-Agent":"Mozilla/5.0 NEOWAVE Intelligence Terminal/3.0","Accept":"application/json,text/plain,*/*","Referer":"https://www.nseindia.com/"})


def _read_json_file(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


def _connector_store_dir(exchange: str, symbol: str) -> Path:
    return INTELLIGENCE_DATA_DIR / safe_component(exchange, 12) / safe_component(symbol, 32)


def load_intelligence_bundle(exchange: str, symbol: str) -> dict:
    p = _connector_store_dir(exchange, symbol) / "INTELLIGENCE_BUNDLE.json"
    bundle = _read_json_file(p, {})
    return bundle if isinstance(bundle, dict) else {}


def _connector_module():
    import importlib.util
    path = M3_LAYER_DIR / "intelligence_connectors.py"
    if not path.exists():
        raise RuntimeError("Milestone 3 intelligence connector layer is missing")
    spec = importlib.util.spec_from_file_location("neowave_intelligence_connectors_m3", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load Milestone 3 intelligence connector layer")
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def validate_intelligence_bundle(exchange: str, symbol: str, bundle: dict) -> dict:
    mod = _connector_module()
    bundle = bundle if isinstance(bundle, dict) else {}
    sector_payload = bundle.get("sector_intelligence")
    financial_payload = bundle.get("financial")
    research_payloads = {m: bundle.get(m) for m in getattr(mod, "RESEARCH_MODULES", [])}
    sector = mod.suppress_if_unsupported(mod.validate_sector_payload(symbol, sector_payload))
    financial = mod.suppress_if_unsupported(mod.validate_financial_payload(symbol, financial_payload))
    research = {m: mod.suppress_if_unsupported(mod.validate_research_payload(m, research_payloads.get(m))) for m in getattr(mod, "RESEARCH_MODULES", [])}
    outputs = {"sector_intelligence": sector, "financial": financial, "financial_periods": financial, **research}
    for _module, _payload in outputs.items():
        if isinstance(_payload, dict):
            _payload.update(normalize_connector_state(
                _payload.get("status"),
                display_status=_payload.get("display_status"),
                status_before_suppression=_payload.get("status_before_suppression"),
                validation_errors=_payload.get("validation_errors"),
            ))
    valid = [k for k,v in outputs.items() if isinstance(v, dict) and v.get("display_status") == "COMPUTED_VALID"]
    suppressed = [k for k,v in outputs.items() if isinstance(v, dict) and v.get("display_status") != "COMPUTED_VALID"]
    return {
        "schema_version": "M3-1.0",
        "exchange": normalize_symbol(exchange), "symbol": normalize_symbol(symbol),
        "status": "COMPUTED_VALID" if valid else ("DEPENDENCY_MISSING" if bundle == {} else "SOURCE_NOT_AVAILABLE"),
        "outputs": outputs,
        "valid_modules": valid,
        "suppressed_modules": suppressed,
        "status_model": {"enum": list(STATUS_ENUM), "separated_dimensions": ["evaluation_status","computation_status","eligibility","display_status"]},
        "dna_lock": {"version": DNA_VERSION, "status": DNA_LOCK_STATE.get("status"), "structural_mutation_allowed": False},
        "structural_mutation_allowed": False,
        "provenance_policy": "SOURCE-GATED; supporting evidence only; never mutates canonical NEOWAVE structure.",
        "validated_at": utcnow(),
    }


def intelligence_connector_state(exchange: str, symbol: str) -> dict:
    registry = _read_json_file(INTELLIGENCE_REGISTRY_PATH, {"version":"1.0","providers":{},"security":{},"ui_fields":[]})
    contract = _read_json_file(INTELLIGENCE_UI_CONTRACT_PATH, {})
    bundle = load_intelligence_bundle(exchange, symbol)
    validation = validate_intelligence_bundle(exchange, symbol, bundle)
    env_map = {}
    for family, providers in (registry.get("providers") or {}).items():
        env_map[family] = {}
        for provider, spec in (providers or {}).items():
            env = spec.get("secret_env") if isinstance(spec, dict) else None
            env_map[family][provider] = {**(spec if isinstance(spec, dict) else {}), "api_key_configured": bool(env and os.environ.get(env, "").strip())}
    files = []
    d = _connector_store_dir(exchange, symbol)
    if d.exists():
        for p in sorted(d.glob("*.json")):
            files.append({"name": p.name, "size_bytes": p.stat().st_size, "modified_at": dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc).isoformat()})
    return {"exchange":normalize_symbol(exchange),"symbol":normalize_symbol(symbol),"registry":registry,"contract":contract,"providers":env_map,"validation":validation,"files":files,"stored":bool(bundle)}


def store_intelligence_module(exchange: str, symbol: str, module: str, payload: dict, actor="operator") -> dict:
    allowed={"sector_intelligence","financial","research_business","research_management","research_forensic","research_macro","research_catalyst","research_stress","research_valuation"}
    if module not in allowed:
        raise ValueError(f"Unsupported intelligence module: {module}")
    if not isinstance(payload, dict):
        raise ValueError("Connector payload must be a JSON object")
    ex, sym = normalize_symbol(exchange), normalize_symbol(symbol)
    current=load_intelligence_bundle(ex,sym)
    current[module]=payload
    validation=validate_intelligence_bundle(ex,sym,current)
    target=_connector_store_dir(ex,sym); target.mkdir(parents=True,exist_ok=True)
    atomic_path=target/"INTELLIGENCE_BUNDLE.json"
    tmp=atomic_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(current,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,atomic_path)
    status=(validation.get("outputs") or {}).get(module) or {}
    normalized = normalize_connector_state(status.get("status"), display_status=status.get("display_status"), status_before_suppression=status.get("status_before_suppression"), validation_errors=status.get("validation_errors",[]))
    return {"exchange":ex,"symbol":sym,"module":module,"status":status.get("status"),"display_status":status.get("display_status"),"status_before_suppression":status.get("status_before_suppression"),"validation_errors":status.get("validation_errors",[]),"status_dimensions":normalized,"validation":validation,"storage_path":str(atomic_path),"structural_mutation_allowed":False,"dna_lock_version":DNA_VERSION}

def safe_component(value: str, max_len: int = 64) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "", str(value or "").upper())[:max_len]

def ohlc_workspace(exchange: str, symbol: str) -> Path:
    return UPLOADED_OHLC_DIR / safe_component(exchange, 12) / safe_component(symbol, 32)

def list_uploaded_ohlc(exchange: str, symbol: str) -> dict:
    ex, sym = normalize_symbol(exchange), normalize_symbol(symbol)
    with db_session() as db:
        rows = db.execute("SELECT timeframe,filename,sha256,size_bytes,row_count,first_timestamp,last_timestamp,uploaded_at,status,metadata_json FROM ohlc_uploads WHERE exchange=? AND symbol=? ORDER BY CASE timeframe WHEN '1M' THEN 1 WHEN '1W' THEN 2 WHEN '1D' THEN 3 WHEN '3H' THEN 4 WHEN '1H' THEN 5 WHEN '15M' THEN 6 ELSE 99 END", (ex, sym)).fetchall()
    items=[]
    for r in rows:
        d=row_to_dict(r);
        try: d["metadata"]=json.loads(d.pop("metadata_json") or "{}")
        except Exception: d["metadata"]={}
        items.append(d)
    present={x["timeframe"] for x in items}
    return {"exchange":ex,"symbol":sym,"required_timeframes":list(ALLOWED_OHLC_TIMEFRAMES),"optional_timeframes":list(OPTIONAL_OHLC_TIMEFRAMES),"uploaded":items,"missing":[tf for tf in ALLOWED_OHLC_TIMEFRAMES if tf not in present],"optional_missing":[tf for tf in OPTIONAL_OHLC_TIMEFRAMES if tf not in present],"ready":not any(tf not in present for tf in ALLOWED_OHLC_TIMEFRAMES)}

def store_uploaded_ohlc(exchange: str, symbol: str, timeframe: str, blob: bytes, filename: str, actor="operator") -> dict:
    ex, sym = normalize_symbol(exchange), normalize_symbol(symbol)
    tf = str(timeframe or "").upper().replace(" ","")
    if tf not in ALLOWED_OHLC_TIMEFRAMES and tf not in OPTIONAL_OHLC_TIMEFRAMES:
        allowed_tfs = ", ".join((*ALLOWED_OHLC_TIMEFRAMES, *OPTIONAL_OHLC_TIMEFRAMES))
        raise ValueError(f"timeframe must be one of {allowed_tfs}")
    if not blob or len(blob) > MAX_BUNDLE_BYTES:
        raise ValueError("OHLC CSV is empty or exceeds the upload limit.")
    safe_name=re.sub(r"[^A-Za-z0-9._-]", "_", PurePosixPath(filename or f"{tf}.csv").name)[:180]
    normalized_name=f"{ex}_{sym}_{tf}_USER_UPLOADED.csv"
    parsed=parse_ohlc_csv(blob, normalized_name, max_rows=200000)
    if parsed.get("status")!="PARSED_VALID":
        raise ValueError(parsed.get("reason") or "Invalid OHLC CSV.")
    # Conservative analysis-quality check: all required columns are present and at least 3 valid bars.
    target=ohlc_workspace(ex,sym); target.mkdir(parents=True,exist_ok=True)
    path=target/normalized_name
    path.write_bytes(blob)
    metadata={"source_filename":safe_name,"timeframe":tf,"columns":parsed.get("columns",[]),"skipped_rows":parsed.get("skipped_rows",0),"source":"USER_UPLOAD","structural_role":"CANONICAL_INPUT_FOR_ANALYSIS"}
    now=utcnow(); digest=sha256_bytes(blob)
    with db_session() as db:
        db.execute("""INSERT INTO ohlc_uploads(exchange,symbol,timeframe,filename,sha256,size_bytes,row_count,first_timestamp,last_timestamp,uploaded_at,storage_path,status,metadata_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(exchange,symbol,timeframe) DO UPDATE SET filename=excluded.filename,sha256=excluded.sha256,size_bytes=excluded.size_bytes,row_count=excluded.row_count,first_timestamp=excluded.first_timestamp,last_timestamp=excluded.last_timestamp,uploaded_at=excluded.uploaded_at,storage_path=excluded.storage_path,status=excluded.status,metadata_json=excluded.metadata_json""",(ex,sym,tf,safe_name,digest,len(blob),parsed["row_count"],parsed.get("first_timestamp"),parsed.get("last_timestamp"),now,str(path),"VALID",json.dumps(metadata,ensure_ascii=False))); db.commit()
    manifest_path=target/"UPLOAD_MANIFEST.json"
    current=list_uploaded_ohlc(ex,sym)
    manifest={"version":"1.0","exchange":ex,"symbol":sym,"required_timeframes":list(ALLOWED_OHLC_TIMEFRAMES),"optional_timeframes":list(OPTIONAL_OHLC_TIMEFRAMES),"ready":current["ready"],"uploaded":current["uploaded"],"updated_at":now,"source":"USER_UPLOAD"}
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    return {**current,"accepted":tf,"sha256":digest,"row_count":parsed["row_count"],"first_timestamp":parsed.get("first_timestamp"),"last_timestamp":parsed.get("last_timestamp")}

def validate_uploaded_workspace_for_analysis(exchange: str, symbol: str) -> dict:
    """Verify uploaded canonical bytes on disk against SQLite metadata before launch.

    Prevents a workspace that merely has DB rows (or a stale/missing storage file)
    from silently falling back to automatic data acquisition.
    """
    ex, sym = normalize_symbol(exchange), normalize_symbol(symbol)
    directory = ohlc_workspace(ex, sym).resolve()
    info = list_uploaded_ohlc(ex, sym)
    missing = [tf for tf in ALLOWED_OHLC_TIMEFRAMES if tf in info.get("missing", [])]
    if missing:
        raise ValueError("INCOMPLETE_OHLC_SET:" + ",".join(missing))
    with db_session() as db:
        rows = db.execute(
            "SELECT timeframe,filename,sha256,size_bytes,row_count,storage_path,status FROM ohlc_uploads WHERE exchange=? AND symbol=?",
            (ex, sym),
        ).fetchall()
    by_tf = {str(r["timeframe"]).upper(): r for r in rows}
    summary = {}
    for tf in ALLOWED_OHLC_TIMEFRAMES:
        row = by_tf.get(tf)
        if row is None:
            raise ValueError(f"UPLOADED_OHLC_METADATA_MISSING:{tf}")
        path = Path(str(row["storage_path"])).resolve()
        if path.parent != directory:
            raise ValueError(f"UPLOADED_OHLC_PATH_MISMATCH:{tf}:expected={directory}:actual={path.parent}")
        if not path.is_file():
            raise ValueError(f"UPLOADED_OHLC_FILE_MISSING:{tf}:{path}")
        blob = path.read_bytes()
        digest = sha256_bytes(blob)
        if digest != str(row["sha256"]):
            raise ValueError(f"UPLOADED_OHLC_SHA256_MISMATCH:{tf}")
        parsed = parse_ohlc_csv(blob, path.name, max_rows=200000)
        if parsed.get("status") != "PARSED_VALID" or int(parsed.get("row_count") or 0) < 3:
            raise ValueError(f"UPLOADED_OHLC_CONTENT_INVALID:{tf}:{parsed.get('reason') or parsed.get('row_count')} ")
        if int(parsed.get("row_count") or 0) != int(row["row_count"] or 0):
            raise ValueError(f"UPLOADED_OHLC_ROW_COUNT_MISMATCH:{tf}:db={row['row_count']}:file={parsed.get('row_count')}")
        if int(row["size_bytes"] or 0) != len(blob):
            raise ValueError(f"UPLOADED_OHLC_SIZE_MISMATCH:{tf}")
        summary[tf] = {"row_count": int(parsed["row_count"]), "sha256": digest, "filename": path.name}
    return {"exchange": ex, "symbol": sym, "canonical_dir": str(directory), "timeframes": summary, "status": "READY_USER_CANONICAL"}


def _build_engine_command(exchange: str, symbol: str, output_dir: Path, canonical_dir: str | None = None) -> str:
    """Format the engine command and refuse uploaded-input runs that cannot pass the source path."""
    command = ENGINE_COMMAND.format(
        exchange=exchange, symbol=symbol, output_dir=str(output_dir), canonical_dir=canonical_dir or ""
    )
    if canonical_dir:
        resolved = str(Path(canonical_dir).resolve())
        if "--canonical-dir" not in command:
            if ENGINE_COMMAND_SOURCE == "BUNDLED_LOCAL_BRIDGE":
                command += f' --canonical-dir "{resolved}"'
            else:
                raise RuntimeError(
                    "UPLOADED_OHLC_ENGINE_COMMAND_INCOMPATIBLE: configured NEOWAVE_ENGINE_COMMAND "
                    "does not accept --canonical-dir; refusing silent fallback to automatic acquisition. "
                    "Remove the override or update it to pass {canonical_dir}."
                )
        if "--canonical-dir" not in command or resolved not in command:
            raise RuntimeError(
                "UPLOADED_OHLC_ENGINE_COMMAND_MISSING_CANONICAL_DIR: uploaded canonical directory "
                "was not passed to the engine; refusing automatic-acquisition fallback."
            )
    return command


def _ensure_ohlc_uploads_accept_15m() -> None:
    """Migrate older SQLite schemas whose OHLC CHECK constraint excluded optional 15M."""
    with db_session() as db:
        row=db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='ohlc_uploads'").fetchone()
        sql=str(row["sql"] or "") if row else ""
        if not sql or "'15M'" in sql:
            return
        db.execute("ALTER TABLE ohlc_uploads RENAME TO ohlc_uploads_legacy")
        db.execute("""CREATE TABLE ohlc_uploads (
          id INTEGER PRIMARY KEY AUTOINCREMENT, exchange TEXT NOT NULL, symbol TEXT NOT NULL,
          timeframe TEXT NOT NULL CHECK(timeframe IN ('1H','3H','1D','1W','1M','15M')),
          filename TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
          row_count INTEGER NOT NULL DEFAULT 0, first_timestamp TEXT, last_timestamp TEXT,
          uploaded_at TEXT NOT NULL, storage_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VALID',
          metadata_json TEXT NOT NULL DEFAULT '{}', UNIQUE(exchange,symbol,timeframe)
        )""")
        db.execute("""INSERT INTO ohlc_uploads(id,exchange,symbol,timeframe,filename,sha256,size_bytes,row_count,first_timestamp,last_timestamp,uploaded_at,storage_path,status,metadata_json)
                     SELECT id,exchange,symbol,timeframe,filename,sha256,size_bytes,row_count,first_timestamp,last_timestamp,uploaded_at,storage_path,status,metadata_json FROM ohlc_uploads_legacy""")
        db.execute("DROP TABLE ohlc_uploads_legacy")
        db.execute("CREATE INDEX IF NOT EXISTS idx_ohlc_uploads_symbol ON ohlc_uploads(exchange,symbol,timeframe)")
        db.commit()


def init_db() -> None:
    schema = (ROOT / "database_schema.sql").read_text(encoding="utf-8")
    with db_session() as db:
        db.executescript(schema)
        db.execute("INSERT OR IGNORE INTO watchlists(name,created_at) VALUES(?,?)", ("Primary Watchlist", utcnow()))
    _ensure_ohlc_uploads_accept_15m()


# Idempotent chart-table guard for callers that import this module outside main().
with db_session() as _db:
    _db.execute("""CREATE TABLE IF NOT EXISTS chart_uploads (
      id INTEGER PRIMARY KEY AUTOINCREMENT, exchange TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
      filename TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL, uploaded_at TEXT NOT NULL,
      storage_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VALID', metadata_json TEXT NOT NULL DEFAULT '{}',
      UNIQUE(exchange,symbol,timeframe)
    )""")
    _db.execute("CREATE INDEX IF NOT EXISTS idx_chart_uploads_symbol ON chart_uploads(exchange,symbol,timeframe)")
    _db.commit()


def json_dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def canonical_hash(payload: dict) -> str:
    return hashlib.sha256(json_dumps(payload).encode("utf-8")).hexdigest()


def as_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        x = float(value)
        if x != x or x in (float("inf"), float("-inf")):
            return None
        return x
    except (TypeError, ValueError):
        return None


def clamp_score(value):
    x = as_number(value)
    if x is None:
        return None
    return max(0.0, min(100.0, x))


def first(*values):
    for v in values:
        if v not in (None, "", [], {}):
            return v
    return None


def deep_get(obj, path, default=None):
    cur = obj
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def normalize_symbol(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]", "", (s or "").upper())
    return s[:32]


def validate_payload(payload: dict) -> dict:
    errors, warnings = [], []
    if not isinstance(payload, dict):
        return {"status": "FAIL", "errors": ["Payload must be a JSON object."], "warnings": []}
    missing = [k for k in REQUIRED_V22 if k not in payload]
    if missing:
        errors.append("Missing required V2.2 fields: " + ", ".join(missing))
    if str(payload.get("schema_version")) != "2.2":
        errors.append("schema_version must be 2.2 for canonical production ingestion.")
    inst = payload.get("instrument") or {}
    for k in ("symbol", "company", "exchange", "currency"):
        if not inst.get(k): errors.append(f"instrument.{k} is required.")
    if not isinstance(payload.get("scenario_registry"), list) or not payload.get("scenario_registry"):
        errors.append("scenario_registry must contain at least one scenario.")
    if not isinstance(payload.get("rule_ledger"), list) or not payload.get("rule_ledger"):
        errors.append("rule_ledger must contain at least one rule result.")
    bars = payload.get("completed_bar_manifest") or []
    if not isinstance(bars, list) or not bars:
        errors.append("completed_bar_manifest must contain completed-bar records.")
    else:
        bad = [b.get("timeframe_id", "?") for b in bars if b.get("developing_bar_excluded") is not True]
        if bad: errors.append("Developing-bar exclusion failed for: " + ", ".join(map(str, bad)))
    part = payload.get("participation_evidence") or {}
    if part.get("structural_mutation_allowed") is not False:
        errors.append("participation_evidence.structural_mutation_allowed must be false.")
    if part.get("role") not in (None, "SUPPORTING_EVIDENCE_ONLY"):
        errors.append("Participation evidence must remain supporting evidence only.")
    lock = payload.get("lock") or {}
    for k in ("hash_algorithm","schema_hash","source_bundle_hash","rule_engine_hash","payload_hash","current_lock_id"):
        if not lock.get(k): errors.append(f"lock.{k} is required.")
    governed = payload.get("governed_structural") or {}
    governed_identity = payload.get("structural_identity") or governed.get("structural_identity") or {}
    governed_targets = payload.get("governed_targets") or governed.get("targets") or {}
    if governed_identity:
        ident = str(governed_identity.get("identity") or "").upper()
        if ident not in {"IMPULSE", "CORRECTION", "AMBIGUOUS"}:
            errors.append("structural_identity.identity must be IMPULSE, CORRECTION, or AMBIGUOUS.")
        cert = payload.get("certification") or governed_identity.get("certification") or governed.get("certification") or {}
        if str(cert.get("status") or "").upper() == "CERTIFIED" and not bool(cert.get("final_structural_lock_permitted")):
            errors.append("CERTIFIED structural identity requires final_structural_lock_permitted=true.")
        targets_list = governed_targets.get("targets", []) if isinstance(governed_targets, dict) else []
        for target in targets_list:
            if not isinstance(target, dict):
                errors.append("governed_targets.targets must contain objects.")
                continue
            state = str(target.get("target_state") or "").upper()
            allowed = {"TARGET_CALCULATED","TARGET_ACTIVE","TARGET_CONFIRMED","TARGET_INVALIDATED","TARGET_LOCKED","TARGET_UNTESTABLE","TARGET_NOT_APPLICABLE"}
            if state not in allowed:
                errors.append(f"Invalid target_state: {state or 'MISSING'}")
                continue
            if state in {"TARGET_CALCULATED","TARGET_ACTIVE","TARGET_CONFIRMED","TARGET_LOCKED"} and target.get("provenance_complete") is not True:
                errors.append(f"Governed target {target.get('target_id') or target.get('id') or 'UNIDENTIFIED'} requires provenance_complete=true before promotion/rendering.")
            if state == "TARGET_LOCKED" and not bool(cert.get("final_structural_lock_permitted")):
                errors.append(f"Governed target {target.get('target_id') or target.get('id') or 'UNIDENTIFIED'} cannot be TARGET_LOCKED while final_structural_lock_permitted is false.")
    else:
        warnings.append("Legacy lock has no V4.17 governed_structural payload; structural identity/target provenance cannot be fully exposed.")

    validation = payload.get("validation") or {}
    if validation.get("analysis_validation") in ("FAIL", False):
        errors.append("Upstream analysis_validation is FAIL.")
    if validation.get("decision_map_validation") in ("FAIL", False):
        errors.append("Upstream decision_map_validation is FAIL.")
    if validation.get("warnings"):
        warnings.extend([str(x) for x in validation.get("warnings") if x])

    # The historical V2.2 JSON schema contains a V10 const in data_acquisition while
    # the current master contract identifies V11.5.1. Treat this as a compatibility
    # warning rather than mutating/rejecting a valid current lock solely on that stale const.
    acq = payload.get("data_acquisition") or {}
    engine = str(acq.get("engine") or "")
    engver = str(acq.get("engine_version") or "")
    if engine and engine != "$NEOWAVE_AUTONOMOUS_INPUT_V10":
        warnings.append(f"Schema-compatibility note: data_acquisition.engine={engine}; master contract may supersede V2.2's historical V10 const.")
    lineage = str(acq.get("lineage") or "").upper()
    local_canonical = engine == "LOCAL_CANONICAL_DIR" or lineage == "USER_SUPPLIED_CANONICAL_OHLC"
    supported_lineage = ("11.5.1" in engver) or ("11.6.0" in engver) or ("11.6" in engver) or ("V11.5.1" in lineage) or ("V11.6" in lineage)
    if engver and not local_canonical and not supported_lineage:
        warnings.append(f"Data acquisition engine version is {engver}; supported terminal lineage is V11.5.1-compatible (including V11.6 cumulative fusion).")

    return {"status": "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS"), "errors": errors, "warnings": warnings}


def primary_scenario(payload: dict) -> dict:
    scenarios = payload.get("scenario_registry") or []
    if not scenarios: return {}
    def score(s):
        cls = str(s.get("classification", "")).upper()
        rank = s.get("rank")
        return (0 if cls == "PRIMARY" else 1, as_number(rank) if as_number(rank) is not None else 999)
    return sorted([s for s in scenarios if isinstance(s, dict)], key=score)[0] if scenarios else {}


def extract_levels(payload: dict) -> dict:
    lsm = payload.get("level_state_machine") or {}
    levels = lsm.get("levels") or {}
    if isinstance(levels, list):
        out = {}
        for item in levels:
            if not isinstance(item, dict): continue
            key = str(first(item.get("id"), item.get("name"), item.get("type"), "level")).lower()
            out[key] = first(item.get("price"), item.get("value"), item.get("level"))
        levels = out
    if not isinstance(levels, dict): levels = {}
    def pick(*keys):
        for k in keys:
            for actual, value in levels.items():
                if str(actual).lower() == k.lower(): return value
        return None
    return {
        "buy_low": first(pick("buy_zone_low","entry_low","preferred_entry_low"), deep_get(payload,"structural_state.finalized_structural_levels.buy_zone_low")),
        "buy_high": first(pick("buy_zone_high","entry_high","preferred_entry_high"), deep_get(payload,"structural_state.finalized_structural_levels.buy_zone_high")),
        "confirmation": first(pick("confirmation","activation_trigger","confirmation_level","breakout"), deep_get(payload,"structural_state.finalized_structural_levels.activation_trigger")),
        "invalidation": first(pick("invalidation","structural_invalidation","stop"), deep_get(payload,"structural_state.finalized_structural_levels.structural_invalidation")),
        "target_1": first(pick("target_1","t1","target1"), deep_get(payload,"structural_state.finalized_structural_levels.target_1")),
        "target_2": first(pick("target_2","t2","target2"), deep_get(payload,"structural_state.finalized_structural_levels.target_2")),
        "target_3": first(pick("target_3","t3","target3"), deep_get(payload,"structural_state.finalized_structural_levels.target_3")),
        "current_state": lsm.get("current_state"),
        "raw": levels,
    }


def extract_governed_structural(payload: dict) -> dict:
    governed = payload.get("governed_structural") or {}
    identity = payload.get("structural_identity") or governed.get("structural_identity") or {}
    targets = payload.get("governed_targets") or governed.get("targets") or {}
    certification = payload.get("certification") or governed.get("certification") or (identity.get("certification") if isinstance(identity,dict) else {}) or {}
    disclosure = payload.get("structural_disclosure") or governed.get("disclosure") or {}
    lineage = payload.get("structural_lineage_audit") or governed.get("lineage_audit") or {}
    forecast = payload.get("forecast_record") or governed.get("forecast") or {}
    return {"identity":identity if isinstance(identity,dict) else {},"targets":targets if isinstance(targets,dict) else {},"certification":certification if isinstance(certification,dict) else {},"disclosure":disclosure if isinstance(disclosure,dict) else {},"lineage_audit":lineage if isinstance(lineage,dict) else {},"forecast":forecast if isinstance(forecast,dict) else {},"level_lock_state":str(governed.get("level_lock_state") or ("LOCKED" if str((payload.get("level_state_machine") or {}).get("current_state") or "").upper() in {"FINALIZED","CERTIFIED","LOCK_READY","LOCKED"} else "BLOCKED"))}


def extract_summary(payload: dict) -> dict:
    inst = payload.get("instrument") or {}
    scen = primary_scenario(payload)
    cc = payload.get("confidence_card") or {}
    market = payload.get("market_snapshot") or {}
    canonical_daily = market.get("canonical_daily") or {}
    levels = extract_levels(payload)
    governed = extract_governed_structural(payload)
    ident = governed["identity"]
    # V4.17 governed records expose formation identity explicitly. Legacy scenario
    # labels/pattern families remain supporting metadata and are never promoted to
    # the user-visible governed formation identity.
    state = str(ident.get("identity") or "AMBIGUOUS").upper() if ident else "AMBIGUOUS"
    confidence = clamp_score(first(
        cc.get("structural_interpretation"), scen.get("confidence"), cc.get("forecast_confidence")
    ))
    evidence = clamp_score(first(cc.get("evidence_completeness"), deep_get(payload,"participation_evidence.participation_confirmation_score")))
    dataq = clamp_score(first(cc.get("data_confidence"), deep_get(payload,"validation.data_quality_score")))
    execution = clamp_score(first(deep_get(payload,"confidence_card.execution_confidence"), deep_get(payload,"execution.score")))
    mtf = clamp_score(first(deep_get(payload,"confidence_card.mtf_alignment"), deep_get(payload,"market_snapshot.mtf_alignment_score")))
    price = as_number(first(canonical_daily.get("close"), canonical_daily.get("Close"), market.get("close"), deep_get(payload,"market_snapshot.last_price")))
    pct = as_number(first(canonical_daily.get("change_pct"), canonical_daily.get("price_change_pct"), market.get("price_change_pct")))
    return {
        "exchange": normalize_symbol(str(inst.get("exchange") or "NSE")),
        "symbol": normalize_symbol(str(inst.get("symbol") or "")),
        "company": str(inst.get("company") or inst.get("symbol") or ""),
        "currency": str(inst.get("currency") or "INR"),
        "sector": str(inst.get("sector") or payload.get("sector") or ""),
        "isin": str(inst.get("isin") or ""),
        "cutoff": str(payload.get("analysis_cutoff") or utcnow()),
        "state": str(state),
        "scenario": str(first(scen.get("label"), scen.get("pattern_family"), "")),
        "legacy_structural_state": str(first(scen.get("label"), scen.get("pattern_family"), levels.get("current_state"), deep_get(payload,"structural_state.pattern"), "")),
        "confidence": confidence,
        "evidence_score": evidence,
        "data_quality_score": dataq,
        "execution_score": execution,
        "mtf_score": mtf,
        "price": price,
        "price_change_pct": pct,
        "levels": levels,
        "next_evidence": payload.get("next_evidence") or [],
        "engine_name": str(deep_get(payload,"engine.name", "NEOWAVE")),
        "engine_version": str(deep_get(payload,"engine.version", "")),
        "schema_version": str(payload.get("schema_version") or ""),
        "lock_id": str(deep_get(payload,"lock.current_lock_id", "")),
        "structural_identity": ident,
        "formation": ident.get("identity"),
        "formation_status": ident.get("status"),
        "formation_evidence_state": ident.get("evidence_state"),
        "current_wave": ident.get("wave"),
        "wave_state": ident.get("wave_state"),
        "wave_degree": ident.get("degree"),
        "certification": governed["certification"],
        "level_lock_state": governed["level_lock_state"],
        "governed_targets": governed["targets"],
        "forecast": governed["forecast"],
        "disclosure": governed["disclosure"],
        "audit_lineage": governed["lineage_audit"],
    }


def compute_delta(previous: sqlite3.Row | None, current: dict) -> dict:
    if previous is None:
        return {"status":"FIRST_LOCK","changes":[],"history_immutable":True}
    fields = ["structural_state","confidence","evidence_score","data_quality_score","execution_score","mtf_score","price"]
    mapping={"structural_state":current["state"],"confidence":current["confidence"],"evidence_score":current["evidence_score"],"data_quality_score":current["data_quality_score"],"execution_score":current["execution_score"],"mtf_score":current["mtf_score"],"price":current["price"]}
    changes=[]
    for f in fields:
        old=previous[f]; new=mapping[f]
        if old != new: changes.append({"field":f,"before":old,"after":new})
    try: old_levels=json.loads(previous["levels_json"] or "{}")
    except Exception: old_levels={}
    for k in ("buy_low","buy_high","confirmation","invalidation","target_1","target_2","target_3"):
        if old_levels.get(k)!=current["levels"].get(k):
            changes.append({"field":f"levels.{k}","before":old_levels.get(k),"after":current["levels"].get(k)})
    try: old_raw=json.loads(previous["raw_json"] or "{}")
    except Exception: old_raw={}
    old_g=extract_governed_structural(old_raw); new_g={
        "identity":current.get("structural_identity") or {},
        "targets":current.get("governed_targets") or {},
        "certification":current.get("certification") or {},
        "level_lock_state":current.get("level_lock_state"),
    }
    old_i=old_g.get("identity") or {}; new_i=new_g.get("identity") or {}
    tracked=[("formation",old_i.get("identity"),new_i.get("identity")),("formation_status",old_i.get("status"),new_i.get("status")),("evidence_state",old_i.get("evidence_state"),new_i.get("evidence_state")),("scenario_id",old_i.get("scenario_id"),new_i.get("scenario_id")),("current_wave",old_i.get("wave"),new_i.get("wave")),("wave_state",old_i.get("wave_state"),new_i.get("wave_state")),("degree",old_i.get("degree"),new_i.get("degree")),("certification",old_g.get("certification",{}).get("status"),new_g.get("certification",{}).get("status")),("level_lock_state",old_g.get("level_lock_state"),new_g.get("level_lock_state"))]
    for field,b,a in tracked:
        if b!=a: changes.append({"field":f"governed.{field}","before":b,"after":a})
    old_targets=old_g.get("targets",{}).get("targets",[]) if isinstance(old_g.get("targets"),dict) else []
    new_targets=new_g.get("targets",{}).get("targets",[]) if isinstance(new_g.get("targets"),dict) else []
    if old_targets!=new_targets:
        changes.append({"field":"governed.target_snapshot","before":old_targets,"after":new_targets})
    return {"status":"CHANGED" if changes else "UNCHANGED","changes":changes,"history_immutable":True}


def build_events(payload: dict, analysis_id: str) -> list[dict]:
    default_ts = str(payload.get("analysis_cutoff") or utcnow())
    events=[]
    def add(stage,status,detail="",event_ts=None):
        events.append({"analysis_id":analysis_id,"ordinal":len(events)+1,"ts":str(event_ts or default_ts),"stage":stage,"status":status,"detail":detail})
    add("DATA_ACQUISITION","PASS", str(deep_get(payload,"data_acquisition.engine_version", deep_get(payload,"data_acquisition.engine", ""))))
    for ev in deep_get(payload,"data_acquisition.source_events",[]) or []:
        if isinstance(ev,dict):
            add(str(ev.get("stage") or ev.get("event") or "SOURCE_EVENT"), str(ev.get("status") or "RECORDED"), str(ev.get("detail") or ev.get("source") or ""), first(ev.get("timestamp"),ev.get("ts"),ev.get("time")))
        else: add("SOURCE_EVENT","RECORDED",str(ev))
    badbars=[x for x in payload.get("completed_bar_manifest",[]) if x.get("developing_bar_excluded") is not True]
    add("COMPLETED_BAR_GATE", "PASS" if not badbars else "FAIL", f"{len(payload.get('completed_bar_manifest',[]))} timeframe manifests")
    governed = extract_governed_structural(payload)
    ident = governed["identity"]
    cert = governed["certification"]
    identity_supported = ident.get("identity") in {"IMPULSE","CORRECTION"}
    identity_evidence = str(ident.get("evidence_state") or "PENDING").upper()
    add("STRUCTURAL_IDENTITY", "SUPPORTED" if identity_supported else ("PENDING" if identity_evidence != "CONTRADICTED" else "FAILED"), f"{ident.get('identity','AMBIGUOUS')} · {ident.get('status','UNKNOWN')} · evidence={identity_evidence}")
    add("CANONICAL_STRUCTURE", "SUPPORTED" if identity_supported else ("PENDING" if identity_evidence != "CONTRADICTED" else "FAILED"), str(ident.get("canonical_source") or "Canonical structural identity recorded"))
    rules=payload.get("rule_ledger") or []
    failed=[r for r in rules if str(r.get("status","")).upper() in ("FAIL","FAILED") or r.get("result") is False]
    add("RULE_LEDGER", "PASS" if not failed else "WARNING", f"{len(rules)} rules; {len(failed)} failed/warning")
    add("SCENARIO_REGISTRY","PASS", f"{len(payload.get('scenario_registry') or [])} scenarios preserved")
    lstate = governed.get("level_lock_state")
    target_rows = governed["targets"].get("targets",[])
    target_states = {str(t.get("target_state") or "").upper() for t in target_rows}
    target_event_status = "PASS" if target_states & {"TARGET_CALCULATED","TARGET_ACTIVE","TARGET_CONFIRMED","TARGET_LOCKED"} else ("UNTESTABLE" if "TARGET_UNTESTABLE" in target_states else "NOT_APPLICABLE")
    add("DEVELOPMENTAL_TARGETS", target_event_status, f"{len(target_rows)} governed target records")
    add("CERTIFICATION", "PASS" if str(cert.get("status")).upper()=="CERTIFIED" else "BLOCKED", "; ".join(cert.get("reasons") or []) or str(cert.get("status")))
    add("FINALIZED_LEVELS", "PASS" if lstate=="LOCKED" else "BLOCKED", str((payload.get("level_state_machine") or {}).get("current_state") or "Finalized levels not locked"))
    add("EVIDENCE_RECONCILIATION","PASS", f"{len(payload.get('next_evidence') or [])} next-evidence conditions")
    for key in ("analysis_chronology","execution_chronology","run_chronology"):
        for ev in payload.get(key) or []:
            if isinstance(ev,dict): add(str(ev.get("stage") or ev.get("event") or key.upper()),str(ev.get("status") or "RECORDED"),str(ev.get("detail") or ev.get("message") or ""),first(ev.get("timestamp"),ev.get("ts"),ev.get("time")))
            else: add(key.upper(),"RECORDED",str(ev))
    v=payload.get("validation") or {}
    add("VALIDATION", "PASS" if v.get("analysis_validation") not in (False,"FAIL") else "FAIL", str(v.get("analysis_validation","recorded")))
    add("LOCK", "PASS" if lstate=="LOCKED" else "BLOCKED", str(deep_get(payload,"lock.current_lock_id", "not locked")))
    add("DISCLOSURE", "PASS", "Structural identity/evidence/certification limitations exposed separately")
    add("AUDIT_LINEAGE", "PASS" if governed.get("lineage_audit") else "PENDING", "Complete structural provenance record attached" if governed.get("lineage_audit") else "Lineage audit unavailable")
    return events


def strict_schema_check(payload: dict) -> dict:
    try:
        import jsonschema  # optional runtime dependency
        schema=json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        jsonschema.validate(payload, schema)
        return {"available":True,"status":"PASS","detail":"JSON Schema V2.2 validation passed."}
    except ModuleNotFoundError:
        return {"available":False,"status":"SKIPPED","detail":"python package jsonschema not installed; contract gate validation still executed."}
    except Exception as exc:
        # Do not blindly fail on the known data_acquisition const drift; surface it.
        msg=str(exc)
        if "data_acquisition" in msg and ("AUTONOMOUS_INPUT_V10" in msg or "const" in msg):
            return {"available":True,"status":"COMPATIBILITY_WARNING","detail":msg[:900]}
        return {"available":True,"status":"FAIL","detail":msg[:1800]}


def rebuild_security_lineage(db: sqlite3.Connection, security_id: int) -> None:
    """Rebuild chronological predecessor/delta/latest flags after any import.

    This makes backfilled imports safe: importing an older lock never displaces a
    newer lock as latest, and a newly inserted historical lock becomes the true
    predecessor for the next chronological record.
    """
    rows=db.execute("SELECT * FROM analyses WHERE security_id=? ORDER BY analysis_cutoff ASC, imported_at ASC, id ASC",(security_id,)).fetchall()
    prev=None
    for idx,row in enumerate(rows):
        try: payload=json.loads(row["raw_json"] or "{}")
        except Exception: payload={}
        current=extract_summary(payload)
        delta=compute_delta(prev,current)
        db.execute("UPDATE analyses SET prior_analysis_id=?,delta_json=?,is_latest=? WHERE id=?",
                   (prev["id"] if prev else None,json.dumps(delta,ensure_ascii=False),1 if idx==len(rows)-1 else 0,row["id"]))
        prev=row


def import_analysis(payload: dict, actor="operator") -> dict:
    validation=validate_payload(payload)
    strict=strict_schema_check(payload)
    if strict["status"]=="FAIL":
        validation["errors"].append("Strict JSON Schema validation failed: "+strict["detail"])
        validation["status"]="FAIL"
    elif strict["status"]=="COMPATIBILITY_WARNING":
        validation["warnings"].append("Strict schema compatibility warning recorded; master-contract compatibility gate applied.")
        if validation["status"]=="PASS": validation["status"]="PASS_WITH_WARNINGS"
    validation["strict_schema"] = strict
    if validation["errors"]:
        raise ValueError(json.dumps(validation, ensure_ascii=False))

    summary=extract_summary(payload)
    if not summary["symbol"]: raise ValueError("Instrument symbol is empty after normalization.")
    src_hash=canonical_hash(payload)
    imported=utcnow()
    with db_session() as db:
        duplicate=db.execute("SELECT * FROM analyses WHERE source_hash=?",(src_hash,)).fetchone()
        if duplicate:
            try: existing_delta=json.loads(duplicate["delta_json"] or "{}")
            except Exception: existing_delta={}
            return {"analysis_id":duplicate["id"],"duplicate":True,"validation":validation,"summary":summary,"delta":existing_delta}
        sec=db.execute("SELECT * FROM securities WHERE exchange=? AND symbol=?",(summary["exchange"],summary["symbol"])).fetchone()
        if sec is None:
            cur=db.execute("INSERT INTO securities(exchange,symbol,company,currency,sector,isin,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                           (summary["exchange"],summary["symbol"],summary["company"],summary["currency"],summary["sector"],summary["isin"],imported,imported))
            security_id=cur.lastrowid
        else:
            security_id=sec["id"]
            db.execute("UPDATE securities SET company=?,currency=?,sector=?,isin=?,updated_at=? WHERE id=?",
                       (summary["company"],summary["currency"],summary["sector"],summary["isin"],imported,security_id))
        prev=db.execute("SELECT * FROM analyses WHERE security_id=? AND analysis_cutoff<? ORDER BY analysis_cutoff DESC, imported_at DESC LIMIT 1",(security_id,summary["cutoff"])).fetchone()
        analysis_id = summary["lock_id"] or f"NW-{summary['exchange']}-{summary['symbol']}-{re.sub(r'[^0-9]','',summary['cutoff'])[:14]}-{src_hash[:8]}"
        analysis_id = re.sub(r"[^A-Za-z0-9._:-]","-",analysis_id)[:160]
        if db.execute("SELECT 1 FROM analyses WHERE id=?",(analysis_id,)).fetchone(): analysis_id += "-"+src_hash[:8]
        delta=compute_delta(prev, summary)
        db.execute("""INSERT INTO analyses(id,security_id,lock_id,analysis_cutoff,imported_at,engine_name,engine_version,schema_version,structural_state,primary_scenario,confidence,evidence_score,data_quality_score,execution_score,mtf_score,price,price_change_pct,levels_json,next_evidence_json,delta_json,source_hash,raw_json,validation_status,validation_json,prior_analysis_id,is_latest)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                   (analysis_id,security_id,summary["lock_id"],summary["cutoff"],imported,summary["engine_name"],summary["engine_version"],summary["schema_version"],summary["state"],summary["scenario"],summary["confidence"],summary["evidence_score"],summary["data_quality_score"],summary["execution_score"],summary["mtf_score"],summary["price"],summary["price_change_pct"],json.dumps(summary["levels"],ensure_ascii=False),json.dumps(summary["next_evidence"],ensure_ascii=False),json.dumps(delta,ensure_ascii=False),src_hash,json.dumps(payload,ensure_ascii=False),validation["status"],json.dumps(validation,ensure_ascii=False),prev["id"] if prev else None))
        for e in build_events(payload, analysis_id):
            db.execute("INSERT INTO analysis_events(analysis_id,ordinal,ts,stage,status,detail) VALUES(?,?,?,?,?,?)",(e["analysis_id"],e["ordinal"],e["ts"],e["stage"],e["status"],e["detail"]))
        fr=payload.get("forecast_record") or {}
        db.execute("INSERT OR IGNORE INTO forecast_outcomes(analysis_id,forecast_id,status,outcome_json) VALUES(?,?,?,?)",(analysis_id,str(fr.get("forecast_id") or ""),str(fr.get("outcome_status") or "OPEN"),json.dumps(fr,ensure_ascii=False)))
        lockfile=LOCKS_DIR/f"{analysis_id}.json"
        tmp=lockfile.with_suffix(".json.tmp"); tmp.write_text(json.dumps(payload,indent=2,ensure_ascii=False),encoding="utf-8"); os.replace(tmp,lockfile)
        rebuild_security_lineage(db,security_id)
        db.execute("INSERT INTO audit_log(ts,request_id,actor,action,object_type,object_id,result,detail) VALUES(?,?,?,?,?,?,?,?)",(imported,"internal",actor,"IMPORT_LOCK","analysis",analysis_id,"PASS",validation["status"]))
        db.commit()
    return {"analysis_id":analysis_id,"duplicate":False,"validation":validation,"summary":summary,"delta":delta}



def _json_or_default(text, default):
    try: return json.loads(text or "")
    except Exception: return default


def _artifact_storage_name_from_fields(filename: str, sha256: str) -> str:
    base=re.sub(r"[^A-Za-z0-9._-]","_",Path(str(filename or "artifact")).name)[:120] or "artifact"
    return f"{str(sha256 or '')[:12]}_{base}"


def resolve_artifact_path(analysis_id: str, artifact: dict | sqlite3.Row) -> Path | None:
    """Resolve an artifact after a local package has been moved to a new folder.

    Older releases stored absolute paths in SQLite. The SHA-derived fallback makes the
    archive relocatable and also repairs downloads/chart reads after extraction elsewhere.
    """
    try:
        stored=Path(str(artifact["storage_path"] or "")).resolve()
        stored.relative_to(ARTIFACTS_DIR.resolve())
        if stored.exists() and stored.is_file(): return stored
    except Exception:
        pass
    filename=str(artifact["filename"] or "")
    sha=str(artifact["sha256"] or "")
    candidate=ARTIFACTS_DIR/analysis_id/_artifact_storage_name_from_fields(filename,sha)
    if candidate.exists() and candidate.is_file(): return candidate
    folder=ARTIFACTS_DIR/analysis_id
    if folder.exists():
        matches=list(folder.glob(f"{sha[:12]}_*")) if sha else []
        if len(matches)==1 and matches[0].is_file(): return matches[0]
    return None


def _canonical_source_map(raw: dict) -> dict:
    manifest=(raw or {}).get("source_manifest") or {}
    out={}
    for src in manifest.get("canonical_sources") or []:
        if isinstance(src,dict) and src.get("source_name"):
            out[Path(str(src["source_name"])).name] = src
    return out


def _price_series_from_artifacts(analysis_id: str, arts: list, raw: dict) -> tuple[dict, list[dict]]:
    declared=_canonical_source_map(raw)
    priority={"1D":0,"3H":1,"1H":2,"1W":3,"1M":4,"UNKNOWN":9}
    candidates=[]
    for row in arts:
        a=row_to_dict(row) if not isinstance(row,dict) else dict(row)
        if a.get("artifact_type")!="CANONICAL_OHLC": continue
        path=resolve_artifact_path(analysis_id,a)
        summary={"filename":a.get("filename"),"sha256":a.get("sha256"),"status":"FILE_MISSING","timeframe":"UNKNOWN","row_count":0,"hash_verified":False}
        if not path:
            candidates.append(summary); continue
        try:
            parsed=parse_ohlc_csv(path.read_bytes(),str(a.get("filename") or path.name))
        except Exception as exc:
            summary.update({"status":"PARSE_FAILED","reason":str(exc)[:300]}); candidates.append(summary); continue
        declaration=declared.get(Path(str(a.get("filename") or "")).name)
        expected=str((declaration or {}).get("sha256") or "").lower()
        verified=bool(expected and expected==str(a.get("sha256") or "").lower())
        declared_ok=bool(declaration)
        summary.update({k:parsed.get(k) for k in ("status","timeframe","row_count","first_timestamp","last_timestamp","skipped_rows","reason") if parsed.get(k) is not None})
        summary["hash_verified"]=verified
        summary["declared_in_lock"]=declared_ok
        # If the lock declares this source, hash mismatch is fatal for rendering. If no
        # canonical declaration exists, retain the candidate for diagnostics but do not
        # silently elevate it above a verified source.
        summary["render_eligible"]=parsed.get("status")=="PARSED_VALID" and (verified or not declared)
        summary["_bars"]=parsed.get("bars") or []
        candidates.append(summary)
    candidates.sort(key=lambda x:(0 if x.get("hash_verified") else 1,priority.get(x.get("timeframe"),9),-int(x.get("row_count") or 0)))
    chosen=next((x for x in candidates if x.get("render_eligible")),None)
    clean_candidates=[{k:v for k,v in x.items() if k!="_bars"} for x in candidates]
    if not chosen:
        return ({"status":"MISSING_CANONICAL_OHLC","bars":[],"row_count":0,"reason":"No verified canonical OHLC CSV is attached to this analysis. Re-import the FULLSTACK bundle with its canonical CSV files, or attach a declared canonical OHLC CSV from Overview."},clean_candidates)
    bars=chosen.get("_bars") or []
    return ({
        "status":"AVAILABLE",
        "source":"CANONICAL_OHLC",
        "filename":chosen.get("filename"),
        "timeframe":chosen.get("timeframe"),
        "sha256":chosen.get("sha256"),
        "hash_verified":bool(chosen.get("hash_verified")),
        "row_count":len(bars),
        "first_timestamp":chosen.get("first_timestamp"),
        "last_timestamp":chosen.get("last_timestamp"),
        "bars":bars,
    },clean_candidates)


def get_fullstack_record(analysis_id: str) -> dict:
    with db_session() as db:
        row=db.execute("SELECT * FROM analysis_fullstack WHERE analysis_id=?",(analysis_id,)).fetchone()
        arts=db.execute("SELECT id,filename,artifact_type,sha256,size_bytes,mime_type,storage_path,parsed_status,metadata_json,imported_at FROM analysis_artifacts WHERE analysis_id=? ORDER BY artifact_type,filename",(analysis_id,)).fetchall()
        ar=db.execute("SELECT raw_json FROM analyses WHERE id=?",(analysis_id,)).fetchone()
    raw=_json_or_default(ar["raw_json"],{}) if ar else {}
    out={"available":bool(row),"analysis_id":analysis_id,"runtime":{},"metric_states":{},"render_payload":{},"page_plan":{},"dcf":{"status":"NOT_SUPPLIED","sheets":[],"key_outputs":{}},"coverage":{},"limitations":{},"bundle_validation":{},"bundle_manifest":{},"artifacts":[]}
    if row:
        d=row_to_dict(row); out["imported_at"]=d.get("imported_at")
        for col,key,default in [
            ("runtime_json","runtime",{}),("metric_states_json","metric_states",{}),("render_payload_json","render_payload",{}),
            ("page_plan_json","page_plan",{}),("dcf_json","dcf",{}),("coverage_json","coverage",{}),
            ("limitations_json","limitations",{}),("bundle_manifest_json","bundle_manifest",{}),("bundle_validation_json","bundle_validation",{}),
        ]: out[key]=_json_or_default(d.get(col),default)
    for a in arts:
        x=row_to_dict(a); x["metadata"]=_json_or_default(x.pop("metadata_json", "{}"),{}); x["download_url"]=f"/api/artifacts/{x['id']}/download"; x.pop("storage_path",None); out["artifacts"].append(x)
    price,candidates=_price_series_from_artifacts(analysis_id,list(arts),raw)
    out["price_series"]=price
    out["price_series_candidates"]=candidates
    return out


def _artifact_storage_name(member: dict) -> str:
    return _artifact_storage_name_from_fields(str(member.get("basename") or "artifact"),str(member.get("sha256") or ""))


def store_fullstack_artifacts(analysis_id: str, authority_lock: dict, inspected: dict, validation: dict, actor="operator") -> dict:
    record=assemble_fullstack_record(authority_lock,inspected["members"],validation)
    imported=utcnow(); target_dir=ARTIFACTS_DIR/analysis_id; target_dir.mkdir(parents=True,exist_ok=True)
    manifest={"bundle_filename":inspected.get("filename"),"is_zip":bool(inspected.get("is_zip")),"artifact_count":len(inspected["members"]),"artifacts":[]}
    for m in inspected["members"]:
        manifest["artifacts"].append({k:m.get(k) for k in ("name","basename","artifact_type","sha256","size_bytes","mime_type","parse_error")})
    with db_session() as db:
        db.execute("""INSERT INTO analysis_fullstack(analysis_id,runtime_json,metric_states_json,render_payload_json,page_plan_json,dcf_json,coverage_json,limitations_json,bundle_manifest_json,bundle_validation_json,imported_at)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)
                      ON CONFLICT(analysis_id) DO UPDATE SET runtime_json=excluded.runtime_json,metric_states_json=excluded.metric_states_json,render_payload_json=excluded.render_payload_json,page_plan_json=excluded.page_plan_json,dcf_json=excluded.dcf_json,coverage_json=excluded.coverage_json,limitations_json=excluded.limitations_json,bundle_manifest_json=excluded.bundle_manifest_json,bundle_validation_json=excluded.bundle_validation_json,imported_at=excluded.imported_at""",
                   (analysis_id,json.dumps(record["runtime"],ensure_ascii=False),json.dumps(record["metric_states"],ensure_ascii=False),json.dumps(record["render_payload"],ensure_ascii=False),json.dumps(record["page_plan"],ensure_ascii=False),json.dumps(record["dcf"],ensure_ascii=False),json.dumps(record["coverage"],ensure_ascii=False),json.dumps(record["limitations"],ensure_ascii=False),json.dumps(manifest,ensure_ascii=False),json.dumps(validation,ensure_ascii=False),imported))
        for m in inspected["members"]:
            path=target_dir/_artifact_storage_name(m)
            if not path.exists() or sha256_bytes(path.read_bytes())!=m["sha256"]:
                tmp=path.with_suffix(path.suffix+".tmp"); tmp.write_bytes(m["data"]); os.replace(tmp,path)
            metadata={"original_path":m["name"],"structural_authority":m["artifact_type"]=="LOCKED_ANALYSIS_V2_2","parse_error":m.get("parse_error")}
            parsed_status="PARSED" if m.get("parsed") is not None or m["artifact_type"]=="DCF_WORKBOOK" else "STORED"
            if m["artifact_type"]=="CANONICAL_OHLC":
                ohlc=parse_ohlc_csv(m["data"],m["name"]); metadata["ohlc"]={k:ohlc.get(k) for k in ("status","timeframe","row_count","first_timestamp","last_timestamp","skipped_rows","reason") if ohlc.get(k) is not None}; parsed_status="PARSED" if ohlc.get("status")=="PARSED_VALID" else "INVALID"
            db.execute("""INSERT OR IGNORE INTO analysis_artifacts(analysis_id,filename,artifact_type,sha256,size_bytes,mime_type,storage_path,parsed_status,metadata_json,imported_at)
                          VALUES(?,?,?,?,?,?,?,?,?,?)""",
                       (analysis_id,m["name"],m["artifact_type"],m["sha256"],m["size_bytes"],m["mime_type"],str(path),parsed_status,json.dumps(metadata,ensure_ascii=False),imported))
        db.execute("INSERT INTO audit_log(ts,request_id,actor,action,object_type,object_id,result,detail) VALUES(?,?,?,?,?,?,?,?)",
                   (imported,"internal",actor,"IMPORT_FULLSTACK_BUNDLE","analysis",analysis_id,"PASS",f"{len(inspected['members'])} artifacts; {validation['status']}"))
        db.commit()
    return get_fullstack_record(analysis_id)


def attach_canonical_ohlc_bytes(analysis_id: str, blob: bytes, filename: str, actor="operator") -> dict:
    """Attach a missing canonical OHLC CSV to an existing locked analysis.

    The file must be explicitly declared by name in source_manifest.canonical_sources and,
    when the lock carries a SHA-256, must match it exactly. This prevents an arbitrary chart
    upload from changing the visual evidence associated with a canonical lock.
    """
    filename=Path(filename or "CANONICAL_OHLC.csv").name
    if not blob or len(blob)>MAX_BUNDLE_BYTES:
        raise ValueError("OHLC CSV is empty or exceeds the upload limit.")
    with db_session() as db:
        row=db.execute("SELECT raw_json FROM analyses WHERE id=?",(analysis_id,)).fetchone()
    if not row: raise ValueError("Analysis not found.")
    raw=_json_or_default(row["raw_json"],{})
    declaration=_canonical_source_map(raw).get(filename)
    if not declaration:
        raise ValueError(f"{filename} is not declared in this lock's canonical source manifest.")
    sha=sha256_bytes(blob); expected=str(declaration.get("sha256") or "").lower()
    if expected and sha.lower()!=expected:
        raise ValueError("OHLC CSV SHA-256 does not match the canonical lock declaration.")
    parsed=parse_ohlc_csv(blob,filename)
    if parsed.get("status")!="PARSED_VALID":
        raise ValueError(parsed.get("reason") or "OHLC CSV is not chart-renderable.")
    member={"basename":filename,"sha256":sha}
    target_dir=ARTIFACTS_DIR/analysis_id; target_dir.mkdir(parents=True,exist_ok=True)
    path=target_dir/_artifact_storage_name(member)
    if not path.exists() or sha256_bytes(path.read_bytes())!=sha:
        tmp=path.with_suffix(path.suffix+".tmp"); tmp.write_bytes(blob); os.replace(tmp,path)
    imported=utcnow(); metadata={"original_path":filename,"structural_authority":False,"canonical_manifest_verified":True,"ohlc":{k:parsed.get(k) for k in ("status","timeframe","row_count","first_timestamp","last_timestamp","skipped_rows")}}
    with db_session() as db:
        db.execute("""INSERT OR IGNORE INTO analysis_artifacts(analysis_id,filename,artifact_type,sha256,size_bytes,mime_type,storage_path,parsed_status,metadata_json,imported_at)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",(analysis_id,filename,"CANONICAL_OHLC",sha,len(blob),"text/csv",str(path),"PARSED",json.dumps(metadata,ensure_ascii=False),imported))
        db.execute("INSERT INTO audit_log(ts,request_id,actor,action,object_type,object_id,result,detail) VALUES(?,?,?,?,?,?,?,?)",(imported,"internal",actor,"ATTACH_CANONICAL_OHLC","analysis",analysis_id,"PASS",f"{filename}; {parsed['row_count']} rows; SHA-256 verified")); db.commit()
    fs=get_fullstack_record(analysis_id)
    return {"analysis_id":analysis_id,"price_series":fs.get("price_series",{}),"price_series_candidates":fs.get("price_series_candidates",[])}


def import_fullstack_bundle_bytes(blob: bytes, filename: str, actor="operator") -> dict:
    if not blob or len(blob)>MAX_BUNDLE_BYTES:
        raise ValueError(json.dumps({"status":"FAIL","errors":[f"Bundle must be 1..{MAX_BUNDLE_BYTES} bytes."],"warnings":[]},ensure_ascii=False))
    inspected=inspect_bundle(blob,filename,REQUIRED_V22,max_files=MAX_BUNDLE_FILES,max_uncompressed_bytes=MAX_BUNDLE_UNCOMPRESSED_BYTES)
    if not inspected["locks"]:
        raise ValueError(json.dumps({"status":"FAIL","errors":["No canonical LOCKED_ANALYSIS V2.2 was found. A FULLSTACK bundle must contain at least one canonical lock."],"warnings":[]},ensure_ascii=False))
    instruments=set()
    preflight=[]
    for lm in inspected["locks"]:
        payload=lm["parsed"]; inst=payload.get("instrument") or {}
        instruments.add((normalize_symbol(str(inst.get("exchange") or "NSE")),normalize_symbol(str(inst.get("symbol") or ""))))
        v=validate_payload(payload); strict=strict_schema_check(payload); v["strict_schema"]=strict
        if strict["status"]=="FAIL": v["errors"].append("Strict JSON Schema validation failed: "+strict["detail"]); v["status"]="FAIL"
        preflight.append({"file":lm["name"],"validation":v})
    if len(instruments)!=1:
        raise ValueError(json.dumps({"status":"FAIL","errors":["A single FULLSTACK bundle may contain locks for only one exchange/symbol."],"instruments":sorted([list(x) for x in instruments])},ensure_ascii=False))
    failed=[x for x in preflight if x["validation"].get("errors")]
    if failed:
        raise ValueError(json.dumps({"status":"FAIL","errors":["One or more canonical locks failed preflight."],"lock_preflight":preflight},ensure_ascii=False))
    authority=inspected["locks"][-1]["parsed"]
    supporting_validation=validate_supporting_artifacts(authority,inspected["members"])
    inspected_warnings=list(inspected.get("warnings") or [])
    if inspected_warnings:
        supporting_validation.setdefault("warnings", []).extend(inspected_warnings)
    if supporting_validation["errors"]:
        raise ValueError(json.dumps(supporting_validation,ensure_ascii=False))
    imports=[]
    for lm in inspected["locks"]:
        imports.append({"file":lm["name"],**import_analysis(lm["parsed"],actor=actor)})
    authority_lock_id=str(deep_get(authority,"lock.current_lock_id","") or "")
    authority_result=next((r for r in imports if str(r.get("analysis_id"))==authority_lock_id),imports[-1])
    analysis_id=authority_result["analysis_id"]
    fullstack=store_fullstack_artifacts(analysis_id,authority,inspected,supporting_validation,actor=actor)
    summary=extract_summary(authority)
    return {"analysis_id":analysis_id,"summary":summary,"locks_imported":imports,"bundle_validation":supporting_validation,"coverage":fullstack.get("coverage",{}),"dcf_status":fullstack.get("dcf",{}).get("status"),"artifact_count":len(fullstack.get("artifacts",[])),"fullstack_available":True}


def row_to_dict(row): return {k: row[k] for k in row.keys()}


def list_stocks(q="", state="", sort="recent", limit=200):
    where=["a.is_latest=1"] ; args=[]
    if q:
        where.append("(s.symbol LIKE ? OR s.company LIKE ? OR s.isin LIKE ? OR a.structural_state LIKE ?)")
        like=f"%{q}%"; args += [like,like,like,like]
    if state:
        where.append("a.structural_state LIKE ?"); args.append(f"%{state}%")
    order={"confidence":"COALESCE(a.confidence,-1) DESC","symbol":"s.symbol ASC","recent":"a.analysis_cutoff DESC"}.get(sort,"a.analysis_cutoff DESC")
    sql=f"""SELECT s.*,a.id AS analysis_id,a.analysis_cutoff,a.structural_state,a.primary_scenario,a.confidence,a.evidence_score,a.data_quality_score,a.execution_score,a.mtf_score,a.price,a.price_change_pct,a.validation_status,a.levels_json,a.delta_json
             FROM securities s JOIN analyses a ON a.security_id=s.id WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?"""
    args.append(min(max(int(limit),1),500))
    with db_session() as db:
        rows=db.execute(sql,args).fetchall()
    out=[]
    for r in rows:
        d=row_to_dict(r); d["levels"]=json.loads(d.pop("levels_json") or "{}"); d["delta"]=json.loads(d.pop("delta_json") or "{}"); out.append(d)
    return out



def _cache_get(key):
    item=MARKET_CACHE.get(key)
    if item and time.time()-item[0] < MARKET_CACHE_TTL:
        return item[1]
    return None

def _cache_put(key,value):
    MARKET_CACHE[key]=(time.time(),value)
    return value

def _yahoo_chart(symbol, range_="1d", interval="5m"):
    key=f"yf:{symbol}:{range_}:{interval}"
    cached=_cache_get(key)
    if cached is not None: return cached
    url=f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol,safe='')}"
    try:
        r=requests.get(url,params={"range":range_,"interval":interval,"includePrePost":"false","events":"div,splits"},headers={"User-Agent":"Mozilla/5.0"},timeout=3)
        r.raise_for_status(); j=r.json(); res=(j.get("chart") or {}).get("result") or []
        if not res: raise RuntimeError("empty yahoo result")
        out=res[0]; q=(out.get("indicators") or {}).get("quote") or [{}]
        quote0=q[0] if q else {}; meta=out.get("meta") or {}
        ts=out.get("timestamp") or []; closes=quote0.get("close") or []; vols=quote0.get("volume") or []
        points=[{"ts":ts[i] if i<len(ts) else None,"close":closes[i] if i<len(closes) else None,"volume":vols[i] if i<len(vols) else None} for i in range(max(len(ts),len(closes),len(vols))) if i < len(ts) and closes[i] is not None]
        return _cache_put(key,{"symbol":symbol,"meta":meta,"points":points})
    except Exception as e:
        return {"symbol":symbol,"meta":{},"points":[],"error":str(e)}

def _yahoo_quote(symbol):
    d=_yahoo_chart(symbol,"1d","5m")
    meta=d.get("meta") or {}; pts=d.get("points") or []
    price=meta.get("regularMarketPrice")
    prev=meta.get("previousClose")
    if price is None and pts: price=pts[-1].get("close")
    if prev is None and price is not None and len(pts)>1: prev=pts[-2].get("close")
    chg=(price-prev) if price is not None and prev is not None else None
    pct=(chg/prev*100) if chg is not None and prev else None
    return {"symbol":symbol,"price":price,"previousClose":prev,"change":chg,"changePct":pct,"points":pts,"meta":meta,"error":d.get("error")}

def _nse_index(index_name):
    key=f"nse:{index_name}"
    cached=_cache_get(key)
    if cached is not None: return cached
    url="https://www.nseindia.com/api/equity-stockIndices"
    try:
        r=MARKET_SESSION.get(url,params={"index":index_name},timeout=3)
        r.raise_for_status(); j=r.json(); data=j.get("data") or []
        rows=[]
        for x in data:
            rows.append({"symbol":x.get("symbol"),"lastPrice":x.get("lastPrice"),"pChange":x.get("pChange"),"change":x.get("change"),"previousClose":x.get("previousClose"),"totalTradedVolume":x.get("totalTradedVolume"),"yearHigh":x.get("yearHigh"),"yearLow":x.get("yearLow")})
        return _cache_put(key,{"index":index_name,"data":rows,"advance":j.get("advance"),"timestamp":j.get("timestamp")})
    except Exception as e:
        return {"index":index_name,"data":[],"advance":None,"error":str(e)}

def _fmt_time(ts):
    if not ts: return "—"
    try:
        if isinstance(ts,(int,float)):
            return dt.datetime.fromtimestamp(ts,dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=5,minutes=30))).strftime("%H:%M")
        return str(ts)[11:16] or str(ts)
    except Exception: return str(ts)

def market_snapshot():
    key="snapshot"
    cached=_cache_get(key)
    if cached is not None: return cached
    indices=[("NIFTY 50","^NSEI"),("SENSEX","^BSESN"),("BANKNIFTY","^NSEBANK")]
    sector_specs=[("IT","^CNXIT"),("BANKING","^NSEBANK"),("PHARMA","^CNXPHARMA"),("AUTO","^CNXAUTO"),("ENERGY","^CNXENERGY")]
    global_specs=[("S&P 500","^GSPC"),("NASDAQ","^IXIC"),("FTSE 100","^FTSE"),("DAX","^GDAXI"),("NIKKEI 225","^N225")]
    def quote_task(item):
        name,sym=item; return name,_yahoo_quote(sym)
    idx_q={}; sec_q={}; glob_q={}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures=[ex.submit(quote_task,x) for x in indices+sector_specs+global_specs]
        for fut in as_completed(futures):
            try:
                name,q=fut.result()
            except Exception:
                continue
            if name in dict(indices): idx_q[name]=q
            elif name in dict(sector_specs): sec_q[name]=q
            else: glob_q[name]=q
        nse_future=ex.submit(_nse_index,"NIFTY 50")
        try: nse50=nse_future.result(timeout=12)
        except Exception: nse50={"data":[]}
    idx=[{"name":name,"symbol":sym,"price":idx_q.get(name,{}).get("price"),"change":idx_q.get(name,{}).get("change"),"changePct":idx_q.get(name,{}).get("changePct")} for name,sym in indices]
    sectors=[{"name":name,"symbol":sym,"changePct":sec_q.get(name,{}).get("changePct"),"price":sec_q.get(name,{}).get("price")} for name,sym in sector_specs]
    movers=[]
    if nse50.get("data"):
        items=[x for x in nse50["data"] if x.get("symbol") and x.get("lastPrice") is not None and x.get("pChange") is not None]
        items=sorted(items,key=lambda x:abs(float(x.get("pChange") or 0)),reverse=True)[:5]
        movers=[{"symbol":x["symbol"],"price":x["lastPrice"],"changePct":x["pChange"]} for x in items]
    if not movers:
        fb=[("RELIANCE","RELIANCE.NS"),("TCS","TCS.NS"),("HDFCBANK","HDFCBANK.NS"),("INFY","INFY.NS"),("ICICIBANK","ICICIBANK.NS")]
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs={ex.submit(_yahoo_quote,sym):name for name,sym in fb}
            for fut in as_completed(futs):
                name=futs[fut]
                try:q=fut.result(timeout=4)
                except Exception:q={}
                movers.append({"symbol":name,"price":q.get("price"),"changePct":q.get("changePct")})
        movers.sort(key=lambda x: abs(float(x.get("changePct") or 0)), reverse=True)
    global_rows=[{"name":name,"symbol":sym,"price":glob_q.get(name,{}).get("price"),"changePct":glob_q.get(name,{}).get("changePct")} for name,sym in global_specs]
    trends=[]
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs={ex.submit(_yahoo_chart,sym,"1mo","1d"):name for name,sym in sector_specs}
        for fut in as_completed(futs):
            name=futs[fut]
            try:
                h=fut.result()
                vals=[float(p["close"]) for p in h.get("points",[]) if p.get("close") is not None]
            except Exception:
                vals=[]
            trends.append({"name":name,"symbol":dict(sector_specs)[name],"values":vals[-24:]})
    trends.sort(key=lambda x:[z[0] for z in sector_specs].index(x["name"]))
    with ThreadPoolExecutor(max_workers=2) as ex:
        fv=ex.submit(_yahoo_chart,"NIFTYBEES.NS","1mo","1d"); fx=ex.submit(_yahoo_quote,"^INDIAVIX")
        try: volh=fv.result(timeout=4)
        except Exception: volh={"points":[]}
        try: vixq=fx.result(timeout=4)
        except Exception: vixq={}
    vols=[float(p.get("volume")) for p in volh.get("points",[]) if p.get("volume") is not None]
    latest_vol=vols[-1] if vols else None; avg_vol=sum(vols[-20:])/len(vols[-20:]) if vols else None
    adv=dec=unc=0
    for x in nse50.get("data") or []:
        pc=x.get("pChange")
        if pc is None: continue
        if float(pc)>0.0001: adv+=1
        elif float(pc)<-0.0001: dec+=1
        else: unc+=1
    breadth_pct=(adv/(adv+dec)*100) if adv+dec else None
    news=[]
    try:
        nr=requests.get("https://news.google.com/rss/search",params={"q":"NSE India stocks market","hl":"en-IN","gl":"IN","ceid":"IN:en"},headers={"User-Agent":"Mozilla/5.0"},timeout=5)
        rootxml=ET.fromstring(nr.content)
        for item in rootxml.findall(".//item")[:6]: news.append({"title":(item.findtext("title") or "").strip(),"link":(item.findtext("link") or "").strip(),"pubDate":(item.findtext("pubDate") or "").strip()})
    except Exception: news=[]
    out={"updatedAt":utcnow(),"indices":idx,"sectors":sectors,"movers":movers,"global":global_rows,"trends":trends,"volume":{"latest":latest_vol,"avg20":avg_vol,"ratio":(latest_vol/avg_vol if latest_vol and avg_vol else None)},"vix":{"price":vixq.get("price"),"changePct":vixq.get("changePct")},"sentiment":{"adv":adv,"dec":dec,"unchanged":unc,"bullPct":breadth_pct,"label":"BULLISH" if breadth_pct is not None and breadth_pct>=55 else ("BEARISH" if breadth_pct is not None and breadth_pct<=45 else "NEUTRAL"),"fii":None,"dii":None},"news":news,"sources":{"nse":"NSE equity-stockIndices endpoint with 20s cache","quotes":"Yahoo Finance chart endpoint with 20s cache","news":"Google News RSS"}}
    return _cache_put(key,out)

def list_uploaded_charts(exchange: str, symbol: str):
    ex,sym=normalize_symbol(exchange),normalize_symbol(symbol)
    with db_session() as db:
        rows=db.execute("SELECT timeframe,filename,sha256,size_bytes,uploaded_at,status,metadata_json FROM chart_uploads WHERE exchange=? AND symbol=? ORDER BY timeframe",(ex,sym)).fetchall()
    out=[]
    for r in rows:
        d=row_to_dict(r)
        try:d["metadata"]=json.loads(d.pop("metadata_json") or "{}")
        except Exception:d["metadata"]={}
        out.append(d)
    return out

def store_uploaded_chart(exchange,symbol,timeframe,blob,filename,actor="operator"):
    ex,sym=normalize_symbol(exchange),normalize_symbol(symbol); tf=str(timeframe).upper()
    if tf not in ALLOWED_CHART_TIMEFRAMES: raise ValueError(f"Unsupported chart timeframe {tf}; expected {', '.join(ALLOWED_CHART_TIMEFRAMES)}")
    if not blob or len(blob)>MAX_BUNDLE_BYTES: raise ValueError("Chart file is empty or exceeds the upload limit.")
    if not (filename.lower().endswith((".png",".jpg",".jpeg",".webp"))): raise ValueError("Chart upload must be PNG, JPG, JPEG or WEBP.")
    digest=sha256_bytes(blob); safe_name=re.sub(r"[^A-Za-z0-9._-]","_",filename)[:200]
    target_dir=CHARTS_DIR/safe_component(ex,12)/safe_component(sym,32); target_dir.mkdir(parents=True,exist_ok=True)
    path=target_dir/f"{tf}_{safe_name}"; path.write_bytes(blob); now=utcnow()
    # Mirror visual evidence into the same canonical workspace used by the engine.
    cdir=ohlc_workspace(ex,sym) / "charts"; cdir.mkdir(parents=True,exist_ok=True)
    cpath=cdir/path.name; cpath.write_bytes(blob)
    with db_session() as db:
        db.execute("""INSERT INTO chart_uploads(exchange,symbol,timeframe,filename,sha256,size_bytes,uploaded_at,storage_path,status,metadata_json) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(exchange,symbol,timeframe) DO UPDATE SET filename=excluded.filename,sha256=excluded.sha256,size_bytes=excluded.size_bytes,uploaded_at=excluded.uploaded_at,storage_path=excluded.storage_path,status=excluded.status,metadata_json=excluded.metadata_json""",(ex,sym,tf,safe_name,digest,len(blob),now,str(path),"VALID",json.dumps({"original_filename":filename,"source":"USER_UPLOAD","actor":actor},ensure_ascii=False)));db.commit()
    # Persist deterministic chart-evidence manifest for the V4.17 bridge.
    manifest_path=cdir / "CHART_EVIDENCE_MANIFEST.json"
    existing=[]
    if manifest_path.exists():
        try: existing=json.loads(manifest_path.read_text(encoding="utf-8")).get("charts") or []
        except Exception: existing=[]
    existing=[x for x in existing if x.get("timeframe")!=tf]
    existing.append({"timeframe":tf,"filename":safe_name,"sha256":digest,"size_bytes":len(blob),"path":str(cpath.resolve()),"source":"USER_UPLOAD"})
    manifest_path.write_text(json.dumps({"exchange":ex,"symbol":sym,"status":"AVAILABLE","charts":sorted(existing,key=lambda x:x.get("timeframe","")),"updated_at":now},ensure_ascii=False,indent=2),encoding="utf-8")
    return {"exchange":ex,"symbol":sym,"timeframe":tf,"filename":safe_name,"sha256":digest,"size_bytes":len(blob),"uploaded_at":now}


def _infer_timeframe_from_name(name: str, chart=False):
    n=str(name or "").upper().replace("-","_").replace(" ","_")
    patterns=[
        ("15M", r"(?:^|[^A-Z0-9])15(?:M|MIN|_MIN|MINUTE)(?:[^A-Z0-9]|$)"),
        ("6M", r"(?:^|[^A-Z0-9])6(?:M|MO|MONTH|_MONTH)(?:[^A-Z0-9]|$)"),
        ("3H", r"(?:^|[^A-Z0-9])(?:3H|180M|180MIN|3_HOUR|3HR|3HRS)(?:[^A-Z0-9]|$)"),
        ("1H", r"(?:^|[^A-Z0-9])(?:1H|60M|60MIN|1_HOUR|1HR|1HRS|HOURLY)(?:[^A-Z0-9]|$)"),
        ("1W", r"(?:^|[^A-Z0-9])1(?:W|WK|WEEK)(?:[^A-Z0-9]|$)|(?:^|[^A-Z0-9])WEEK(?:LY)?(?:[^A-Z0-9]|$)"),
        ("1D", r"(?:^|[^A-Z0-9])1(?:D|DAY)(?:[^A-Z0-9]|$)|(?:^|[^A-Z0-9])DAY(?:LY)?(?:[^A-Z0-9]|$)"),
        ("1M", r"(?:^|[^A-Z0-9])1(?:M|MO|MONTH|_MONTH)(?:[^A-Z0-9]|$)|(?:^|[^A-Z0-9])MONTH(?:LY)?(?:[^A-Z0-9]|$)"),
    ]
    for tf,pat in patterns:
        if re.search(pat,n): return tf
    compact=re.sub(r"[^A-Z0-9]", "", n)
    strong=[
        ("15M", ("15M","15MIN","15MINUTE")),
        ("6M", ("6M","6MO","6MONTH")),
        ("3H", ("3H","180M","180MIN")),
        ("1H", ("1H","60M","60MIN","HOURLY")),
        ("1W", ("1W","1WK","1WEEK","WEEK","WEEKLY")),
        ("1D", ("1D","1DAY","DAY","DAILY")),
        ("1M", ("1M","1MO","1MONTH","MONTH","MONTHLY")),
    ]
    for tf,tokens in strong:
        if any(tok in compact for tok in tokens): return tf
    return None

def _infer_csv_timeframe_from_content(blob: bytes, filename: str = ""):
    """Infer OHLC timeframe from timestamps when filename does not carry a usable token.
    This is an ingress convenience only; it does not invent or repair bars."""
    name_tf=_infer_timeframe_from_name(filename, chart=False)
    if name_tf in ALLOWED_OHLC_TIMEFRAMES or name_tf in OPTIONAL_OHLC_TIMEFRAMES:
        return name_tf, "FILENAME"
    try:
        parsed=parse_ohlc_csv(blob, filename or "CANONICAL_OHLC.csv", max_rows=2000)
        bars=parsed.get("bars") or []
        if len(bars)<4:
            return None, "INSUFFICIENT_TIMESTAMP_HISTORY"
        stamps=[]
        for b in bars[:2000]:
            raw=str(b.get("timestamp") or "").strip().replace("Z","+00:00")
            try:
                ts=dt.datetime.fromisoformat(raw)
            except Exception:
                try:
                    ts=dt.datetime.strptime(raw, "%Y-%m-%d")
                except Exception:
                    continue
            stamps.append(ts)
        stamps=sorted(set(stamps))
        if len(stamps)<4:
            return None, "UNPARSEABLE_TIMESTAMPS"
        deltas=[]
        for a,b in zip(stamps,stamps[1:]):
            sec=(b-a).total_seconds()
            if sec>0:
                deltas.append(sec/60.0)
        if len(deltas)<3:
            return None, "INSUFFICIENT_INTERVALS"
        deltas.sort()
        median=deltas[len(deltas)//2]
        candidates=[("15M",15.0),("1H",60.0),("3H",180.0),("1D",1440.0),("1W",10080.0),("1M",43200.0)]
        tf,best=min(candidates,key=lambda x:abs(median-x[1]))
        # Broad but conservative acceptance around expected interval. Monthly accepts ordinary 28-31 day spacing.
        rel=abs(median-best)/best if best else 999.0
        acceptable = (median <= 25 and tf=="15M") or (rel <= 0.20)
        return (tf,"TIMESTAMP_MEDIAN") if acceptable else (None,"TIMESTAMP_INTERVAL_AMBIGUOUS")
    except Exception:
        return None, "INFERENCE_ERROR"

def _iter_workspace_members(blob: bytes, depth: int = 0, prefix: str = ""):
    """Yield (display_name, bytes, kind) from a workspace ZIP, including nested ZIPs (depth <= 2)."""
    import zipfile
    if depth > 2:
        return
    try:
        zf=zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        return
    for info in zf.infolist():
        if info.is_dir() or info.filename.startswith("__MACOSX/"):
            continue
        name=f"{prefix}{info.filename}"
        data=zf.read(info)
        low=info.filename.lower()
        if low.endswith(".zip"):
            yield from _iter_workspace_members(data, depth+1, prefix=info.filename + "/")
        else:
            yield name, data, "file"


def import_workspace_bundle(exchange,symbol,blob,filename,actor="operator"):
    """Single-click ingestion of a ZIP containing OHLC CSVs and chart images."""
    ex,sym=normalize_symbol(exchange),normalize_symbol(symbol)
    if not (blob[:4] in (b"PK\x03\x04",b"PK\x05\x06",b"PK\x07\x08") or str(filename).lower().endswith(".zip")):
        raise ValueError("Unified workspace upload requires a ZIP archive.")
    members=list(_iter_workspace_members(blob))
    if len(members)>MAX_BUNDLE_FILES: raise ValueError(f"ZIP contains {len(members)} files; limit is {MAX_BUNDLE_FILES}.")
    summary={"exchange":ex,"symbol":sym,"uploaded_ohlc":[],"uploaded_charts":[],"unmapped":[],"errors":[],"auto_mapped":[]}
    pending_charts=[]
    for name,data,kind in members:
        lower=name.lower()
        try:
            if lower.endswith(".csv"):
                tf,tf_source=_infer_csv_timeframe_from_content(data,Path(name).name)
                if tf is None:
                    tf=_infer_timeframe_from_name(Path(name).name,False)
                    if tf: tf_source="FILENAME_STRONG_TOKEN"
                if tf not in ALLOWED_OHLC_TIMEFRAMES and tf not in OPTIONAL_OHLC_TIMEFRAMES:
                    summary["unmapped"].append(name); continue
                res=store_uploaded_ohlc(ex,sym,tf,data,Path(name).name,actor=actor); res["inference_source"]=tf_source; res["bundle_member"]=name; summary["uploaded_ohlc"].append(res)
            elif lower.endswith((".png",".jpg",".jpeg",".webp")):
                tf=_infer_timeframe_from_name(Path(name).name,True)
                if tf in ALLOWED_CHART_TIMEFRAMES:
                    res=store_uploaded_chart(ex,sym,tf,data,Path(name).name,actor=actor); res["mapping_source"]="FILENAME"; res["bundle_member"]=name; summary["uploaded_charts"].append(res)
                else:
                    pending_charts.append((name,data))
            else:
                summary["unmapped"].append(name)
        except Exception as exc:
            summary["errors"].append({"file":name,"error":str(exc)[:400]})
    used={r.get("timeframe") for r in summary["uploaded_charts"]}
    remaining=[tf for tf in WORKSPACE_AUTO_CHART_ORDER if tf not in used]
    if pending_charts and len(pending_charts)==len(remaining):
        for (name,data),tf in zip(sorted(pending_charts,key=lambda x:x[0].upper()),remaining):
            try:
                res=store_uploaded_chart(ex,sym,tf,data,Path(name).name,actor=actor); res["mapping_source"]="AUTO_ORDERED"; res["auto_mapping_confidence"]="PROVISIONAL_FILENAME_UNLABELED"; res["bundle_member"]=name; summary["uploaded_charts"].append(res); summary["auto_mapped"].append({"file":name,"timeframe":tf})
            except Exception as exc:
                summary["errors"].append({"file":name,"error":str(exc)[:400]})
    else:
        summary["unmapped"].extend(name for name,_ in pending_charts)
    return summary

def dashboard_stats():
    with db_session() as db:
        counts=db.execute("""SELECT COUNT(*) stocks, SUM(CASE WHEN a.confidence>=80 THEN 1 ELSE 0 END) high_confidence, AVG(a.data_quality_score) avg_data_quality, COUNT(DISTINCT a.id) latest_analyses FROM analyses a WHERE a.is_latest=1""").fetchone()
        locks=db.execute("SELECT COUNT(*) n FROM analyses").fetchone()["n"]
        open_forecasts=db.execute("SELECT COUNT(*) n FROM forecast_outcomes WHERE status NOT IN ('RESOLVED','CLOSED','SUCCESS','FAIL')").fetchone()["n"]
        latest=list_stocks(limit=8)
    return {"stocks":counts["stocks"] or 0,"high_confidence":counts["high_confidence"] or 0,"avg_data_quality":counts["avg_data_quality"],"locks":locks,"open_forecasts":open_forecasts,"recent":latest}


def stock_detail(exchange,symbol):
    exchange=normalize_symbol(exchange); symbol=normalize_symbol(symbol)
    with db_session() as db:
        sec=db.execute("SELECT * FROM securities WHERE exchange=? AND symbol=?",(exchange,symbol)).fetchone()
        if not sec: return None
        analyses=db.execute("SELECT * FROM analyses WHERE security_id=? ORDER BY analysis_cutoff DESC",(sec["id"],)).fetchall()
    if not analyses: return None
    latest=analyses[0]
    out={"security":row_to_dict(sec),"latest":analysis_public(latest,include_raw=True),"history":[analysis_public(a,include_raw=False) for a in analyses]}
    out["fullstack"]=get_fullstack_record(latest["id"])
    return out


def analysis_public(row, include_raw=False):
    d=row_to_dict(row)
    for k in ("levels_json","next_evidence_json","delta_json","validation_json"):
        d[k[:-5] if k.endswith("_json") else k]=json.loads(d.pop(k) or ("[]" if k=="next_evidence_json" else "{}"))
    if include_raw:
        d["raw"]=json.loads(d.pop("raw_json"))
    else: d.pop("raw_json",None)
    with db_session() as db:
        ev=db.execute("SELECT ordinal,ts,stage,status,detail FROM analysis_events WHERE analysis_id=? ORDER BY ordinal",(d["id"],)).fetchall()
    d["events"]=[row_to_dict(x) for x in ev]
    return d


def system_info():
    contract={}
    try:
        contract=json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    except Exception: pass
    meta=contract.get("contract_meta",{})
    versions=meta.get("version_inheritance",{})
    return {
      "terminal_version":"3.3.30-local-v4.17-m3-forward-reachability-walkforward",
      "runtime_version": (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "UNKNOWN",
      "canonical_contract": "V4.17-M3-DNA-GOSPEL-SDE-CSEA-POSTBOOK-RECON-GUARDED",
      "market_data_engine":versions.get("market_data_engine","V11.6.0-MARE-EXCHANGE-YFINANCE-RECOVERY-FUSION"),
      "metric_engine":versions.get("metric_capability_engine","MCE-1.0"),
      "schema":"2.2",
      "engine_bridge_configured":bool(ENGINE_COMMAND),
      "engine_command_source":ENGINE_COMMAND_SOURCE,
      "local_bridge_available":LOCAL_BRIDGE_PATH.exists(),
      "structural_engine_configured":STRUCTURAL_ENGINE_CONFIGURED,
      "bundled_canonical_structural_engine_available":BUNDLED_CSEA_AVAILABLE,
      "external_structural_engine_configured":EXTERNAL_STRUCTURAL_ENGINE_CONFIGURED,
      "canonical_structural_engine":"CSEA-1.0" if BUNDLED_CSEA_AVAILABLE else None,
      "analysis_mode":"AUTONOMOUS_CANONICAL_CONSTRUCTION_GUARDED" if STRUCTURAL_ENGINE_CONFIGURED else ("LOCAL_V4_17_FULLSTACK_SAFE_BLOCK" if ENGINE_COMMAND else "INGEST_ONLY"),
      "write_auth_enabled":bool(ADMIN_TOKEN),
      "database":str(DB_PATH),
      "structural_firewall":"ENFORCED_AT_INGESTION_AND_PRESENTATION",
      "field_policy":meta.get("field_policy","Missing data remains explicit; never fabricate."),
      "engine_release":"NEOWAVE V4.17 M3 CH3-CH12 + SDE DNA/GOSPEL GUARDED RUNTIME",
      "sde_engine":"SDE-1.0",
      "sde_contract":"V4.17-M3-CH3-CH12-SDE-DNA/GOSPEL-GUARDED-1.0",
      "sde_runtime_sha256":"EXTERNAL_FINAL_PACKAGE_SHA256",
      "sde_structural_mutation_allowed":False,
      "sde_promotion_policy":"DISCOVERY_ONLY; DOWNSTREAM CH3-CH12 → SCG → MQG",
      "release_sha256":V417_RELEASE_SHA256,
      "runtime_archive_sha256":RUNTIME_ARCHIVE_SHA256,
      "controller_sha256":__import__("hashlib").sha256(V417_CONTROLLER.read_bytes()).hexdigest() if V417_CONTROLLER.exists() else None,
      "sde_sha256":__import__("hashlib").sha256((V417_DIR / "NEOWAVE_SDE_1_0.py").read_bytes()).hexdigest() if (V417_DIR / "NEOWAVE_SDE_1_0.py").exists() else None,
      "master_dna_sha256":__import__("hashlib").sha256((V417_DIR / "NEOWAVE_V4_17_M3_MASTER_DNA.py").read_bytes()).hexdigest() if (V417_DIR / "NEOWAVE_V4_17_M3_MASTER_DNA.py").exists() else None,
      "post_book_engine_sha256":__import__("hashlib").sha256((V417_DIR / "current_layer/current_neowave_extensions_engine.py").read_bytes()).hexdigest() if (V417_DIR / "current_layer/current_neowave_extensions_engine.py").exists() else None,
      "canonical_structural_provider_sha256":__import__("hashlib").sha256(BUNDLED_CSEA_PATH.read_bytes()).hexdigest() if BUNDLED_CSEA_PATH.exists() else None,
      "authoritative_release_identity":str(ROOT / "RELEASE_IDENTITY.json"),
      "v4_17_controller":str(V417_CONTROLLER),
      "v4_17_release_available":V417_CONTROLLER.exists(),
      "v4_17_source_sha256":V417_RELEASE_SHA256,
      "v4_17_forensic_validation_available":(V417_DIR / "FORENSIC_VALIDATION_REPORT.json").exists(),
      "release_certification_available":RELEASE_CERT_PATH.exists(),
      "dna_lock": DNA_LOCK_STATE,
      "dna_lock_version": DNA_VERSION,
      "dna_lock_status": DNA_LOCK_STATE.get("status"),
      "connector_modules": list(CONNECTOR_MODULES),
      "connector_status_enum": list(STATUS_ENUM),
      "connector_execution_flow": list(EXECUTION_FLOW),
      "connector_structural_mutation_allowed": False,
    }


def _job_event_path(job_id: str) -> Path:
    return JOBS_DIR / job_id / "events.jsonl"

def _emit_job_event(job_id: str, stage: str, status: str, detail: str = "") -> None:
    path=_job_event_path(job_id); path.parent.mkdir(parents=True, exist_ok=True)
    event={"ts":utcnow(),"stage":str(stage or "ENGINE"),"status":str(status or "INFO"),"detail":str(detail or "")}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

def _read_job_events(job_id: str, limit: int = 500) -> list[dict]:
    path=_job_event_path(job_id)
    if not path.exists(): return []
    try:
        lines=path.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1,limit):]
        return [json.loads(x) for x in lines if x.strip()]
    except Exception:
        return []

def _classify_engine_line(line: str) -> tuple[str,str]:
    text=line.strip()
    if text.startswith("NEOWAVE_EVENT|"):
        parts=text.split("|",3)
        if len(parts)>=3: return parts[1],parts[2]
    upper=text.upper()
    if "ACQUIRE" in upper or "NSE" in upper or "MARKET DATA" in upper: return "DATA_ACQUISITION","RUNNING"
    if "CANONICAL" in upper or "OHLC" in upper or "TIMEFRAME" in upper: return "OHLC_CANONICALIZATION","RUNNING"
    if "CH1" in upper or "CH2" in upper or "CH3" in upper or "CH4" in upper or "CH5" in upper or "CH6" in upper or "CH7" in upper or "CH8" in upper or "CH9" in upper or "CH10" in upper or "CH11" in upper or "CH12" in upper: return "CH3_CH12_RUNTIME","RUNNING"
    if "CURRENT" in upper or "POST-BOOK" in upper or "V4.17" in upper: return "V4.17_POST_BOOK","RUNNING"
    if "TPP" in upper or "TIME_PRICE" in upper: return "TIME_PRICE_PROPORTIONALITY","RUNNING"
    if "FINAL" in upper or "CERTIF" in upper or "DECISION" in upper: return "FINALIZATION","RUNNING"
    if "ERROR" in upper or "TRACEBACK" in upper or "FAILED" in upper: return "ENGINE","ERROR"
    return "ENGINE_OUTPUT","INFO"

def _assert_uploaded_source_manifest(output_dir: Path) -> dict:
    """Fail before FULLSTACK import if an uploaded-data job actually used auto acquisition."""
    manifest_path = Path(output_dir) / "ACQUISITION_MANIFEST.json"
    if not manifest_path.is_file():
        raise RuntimeError("UPLOADED_OHLC_SOURCE_PROVENANCE_MISSING: ACQUISITION_MANIFEST.json was not emitted")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise RuntimeError(f"UPLOADED_OHLC_SOURCE_PROVENANCE_INVALID:{type(exc).__name__}:{exc}") from exc
    status = str(manifest.get("status") or "").upper()
    engine = str(manifest.get("engine") or manifest.get("actual_engine") or "").upper()
    lineage = str(manifest.get("lineage") or "").upper()
    if not (status == "READY_USER_CANONICAL" and engine == "LOCAL_CANONICAL_DIR" and lineage == "USER_SUPPLIED_CANONICAL_OHLC"):
        raise RuntimeError(
            "UPLOADED_OHLC_SOURCE_MISMATCH: job was launched in uploaded-data mode, but engine provenance "
            f"shows status={status or 'MISSING'}, engine={engine or 'MISSING'}, lineage={lineage or 'MISSING'}. "
            "Refusing FULLSTACK import; inspect NEOWAVE_ENGINE_COMMAND and confirm the active server is 3.3.30."
        )
    return manifest


def run_engine_job(job_id, exchange, symbol, canonical_dir: str | None = None):
    """Run the local engine with a Windows-safe hard wall-clock watchdog.

    The previous implementation waited on stdout iteration before applying the
    process timeout. A child that stayed alive while blocking on network I/O could
    therefore make the web job appear frozen indefinitely. This implementation
    drains stdout in a reader thread while the main thread enforces a monotonic
    deadline and terminates/kills the child if required.
    """
    import queue
    started = utcnow(); outdir = JOBS_DIR / job_id; outdir.mkdir(parents=True, exist_ok=True)
    _emit_job_event(job_id, "JOB", "STARTED", f"Starting NEOWAVE analysis for {exchange}:{symbol}")
    with db_session() as db:
        db.execute("UPDATE jobs SET status='RUNNING',started_at=?,output_dir=? WHERE id=?", (started, str(outdir), job_id)); db.commit()
    try:
        if not ENGINE_COMMAND: raise RuntimeError("ENGINE_NOT_CONFIGURED")
        canonical_dir = str(Path(canonical_dir).resolve()) if canonical_dir else ""
        if canonical_dir and not Path(canonical_dir).exists(): raise RuntimeError("UPLOADED_OHLC_WORKSPACE_MISSING")
        command = _build_engine_command(exchange, symbol, outdir, canonical_dir or None)
        if canonical_dir:
            preflight = validate_uploaded_workspace_for_analysis(exchange, symbol)
            _emit_job_event(job_id, "USER_CANONICAL_PREFLIGHT", "PASS",
                            "Verified uploaded OHLC bytes/hash/rows before engine launch: " +
                            ", ".join(f"{tf}={meta['row_count']} rows" for tf, meta in preflight["timeframes"].items()))
        timeout_seconds = max(5, int(os.environ.get("NEOWAVE_ENGINE_TIMEOUT_SECONDS", "900")))
        _emit_job_event(job_id, "ENGINE", "LAUNCHING", command)
        proc = subprocess.Popen(
            shlex.split(command), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, universal_newlines=True,
        )
        assert proc.stdout is not None
        q: queue.Queue[str | None] = queue.Queue()
        lines: list[str] = []
        def _reader() -> None:
            try:
                for raw_line in proc.stdout: q.put(raw_line.rstrip("\r\n"))
            finally:
                q.put(None)
        reader = threading.Thread(target=_reader, name=f"neowave-engine-reader-{job_id}", daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout_seconds
        eof = False
        while True:
            try:
                item = q.get(timeout=0.20)
                if item is None:
                    eof = True
                else:
                    lines.append(item)
                    stage, status = _classify_engine_line(item)
                    _emit_job_event(job_id, stage, status, item)
            except queue.Empty:
                pass
            if proc.poll() is not None and eof:
                break
            if time.monotonic() >= deadline:
                _emit_job_event(job_id, "ENGINE", "TIMEOUT", f"Engine wall-clock budget exceeded ({timeout_seconds}s); terminating child process.")
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try: proc.kill()
                    except Exception: pass
                raise TimeoutError(f"ENGINE_TIMEOUT_{timeout_seconds}s")
        rc = proc.wait(timeout=5)
        stdout = "\n".join(lines)
        (outdir / "stdout.log").write_text(stdout, encoding="utf-8")
        (outdir / "stderr.log").write_text("", encoding="utf-8")
        if rc != 0: raise RuntimeError(f"ENGINE_EXIT_{rc}: {stdout[-1200:]}")
        if canonical_dir:
            source_manifest = _assert_uploaded_source_manifest(outdir)
            _emit_job_event(job_id, "USER_CANONICAL_SOURCE", "PASS",
                            "Engine attested USER_SUPPLIED_CANONICAL_OHLC; acquisition manifest retained source provenance.")
        _emit_job_event(job_id, "ENGINE", "FINISHED", "Canonical engine process completed successfully.")
        bundle = outdir / "FULLSTACK_EVIDENCE_BUNDLE.zip"
        if bundle.exists():
            _emit_job_event(job_id, "INGEST", "RUNNING", "Importing FULLSTACK evidence bundle…")
            imported = import_fullstack_bundle_bytes(bundle.read_bytes(), bundle.name, actor="engine-bridge")
            analysis_id = imported.get("analysis_id") or ((imported.get("imports") or [{}])[-1].get("analysis_id") if isinstance(imported, dict) else None)
            if not analysis_id: raise RuntimeError("ENGINE_BUNDLE_IMPORT_MISSING_ANALYSIS_ID")
        else:
            candidates = [outdir / "LOCKED_ANALYSIS.json", outdir / f"{symbol}_NEOWAVE_LOCKED_ANALYSIS.json"] + list(outdir.glob("*LOCKED*ANALYSIS*.json"))
            lock = next((p for p in candidates if p.exists()), None)
            if not lock: raise RuntimeError("ENGINE_OUTPUT_MISSING_LOCKED_ANALYSIS")
            _emit_job_event(job_id, "INGEST", "RUNNING", "Importing locked analysis output…")
            payload = json.loads(lock.read_text(encoding="utf-8")); res = import_analysis(payload, actor="engine-bridge"); analysis_id = res["analysis_id"]
        _emit_job_event(job_id, "FINALIZATION", "PASS", f"Analysis imported successfully: {analysis_id}")
        with db_session() as db:
            db.execute("UPDATE jobs SET status='COMPLETE',finished_at=?,analysis_id=? WHERE id=?", (utcnow(), analysis_id, job_id)); db.commit()
    except Exception as exc:
        code = "ENGINE_NOT_CONFIGURED" if str(exc) == "ENGINE_NOT_CONFIGURED" else ("UPLOADED_OHLC_WORKSPACE_MISSING" if str(exc) == "UPLOADED_OHLC_WORKSPACE_MISSING" else ("ENGINE_RUN_TIMEOUT" if isinstance(exc, TimeoutError) else "ENGINE_RUN_FAILED"))
        _emit_job_event(job_id, "JOB", "FAILED", f"{code}: {exc}")
        with db_session() as db:
            db.execute("UPDATE jobs SET status='FAILED',finished_at=?,error_code=?,error_detail=? WHERE id=?", (utcnow(), code, str(exc)[:2000], job_id)); db.commit()


class Handler(BaseHTTPRequestHandler):
    server_version = "NEOWAVE-Terminal/4.17-M3-WINDOWS-RESEARCH-HARDENED-FINAL"

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {self.client_address[0]} {fmt % args}")

    def request_id(self):
        return self.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]

    def actor(self):
        return (self.headers.get("X-NEOWAVE-User") or "operator")[:80]

    def security_headers(self, content_type="application/json; charset=utf-8"):
        self.send_header("Content-Type",content_type)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=(), payment=()")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; script-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")

    def send_json(self,status,obj):
        data=json.dumps(obj,ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.security_headers(); self.send_header("Content-Length",str(len(data))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(data)

    def read_json(self):
        length=int(self.headers.get("Content-Length","0") or 0)
        if length<=0 or length>MAX_BODY: raise ValueError("Invalid or excessive request body size.")
        return json.loads(self.rfile.read(length))

    def read_bytes(self,limit=MAX_BUNDLE_BYTES):
        length=int(self.headers.get("Content-Length","0") or 0)
        if length<=0 or length>limit: raise ValueError("Invalid or excessive request body size.")
        return self.rfile.read(length)

    def send_download(self,path: Path,filename: str,mime_type: str):
        target=path.resolve()
        try: target.relative_to(ARTIFACTS_DIR.resolve())
        except ValueError: return self.send_json(403,{"error":"FORBIDDEN"})
        if not target.exists() or not target.is_file(): return self.send_json(404,{"error":"ARTIFACT_FILE_MISSING"})
        data=target.read_bytes(); safe=re.sub(r"[^A-Za-z0-9._-]","_",filename or target.name)[:160]
        self.send_response(200); self.security_headers(mime_type or "application/octet-stream"); self.send_header("Content-Length",str(len(data))); self.send_header("Content-Disposition",f'attachment; filename="{safe}"'); self.send_header("Cache-Control","private,no-store"); self.end_headers(); self.wfile.write(data)

    def send_text(self,status: int,text: str,content_type: str="text/plain; charset=utf-8"):
        data=text.encode("utf-8")
        self.send_response(status); self.security_headers(content_type); self.send_header("Content-Length",str(len(data))); self.send_header("Cache-Control","private,no-store"); self.end_headers(); self.wfile.write(data)

    def require_write_auth(self):
        if not ADMIN_TOKEN: return True
        auth=self.headers.get("Authorization","")
        if auth == f"Bearer {ADMIN_TOKEN}": return True
        self.send_json(HTTPStatus.UNAUTHORIZED,{"error":"WRITE_AUTH_REQUIRED"}); return False

    def audit(self,action,objtype,objid,result,detail=""):
        try:
            with db_session() as db:
                db.execute("INSERT INTO audit_log(ts,request_id,actor,action,object_type,object_id,result,detail) VALUES(?,?,?,?,?,?,?,?)",(utcnow(),self.request_id(),self.actor(),action,objtype,objid,result,detail[:1200])); db.commit()
        except Exception: pass

    def do_HEAD(self):
        u=urlparse(self.path); path=unquote(u.path)
        if path.startswith("/api/"):
            self.send_response(200); self.security_headers(); self.send_header("Cache-Control","no-store"); self.end_headers(); return
        if path in ("","/"): path="/index.html"
        rel=Path(path.lstrip("/")); target=(WEB_ROOT/rel).resolve()
        try: target.relative_to(WEB_ROOT.resolve())
        except ValueError: self.send_response(403); self.end_headers(); return
        if not target.exists() or not target.is_file(): target=WEB_ROOT/"index.html"
        ctype=mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200); self.security_headers(ctype); self.send_header("Content-Length",str(target.stat().st_size)); self.end_headers()

    def do_GET(self):
        try:
            u=urlparse(self.path); path=unquote(u.path); qs=parse_qs(u.query)
            if path=="/api/health": return self.send_json(200,{**runtime_health(),"time":utcnow()})
            if path=="/api/system": return self.send_json(200,system_info())
            if path=="/api/dna-lock": return self.send_json(200, {**DNA_LOCK_STATE, "version": DNA_VERSION, "status_model": list(STATUS_ENUM), "connector_modules": list(CONNECTOR_MODULES), "execution_flow": list(EXECUTION_FLOW), "structural_mutation_allowed": False})
            if path=="/api/dashboard": return self.send_json(200,dashboard_stats())
            if path=="/api/stocks": return self.send_json(200,{"items":list_stocks(q=(qs.get("q")or[""])[0],state=(qs.get("state")or[""])[0],sort=(qs.get("sort")or["recent"])[0],limit=(qs.get("limit")or[200])[0])})
            m=re.fullmatch(r"/api/stocks/([^/]+)/([^/]+)",path)
            if m:
                data=stock_detail(m.group(1),m.group(2)); return self.send_json(200,data) if data else self.send_json(404,{"error":"STOCK_NOT_FOUND"})
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)",path)
            if m:
                return self.send_json(200,list_uploaded_ohlc(m.group(1),m.group(2)))
            m=re.fullmatch(r"/api/analyses/([^/]+)/fullstack",path)
            if m:
                with db_session() as db: exists=db.execute("SELECT 1 FROM analyses WHERE id=?",(m.group(1),)).fetchone()
                return self.send_json(200,get_fullstack_record(m.group(1))) if exists else self.send_json(404,{"error":"ANALYSIS_NOT_FOUND"})
            m=re.fullmatch(r"/api/analyses/([^/]+)/runtime-output/(CHATGPT_SCENARIO_MIN\.json|LOCAL_NEOWAVE_DETAILED_REPORT\.md|TRADINGVIEW_NEOWAVE_[A-Z0-9_]+\.pine|NEOWAVE_PINE_RENDER_MANIFEST\.json)",path)
            if m:
                analysis_id=m.group(1); filename=m.group(2)
                with db_session() as db:
                    row=db.execute("SELECT * FROM analysis_artifacts WHERE analysis_id=? AND filename=? ORDER BY id DESC LIMIT 1",(analysis_id,filename)).fetchone()
                if not row:
                    return self.send_json(404,{"error":"RUNTIME_OUTPUT_NOT_FOUND","filename":filename})
                target=resolve_artifact_path(analysis_id,row)
                if not target:
                    return self.send_json(404,{"error":"RUNTIME_OUTPUT_FILE_MISSING","filename":filename})
                if (qs.get("view") or ["0"])[0] == "1":
                    try: source=target.read_text(encoding="utf-8")
                    except Exception as exc: return self.send_json(500,{"error":"RUNTIME_OUTPUT_TEXT_READ_FAILED","detail":str(exc)[:200]})
                    return self.send_text(200,source,"text/plain; charset=utf-8")
                return self.send_download(target,filename,row["mime_type"] or "application/octet-stream")
            m=re.fullmatch(r"/api/artifacts/(\d+)/download",path)
            if m:
                with db_session() as db: row=db.execute("SELECT * FROM analysis_artifacts WHERE id=?",(int(m.group(1)),)).fetchone()
                if not row: return self.send_json(404,{"error":"ARTIFACT_NOT_FOUND"})
                path=resolve_artifact_path(str(row["analysis_id"]),row)
                return self.send_download(path,row["filename"],row["mime_type"]) if path else self.send_json(404,{"error":"ARTIFACT_FILE_MISSING"})
            m=re.fullmatch(r"/api/analyses/([^/]+)",path)
            if m:
                with db_session() as db: row=db.execute("SELECT * FROM analyses WHERE id=?",(m.group(1),)).fetchone()
                return self.send_json(200,analysis_public(row,include_raw=True)) if row else self.send_json(404,{"error":"ANALYSIS_NOT_FOUND"})
            m=re.fullmatch(r"/api/jobs/([^/]+)",path)
            if m:
                with db_session() as db: row=db.execute("SELECT * FROM jobs WHERE id=?",(m.group(1),)).fetchone()
                if not row: return self.send_json(404,{"error":"JOB_NOT_FOUND"})
                out=row_to_dict(row); out["events"]=_read_job_events(m.group(1)); return self.send_json(200,out)
            if path=="/api/performance":
                with db_session() as db:
                    rows=db.execute("SELECT status,target_achieved,invalidated,mfe_pct,mae_pct,days_to_resolution FROM forecast_outcomes").fetchall()
                total=len(rows); resolved=[r for r in rows if r["status"] not in ("OPEN","PENDING","")]
                wins=[r for r in resolved if r["target_achieved"]==1]
                return self.send_json(200,{"total":total,"resolved":len(resolved),"target_achieved_pct":(len(wins)/len(resolved)*100 if resolved else None),"items":[row_to_dict(r) for r in rows[-100:]]})
            if path=="/api/audit":
                with db_session() as db: rows=db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100").fetchall()
                return self.send_json(200,{"items":[row_to_dict(r) for r in rows]})
            m=re.fullmatch(r"/api/research/ier/([^/]+)/([^/]+)/status",path)
            if m:
                return self.send_json(200, ier_ingress_status(ROOT, m.group(1), m.group(2)))
            if path=="/api/intelligence/connectors":
                exchange=normalize_symbol((qs.get("exchange") or ["NSE"])[0]); symbol=normalize_symbol((qs.get("symbol") or [""])[0])
                if not symbol: return self.send_json(400,{"error":"SYMBOL_REQUIRED"})
                return self.send_json(200,intelligence_connector_state(exchange,symbol))
            if path=="/api/market/snapshot": return self.send_json(200,market_snapshot())
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/charts",path)
            if m: return self.send_json(200,{"exchange":normalize_symbol(m.group(1)),"symbol":normalize_symbol(m.group(2)),"charts":list_uploaded_charts(m.group(1),m.group(2))})
            if path=="/api/preferences":
                user=(qs.get("user")or["operator"])[0][:80]
                with db_session() as db: row=db.execute("SELECT * FROM user_preferences WHERE user_key=?",(user,)).fetchone()
                return self.send_json(200,row_to_dict(row) if row else {"user_key":user,"theme":"glass-intelligence","motion":1,"settings_json":"{}"})
            return self.serve_static(path)
        except Exception as exc:
            traceback.print_exc(); self.send_json(500,{"error":"INTERNAL_ERROR","detail":str(exc)[:500]})

    def do_POST(self):
        try:
            u=urlparse(self.path); path=unquote(u.path)
            if path.startswith("/api/") and not self.require_write_auth(): return
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/workspace/import",path)
            if m:
                blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=unquote(self.headers.get("X-NEOWAVE-Filename") or "NEOWAVE_WORKSPACE.zip")[:240]
                try: res=import_workspace_bundle(m.group(1),m.group(2),blob,filename,actor=self.actor())
                except ValueError as exc: return self.send_json(422,{"error":"WORKSPACE_UPLOAD_VALIDATION_FAILED","detail":str(exc)})
                self.audit("UPLOAD_WORKSPACE","security",f"{m.group(1)}:{m.group(2)}","PASS",f"ohlc={len(res['uploaded_ohlc'])}; charts={len(res['uploaded_charts'])}; unmapped={len(res['unmapped'])}")
                return self.send_json(201,res)
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/workspace/file",path)
            if m:
                blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=unquote(self.headers.get("X-NEOWAVE-Filename") or "workspace.csv")[:240]
                tf,source=_infer_csv_timeframe_from_content(blob,filename)
                if tf not in ALLOWED_OHLC_TIMEFRAMES and tf not in OPTIONAL_OHLC_TIMEFRAMES:
                    return self.send_json(422,{"error":"WORKSPACE_TIMEFRAME_UNRESOLVED","detail":"Could not determine an allowed OHLC timeframe from the filename or timestamp cadence.","filename":filename,"inference_source":source,"allowed_timeframes":[*ALLOWED_OHLC_TIMEFRAMES,*OPTIONAL_OHLC_TIMEFRAMES]})
                try:
                    res=store_uploaded_ohlc(m.group(1),m.group(2),tf,blob,filename,actor=self.actor()); res["inference_source"]=source
                except ValueError as exc:
                    self.audit("UPLOAD_WORKSPACE_FILE","security",f"{m.group(1)}:{m.group(2)}","FAIL",str(exc)); return self.send_json(422,{"error":"OHLC_UPLOAD_VALIDATION_FAILED","detail":str(exc)})
                self.audit("UPLOAD_WORKSPACE_FILE","security",f"{m.group(1)}:{m.group(2)}","PASS",f"{tf} via {source}; {res.get('row_count',0)} rows; {res.get('sha256')}")
                return self.send_json(201,res)
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/charts/upload",path)
            if m:
                timeframe=unquote(self.headers.get("X-NEOWAVE-Timeframe") or "").upper(); blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=unquote(self.headers.get("X-NEOWAVE-Filename") or "chart.png")[:240]
                try: res=store_uploaded_chart(m.group(1),m.group(2),timeframe,blob,filename,actor=self.actor())
                except ValueError as exc: return self.send_json(422,{"error":"CHART_UPLOAD_VALIDATION_FAILED","detail":str(exc)})
                self.audit("UPLOAD_CHART","security",f"{m.group(1)}:{m.group(2)}","PASS",f"{timeframe}; {len(blob)} bytes; {res['sha256']}")
                return self.send_json(201,res)
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/upload",path)
            if m:
                timeframe=unquote(self.headers.get("X-NEOWAVE-Timeframe") or "")
                blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=unquote(self.headers.get("X-NEOWAVE-Filename") or f"{timeframe}.csv")[:240]
                try: res=store_uploaded_ohlc(m.group(1),m.group(2),timeframe,blob,filename,actor=self.actor())
                except ValueError as exc:
                    self.audit("UPLOAD_OHLC","security",f"{m.group(1)}:{m.group(2)}","FAIL",str(exc)); return self.send_json(422,{"error":"OHLC_UPLOAD_VALIDATION_FAILED","detail":str(exc)})
                self.audit("UPLOAD_OHLC","security",f"{m.group(1)}:{m.group(2)}","PASS",f"{timeframe}; {res['row_count']} rows; {res['sha256']}")
                return self.send_json(201,res)
            m=re.fullmatch(r"/api/analyses/([^/]+)/ohlc/import",path)
            if m:
                blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=unquote(self.headers.get("X-NEOWAVE-Filename") or "CANONICAL_OHLC.csv")[:240]
                try: res=attach_canonical_ohlc_bytes(m.group(1),blob,filename,actor=self.actor())
                except ValueError as exc:
                    self.audit("ATTACH_CANONICAL_OHLC","analysis",m.group(1),"FAIL",str(exc)); return self.send_json(422,{"error":"CANONICAL_OHLC_VALIDATION_FAILED","detail":str(exc)})
                return self.send_json(201,res)
            if path=="/api/bundles/import":
                blob=self.read_bytes(MAX_BUNDLE_BYTES); filename=self.headers.get("X-NEOWAVE-Filename") or "FULLSTACK_UPLOAD.zip"
                filename=unquote(filename)[:240]
                try: res=import_fullstack_bundle_bytes(blob,filename,actor=self.actor())
                except ValueError as exc:
                    try: detail=json.loads(str(exc))
                    except Exception: detail={"status":"FAIL","errors":[str(exc)]}
                    self.audit("IMPORT_FULLSTACK_BUNDLE","bundle",filename,"FAIL",str(exc)); return self.send_json(422,{"error":"FULLSTACK_BUNDLE_VALIDATION_FAILED","validation":detail})
                self.audit("IMPORT_FULLSTACK_BUNDLE","analysis",res["analysis_id"],"PASS",f"{res['artifact_count']} artifacts"); return self.send_json(201,res)
            if path=="/api/analyses/import":
                body=self.read_json(); payload=body.get("payload") if isinstance(body,dict) and "payload" in body else body
                try: res=import_analysis(payload,actor=self.actor())
                except ValueError as exc:
                    try: detail=json.loads(str(exc))
                    except Exception: detail={"errors":[str(exc)]}
                    self.audit("IMPORT_LOCK","analysis","","FAIL",str(exc)); return self.send_json(422,{"error":"LOCK_VALIDATION_FAILED","validation":detail})
                self.audit("IMPORT_LOCK","analysis",res["analysis_id"],"PASS",res["validation"]["status"]); return self.send_json(201,res)
            m=re.fullmatch(r"/api/research/ier/([^/]+)/([^/]+)/upload",path)
            if m:
                exchange, symbol = map(unquote, m.groups())
                blob = self.read_bytes(MAX_BUNDLE_BYTES)
                filename = unquote(self.headers.get("X-NEOWAVE-Filename") or "NEOWAVE_IER_CANONICAL_RESEARCH_INPUT.json")[:240]
                try:
                    res = ingest_ier_canonical(ROOT, exchange, symbol, blob, filename, actor=self.actor())
                except ValueError as exc:
                    detail = str(exc)
                    try:
                        detail_obj = json.loads(detail)
                    except Exception:
                        detail_obj = {"status":"BLOCKED","errors":[detail]}
                    self.audit("IER_CANONICAL_UPLOAD","research",f"{exchange}:{symbol}","FAIL",detail)
                    return self.send_json(422,{"error":"IER_CANONICAL_VALIDATION_FAILED","validation":detail_obj})
                self.audit("IER_CANONICAL_UPLOAD","research",f"{exchange}:{symbol}","PASS",f"lock={res.get('lock_id')}; hash={res.get('sha256')}")
                return self.send_json(201,res)
            m=re.fullmatch(r"/api/intelligence/connectors/([^/]+)/([^/]+)/reset",path)
            if m:
                exchange,symbol=map(unquote,m.groups()); d=_connector_store_dir(exchange,symbol)
                if d.exists(): shutil.rmtree(d)
                self.audit("INTELLIGENCE_CONNECTOR_RESET","connector",f"{exchange}:{symbol}","PASS","bundle removed")
                return self.send_json(200,intelligence_connector_state(exchange,symbol))
            m=re.fullmatch(r"/api/intelligence/connectors/([^/]+)/([^/]+)/([^/]+)",path)
            if m:
                exchange,symbol,module=map(unquote,m.groups())
                body=self.read_json()
                try:
                    res=store_intelligence_module(exchange,symbol,module,body,actor=self.actor())
                except ValueError as exc:
                    self.audit("INTELLIGENCE_CONNECTOR_UPLOAD","connector",f"{exchange}:{symbol}:{module}","FAIL",str(exc))
                    return self.send_json(422,{"error":"INTELLIGENCE_CONNECTOR_VALIDATION_FAILED","detail":str(exc)})
                self.audit("INTELLIGENCE_CONNECTOR_UPLOAD","connector",f"{exchange}:{symbol}:{module}","PASS",str(res.get("status_before_suppression") or res.get("status")))
                return self.send_json(201,res)

            if path=="/api/analyze":
                body=self.read_json(); exchange=normalize_symbol(body.get("exchange","NSE")); symbol=normalize_symbol(body.get("symbol",""))
                if not symbol: return self.send_json(400,{"error":"SYMBOL_REQUIRED"})
                if not ENGINE_COMMAND: return self.send_json(503,{"error":"ENGINE_NOT_CONFIGURED","detail":"Bundled local bridge is missing or disabled. Restore engine/local_canonical_bridge.py or set NEOWAVE_ENGINE_COMMAND. The website will not fabricate canonical structure."})
                use_uploaded=bool(body.get("use_uploaded_ohlc") or body.get("data_source")=="uploaded")
                canonical_dir=None
                if use_uploaded:
                    uploaded=list_uploaded_ohlc(exchange,symbol)
                    if not uploaded["ready"]:
                        return self.send_json(422,{"error":"INCOMPLETE_OHLC_SET","detail":"Upload all five required timeframes before running an uploaded-data analysis.","missing":uploaded["missing"],"required_timeframes":uploaded["required_timeframes"]})
                    try:
                        preflight=validate_uploaded_workspace_for_analysis(exchange,symbol)
                    except ValueError as exc:
                        return self.send_json(422,{"error":"UPLOADED_OHLC_PREFLIGHT_FAILED","detail":str(exc),"data_source":"USER_UPLOADED_OHLC"})
                    canonical_dir=preflight["canonical_dir"]
                job_id="JOB-"+uuid.uuid4().hex[:12].upper(); now=utcnow()
                with db_session() as db: db.execute("INSERT INTO jobs(id,exchange,symbol,status,created_at) VALUES(?,?,?,?,?)",(job_id,exchange,symbol,"QUEUED",now)); db.commit()
                threading.Thread(target=run_engine_job,args=(job_id,exchange,symbol,canonical_dir),daemon=True).start()
                self.audit("RUN_ANALYSIS","job",job_id,"QUEUED",f"{exchange}:{symbol}; source={'USER_UPLOADED_OHLC' if use_uploaded else 'AUTO_ACQUISITION'}")
                return self.send_json(202,{"job_id":job_id,"status":"QUEUED","data_source":"USER_UPLOADED_OHLC" if use_uploaded else "AUTO_ACQUISITION","timeframes":uploaded["uploaded"] if use_uploaded else None,"mfe_15m": {"available": "15M" in {x.get("timeframe") for x in (uploaded.get("uploaded") or [])}} if use_uploaded else None})
            m=re.fullmatch(r"/api/stocks/([^/]+)/([^/]+)/favorite",path)
            if m:
                ex,sym=normalize_symbol(m.group(1)),normalize_symbol(m.group(2)); body=self.read_json(); val=1 if body.get("favourite",True) else 0
                with db_session() as db:
                    cur=db.execute("UPDATE securities SET favourite=?,updated_at=? WHERE exchange=? AND symbol=?",(val,utcnow(),ex,sym)); db.commit()
                if not cur.rowcount: return self.send_json(404,{"error":"STOCK_NOT_FOUND"})
                self.audit("SET_FAVOURITE","security",f"{ex}:{sym}","PASS",str(val)); return self.send_json(200,{"favourite":bool(val)})
            if path=="/api/market/snapshot": return self.send_json(200,market_snapshot())
            m=re.fullmatch(r"/api/ohlc/([^/]+)/([^/]+)/charts",path)
            if m: return self.send_json(200,{"exchange":normalize_symbol(m.group(1)),"symbol":normalize_symbol(m.group(2)),"charts":list_uploaded_charts(m.group(1),m.group(2))})
            if path=="/api/preferences":
                body=self.read_json(); user=str(body.get("user_key") or self.actor())[:80]; theme=str(body.get("theme") or "glass-intelligence")[:60]; motion=1 if body.get("motion",True) else 0; settings=body.get("settings") or {}
                now=utcnow()
                with db_session() as db:
                    db.execute("""INSERT INTO user_preferences(user_key,theme,motion,settings_json,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(user_key) DO UPDATE SET theme=excluded.theme,motion=excluded.motion,settings_json=excluded.settings_json,updated_at=excluded.updated_at""",(user,theme,motion,json.dumps(settings),now)); db.commit()
                return self.send_json(200,{"user_key":user,"theme":theme,"motion":motion,"updated_at":now})
            return self.send_json(404,{"error":"NOT_FOUND"})
        except json.JSONDecodeError: return self.send_json(400,{"error":"INVALID_JSON"})
        except ValueError as exc: return self.send_json(400,{"error":"BAD_REQUEST","detail":str(exc)})
        except Exception as exc:
            traceback.print_exc(); return self.send_json(500,{"error":"INTERNAL_ERROR","detail":str(exc)[:500]})

    def serve_static(self,path):
        if path in ("","/"): path="/index.html"
        rel=Path(path.lstrip("/"))
        target=(WEB_ROOT/rel).resolve()
        try: target.relative_to(WEB_ROOT.resolve())
        except ValueError: return self.send_json(403,{"error":"FORBIDDEN"})
        if not target.exists() or not target.is_file():
            if "." not in rel.name: target=WEB_ROOT/"index.html"
            else: return self.send_json(404,{"error":"NOT_FOUND"})
        data=target.read_bytes(); ctype=mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200); self.security_headers(ctype); self.send_header("Content-Length",str(len(data)));
        # Front-end bundles are intentionally revalidated on every load. Previous releases marked app.js/styles.css immutable for one year, which could leave a new index.html paired with stale JavaScript and make new controls appear inert.
        if target.suffix.lower() in (".html", ".js", ".css"):
            self.send_header("Cache-Control","no-store, max-age=0")
            self.send_header("Pragma","no-cache")
            self.send_header("Expires","0")
        else:
            self.send_header("Cache-Control","public,max-age=86400")
        self.end_headers(); self.wfile.write(data)


def main():
    init_db()
    print(f"NEOWAVE Intelligence Terminal production server: http://{HOST}:{PORT}")
    print(f"DB: {DB_PATH}")
    print("Engine bridge:", ENGINE_COMMAND_SOURCE if ENGINE_COMMAND else "not configured")
    print("Structural provider:", "configured (bundled CSEA-1.0 or external provider)" if STRUCTURAL_ENGINE_CONFIGURED else "not configured (runs remain safely blocked at structural-lock stage)")
    ThreadingHTTPServer.allow_reuse_address = True
    httpd=ThreadingHTTPServer((HOST,PORT),Handler)
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close()

if __name__=="__main__": main()
