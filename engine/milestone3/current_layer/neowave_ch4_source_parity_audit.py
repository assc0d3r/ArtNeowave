from __future__ import annotations
import ast, csv, json
from pathlib import Path

ENGINE_VERSION = "CH4-SOURCE-PARITY-AUDIT-1.1-23-OBLIGATIONS"
SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
MATRIX_REL = "engine/milestone3/current_layer/NEOWAVE_3.3.83_CH4_SOURCE_PARITY_MATRIX.csv"

def _defined_symbols(path: Path) -> set[str]:
    tree=ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    out=set()
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            out.add(node.name)
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target,ast.Name): out.add(target.id)
    return out

def _test_functions(path: Path) -> set[str]:
    tree=ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}

def run_audit(root: str | Path) -> dict:
    root=Path(root).resolve(); matrix=root/MATRIX_REL
    failures=[]; obligation_rows=[]
    try:
        with matrix.open(newline="",encoding="utf-8") as f: obligation_rows=list(csv.DictReader(f))
    except Exception as exc:
        return {"engine":ENGINE_VERSION,"status":"FAIL","failures":[f"MATRIX_READ:{type(exc).__name__}:{exc}"],"obligation_count":0}
    ids=[x.get("obligation_id") for x in obligation_rows]
    if len(obligation_rows)!=23 or len(set(ids))!=23 or any(not x for x in ids): failures.append("OBLIGATION_MATRIX_MUST_HAVE_23_UNIQUE_IDS")
    symbol_cache={}; test_cache={}
    for row in obligation_rows:
        oid=row.get("obligation_id") or "UNKNOWN"
        try: impl=json.loads(row.get("implementation_refs") or "[]"); symbols=json.loads(row.get("required_symbols") or "[]"); tests=json.loads(row.get("exact_test_refs") or "[]")
        except Exception as exc:
            failures.append(f"{oid}:MALFORMED_MATRIX_JSON:{type(exc).__name__}"); continue
        if not impl or not symbols or not tests: failures.append(f"{oid}:IMPLEMENTATION_SYMBOL_AND_TEST_REFS_REQUIRED")
        for rel in impl:
            path=root/rel
            if not path.is_file(): failures.append(f"{oid}:MISSING_IMPLEMENTATION:{rel}")
        for token in symbols:
            if "#" not in token: failures.append(f"{oid}:MALFORMED_SYMBOL_REF:{token}"); continue
            rel,symbol=token.rsplit("#",1); path=root/rel
            if rel not in symbol_cache:
                try: symbol_cache[rel]=_defined_symbols(path) if path.is_file() else set()
                except Exception as exc: symbol_cache[rel]=set(); failures.append(f"{oid}:AST_PARSE_IMPLEMENTATION:{rel}:{type(exc).__name__}")
            if symbol not in symbol_cache[rel]: failures.append(f"{oid}:MISSING_IMPLEMENTATION_SYMBOL:{token}")
        for test_ref in tests:
            if "::" not in test_ref: failures.append(f"{oid}:MALFORMED_TEST_REF:{test_ref}"); continue
            rel,fn=test_ref.split("::",1); path=root/rel
            if rel not in test_cache:
                try: test_cache[rel]=_test_functions(path) if path.is_file() else set()
                except Exception as exc: test_cache[rel]=set(); failures.append(f"{oid}:AST_PARSE_TEST:{rel}:{type(exc).__name__}")
            if fn not in test_cache[rel]: failures.append(f"{oid}:MISSING_EXACT_TEST:{test_ref}")
        if row.get("disposition")!="IMPLEMENTED_AND_EXACT_TEST_MAPPED": failures.append(f"{oid}:NON_IMPLEMENTED_DISPOSITION")
    # Pin the source page/figure coordinate contract and Figure 4-3 page location.
    try:
        source=json.loads((root/"neowave-corpus/ch04_intermediary_observations.json").read_text(encoding="utf-8"))
        reg=ast.parse((root/"engine/milestone3/current_layer/neowave_ch4_series_registry.py").read_text(encoding="utf-8"))
        regvals={}
        for n in reg.body:
            if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
                try: regvals[n.targets[0].id]=ast.literal_eval(n.value)
                except Exception: pass
        if source.get("source_sha256")!=SOURCE_SHA256: failures.append("SOURCE_PDF_SHA256_MISMATCH")
        if source.get("page_range")!="4-1..4-12" or source.get("physical_pdf_pages")!=[172,183] or source.get("printed_footer_counters")!=[160,171]: failures.append("CHAPTER4_PAGE_COORDINATE_CONTRACT_MISMATCH")
        pmap=source.get("page_map") or []
        f43=next((p for p in pmap if p.get("chapter_page")=="4-2"),{})
        if f43.get("physical_pdf_page")!=173 or f43.get("printed_footer_counter")!=161: failures.append("FIGURE_4_3_PAGE_COORDINATE_MISMATCH")
        locator=regvals.get("SOURCE_LOCATOR",{})
        if locator.get("chapter_relative_page")!="4-2" or locator.get("physical_pdf_page")!=173 or locator.get("printed_footer")!="000161": failures.append("FIGURE_4_3_REGISTRY_LOCATOR_MISMATCH")
        if source.get("human_verified_all_pages") is not False: failures.append("HUMAN_VERIFICATION_SCOPE_MUST_NOT_BE_OVERCLAIMED")
    except Exception as exc: failures.append(f"SOURCE_PAGE_CONTRACT_READ:{type(exc).__name__}:{exc}")
    # Runtime authority and production bridge wiring are invariant checks.
    try:
        engine=(root/"engine/milestone3/NEOWAVE_CH4_INTERMEDIARY_OBSERVATIONS_ENGINE_V1.py").read_text(encoding="utf-8")
        bridge=(root/"engine/milestone3/NEOWAVE_CH4_CH3_HANDOFF_BRIDGE_V1.py").read_text(encoding="utf-8")
        fullstack=(root/"engine/milestone3/NEOWAVE_V4_14_FULLSTACK_RUNTIME.py").read_text(encoding="utf-8")
        if "final_lock_grant_authority':False" not in engine or "final_lock_veto_authority':False" not in engine or "'final_lock_permitted':False" not in engine: failures.append("CH4_AUTHORITY_NOT_EXPLICITLY_NON_GATING")
        if "build_evaluator_candidates" not in fullstack or "evaluate_candidates(_cands4)" not in fullstack: failures.append("CH3_TO_CH4_PRODUCTION_BRIDGE_NOT_WIRED")
        if "chapter4_grouping_handoff" not in bridge or "chapter4_standard_series_scan" not in bridge: failures.append("BOTH_CH3_CH4_BRANCHES_NOT_CONSUMED")
        if "CH4_CH3_HANDOFF_REJECTION_REQUIRES_RECONCILIATION" not in fullstack: failures.append("PRODUCTION_PATH_MAY_SILENTLY_DROP_REJECTIONS")
        if "CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED" not in engine: failures.append("SOURCE_REF_ASSURANCE_BOUNDARY_MISSING")
        if "def ordered_chapter_gate_failures(" not in fullstack or "candidate_evidence_gate_pass" not in fullstack:
            failures.append("CH4_REQUIRED_EVIDENCE_GATE_MUST_NOT_REQUIRE_CH4_FINAL_LOCK_PERMISSION")
    except Exception as exc: failures.append(f"PRODUCTION_WIRING_READ:{type(exc).__name__}:{exc}")
    return {"engine":ENGINE_VERSION,"source_sha256":SOURCE_SHA256,
      "status":"PASS" if not failures else "FAIL","obligation_count":len(obligation_rows),
      "implemented_and_test_mapped":sum(1 for x in obligation_rows if x.get("disposition")=="IMPLEMENTED_AND_EXACT_TEST_MAPPED"),
      "missing_or_failed":failures,"page_scope":{"chapter_pages":"4-1..4-12","physical_pdf_pages":[172,183],"printed_footer_counters":[160,171],"figure_4_3_physical_pdf_page":173,"human_verified_all_pages":False},
      "authority":{"canonical_selection":"NONE","structural_mutation_allowed":False,"certification_authority":"NONE","final_lock_grant_authority":False,"final_lock_veto_authority":False},
      "assurance":"CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED"}

if __name__ == "__main__":
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument("--root",default=str(Path(__file__).resolve().parents[3])); ap.add_argument("--output")
    args=ap.parse_args(); result=run_audit(args.root); raw=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.output: Path(args.output).write_text(raw,encoding="utf-8")
    print(raw,end="")
    raise SystemExit(0 if result["status"]=="PASS" else 1)
