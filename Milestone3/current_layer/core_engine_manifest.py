from __future__ import annotations
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parent.parent
CORE_ENGINES = {
 3:'NEOWAVE_CH3_PRELIMINARY_ANALYSIS_ENGINE_V1.py',
 4:'NEOWAVE_CH4_INTERMEDIARY_OBSERVATIONS_ENGINE_V1.py',
 5:'NEOWAVE_CH5_CENTRAL_CONSIDERATIONS_ENGINE_V1.py',
 6:'NEOWAVE_CH6_POST_CONSTRUCTIVE_RULES_ENGINE_V1.py',
 7:'NEOWAVE_CH7_CONCLUSIONS_ENGINE_V1.py',
 8:'NEOWAVE_CH8_COMPLEX_POLYWAVES_ENGINE_V1.py',
 9:'NEOWAVE_CH9_BASIC_NEELY_EXTENSIONS_ENGINE_V2.py',
10:'NEOWAVE_CH10_ADVANCED_LOGIC_ENGINE_V1.py',
11:'NEOWAVE_CH11_ADVANCED_PROGRESS_LABEL_ENGINE_V1.py',
12:'NEOWAVE_CH12_SOURCE_TIGHTENING_ENGINE_V2.py',
}

def manifest():
    out={}
    for ch,name in CORE_ENGINES.items():
        p=ROOT/name
        out[str(ch)]={"file":name,"exists":p.is_file(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None}
    return out

def assert_complete():
    m=manifest(); missing=[ch for ch,v in m.items() if not v['exists']]
    if missing: raise AssertionError(f'Missing Master-Bible engines: {missing}')
    return m
