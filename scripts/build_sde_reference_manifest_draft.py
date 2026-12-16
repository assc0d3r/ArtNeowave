#!/usr/bin/env python3
"""Build a PENDING_APPROVAL SDE reference manifest; never grants approval."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'engine' / 'milestone3'), str(ROOT / 'engine' / 'milestone3' / 'current_layer')]
from run_neowave_3_3_76_integration import load_research_frames
from engine.milestone3.current_layer.neowave_sde_reference_benchmark import build_reference_manifest_draft


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data-dir', required=True)
    ap.add_argument('--annotations-csv', required=True)
    ap.add_argument('--output-json', required=True)
    ap.add_argument('--instrument', default='NSE:NIFTY 50')
    args = ap.parse_args()
    frames, _, _ = load_research_frames(Path(args.data_dir).resolve())
    annotation_path = Path(args.annotations_csv).resolve()
    rows = pd.read_csv(annotation_path).to_dict(orient='records')
    manifest = build_reference_manifest_draft(rows=rows, frames=frames, instrument=args.instrument)
    manifest['annotation_source_file_sha256'] = __import__('hashlib').sha256(annotation_path.read_bytes()).hexdigest()
    output = Path(args.output_json).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'status': manifest['status'], 'reference_row_count': manifest['reference_row_count'],
        'draft_annotation_sha256': manifest['annotation_sha256'],
        'source_dataset_sha256': manifest['source_dataset_sha256'],
        'blockers': manifest['draft_validation_blockers'], 'output': str(output)}))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
