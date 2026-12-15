#!/usr/bin/env python3
"""NEOWAVE Chapter-6 Post-Constructive Rules of Logic engine.

Source: Master Bible Chapter 6, printed pages 6-1..6-7, 513-page PDF physical pages 253-259.
SHA-256: 2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585

The engine evaluates post-constructive behavior only. It never creates or mutates
wave endpoints, degrees, pattern families, or structural labels.
"""
from __future__ import annotations
import datetime as dt
import hashlib, json, math, re
from typing import Any, Dict, Mapping, Optional

ENGINE_VERSION='CH6-PCL-2.0-EXHAUSTIVE-SOURCE-PARITY-CLOSURE'
SOURCE_AUTHORITY={
    'authority':'MASTER_BIBLE_CHAPTER_6_POST_CONSTRUCTIVE_RULES_OF_LOGIC',
    'pdf_sha256':'2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585',
    'raw_pdf_pages':513,'physical_pdf_pages':[253,259],'printed_pages':'6-1..6-7',
}
SECTIONS={
    'IMPULSIONS':[253,255],'CORRECTIONS':[255,257],'TRIANGLES':[256,258],
    'RUNNING_CORRECTION':[259],
}
PAGE_MAP_STATUS='SECTION_SPANS_VERIFIED_AGAINST_PINNED_PDF'
SUPPORTED_FAMILIES=frozenset({
    'IMPULSE','STANDARD_IMPULSE','IMPULSION','TRENDING_IMPULSE','TERMINAL','TERMINAL_IMPULSE','TERMINAL_IMPULSION','MOTIVE',
    'FLAT','ZIGZAG','DOUBLE_ZIGZAG','TRIPLE_ZIGZAG','DOUBLE_COMBINATION','TRIPLE_COMBINATION',
    'COMMON','IRREGULAR','IRREGULAR_FAILURE','B_FAILURE','C_FAILURE','RUNNING_CORRECTION',
    'DOUBLE_THREE_RUNNING_CORRECTION','TRIPLE_THREE_RUNNING_CORRECTION','CORRECTION',
    'TRIANGLE_CONTRACTING','CONTRACTING_TRIANGLE','TRIANGLE_EXPANDING','EXPANDING_TRIANGLE','TRIANGLE',
    'NEUTRAL_TRIANGLE','TRIANGLE_NEUTRAL',
})
RULE_IDS={
    'IMPULSE_STAGE1':'CH6-I-S1-2_4-BREAK-TIME',
    'IMPULSE_STAGE2':'CH6-I-S2-RETRACE-MATRIX',
    'IMPULSE_W1X':'CH6-I-W1X-RETRACE',
    'IMPULSE_W3X':'CH6-I-W3X-RETRACE',
    'IMPULSE_W5X':'CH6-I-W5X-61_8',
    'IMPULSE_W5_FAILURE':'CH6-I-W5-FAILURE-FULL-RETRACE',
    'CORRECTION_STAGE_ROUTING':'CH6-C-STAGE-ROUTING',
    'CORRECTION_STAGE_ORDER':'CH6-C-CONFIRMATION-STAGE-ORDER',
    'CORRECTION_B_SHORT':'CH6-C-BSHORT-0B-BREAK-FIRST',
    'CORRECTION_B_SHORT_STAGE2':'CH6-C-BSHORT-C-RETRACE-SECOND',
    'CORRECTION_B_LONG':'CH6-C-BLONG-C-RETRACE-FIRST',
    'CORRECTION_B_LONG_STAGE2':'CH6-C-BLONG-0B-BREAK-SECOND',
    'TRIANGLE_EXPANDING':'CH6-T-EXPANDING-NONCONFIRMATION',
    'TRIANGLE_CONTRACTING_STAGE1':'CH6-T-CONTRACTING-BD-BREAK',
    'TRIANGLE_CONTRACTING_STAGE2':'CH6-T-CONTRACTING-THRUST-TIME',
    'RUNNING_1618':'CH6-GENERAL-RUNNING-CORRECTION-161_8',
    'REASSESSMENT':'CH6-REASSESSMENT-RETURN-TO-CH3',
}

def _hash(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False,default=str).encode()).hexdigest()


def _candidate_evidence_sha256(value):
    payload=json.dumps(value,sort_keys=True,separators=(",",":"),default=str,allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def _norm(x): return str(x or '').upper().strip().replace('-','_').replace(' ','_')
def _f(x):
    try:
        y=float(x); return y if math.isfinite(y) else None
    except Exception:return None

def _endpoint_label(value):
    """Normalize an explicitly named endpoint role; never infer role from list position."""
    label=_norm(value).replace('WAVE_','').replace('_ENDPOINT','').replace('_TERMINATION','').replace('_END','')
    if label in ('O','ORIGIN','START','BEGIN','ZERO','WAVE_ZERO'):
        return '0'
    return label

def _endpoint_aliases(k):
    role=_endpoint_label(k)
    aliases={role}
    if role=='0':
        aliases.update({'O','ORIGIN','START','BEGIN','ZERO','WAVE_0','WAVE_ZERO','START_POINT'})
    elif role in ('A','B','C','D','E'):
        aliases.update({f'WAVE_{role}',f'{role}_END',f'WAVE_{role}_END',f'{role}_TERMINATION',f'WAVE_{role}_TERMINATION'})
    return aliases

def _ep(c,k):
    """Resolve a uniquely labelled endpoint from mapping or labelled sequence."""
    e=c.get('endpoints') or {}
    aliases=_endpoint_aliases(k)
    if isinstance(e,Mapping):
        # Resolve all matching role labels together: duplicate aliases are
        # ambiguous even when one happens to match the caller's spelling.
        matches=[value for key,value in e.items() if _endpoint_label(key) in aliases and value is not None]
    elif isinstance(e,(list,tuple)):
        matches=[]
        for point in e:
            if not isinstance(point,Mapping):
                continue
            labels=[point.get(field) for field in ('endpoint_role','label','role','pivot_role','wave_label','wave_id')]
            if any(label is not None and _endpoint_label(label) in aliases for label in labels):
                matches.append(point)
    else:
        return None
    # Duplicate role labels are ambiguous; do not pick the first.
    if len(matches)!=1:
        return None
    return matches[0]

def _price(p):
    if isinstance(p,Mapping):return _f(p.get('price',p.get('y')))
    return None

def _idx(p):
    if isinstance(p,Mapping):return _f(p.get('index',p.get('bar_index',p.get('x'))))
    return None

def _dur(a,b):
    x,y=_idx(a),_idx(b);return None if x is None or y is None else abs(y-x)

def _dist(a,b):
    x,y=_price(a),_price(b);return None if x is None or y is None else abs(y-x)

def _frac(v):
    x=_f(v)
    if x is None:return None
    return x/100 if abs(x)>3.5 else x

def _pred(v, pending=False):
    if v is None:return 'PENDING' if pending else 'UNTESTABLE'
    return 'PASS' if bool(v) else 'FAIL'

def _row(rule_id,result,evidence,severity='HARD',note=None):
    rid=str(rule_id)
    if rid.startswith('CH6-I-S1'):
        pages=[253]; printed='6-1'
    elif rid.startswith('CH6-I-W1X') or rid.startswith('CH6-I-W3X') or rid.startswith('CH6-I-W5X') or rid.startswith('CH6-I-W5-'):
        pages=[254,255] if 'FAILURE' in rid else [254]; printed='6-2..6-3' if 'FAILURE' in rid else '6-2'
    elif rid.startswith('CH6-C-BSHORT') or rid.startswith('CH6-C-STAGE') or rid.startswith('CH6-C-COMPLEX'):
        pages=[255]; printed='6-3'
    elif rid.startswith('CH6-C-BLONG'):
        pages=[256]; printed='6-4'
    elif rid.startswith('CH6-T-EXPANDING'):
        pages=[256,257]; printed='6-4..6-5'
    elif rid.startswith('CH6-T-CONTRACTING'):
        pages=[257,258]; printed='6-5..6-6'
    elif rid.startswith('CH6-GENERAL') or rid.startswith('CH6-G-RUNNING'):
        pages=[259]; printed='6-7'
    else:
        pages=[253,259]; printed='6-1..6-7'
    r={'rule_id':rule_id,'result':result,'severity':severity,'evidence':evidence,'source':{'authority':SOURCE_AUTHORITY['authority'],'pdf_pages':pages,'printed_pages':printed,'page_map_status':PAGE_MAP_STATUS}}
    if note:r['note']=note
    return r

def _extension(c):
    ext=_norm(c.get('extension',c.get('extended_wave')))
    return ext.replace('WAVE_','').replace('EXTENSION','').strip('_')


_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_OBSERVATION_TIMEFRAMES = frozenset({'5M','15M','30M','1H','3H','1D','1W','1M'})


def _endpoint_fingerprint(candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Canonical candidate/pivot coordinates used to bind a post-pattern path."""
    rows = []
    for role in ('0','1','2','3','4','5','A','B','C','D','E'):
        point = _ep(candidate, role)
        if not isinstance(point, Mapping):
            continue
        rows.append({
            'role': role,
            'pivot_id': point.get('pivot_id'),
            'index': _idx(point),
            'timestamp': point.get('timestamp'),
            'price': _price(point),
        })
    return rows


def _endpoint_fingerprint_is_usable(rows):
    if not rows or not all(
        isinstance(row.get('pivot_id'), str) and row.get('pivot_id').strip()
        and row.get('index') is not None and row.get('price') is not None
        for row in rows
    ):
        return False
    pivot_ids=[row['pivot_id'] for row in rows]
    return len(pivot_ids) == len(set(pivot_ids))


def _nested_candidate_compact(candidate):
    if not isinstance(candidate, Mapping):
        return None
    return {
        'candidate_id': candidate.get('candidate_id'),
        'parent_candidate_id': candidate.get('parent_candidate_id'),
        'candidate_role': candidate.get('candidate_role'),
        'parent_chapter5_immutable_identity_sha256': candidate.get('parent_chapter5_immutable_identity_sha256'),
        'chapter5_immutable_identity_sha256': candidate.get('chapter5_immutable_identity_sha256'),
        'chapter5_specialist_identity_sha256': (candidate.get('chapter5_specialist_evidence') or {}).get('immutable_identity_sha256')
            if isinstance(candidate.get('chapter5_specialist_evidence'), Mapping) else None,
        'ch3_ch4_ch5_candidate_identity_sha256': candidate.get('ch3_ch4_ch5_candidate_identity_sha256'),
        'parent_ch3_ch4_ch5_candidate_identity_sha256': candidate.get('parent_ch3_ch4_ch5_candidate_identity_sha256'),
        'declared_parent_ch3_ch4_ch5_candidate_identity_sha256': candidate.get('declared_parent_ch3_ch4_ch5_candidate_identity_sha256'),
        'timeframe': candidate.get('timeframe'),
        'degree': candidate.get('degree', candidate.get('degree_label')),
        'pattern_family': _norm(candidate.get('pattern_family', candidate.get('family'))),
        'pattern_complete': candidate.get('pattern_complete'),
        'endpoints': _endpoint_fingerprint(candidate),
        'wave5_extreme_pivot': candidate.get('wave5_extreme_pivot'),
        'subdivision_start_pivot': candidate.get('subdivision_start_pivot'),
        'subdivision_end_pivot': candidate.get('subdivision_end_pivot'),
    }


def _nested_candidate_lineage_fingerprint(candidate):
    post = candidate.get('post_pattern') if isinstance(candidate.get('post_pattern'), Mapping) else {}
    source_ch4 = candidate.get('source_ch4_candidate') or candidate.get('original_ch4_candidate')
    if not isinstance(source_ch4, Mapping):
        evidence = candidate.get('chapter5_specialist_evidence')
        construction = evidence.get('construction') if isinstance(evidence, Mapping) else None
        source_ch4 = construction.get('source_ch4_candidate') if isinstance(construction, Mapping) else None
    preceding = candidate.get('preceding_wave_group')
    preceding_compact = None
    if isinstance(preceding, Mapping):
        preceding_compact = {
            'candidate_id': preceding.get('candidate_id'),
            'parent_candidate_id': preceding.get('parent_candidate_id'),
            'candidate_role': preceding.get('candidate_role'),
            'timeframe': preceding.get('timeframe'),
            'degree': preceding.get('degree', preceding.get('degree_label')),
            'source_record_sha256': preceding.get('source_record_sha256'),
            'start_pivot': preceding.get('start_pivot'),
            'end_pivot': preceding.get('end_pivot'),
        }
    return {
        'parent_ch5_identity': candidate.get('chapter5_immutable_identity_sha256'),
        'parent_ch5_specialist_identity': (candidate.get('chapter5_specialist_evidence') or {}).get('immutable_identity_sha256')
            if isinstance(candidate.get('chapter5_specialist_evidence'), Mapping) else None,
        'child_candidate_ids': sorted(map(str, candidate.get('child_candidate_ids') or [])),
        'source_ch4_candidate': dict(source_ch4) if isinstance(source_ch4, Mapping) else None,
        'preceding_wave_group': preceding_compact,
        'terminal_wave5_subdivision_candidate': _nested_candidate_compact(candidate.get('terminal_wave5_subdivision_candidate')),
        'terminal_wave5_subdivision_candidates': [_nested_candidate_compact(x) for x in (candidate.get('terminal_wave5_subdivision_candidates') or [])],
        'terminal_standard_child_candidate': _nested_candidate_compact(candidate.get('terminal_standard_child_candidate')),
        'terminal_standard_child_candidates': [_nested_candidate_compact(x) for x in (candidate.get('terminal_standard_child_candidates') or [])],
        'following_thrust_candidate': _nested_candidate_compact(post.get('following_thrust_candidate')),
        'following_thrust_candidates': [_nested_candidate_compact(x) for x in (post.get('following_thrust_candidates') or [])],
        'following_impulse_candidate': _nested_candidate_compact(post.get('following_impulse_candidate')),
        'following_impulse_candidates': [_nested_candidate_compact(x) for x in (post.get('following_impulse_candidates') or [])],
    }


def _structural_candidate_fingerprint(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Bind observed bars to the exact declared candidate branch and pivot set.

    This protects against mutation between binding and evaluation. It does not
    authenticate who created the candidate; that authority remains an upstream
    CH3/CH5 governance responsibility and cannot be conferred by this digest.
    """
    return {
        'candidate_id': str(candidate.get('candidate_id') or '').strip(),
        'pattern_family': _norm(candidate.get('pattern_family', candidate.get('family'))),
        'extension': _extension(candidate),
        'triangle_mode': _norm(candidate.get('triangle_mode')),
        'degree': candidate.get('degree', candidate.get('degree_label')),
        'larger_degree_position': _norm(candidate.get('larger_degree_position')) or None,
        'chapter5_immutable_identity_sha256': candidate.get('chapter5_immutable_identity_sha256'),
        'chapter5_specialist_identity_sha256': (candidate.get('chapter5_specialist_evidence') or {}).get('immutable_identity_sha256')
            if isinstance(candidate.get('chapter5_specialist_evidence'), Mapping) else None,
        'ch3_ch4_ch5_candidate_identity_sha256': candidate.get('ch3_ch4_ch5_candidate_identity_sha256'),
        'parent_ch3_ch4_ch5_candidate_identity_sha256': candidate.get('parent_ch3_ch4_ch5_candidate_identity_sha256'),
        'ch3_handoff_provenance_sha256': _hash(candidate.get('ch3_handoff_provenance')) if isinstance(candidate.get('ch3_handoff_provenance'), Mapping) else None,
        'pattern_complete_claim': candidate.get('pattern_complete'),
        'is_complex_correction_claim': candidate.get('is_complex_correction'),
        'endpoints': _endpoint_fingerprint(candidate),
    }


def _normalise_observed_bars(bars: Any) -> Optional[list[dict[str, Any]]]:
    """Validate raw OHLC observations; do not consume asserted event booleans."""
    if not isinstance(bars, (list, tuple)) or not bars:
        return None
    normalized = []
    previous_index = None
    previous_timestamp = None
    for raw in bars:
        if not isinstance(raw, Mapping):
            return None
        index = _f(raw.get('bar_index', raw.get('index')))
        timestamp = raw.get('timestamp_utc', raw.get('timestamp'))
        o, h, l, cl = (_f(raw.get(k)) for k in ('open','high','low','close'))
        if index is None or not float(index).is_integer() or not isinstance(timestamp, str) or not timestamp.strip():
            return None
        try:
            parsed_timestamp=dt.datetime.fromisoformat(timestamp.strip().replace('Z','+00:00'))
            if parsed_timestamp.tzinfo is None:
                return None
            timestamp=parsed_timestamp.astimezone(dt.timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
        except (TypeError,ValueError,OverflowError):
            return None
        if None in (o,h,l,cl) or h < l or h < max(o,cl) or l > min(o,cl):
            return None
        if previous_index is not None and index <= previous_index:
            return None
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            return None
        normalized.append({
            'bar_index': index, 'timestamp_utc': timestamp,
            'open': o, 'high': h, 'low': l, 'close': cl,
        })
        previous_index, previous_timestamp = index, timestamp
    return normalized


def bind_observed_ohlc_path(candidate: Mapping[str, Any], bars: Any, *,
                            source_file_sha256: str, mda_ledger_sha256: str,
                            timeframe: str) -> dict[str, Any]:
    """Create a content binding for raw OHLC observations.

    This binds the path to candidate endpoints and the named MDA source/ledger
    digests. It is not a provider signature or canonical-admission certificate;
    MDA-2.1 authority checks remain a separate prerequisite.
    """
    if not isinstance(candidate, Mapping):
        raise TypeError('candidate must be a mapping')
    if not str(candidate.get('candidate_id') or '').strip():
        raise ValueError('OBSERVED_OHLC_CANDIDATE_ID_MISSING')
    pivots = _endpoint_fingerprint(candidate)
    structure_fingerprint = _structural_candidate_fingerprint(candidate)
    if not _endpoint_fingerprint_is_usable(pivots):
        raise ValueError('OBSERVED_OHLC_PIVOT_IDENTITY_INCOMPLETE')
    normal = _normalise_observed_bars(bars)
    if normal is None:
        raise ValueError('OBSERVED_OHLC_PATH_INVALID')
    source_hash = str(source_file_sha256 or '').lower()
    ledger_hash = str(mda_ledger_sha256 or '').lower()
    tf = str(timeframe or '').upper()
    if not _SHA256_RE.fullmatch(source_hash) or not _SHA256_RE.fullmatch(ledger_hash):
        raise ValueError('OBSERVED_OHLC_SOURCE_DIGEST_INVALID')
    if tf not in _OBSERVATION_TIMEFRAMES:
        raise ValueError('OBSERVED_OHLC_TIMEFRAME_INVALID')
    return {
        'schema': 'CH6_OBSERVED_OHLC_BINDING_V3',
        'candidate_id': candidate.get('candidate_id'),
        'candidate_pivots_sha256': _hash(pivots),
        'structural_candidate_sha256': _hash(structure_fingerprint),
        'nested_candidate_lineage_sha256': _hash(_nested_candidate_lineage_fingerprint(candidate)),
        'observed_path_sha256': _hash(normal),
        'declared_source_file_sha256': source_hash,
        'declared_mda_ledger_sha256': ledger_hash,
        'timeframe': tf,
        'bar_count': len(normal),
        'first_bar_index': normal[0]['bar_index'],
        'last_bar_index': normal[-1]['bar_index'],
        'measurement_authority': 'CONTENT_BOUND_NONCANONICAL_INPUT',
    }


def _observed_path(candidate: Mapping[str, Any], post: Mapping[str, Any]):
    normal = _normalise_observed_bars(post.get('observed_ohlc_path'))
    binding = post.get('observed_path_binding')
    pivots = _endpoint_fingerprint(candidate)
    structure_fingerprint = _structural_candidate_fingerprint(candidate)
    if not str(candidate.get('candidate_id') or '').strip():
        return None, {'status': 'INVALID', 'reason': 'CANDIDATE_ID_MISSING'}
    if not _endpoint_fingerprint_is_usable(pivots):
        return None, {'status': 'INVALID', 'reason': 'CANDIDATE_PIVOT_IDENTITY_INCOMPLETE'}
    if normal is None or not isinstance(binding, Mapping):
        return None, {'status': 'MISSING', 'reason': 'OBSERVED_OHLC_PATH_OR_BINDING_MISSING'}
    source_hash = str(binding.get('declared_source_file_sha256') or '').lower()
    ledger_hash = str(binding.get('declared_mda_ledger_sha256') or '').lower()
    tf = str(binding.get('timeframe') or '').upper()
    upstream_identity = validate_ch3_ch4_ch5_identity(candidate)
    require_upstream = candidate.get('candidate_origin') in {'CH3_CH4_CH5_SPECIALIST_BRANCH', 'CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE'}
    checks = {
        'upstream_ch3_ch4_ch5_identity': (upstream_identity.get('valid') is True) if require_upstream else True,
        'parent_ch3_ch4_ch5_identity': (candidate.get('parent_ch3_ch4_ch5_candidate_identity_sha256') == candidate.get('declared_parent_ch3_ch4_ch5_candidate_identity_sha256')) if candidate.get('declared_parent_ch3_ch4_ch5_candidate_identity_sha256') else True,
        'schema': binding.get('schema') == 'CH6_OBSERVED_OHLC_BINDING_V3',
        'candidate_id': binding.get('candidate_id') == candidate.get('candidate_id'),
        'candidate_pivots_sha256': binding.get('candidate_pivots_sha256') == _hash(pivots),
        'structural_candidate_sha256': binding.get('structural_candidate_sha256') == _hash(structure_fingerprint),
        'nested_candidate_lineage_sha256': binding.get('nested_candidate_lineage_sha256') == _hash(_nested_candidate_lineage_fingerprint(candidate)),
        'observed_path_sha256': binding.get('observed_path_sha256') == _hash(normal),
        'declared_source_file_sha256_format': bool(_SHA256_RE.fullmatch(source_hash)),
        'declared_mda_ledger_sha256_format': bool(_SHA256_RE.fullmatch(ledger_hash)),
        'timeframe': tf in _OBSERVATION_TIMEFRAMES,
        'bar_count': binding.get('bar_count') == len(normal),
        'first_bar_index': binding.get('first_bar_index') == normal[0]['bar_index'],
        'last_bar_index': binding.get('last_bar_index') == normal[-1]['bar_index'],
    }
    failed = sorted(k for k,v in checks.items() if not v)
    if failed:
        return None, {'status': 'INVALID', 'reason': 'OBSERVED_PATH_BINDING_MISMATCH', 'failed_checks': failed}
    return normal, {
        'status': 'CONTENT_BOUND_NONCANONICAL',
        'declared_source_file_sha256': source_hash,
        'declared_mda_ledger_sha256': ledger_hash, 'timeframe': tf,
        'source_identity_verification': 'NOT_PERFORMED_BY_CH6',
        'mda_authority_verification': 'DEFERRED_TO_MDA_ADMISSION_GATE',
        'observed_path_sha256': _hash(normal),
        'candidate_pivots_sha256': _hash(pivots),
        'structural_candidate_sha256': _hash(structure_fingerprint),
        'bar_count': len(normal),
        'first_bar_index': normal[0]['bar_index'],
        'last_bar_index': normal[-1]['bar_index'],
        'measurement_authority': 'CONTENT_BOUND_NONCANONICAL_INPUT',
    }


def _first_level_touch(bars, start_point, level, direction):
    start = _idx(start_point); target = _f(level)
    if bars is None or start is None or target is None or direction not in ('UP','DOWN'):
        return None
    for bar in bars:
        if bar['bar_index'] <= start:
            continue
        touched = bar['high'] >= target if direction == 'UP' else bar['low'] <= target
        if touched:
            return {'time': bar['bar_index']-start, 'bar_index': bar['bar_index'], 'timestamp_utc': bar['timestamp_utc'], 'level': target}
    return None


def _first_level_beyond(bars, start_point, level, direction):
    """Measure a strict beyond-level event; equality/touch is not beyond."""
    start = _idx(start_point); target = _f(level)
    if bars is None or start is None or target is None or direction not in ('UP', 'DOWN'):
        return None
    for bar in bars:
        if bar['bar_index'] <= start:
            continue
        breached = bar['high'] > target if direction == 'UP' else bar['low'] < target
        if breached:
            return {'time': bar['bar_index']-start, 'bar_index': bar['bar_index'],
                    'timestamp_utc': bar['timestamp_utc'], 'level': target,
                    'strict_beyond': True, 'direction': direction}
    return None


def _first_trendline_break(bars, start_point, anchor_a, anchor_b, break_side):
    start = _idx(start_point)
    ax, ay, bx, by = _idx(anchor_a), _price(anchor_a), _idx(anchor_b), _price(anchor_b)
    if (bars is None or None in (start,ax,ay,bx,by) or bx <= ax
            or start < bx or break_side not in ('ABOVE','BELOW')):
        return None
    for bar in bars:
        x = bar['bar_index']
        if x <= start:
            continue
        line = ay + (by-ay) * ((x-ax)/(bx-ax))
        crossed = bar['high'] > line if break_side == 'ABOVE' else bar['low'] < line
        if crossed:
            return {'time': x-start, 'bar_index': x, 'timestamp_utc': bar['timestamp_utc'], 'line_price': line, 'break_side': break_side}
    return None


def _measure_wave5_retracement(candidate, bars):
    p0,p4,p5 = _ep(candidate,'0'),_ep(candidate,4),_ep(candidate,5)
    if bars is None or any(p is None for p in (p0,p4,p5)):
        return None
    p0v,p4v,p5v = _price(p0),_price(p4),_price(p5)
    start = _idx(p5); duration = abs(p5v-p4v) if None not in (p4v,p5v) else None
    x0, x4 = _idx(p0), _idx(p4)
    if (None in (p0v,p4v,p5v,start,x0,x4) or not duration or duration <= 0
            or not (x0 < x4 < start) or p5v == p0v):
        return None
    up = p5v > p0v
    if (up and p5v <= p4v) or (not up and p5v >= p4v):
        return None
    post = [b for b in bars if b['bar_index'] > start]
    if not post:
        return None
    adverse = min((b['low'] for b in post), default=p5v) if up else max((b['high'] for b in post), default=p5v)
    retrace_distance = max(0.0, p5v-adverse) if up else max(0.0, adverse-p5v)
    ratio = retrace_distance/duration
    threshold = p5v-0.618*duration if up else p5v+0.618*duration
    threshold_hit = _first_level_touch(bars,p5,threshold,'DOWN' if up else 'UP')
    full_hit = _first_level_touch(bars,p5,p4v,'DOWN' if up else 'UP')
    new_extreme = None
    for bar in post:
        beyond = bar['high'] > p5v if up else bar['low'] < p5v
        if beyond:
            new_extreme = {'bar_index':bar['bar_index'],'timestamp_utc':bar['timestamp_utc']}; break
    new_before_full = None
    if full_hit is not None and new_extreme is not None:
        new_before_full = new_extreme['bar_index'] < full_hit['bar_index']
        if new_extreme['bar_index'] == full_hit['bar_index']:
            new_before_full = None
    elif full_hit is not None:
        new_before_full = False
    impulse_full = _first_level_touch(bars,p5,p0v,'DOWN' if up else 'UP')
    new_before_impulse_full = None
    if impulse_full is not None and new_extreme is not None:
        new_before_impulse_full = new_extreme['bar_index'] < impulse_full['bar_index']
        if new_extreme['bar_index'] == impulse_full['bar_index']:
            new_before_impulse_full = None
    elif impulse_full is not None:
        new_before_impulse_full = False
    return {
        'retracement_ratio':ratio,
        'retraces_at_least_61_8pct_of_wave5': ratio >= 0.618,
        'threshold_touch':threshold_hit,
        'wave5_complete_retrace': full_hit is not None,
        'wave5_complete_retrace_touch':full_hit,
        'impulse_complete_retrace':impulse_full is not None,
        'impulse_complete_retrace_touch':impulse_full,
        'new_extreme_before_wave5_retrace':new_before_full,
        'new_extreme_before_impulse_retrace':new_before_impulse_full,
        'new_extreme_touch':new_extreme,
        'adverse_extreme':adverse,
        'wave5_direction':'UP' if up else 'DOWN',
    }


def _measure_correction_events(candidate, bars):
    p0,pb,pc = _ep(candidate,'0'),_ep(candidate,'b'),_ep(candidate,'c')
    if bars is None or any(p is None for p in (p0,pb,pc)):
        return None
    origin,b,cend = _price(p0),_price(pb),_price(pc)
    x0, xb, xc = _idx(p0), _idx(pb), _idx(pc)
    if (None in (origin,b,cend,x0,xb,xc) or not (x0 < xb < xc)
            or cend == b):
        return None
    start = xc
    retrace = _first_level_touch(bars,pc,b,'UP' if cend < b else 'DOWN')
    # The confirming 0-B break is against the original 0-to-B slope,
    # not inferred from C's endpoint relative to the origin.
    # A descending 0-B line must be broken ABOVE; an ascending line BELOW.
    break_side = 'ABOVE' if b < origin else 'BELOW'
    line_break = _first_trendline_break(bars,pc,p0,pb,break_side)
    return {'time_to_retrace_c':None if retrace is None else retrace['time'],
            'c_retrace_touch':retrace,'time_to_break_0b':None if line_break is None else line_break['time'],
            'zero_b_break_touch':line_break,'c_duration':_dur(pb,pc)}


def _measure_expanding_triangle(candidate, bars):
    pd,pe = _ep(candidate,'d'),_ep(candidate,'e')
    if bars is None or pd is None or pe is None:
        return None
    d,e = _price(pd),_price(pe)
    x_d, x_e = _idx(pd), _idx(pe)
    e_duration = _dur(pd,pe)
    if (None in (d,e,x_d,x_e,e_duration) or not (x_d < x_e)
            or d == e or e_duration <= 0):
        return None
    touch = _first_level_touch(bars,pe,d,'DOWN' if e>d else 'UP')
    return {'e_completely_retraced':touch is not None,
            'e_retrace_observation':('RETRACED_WITHIN_SUPPLIED_WINDOW' if touch is not None
                                     else 'NOT_OBSERVED_WITHIN_SUPPLIED_WINDOW'),
            'time_to_complete_e_retrace':None if touch is None else touch['time'],
            'e_retrace_touch':touch,'wave_e_duration':e_duration,
            'observation_window_first_bar_index':bars[0]['bar_index'],
            'observation_window_last_bar_index':bars[-1]['bar_index'],
            'observation_window_bar_count':len(bars)}


def _explicit_alternative_set_id(candidate):
    # Never infer an alternative relationship from common geometry or family.
    for key in ('alternative_set_id', 'alternative_group_id', 'structural_alternative_set_id', 'hypothesis_set_id'):
        value = candidate.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _candidate_branch_descriptor(candidate):
    family = _norm(candidate.get('pattern_family', candidate.get('family')))
    mode = _norm(candidate.get('triangle_mode'))
    if 'CONTRACT' in mode: mode = 'CONTRACTING'
    elif 'EXPAND' in mode: mode = 'EXPANDING'
    elif 'NEUTRAL' in mode: mode = 'NEUTRAL'
    if family in ('TRIANGLE', 'TRIANGLE_CONTRACTING', 'CONTRACTING_TRIANGLE', 'TRIANGLE_EXPANDING',
                  'EXPANDING_TRIANGLE', 'NEUTRAL_TRIANGLE', 'TRIANGLE_NEUTRAL') and not mode:
        inferred = ('CONTRACTING' if 'CONTRACT' in family else 'EXPANDING' if 'EXPAND' in family
                    else 'NEUTRAL' if 'NEUTRAL' in family else '')
        valid_ch4, ch4 = _source_ch4_record_valid(candidate)
        source_subtype = _norm(ch4.get('triangle_subtype', ch4.get('subtype', ''))) if valid_ch4 else ''
        source_mode = ('NEUTRAL' if 'NEUTRAL' in source_subtype else 'CONTRACTING' if 'CONTRACT' in source_subtype
                       else 'EXPANDING' if 'EXPAND' in source_subtype else '')
        mode = inferred or source_mode
    if family in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE'):
        branch_kind = 'STANDARD_IMPULSE'
    elif family in ('TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION'):
        branch_kind = 'TERMINAL_IMPULSE'
    elif family in ('TRIANGLE_NEUTRAL', 'NEUTRAL_TRIANGLE') or mode == 'NEUTRAL':
        branch_kind = 'NEUTRAL_TRIANGLE'
    elif family in ('TRIANGLE_CONTRACTING', 'CONTRACTING_TRIANGLE') or mode == 'CONTRACTING':
        branch_kind = 'CONTRACTING_TRIANGLE'
    elif family in ('TRIANGLE_EXPANDING', 'EXPANDING_TRIANGLE') or mode == 'EXPANDING':
        branch_kind = 'EXPANDING_TRIANGLE'
    elif family in ('FLAT', 'ZIGZAG', 'DOUBLE_ZIGZAG', 'TRIPLE_ZIGZAG', 'DOUBLE_COMBINATION',
                    'TRIPLE_COMBINATION', 'COMMON', 'IRREGULAR', 'IRREGULAR_FAILURE',
                    'B_FAILURE', 'C_FAILURE', 'RUNNING_CORRECTION',
                    'DOUBLE_THREE_RUNNING_CORRECTION', 'TRIPLE_THREE_RUNNING_CORRECTION', 'CORRECTION'):
        branch_kind = 'CORRECTION:' + (family or 'UNSPECIFIED')
    else:
        branch_kind = 'UNRESOLVED:' + (family or 'EMPTY')
    return {
        'candidate_id': candidate.get('candidate_id'),
        'alternative_set_id': _explicit_alternative_set_id(candidate),
        'alternative_label': candidate.get('alternative_label'),
        'branch_kind': branch_kind,
        'pattern_family': family or None,
        'triangle_mode': mode or None,
        'extension': _extension(candidate) or None,
        'correction_variant': _norm(candidate.get('correction_variant')) or None,
        'candidate_role': candidate.get('candidate_role'),
        'parent_candidate_id': candidate.get('parent_candidate_id'),
        'timeframe': candidate.get('timeframe'),
        'degree': candidate.get('degree', candidate.get('degree_label')),
        'branch_identity_sha256': _hash(_structural_candidate_fingerprint(candidate)),
        'preservation_policy': 'KEEP_EACH_BRANCH_NO_DEDUPE_NO_RANK_NO_CANONICAL_SELECTION',
    }


def evaluate_candidate(candidate:Mapping[str,Any])->Dict[str,Any]:
    c=dict(candidate); fam=_norm(c.get('pattern_family',c.get('family')))
    post=c.get('post_pattern') if isinstance(c.get('post_pattern'),Mapping) else {}
    complete=c.get('pattern_complete') is True
    rows=[]; blockers=[]; holds=[]; reassessment=[]
    bars, path_binding = _observed_path(c,post)
    ignored_claims = sorted(k for k in post if k not in ('observed_ohlc_path','observed_path_binding'))
    structural_fingerprint=_structural_candidate_fingerprint(c)
    measurement_context={'observed_path':path_binding,'ignored_caller_claim_fields':ignored_claims,
                         'rule_authority':'ENDPOINT_AND_CONTENT_BOUND_OHLC_MEASUREMENTS_ONLY',
                         'structural_candidate_sha256':_hash(structural_fingerprint),
                         'structural_identity_authority':'UNVERIFIED_UPSTREAM_CANDIDATE',
                         'required_structural_authority':'SOURCE_BOUND_CH3_CH5_CANDIDATE',
                         'structural_identity_declarations':{
                             'pattern_family':structural_fingerprint['pattern_family'],
                             'extension':structural_fingerprint['extension'],
                             'triangle_mode':structural_fingerprint['triangle_mode'],
                             'degree':structural_fingerprint['degree'],
                             'pattern_complete_claim':structural_fingerprint['pattern_complete_claim'],
                         }}

    if fam in ('IMPULSE','STANDARD_IMPULSE','IMPULSION','TRENDING_IMPULSE','TERMINAL','TERMINAL_IMPULSE','TERMINAL_IMPULSION','MOTIVE'):
        p0,p2,p3,p4,p5=(_ep(c,x) for x in ('0',2,3,4,5))
        w5=_dur(p4,p5)
        up = _price(p5) is not None and _price(p0) is not None and _price(p5)>_price(p0)
        break_measure=_first_trendline_break(bars,p5,p2,p4,'BELOW' if up else 'ABOVE') if all(x is not None for x in (p0,p2,p4,p5)) else None
        s1=None if break_measure is None or w5 is None else break_measure['time']<=w5
        rows.append(_row(RULE_IDS['IMPULSE_STAGE1'],_pred(s1,complete),{
            'time_to_break_2_4_trendline':None if break_measure is None else break_measure['time'],
            'wave5_duration_from_endpoints':w5,'trendline_break_measurement':break_measure,
            'caller_time_to_break_2_4_trendline_ignored':post.get('time_to_break_2_4_trendline'),
            'caller_stage1_break_2_4_time_ignored':post.get('stage1_break_2_4_time'),
            'reassessment_alternatives': ([
                'WAVE5_MAY_BE_DEVELOPING_INTO_A_TERMINAL',
                'WAVE4_MAY_NOT_BE_COMPLETE',
                'IMPULSE_INTERPRETATION_MAY_BE_INCORRECT'
            ] if s1 is False else []),
            'progress_label_review_only_no_mutation': s1 is False,
            'measurement_source':'CONTENT_BOUND_NONCANONICAL_OHLC_PATH' if bars is not None else 'MISSING'},
            note='Caller-supplied elapsed-time or break Booleans are ignored. The first observed OHLC crossing of the 2-4 line is measured after pivot 5.'))
        if s1 is False:
            holds.append('IMPULSE_STAGE1_FAILED'); reassessment.append('TERMINAL_OR_WAVE4_OR_RECOUNT')

        ext=_extension(c)
        if ext in ('1','FIRST','1ST'):
            # Wave-4's internal price zone is not inferred from a caller Boolean or
            # the single 3/4 endpoints. It requires its own complete historical bar range.
            rows.append(_row(RULE_IDS['IMPULSE_W1X'],'UNTESTABLE',{
                'returns_to_wave4_zone':None,'caller_returns_to_wave4_zone_ignored':post.get('returns_to_wave4_zone'),
                'caller_moves_beyond_wave2_termination_ignored':post.get('moves_beyond_wave2_termination'),
                'required_evidence':'CANDIDATE_BOUND_WAVE4_INTERNAL_OHLC_ZONE'},severity='HARD'))
        elif ext in ('3','THIRD','3RD'):
            rows.append(_row(RULE_IDS['IMPULSE_W3X'],'UNTESTABLE',{
                'returns_to_wave4_zone':None,'caller_returns_to_wave4_zone_ignored':post.get('returns_to_wave4_zone'),
                'required_evidence':'CANDIDATE_BOUND_WAVE4_INTERNAL_OHLC_ZONE'},severity='HARD'))
        elif ext in ('5','FIFTH','5TH'):
            measured=_measure_wave5_retracement(c,bars)
            if measured is None:
                result='PENDING' if complete else 'UNTESTABLE'
                evidence={'retraces_at_least_61_8pct_of_wave5':None,'full_retrace':None,
                          'caller_retraces_at_least_61_8pct_ignored':post.get('retraces_at_least_61_8pct_of_wave5'),
                          'caller_full_retrace_ignored':post.get('next_same_degree_complete_retrace'),
                          'required_evidence':'CONTENT_BOUND_NONCANONICAL_POST_WAVE5_OHLC_PATH'}
            else:
                full=measured['wave5_complete_retrace']
                result='PASS' if measured['retraces_at_least_61_8pct_of_wave5'] and not full else 'FAIL' if not measured['retraces_at_least_61_8pct_of_wave5'] else 'UNTESTABLE'
                evidence={**measured,'caller_retraces_at_least_61_8pct_ignored':post.get('retraces_at_least_61_8pct_of_wave5'),
                          'caller_full_retrace_ignored':post.get('next_same_degree_complete_retrace')}
            rows.append(_row(RULE_IDS['IMPULSE_W5X'],result,evidence,severity='HARD',
                note='61.8% and full-retrace states are calculated from post-wave-5 OHLC bars; caller assertions are never authoritative.'))
            if measured and measured['wave5_complete_retrace']:
                reassessment.extend(['LARGER_5TH_EXTENSION_IMPULSE','C_WAVE_FLAT_OR_ZIGZAG'])
        else:
            supported_extensions=('1','FIRST','1ST','3','THIRD','3RD','5','FIFTH','5TH')
            extension_result='UNTESTABLE' if not ext else 'FAIL'
            rows.append(_row('CH6-I-EXTENSION-UNRESOLVED',extension_result,{'extension':ext or None,'supported_extensions':['1ST','3RD','5TH']},severity='HARD'))
            if ext and ext not in supported_extensions: reassessment.append('REASSESS_IMPULSE_EXTENSION_IDENTIFICATION')

        # Fifth-wave failure is determined only by measured endpoint lengths.
        failure=None
        if all(x is not None for x in (p3,p4,p5)):
            w5price=_dist(p4,p5); w4price=_dist(p3,p4)
            failure=None if w5price is None or w4price is None else w5price < w4price
        if failure:
            measured=_measure_wave5_retracement(c,bars)
            full=None if measured is None else measured['impulse_complete_retrace']
            newext=None if measured is None else measured['new_extreme_before_impulse_retrace']
            rr='PASS' if full is True and newext is False else 'FAIL' if full is False or newext is True else 'PENDING' if complete else 'UNTESTABLE'
            rows.append(_row(RULE_IDS['IMPULSE_W5_FAILURE'],rr,{
                'wave5_shorter_than_wave4':True,'wave5_price_length':_dist(p4,p5),'wave4_price_length':_dist(p3,p4),
                'impulse_fully_retraced_from_ohlc':full,'new_high_or_low_before_full_retrace_from_ohlc':newext,
                'caller_wave5_failure_ignored':post.get('wave5_failure'),
                'caller_impulse_fully_retraced_ignored':post.get('impulse_fully_retraced'),
                'caller_new_high_or_low_before_full_retrace_ignored':post.get('new_high_or_low_before_full_retrace'),
                'measurement_source':'CONTENT_BOUND_NONCANONICAL_OHLC_PATH' if measured else 'MISSING'},severity='HARD'))
            if rr=='FAIL': reassessment.append('RETURN_TO_CHAPTER_3_IDENTIFICATION')

    elif fam in ('FLAT','ZIGZAG','DOUBLE_ZIGZAG','TRIPLE_ZIGZAG','DOUBLE_COMBINATION','TRIPLE_COMBINATION','COMMON','IRREGULAR','IRREGULAR_FAILURE','B_FAILURE','C_FAILURE','RUNNING_CORRECTION','DOUBLE_THREE_RUNNING_CORRECTION','TRIPLE_THREE_RUNNING_CORRECTION','CORRECTION'):
        origin,a,b,cend=_ep(c,'0'),_ep(c,'a'),_ep(c,'b'),_ep(c,'c')
        a_price_length=_dist(origin,a); b_price_length=_dist(a,b)
        b_to_a_ratio=None if a_price_length in (None,0) or b_price_length is None else b_price_length/a_price_length
        bshort=None if a_price_length is None or b_price_length is None or a_price_length<=0 or b_price_length<=0 or b_price_length==a_price_length else b_price_length<a_price_length
        measured=_measure_correction_events(c,bars)
        break_time=None if measured is None else measured['time_to_break_0b']
        retrace_time=None if measured is None else measured['time_to_retrace_c']
        c_duration=None if measured is None else measured['c_duration']
        break_event = None if measured is None else measured.get('zero_b_break_touch')
        retrace_event = None if measured is None else measured.get('c_retrace_touch')
        if bshort is True:
            expected_order = 'ZERO_B_BREAK_BEFORE_C_RETRACE'
        elif bshort is False:
            expected_order = 'C_RETRACE_BEFORE_ZERO_B_BREAK'
        else:
            expected_order = None
        if expected_order is None:
            order_result = 'UNTESTABLE'
            order_state = 'B_A_RELATIONSHIP_UNRESOLVED'
        elif measured is None:
            order_result = 'UNTESTABLE'
            order_state = 'OBSERVED_PATH_OR_EVENT_MEASUREMENT_MISSING'
        elif break_event is None or retrace_event is None:
            order_result = 'PENDING'
            order_state = 'BOTH_CONFIRMATION_EVENTS_NOT_YET_OBSERVED'
        elif break_event['bar_index'] == retrace_event['bar_index']:
            order_result = 'UNTESTABLE'
            order_state = 'SAME_BAR_ORDER_UNRESOLVED'
        else:
            observed_order = ('ZERO_B_BREAK_BEFORE_C_RETRACE'
                              if break_event['bar_index'] < retrace_event['bar_index']
                              else 'C_RETRACE_BEFORE_ZERO_B_BREAK')
            order_result = 'PASS' if observed_order == expected_order else 'FAIL'
            order_state = observed_order
        rows.append(_row(RULE_IDS['CORRECTION_STAGE_ORDER'], order_result, {
            'expected_order': expected_order, 'observed_order_or_state': order_state,
            'zero_b_break_event': break_event, 'c_retrace_event': retrace_event,
            'same_bar_order_inferred': False,
        }, severity='HARD', note='Two-stage confirmation must occur in the source-defined order; OHLC same-bar sequencing remains unresolved.'))
        if bshort is True:
            stage1=None if break_time is None or c_duration is None else break_time<=c_duration
            stage2=None if retrace_time is None or c_duration is None else retrace_time<=c_duration
            rows.append(_row(RULE_IDS['CORRECTION_B_SHORT'],_pred(stage1,complete),{
                'b_shorter_than_a':True,'a_price_length':a_price_length,'b_price_length':b_price_length,'b_to_a_ratio':b_to_a_ratio,
                'routing_basis':'WAVE_B_PRICE_LENGTH_VS_WAVE_A_PRICE_LENGTH','time_to_break_0b':break_time,'c_duration_from_endpoints':c_duration,
                'measurement':None if measured is None else measured['zero_b_break_touch'],
                'caller_time_to_break_0b_ignored':post.get('time_to_break_0b_trendline')},
                note='For B shorter than A, 0-B break is Stage 1; event time is derived from ordered OHLC bars.'))
            rows.append(_row(RULE_IDS['CORRECTION_B_SHORT_STAGE2'],_pred(stage2,complete),{
                'c_fully_retraced_in_time':stage2,'a_price_length':a_price_length,'b_price_length':b_price_length,'b_to_a_ratio':b_to_a_ratio,
                'routing_basis':'WAVE_B_PRICE_LENGTH_VS_WAVE_A_PRICE_LENGTH','time_to_retrace_c':retrace_time,'c_duration_from_endpoints':c_duration,
                'measurement':None if measured is None else measured['c_retrace_touch'],
                'caller_time_to_retrace_c_ignored':post.get('time_to_retrace_c')},
                note='Stage 2 follows Stage 1; full C retracement is a measured return to the B price.'))
        elif bshort is False:
            stage1=None if retrace_time is None or c_duration is None else retrace_time<=c_duration
            stage2=None if break_time is None or c_duration is None else break_time<=c_duration
            rows.append(_row(RULE_IDS['CORRECTION_B_LONG'],_pred(stage1,complete),{
                'b_longer_than_a':True,'a_price_length':a_price_length,'b_price_length':b_price_length,'b_to_a_ratio':b_to_a_ratio,
                'routing_basis':'WAVE_B_PRICE_LENGTH_VS_WAVE_A_PRICE_LENGTH','time_to_retrace_c':retrace_time,'c_duration_from_endpoints':c_duration,
                'measurement':None if measured is None else measured['c_retrace_touch'],
                'caller_time_to_retrace_c_ignored':post.get('time_to_retrace_c')},
                note='For B longer than A, C retracement is Stage 1; event time is derived from ordered OHLC bars.'))
            stage2_result=_pred(stage2,complete)
            rows.append(_row(RULE_IDS['CORRECTION_B_LONG_STAGE2'],stage2_result,{
                'b_longer_than_a':True,'a_price_length':a_price_length,'b_price_length':b_price_length,'b_to_a_ratio':b_to_a_ratio,
                'routing_basis':'WAVE_B_PRICE_LENGTH_VS_WAVE_A_PRICE_LENGTH','time_to_break_0b':break_time,'c_duration_from_endpoints':c_duration,
                'measurement':None if measured is None else measured['zero_b_break_touch'],
                'caller_large_b_wave_ignored':post.get('large_b_wave'),
                'leniency_applied':False,'leniency_status':'UNRESOLVED_SOURCE_CONTEXT' if fam in ('RUNNING_CORRECTION','IRREGULAR_FAILURE') else 'NOT_APPLICABLE'},
                severity='HARD',note='Caller large_b_wave cannot create leniency. The source exception remains a separate unresolved branch until a source-defined measurable criterion is available.'))
            if fam in ('RUNNING_CORRECTION','IRREGULAR_FAILURE'):
                rows.append(_row('CH6-C-LARGE-B-LENIENCY-UNRESOLVED','CONTEXTUAL',{
                    'caller_large_b_wave_ignored':post.get('large_b_wave'),
                    'measured_b_to_a_ratio':b_to_a_ratio,
                    'numeric_source_threshold':'NOT_SPECIFIED',
                },severity='CONTEXTUAL',note='No numerical large-B threshold is inferred or accepted from a caller flag. Preserve this leniency interpretation as an unresolved branch.'))
        else:
            rows.append(_row(RULE_IDS['CORRECTION_STAGE_ROUTING'],'UNTESTABLE',{'a_price_length':a_price_length,'b_price_length':b_price_length,'b_to_a_ratio':b_to_a_ratio,'routing_basis':'WAVE_B_PRICE_LENGTH_VS_WAVE_A_PRICE_LENGTH'},severity='HARD'))
            reassessment.append('REASSESS_CORRECTION_B_A_RELATIONSHIP')

        if 'DOUBLE' in fam or 'TRIPLE' in fam or 'COMBINATION' in fam or c.get('is_complex_correction') is True:
            # A caller Boolean cannot prove a terminal Standard correction. A nested
            # terminal candidate is handled in a later source-bound child evaluator.
            rows.append(_row('CH6-C-COMPLEX-TERMINAL-STANDARD','PENDING' if complete else 'UNTESTABLE',{
                'terminal_standard_correction_confirmed':None,
                'caller_terminal_standard_correction_confirmed_ignored':post.get('terminal_standard_correction_confirmed'),
                'required_evidence':'IDENTITY_BOUND_TERMINAL_STANDARD_CANDIDATE'},severity='HARD'))

    elif fam in ('TRIANGLE_CONTRACTING','CONTRACTING_TRIANGLE','TRIANGLE_EXPANDING','EXPANDING_TRIANGLE','TRIANGLE','NEUTRAL_TRIANGLE','TRIANGLE_NEUTRAL'):
        explicit_mode=_norm(c.get('triangle_mode'))
        if 'CONTRACT' in explicit_mode: explicit_mode='CONTRACTING'
        elif 'EXPAND' in explicit_mode: explicit_mode='EXPANDING'
        inferred_mode='CONTRACTING' if 'CONTRACT' in fam else 'EXPANDING' if 'EXPAND' in fam else 'NEUTRAL' if 'NEUTRAL' in fam else ''
        source_valid, source_ch4 = _source_ch4_record_valid(c)
        source_subtype = _norm(source_ch4.get('triangle_subtype', source_ch4.get('subtype', ''))) if source_valid else ''
        source_mode = ('NEUTRAL' if 'NEUTRAL' in source_subtype else 'CONTRACTING' if 'CONTRACT' in source_subtype else 'EXPANDING' if 'EXPAND' in source_subtype else '')
        mode=explicit_mode or inferred_mode or source_mode
        subtype_conflict = bool(mode and source_mode and mode != source_mode)
        if subtype_conflict:
            rows.append(_row('CH6-T-SUBTYPE-CONFLICT','FAIL',{
                'declared_triangle_mode':explicit_mode or inferred_mode,
                'hash_bound_ch4_triangle_subtype':source_subtype,
                'resolved_mode':None,
                'contracting_expanding_neutral_alternatives_preserved':True,
            },severity='HARD',note='Conflicting candidate and CH4 subtype declarations are not reconciled by choosing either branch.'))
        elif mode=='NEUTRAL':
            rows.append(_row('CH6-T-NEUTRAL-RETAINED-UNRESOLVED','UNTESTABLE',{
                'triangle_mode':'NEUTRAL', 'source_ch4_record_hash_valid':source_valid,
                'source_ch4_subtype':source_subtype or None,
                'chapter6_confirmation_rules_applied':[],
                'preserved_as_distinct_candidate_branch':True,
                'reason':'CHAPTER_6_DOES_NOT_AUTHORIZE_NEUTRAL_AS_CONTRACTING_OR_EXPANDING',
            },severity='CONTEXTUAL',note='Neutral Triangle is retained as Neutral; no Contracting or Expanding confirmation rule is substituted.'))
        elif mode=='CONTRACTING' and not subtype_conflict:
            pb,pd,pe=(_ep(c,x) for x in ('b','d','e'))
            e_duration=_dur(pd,pe)
            bd_break=None
            if bars is not None and all(x is not None for x in (pb,pd,pe)):
                line_at_e=_price(pb)+(_price(pd)-_price(pb))*((_idx(pe)-_idx(pb))/(_idx(pd)-_idx(pb))) if _idx(pd)!=_idx(pb) else None
                if line_at_e is not None:
                    side='ABOVE' if _price(pe)<line_at_e else 'BELOW' if _price(pe)>line_at_e else None
                    if side: bd_break=_first_trendline_break(bars,pe,pb,pd,side)
            stage1=None if bd_break is None or e_duration is None else bd_break['time']<=e_duration
            rows.append(_row(RULE_IDS['TRIANGLE_CONTRACTING_STAGE1'],_pred(stage1,complete),{
                'time_to_break_bd':None if bd_break is None else bd_break['time'],'e_duration_from_endpoints':e_duration,
                'measured_break':bd_break,'caller_time_to_break_bd_ignored':post.get('time_to_break_bd_trendline')},severity='HARD'))
            rows.append(_row(RULE_IDS['TRIANGLE_CONTRACTING_STAGE2'],'UNTESTABLE',{
                'thrust_exceeds_triangle_extreme':None,'caller_thrust_exceeds_triangle_extreme_ignored':post.get('thrust_exceeds_triangle_extreme'),
                'caller_thrust_duration_ignored':post.get('thrust_duration'),'caller_triangle_duration_ignored':post.get('triangle_duration'),
                'caller_non_limiting_triangle_ignored':post.get('non_limiting_triangle'),
                'required_evidence':'MEASURED_TRIANGLE_EXTREMES_AND_POST_E_THRUST_PATH'},severity='HARD',
                note='Thrust and Non-Limiting status cannot be asserted by caller flags.'))
        elif mode=='EXPANDING' and not subtype_conflict:
            measured=_measure_expanding_triangle(c,bars)
            full=None if measured is None else measured['e_completely_retraced']
            rtime=None if measured is None else measured['time_to_complete_e_retrace']
            endpoint_e_duration=_dur(_ep(c,'d'),_ep(c,'e'))
            e_duration=endpoint_e_duration if measured is None else measured['wave_e_duration']
            reported_e_duration=_f(post.get('wave_e_duration'))
            duration_conflict=reported_e_duration is not None and endpoint_e_duration is not None and reported_e_duration != endpoint_e_duration
            if measured is None: pred=None
            elif full is False: pred=True
            else: pred=rtime is not None and e_duration is not None and rtime>e_duration
            rows.append(_row(RULE_IDS['TRIANGLE_EXPANDING'],_pred(pred,complete),{
                'e_completely_retraced_from_ohlc':full,
                'e_retrace_observation':None if measured is None else measured['e_retrace_observation'],
                'time_to_retrace_e_from_ohlc':rtime,
                'wave_e_duration_from_endpoints':e_duration,'wave_e_duration_source':'ENDPOINTS' if endpoint_e_duration is not None else 'MISSING',
                'wave_e_duration_conflict':duration_conflict,'reported_wave_e_duration_ignored':reported_e_duration,
                'measurement':None if measured is None else measured['e_retrace_touch'],
                'observation_window_first_bar_index':None if measured is None else measured['observation_window_first_bar_index'],
                'observation_window_last_bar_index':None if measured is None else measured['observation_window_last_bar_index'],
                'observation_window_bar_count':None if measured is None else measured['observation_window_bar_count'],
                'caller_e_completely_retraced_ignored':post.get('e_completely_retraced'),
                'caller_time_to_complete_e_retrace_ignored':post.get('time_to_complete_e_retrace'),
                'caller_wave_e_duration_ignored':post.get('wave_e_duration'),
                'legacy_c_wave_duration_ignored':post.get('c_wave_duration'),
                'measurement_source':'CONTENT_BOUND_NONCANONICAL_OHLC_PATH' if measured is not None else 'MISSING'},severity='HARD',
                note='E retracement is measured as a return to D after E. Equality with D-to-E formation duration does not satisfy the strict greater-than condition.'))
        elif not subtype_conflict:
            rows.append(_row('CH6-T-MODE-UNRESOLVED','UNTESTABLE',{'pattern_family':fam,'triangle_mode':c.get('triangle_mode'),'source_ch4_triangle_subtype':source_subtype or None},severity='HARD'))

    # Cross-pattern running-correction implication is activated only by the
    # explicit candidate family, never by a caller's is_running_correction flag.
    running=fam in ('RUNNING_CORRECTION','DOUBLE_THREE_RUNNING_CORRECTION','TRIPLE_THREE_RUNNING_CORRECTION')
    if running:
        rows.append(_row(RULE_IDS['RUNNING_1618'],'UNTESTABLE',{
            'next_move_impulsive':None,'next_move_length':None,'preceding_wave_or_group_length':None,
            'caller_is_running_correction_ignored':c.get('is_running_correction'),
            'caller_next_move_impulsive_ignored':post.get('next_move_impulsive'),
            'caller_next_move_length_ignored':post.get('next_move_length'),
            'caller_preceding_wave_or_group_length_ignored':post.get('preceding_wave_or_group_length'),
            'required_evidence':'CH3_IDENTITY_BOUND_NEXT_IMPULSE_AND_SAME_DEGREE_GROUP_LENGTH'},severity='HARD'))

    if fam in SUPPORTED_FAMILIES:
        rows.append(_row_pcl15('CH6-G-PATTERN-IMPLICATION-CONSISTENCY-CH10', 'UNTESTABLE', {
            'source_instruction': 'Pattern strength/weakness implications must be consistent with following market action; contradictory corrective and directional strength is a reliability warning.',
            'chapter6_quantitative_strength_threshold': None,
            'strength_assessment_owner': 'CHAPTER_10_ADVANCED_RULES_OF_LOGIC',
            'caller_strength_or_weakness_assertions_ignored': {
                'preceding_pattern_strength': post.get('preceding_pattern_strength'),
                'following_move_strength': post.get('following_move_strength'),
                'pattern_implication_consistent': post.get('pattern_implication_consistent'),
            },
            'required_handoff': 'IDENTITY_BOUND_CH10_PATTERN_IMPLICATION_EVIDENCE_OR_EXPLICIT_MANUAL_REVIEW',
            'no_strength_threshold_invented': True,
        }, severity='CONTEXTUAL', source_page=('6-7', 259),
            note='Chapter 6 expressly defers the general strength/weakness framework to Chapter 10. The engine records the handoff but does not manufacture a numeric strength test.'))

    if fam not in SUPPORTED_FAMILIES:
        rows.append(_row('CH6-UNSUPPORTED-PATTERN-FAMILY','FAIL',{'pattern_family':fam or None,'supported_families':sorted(SUPPORTED_FAMILIES)},severity='HARD'))
        blockers.append('CH6_UNSUPPORTED_PATTERN_FAMILY')
    elif not rows:
        rows.append(_row('CH6-ZERO-RULE-EVALUATION','FAIL',{'pattern_family':fam,'rule_count':0},severity='HARD'))
        blockers.append('CH6_ZERO_RULE_EVALUATION')

    if any(r['result']=='FAIL' and r['rule_id'] in (RULE_IDS['IMPULSE_STAGE1'],RULE_IDS['IMPULSE_W5_FAILURE'],RULE_IDS['CORRECTION_B_SHORT']) for r in rows):
        reassessment.append('PROGRESS_LABEL_REVIEW_BEFORE_FULL_RECOUNT')
    hard_fail=[r['rule_id'] for r in rows if r.get('severity')=='HARD' and r.get('result')=='FAIL']
    hard_fail.extend(blockers); hard_fail=sorted(set(hard_fail))
    pending=[r['rule_id'] for r in rows if r.get('result') in ('PENDING','UNTESTABLE','CONTEXTUAL')]
    # A path digest binds bytes to a candidate; it does not authenticate the
    # provider, certify the MDA ledger, or prove external source admission.
    # Keep rule measurements visible, but do not grant a CH6 final lock until
    # the separate MDA controller supplies a verified authority result.
    if bars is not None:
        pending.append('CH6_OBSERVED_PATH_SOURCE_AUTHORITY_NOT_VERIFIED')
    pending=sorted(set(pending))
    result='BLOCKED' if hard_fail else 'PENDING' if pending else 'PASS'
    return {
        'engine':ENGINE_VERSION,'source_authority':SOURCE_AUTHORITY,'candidate_id':c.get('candidate_id'),'pattern_family':fam,
        'status':result,'rules':rows,'hard_blockers':hard_fail,'pending_rules':pending,
        'reassessment_triggers':sorted(set(reassessment)),
        'measurement_context':measurement_context,
        'certification_authority':'NONE',
        'structural_mutation_allowed':False,
        'final_lock_permitted': False,
        'audit_sha256':_hash({'candidate':c,'rules':rows,'reassessment_triggers':sorted(set(reassessment)),'measurement_context':measurement_context}),
    }

def evaluate_candidates(candidates):
    if isinstance(candidates,Mapping):
        raw=[candidates]
    elif isinstance(candidates,(list,tuple)):
        raw=list(candidates)
    else:
        raw=[]
    invalid_count=sum(1 for c in raw if not isinstance(c,Mapping))
    rows=[evaluate_candidate(c) for c in raw if isinstance(c,Mapping)]
    blockers=[b for r in rows for b in r['hard_blockers']]
    if invalid_count:
        blockers.append('CH6_MALFORMED_CANDIDATE_INPUT')
    if not rows:
        blockers.append('CH6_NO_STRUCTURED_CANDIDATES')
    blockers=sorted(set(blockers))
    holds=[]
    for r in rows:
        hold_rules=list(r.get('pending_rules', []))
        if r.get('final_lock_permitted') is not True:
            hold_rules=sorted(set(hold_rules + ['CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED']))
        if r.get('status')!='PASS' or r.get('final_lock_permitted') is not True:
            holds.append({'candidate_id':r.get('candidate_id'),'status':r['status'],'pending_rules':hold_rules})
    if len(rows)>1:
        holds.append({'candidate_id':None,'status':'MULTIPLE_CANDIDATES_RETAINED','pending_rules':['CH6_CANONICAL_SELECTION_NOT_AUTHORIZED']})
    status='BLOCKED' if blockers else 'PENDING' if holds or len(rows)!=1 else 'PASS'
    return {
        'engine':ENGINE_VERSION,'source_authority':SOURCE_AUTHORITY,'status':status,
        'candidate_count':len(rows),'input_candidate_count':len(raw),'invalid_candidate_count':invalid_count,
        'candidates':rows,'hard_blockers':blockers,'certification_holds':holds,
        'final_lock_permitted':bool(len(rows)==1 and not blockers and not holds and rows[0].get('final_lock_permitted') is True),
        'canonical_selection':'NONE','structural_mutation_allowed':False,
        'determinism_sha256':_hash(rows),
    }


# ---------------------------------------------------------------------------
# PCL-1.5: evidence contracts for Terminal/standard exceptions, complete
# extension conditions, contracting thrust, Running Correction implication,
# and identity-bound terminal Standard confirmation.
# ---------------------------------------------------------------------------

ENGINE_VERSION_PCL15 = 'CH6-PCL-1.5-SOURCE-PARITY-REPLAY-GATED'
_evaluate_candidate_pcl12 = evaluate_candidate

QOW_AUTHORITY = {
    'QOW-924': {
        'url': 'https://www.neowave.com/qow/qow-archive-924.asp',
        'scope': 'TERMINAL_WAVE3_BASELINE_EXCEPTION',
        'relationship': 'LATER_OFFICIAL_QOW_INTERPRETATION_NOT_LITERAL_1990_CH6_TEXT',
    },
    'QOW-1544': {
        'url': 'https://www.neowave.com/qow/qow-archive-1544.asp',
        'scope': 'TERMINAL_FIFTH_WAVE_SUBDIVISION_2_4_BREAK_EXCEPTION',
        'relationship': 'LATER_OFFICIAL_QOW_INTERPRETATION_NOT_LITERAL_1990_CH6_TEXT',
    },
}


def _valid_sha(value):
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value.lower()))


def _role_point(candidate, role):
    return _ep(candidate, role)


def _bars_between(bars, start_index, end_index, inclusive=True):
    if bars is None or start_index is None or end_index is None or end_index < start_index:
        return None
    selected = [b for b in bars if (b['bar_index'] >= start_index if inclusive else b['bar_index'] > start_index)
                and b['bar_index'] <= end_index]
    if not selected:
        return None
    # A complete bar-index run is required; an absent bar cannot be treated as
    # evidence that a price zone or trendline was respected.
    expected = int(end_index - (start_index - (1 if inclusive else 0)))
    if len(selected) != expected:
        return None
    return selected


def _line_breaches(bars, anchor_a, anchor_b, start_index, end_index, breach_side):
    ax, ay, bx, by = _idx(anchor_a), _price(anchor_a), _idx(anchor_b), _price(anchor_b)
    if bars is None or None in (ax, ay, bx, by, start_index, end_index) or bx <= ax or end_index < start_index:
        return None
    selected = _bars_between(bars, start_index, end_index, inclusive=False)
    if selected is None:
        return None
    out = []
    for bar in selected:
        line = ay + (by - ay) * ((bar['bar_index'] - ax) / (bx - ax))
        breached = bar['low'] < line if breach_side == 'BELOW' else bar['high'] > line
        if breached:
            out.append({'bar_index': bar['bar_index'], 'timestamp_utc': bar['timestamp_utc'],
                        'line_price': line, 'bar_low': bar['low'], 'bar_high': bar['high'],
                        'breach_side': breach_side})
    return out


def _bar_at_index(bars, index):
    if bars is None:
        return None
    matches = [b for b in bars if b['bar_index'] == index]
    return matches[0] if len(matches) == 1 else None


def _wave_zone(bars, start_point, end_point):
    a, b = _idx(start_point), _idx(end_point)
    if bars is None or a is None or b is None or b <= a:
        return None
    path = _bars_between(bars, a, b, inclusive=True)
    if path is None:
        return None
    return {'low': min(x['low'] for x in path), 'high': max(x['high'] for x in path),
            'start_bar_index': a, 'end_bar_index': b, 'bar_count': len(path),
            'path_sha256': _hash(path)}


def _first_zone_intersection(bars, start_point, zone):
    start = _idx(start_point)
    if bars is None or start is None or not isinstance(zone, Mapping):
        return None
    for bar in bars:
        if bar['bar_index'] <= start:
            continue
        if bar['high'] >= zone['low'] and bar['low'] <= zone['high']:
            return {'bar_index': bar['bar_index'], 'timestamp_utc': bar['timestamp_utc'],
                    'bar_high': bar['high'], 'bar_low': bar['low'], 'zone': dict(zone)}
    return None


def _post_pattern_adverse_extreme(candidate, bars):
    p0, p5 = _ep(candidate, '0'), _ep(candidate, '5')
    if bars is None or p0 is None or p5 is None:
        return None
    x0, x5, y0, y5 = _idx(p0), _idx(p5), _price(p0), _price(p5)
    if None in (x0, x5, y0, y5) or x5 <= x0 or y5 == y0:
        return None
    post = [b for b in bars if b['bar_index'] > x5]
    if not post:
        return None
    up = y5 > y0
    extreme_bar = min(post, key=lambda b: b['low']) if up else max(post, key=lambda b: b['high'])
    return {'direction': 'UP' if up else 'DOWN', 'bar_index': extreme_bar['bar_index'],
            'timestamp_utc': extreme_bar['timestamp_utc'],
            'adverse_price': extreme_bar['low'] if up else extreme_bar['high'],
            'retracement_distance': max(0.0, y5-extreme_bar['low']) if up else max(0.0, extreme_bar['high']-y5),
            'entire_pattern_length': abs(y5-y0)}



def _identity_sha256(value):
    """Match the CH3->CH5 bridge canonical JSON hash encoding exactly."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
        default=str, allow_nan=False).encode('utf-8')).hexdigest()

def validate_ch3_ch4_ch5_identity(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Recompute the exact upstream CH3/CH4/CH5 candidate identity envelope.

    This proves content consistency and branch binding only. It does not
    authenticate the exchange/provider, CH3 annotator, or upstream signer.
    """
    errors=[]
    envelope=candidate.get('ch3_ch4_ch5_candidate_identity')
    declared=candidate.get('ch3_ch4_ch5_candidate_identity_sha256')
    ev=candidate.get('chapter5_specialist_evidence')
    provenance=candidate.get('ch3_handoff_provenance')
    if not isinstance(envelope, Mapping):
        return {'status':'MISSING','valid':False,'errors':['CH3_CH4_CH5_IDENTITY_ENVELOPE_MISSING'],
                'provider_authentication':'NOT_PERFORMED'}
    if not _valid_sha(declared) or _identity_sha256(envelope)!=str(declared).lower():
        errors.append('CH3_CH4_CH5_COMPOSITE_IDENTITY_HASH_MISMATCH')
    if envelope.get('schema')!='NEOWAVE_CH3_CH4_CH5_IMMUTABLE_CANDIDATE_IDENTITY_V1':
        errors.append('CH3_CH4_CH5_IDENTITY_SCHEMA_MISMATCH')
    if str(envelope.get('candidate_id') or '')!=str(candidate.get('candidate_id') or ''):
        errors.append('CH3_CH4_CH5_CANDIDATE_ID_MISMATCH')
    ch3=envelope.get('ch3') if isinstance(envelope.get('ch3'),Mapping) else {}
    ch4=envelope.get('ch4') if isinstance(envelope.get('ch4'),Mapping) else {}
    ch5=envelope.get('ch5') if isinstance(envelope.get('ch5'),Mapping) else {}
    if not isinstance(provenance,Mapping):
        errors.append('CH3_HANDOFF_PROVENANCE_MISSING')
    else:
        if provenance != ch3.get('handoff_provenance'):
            errors.append('CH3_HANDOFF_PROVENANCE_CONTENT_MISMATCH')
        if _identity_sha256(dict(provenance))!=ch3.get('handoff_provenance_sha256'):
            errors.append('CH3_HANDOFF_PROVENANCE_HASH_MISMATCH')
        if provenance.get('timeframe')!=ch3.get('timeframe') or provenance.get('timeframe')!=candidate.get('timeframe'):
            errors.append('CH3_TIMEFRAME_IDENTITY_MISMATCH')
        if provenance.get('prepared_input_sha256')!=ch3.get('prepared_input_sha256'):
            errors.append('CH3_PREPARED_INPUT_IDENTITY_MISMATCH')
        if provenance.get('source_handoff_sha256')!=ch4.get('source_handoff_sha256'):
            errors.append('CH3_CH4_HANDOFF_HASH_LINK_MISMATCH')
    if ch3.get('timeframe')!=candidate.get('timeframe'):
        errors.append('CH3_CH4_CH5_TIMEFRAME_MISMATCH')
    if not _valid_sha(ch3.get('source_snapshot_sha256')):
        errors.append('CH3_SOURCE_SNAPSHOT_HASH_MISSING_OR_INVALID')
    if not _valid_sha(ch3.get('wave_ledger_sha256')) or not _valid_sha(ch3.get('pivot_ledger_sha256')):
        errors.append('CH3_IMMUTABLE_LEDGER_HASH_MISSING_OR_INVALID')
    csea_set = ch3.get('csea_alternative_set_envelope')
    csea_set_sha = ch3.get('csea_alternative_set_envelope_sha256')
    if csea_set is not None:
        if (not isinstance(csea_set, Mapping) or csea_set.get('schema') != 'CH5_CSEA_ALTERNATIVE_SET_ENVELOPE_V1'
                or not _valid_sha(csea_set_sha) or _identity_sha256({k: v for k, v in csea_set.items() if k != 'envelope_sha256'}) != str(csea_set_sha).lower()
                or csea_set.get('envelope_sha256') != csea_set_sha):
            errors.append('CSEA_ALTERNATIVE_SET_ENVELOPE_INVALID')
        else:
            alternatives = csea_set.get('alternatives')
            if not isinstance(alternatives, list) or not alternatives:
                errors.append('CSEA_ALTERNATIVE_SET_EMPTY_OR_MISSING')
            for alt in alternatives or []:
                if (not isinstance(alt, Mapping) or not isinstance(alt.get('evidence_envelope'), Mapping)
                        or not _valid_sha(alt.get('evidence_envelope_sha256'))
                        or _identity_sha256(dict(alt.get('evidence_envelope'))) != str(alt.get('evidence_envelope_sha256')).lower()):
                    errors.append('CSEA_ALTERNATIVE_EVIDENCE_ENVELOPE_INVALID')
                elif alt['evidence_envelope'].get('ordered_source_wave_ids') != ch4.get('ordered_wave_ids'):
                    errors.append('CSEA_ALTERNATIVE_CH4_WAVE_IDENTITY_MISMATCH')
            if csea_set.get('selection') != 'NONE_ALL_ALTERNATIVES_RETAINED':
                errors.append('CSEA_ALTERNATIVE_SELECTION_OR_DROPPING_NOT_PERMITTED')
            selected_csea = ch3.get('csea_candidate_evidence_envelope')
            selected_csea_sha = ch3.get('csea_candidate_evidence_envelope_sha256')
            if (not isinstance(selected_csea, Mapping) or not _valid_sha(selected_csea_sha)
                    or _identity_sha256(dict(selected_csea)) != str(selected_csea_sha).lower()):
                errors.append('CSEA_SELECTED_ALTERNATIVE_ENVELOPE_MISSING_OR_INVALID')
            else:
                selected_matches = [alt for alt in alternatives or [] if isinstance(alt, Mapping)
                    and alt.get('candidate_id') == candidate.get('candidate_id')
                    and alt.get('evidence_envelope_sha256') == selected_csea_sha
                    and alt.get('pattern_family') == ch3.get('csea_candidate_family_hypothesis')]
                if len(selected_matches) != 1:
                    errors.append('CSEA_SELECTED_ALTERNATIVE_NOT_UNIQUELY_IN_SEALED_SET')
    if not _valid_sha(ch4.get('source_candidate_sha256')) or not _valid_sha(ch4.get('source_handoff_sha256')) or not _valid_sha(ch4.get('pivot_ledger_sha256')):
        errors.append('CH4_SOURCE_IDENTITY_HASH_MISSING_OR_INVALID')
    if not isinstance(ch4.get('ordered_wave_ids'),list) or not ch4.get('ordered_wave_ids'):
        errors.append('CH4_ORDERED_WAVE_IDENTITY_MISSING')
    if not isinstance(ev,Mapping):
        errors.append('CH5_SPECIALIST_EVIDENCE_MISSING')
    else:
        immutable=ev.get('immutable_identity')
        immutable_hash=ev.get('immutable_identity_sha256')
        if not isinstance(immutable,Mapping) or not _valid_sha(immutable_hash):
            errors.append('CH5_IMMUTABLE_IDENTITY_PAYLOAD_MISSING')
        else:
            if _identity_sha256(dict(immutable))!=str(immutable_hash).lower():
                errors.append('CH5_IMMUTABLE_IDENTITY_RECOMPUTATION_FAILED')
            if immutable_hash!=candidate.get('chapter5_immutable_identity_sha256') or immutable_hash!=ch5.get('immutable_identity_sha256'):
                errors.append('CH5_IMMUTABLE_IDENTITY_LINK_MISMATCH')
            if immutable.get('timeframe')!=ch3.get('timeframe') or immutable.get('as_of')!=ch3.get('as_of'):
                errors.append('CH3_CH5_CUTOFF_OR_TIMEFRAME_LINK_MISMATCH')
            if immutable.get('prepared_input_sha256')!=ch3.get('prepared_input_sha256') or immutable.get('ch3_source_snapshot_sha256')!=ch3.get('source_snapshot_sha256'):
                errors.append('CH3_CH5_SOURCE_SNAPSHOT_LINK_MISMATCH')
            if immutable.get('ch3_wave_ledger_sha256')!=ch3.get('wave_ledger_sha256') or immutable.get('ch3_pivot_ledger_sha256')!=ch3.get('pivot_ledger_sha256'):
                errors.append('CH3_CH5_LEDGER_LINK_MISMATCH')
            if immutable.get('ch4_source_candidate_id')!=ch4.get('source_candidate_id') or immutable.get('ch4_source_candidate_sha256')!=ch4.get('source_candidate_sha256'):
                errors.append('CH4_CH5_SOURCE_CANDIDATE_LINK_MISMATCH')
            if isinstance(csea_set, Mapping):
                immutable_pivots = immutable.get('pivot_ledger')
                expected_pivot_ids = [str(x.get('pivot_id')) for x in immutable_pivots if isinstance(x, Mapping)] if isinstance(immutable_pivots, list) else []
                for alt in csea_set.get('alternatives') or []:
                    csea_env = alt.get('evidence_envelope') if isinstance(alt, Mapping) else None
                    if isinstance(csea_env, Mapping) and csea_env.get('ordered_endpoint_pivot_ids') != expected_pivot_ids:
                        errors.append('CSEA_ALTERNATIVE_CH5_PIVOT_IDENTITY_MISMATCH')
            if immutable.get('ordered_wave_ids')!=ch4.get('ordered_wave_ids') or immutable.get('pivot_ledger_sha256')!=ch4.get('pivot_ledger_sha256'):
                errors.append('CH4_CH5_PIVOT_OR_WAVE_LEDGER_LINK_MISMATCH')
        bundle={k:ev.get(k) for k in ('construction','conditional_impulse','breaking_point_channeling','engine_replay')}
        if not _valid_sha(ch5.get('specialist_bundle_sha256')) or _identity_sha256(bundle)!=ch5.get('specialist_bundle_sha256'):
            errors.append('CH5_SPECIALIST_BUNDLE_HASH_MISMATCH')
        if ch5.get('source_pdf_sha256')!=SOURCE_AUTHORITY.get('pdf_sha256'):
            errors.append('CH5_SOURCE_AUTHORITY_HASH_MISMATCH')
        if ev.get('candidate_id')!=candidate.get('candidate_id') or ev.get('timeframe')!=candidate.get('timeframe'):
            errors.append('CH5_SPECIALIST_CANDIDATE_IDENTITY_MISMATCH')
        if ev.get('source_candidate_id')!=ch4.get('source_candidate_id'):
            errors.append('CH4_CH5_SOURCE_CANDIDATE_ID_MISMATCH')
        if ev.get('structure_series_name')!=ch4.get('structure_series_name'):
            errors.append('CH4_CH5_STRUCTURE_SERIES_MISMATCH')
        if candidate.get('source_structure_series_name') is not None and candidate.get('source_structure_series_name')!=ch4.get('structure_series_name'):
            errors.append('CH4_CANDIDATE_STRUCTURE_SERIES_MISMATCH')
        construction=ev.get('construction') if isinstance(ev.get('construction'),Mapping) else {}
        source_record=construction.get('source_ch4_candidate') if isinstance(construction,Mapping) else None
        if not isinstance(source_record,Mapping) or source_record.get('candidate_id')!=ch4.get('source_candidate_id'):
            errors.append('CH4_CONSTRUCTION_SOURCE_RECORD_ID_MISMATCH')
    return {'status':'VALID_CONTENT_BOUND' if not errors else 'INVALID', 'valid':not errors,
            'errors':sorted(set(errors)), 'identity_sha256':declared,
            'authority':'CONTENT_CHAIN_RECOMPUTED_NOT_PROVIDER_AUTHENTICATED',
            'provider_authentication':'NOT_PERFORMED_BY_CH6'}


def _ch5_identity_valid(candidate):
    h = candidate.get('chapter5_immutable_identity_sha256')
    ev = candidate.get('chapter5_specialist_evidence')
    if not _valid_sha(h) or not isinstance(ev, Mapping):
        return False
    immutable = ev.get('immutable_identity')
    declared = ev.get('immutable_identity_sha256')
    return bool(isinstance(immutable, Mapping) and declared == h and
                _valid_sha(declared) and _identity_sha256(dict(immutable)) == str(declared).lower())


def _source_ch4_record(candidate):
    ev = candidate.get('chapter5_specialist_evidence')
    construction = ev.get('construction') if isinstance(ev, Mapping) else None
    return (construction.get('source_ch4_candidate') if isinstance(construction, Mapping) else None) or candidate.get('source_ch4_candidate') or candidate.get('original_ch4_candidate')


def _source_ch4_record_valid(candidate):
    source = _source_ch4_record(candidate)
    if not isinstance(source, Mapping):
        return False, None
    declared = source.get('source_record_sha256') or source.get('record_sha256') or candidate.get('source_ch4_candidate_sha256')
    payload = {k: v for k, v in source.items() if k not in ('source_record_sha256', 'record_sha256')}
    return bool(_valid_sha(declared) and _hash(payload) == str(declared).lower()), source


def _linked_child_valid(parent, child, role):
    """Validate child lineage; hashes bind content but are not provider signatures."""
    if not isinstance(child, Mapping):
        return False, ['CHILD_CANDIDATE_MISSING']
    problems = []
    pid = str(parent.get('candidate_id') or '')
    cid = str(child.get('candidate_id') or '')
    if not cid or child.get('parent_candidate_id') != pid:
        problems.append('PARENT_CHILD_ID_MISMATCH')
    if child.get('candidate_role') != role:
        problems.append('CHILD_ROLE_MISMATCH')
    if child.get('timeframe') != parent.get('timeframe'):
        problems.append('TIMEFRAME_MISMATCH')
    if child.get('degree', child.get('degree_label')) != parent.get('degree', parent.get('degree_label')):
        problems.append('DEGREE_MISMATCH')
    if not _ch5_identity_valid(parent) or not _ch5_identity_valid(child):
        problems.append('CH5_IMMUTABLE_IDENTITY_MISSING_OR_MISMATCHED')
    parent_chain = validate_ch3_ch4_ch5_identity(parent)
    child_chain = validate_ch3_ch4_ch5_identity(child)
    if not parent_chain.get('valid'):
        problems.append('PARENT_CH3_CH5_COMPOSITE_IDENTITY_INVALID')
    if not child_chain.get('valid'):
        problems.append('CHILD_CH3_CH5_COMPOSITE_IDENTITY_INVALID')
    if child.get('parent_chapter5_immutable_identity_sha256') != parent.get('chapter5_immutable_identity_sha256'):
        problems.append('PARENT_CH5_IDENTITY_MISMATCH')
    if child.get('parent_ch3_ch4_ch5_candidate_identity_sha256') != parent.get('ch3_ch4_ch5_candidate_identity_sha256'):
        problems.append('PARENT_CH3_CH4_CH5_COMPOSITE_IDENTITY_MISMATCH')
    if not cid or cid not in set(map(str, parent.get('child_candidate_ids') or [])):
        problems.append('CHILD_NOT_LISTED_BY_PARENT')
    return not problems, problems


def _observed_pivot_matches_bar(pivot, bars):
    if not isinstance(pivot, Mapping) or bars is None:
        return False, None, 'PIVOT_OR_OBSERVED_PATH_MISSING'
    idx, price = _idx(pivot), _price(pivot)
    try:
        parsed = dt.datetime.fromisoformat(str(pivot.get('timestamp') or '').replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError('naive timestamp')
        timestamp = parsed.astimezone(dt.timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')
    except Exception:
        return False, None, 'PIVOT_TIMESTAMP_INVALID'
    matches = [b for b in bars if b['bar_index'] == idx and b['timestamp_utc'] == timestamp]
    if len(matches) != 1:
        return False, None, 'PIVOT_DOES_NOT_MATCH_EXACTLY_ONE_SOURCE_BAR'
    bar = matches[0]
    if price is None or not (bar['low'] <= price <= bar['high']):
        return False, None, 'PIVOT_PRICE_OUTSIDE_SOURCE_BAR_RANGE'
    if not pivot.get('pivot_id'):
        return False, None, 'PIVOT_ID_MISSING'
    return True, bar, None


def _validate_pivots_against_observed_bars(candidate, bars):
    pivots = _endpoint_fingerprint(candidate)
    if not _endpoint_fingerprint_is_usable(pivots) or bars is None:
        return {'status': 'UNTESTABLE', 'errors': ['PIVOT_LEDGER_OR_OBSERVED_PATH_MISSING'], 'checked_count': 0}
    by_index = {}
    for bar in bars:
        by_index.setdefault(bar['bar_index'], []).append(bar)
    errors = []
    missing_window = []
    checked = 0
    for pivot in pivots:
        matches = by_index.get(pivot['index'], [])
        if len(matches) == 0:
            missing_window.append({'pivot_id': pivot['pivot_id'], 'bar_index': pivot['index'],
                                   'status': 'PIVOT_BAR_OUTSIDE_SUPPLIED_POST_PATTERN_WINDOW'})
            continue
        if len(matches) != 1:
            errors.append({'pivot_id': pivot['pivot_id'], 'error': 'PIVOT_BAR_INDEX_NOT_UNIQUE'})
            continue
        bar = matches[0]
        raw_ts = pivot.get('timestamp')
        try:
            parsed = dt.datetime.fromisoformat(str(raw_ts).replace('Z', '+00:00'))
            if parsed.tzinfo is None:
                raise ValueError('naive timestamp')
            pivot_ts = parsed.astimezone(dt.timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')
        except Exception:
            errors.append({'pivot_id': pivot['pivot_id'], 'error': 'PIVOT_TIMESTAMP_MISSING_OR_NOT_TIMEZONE_AWARE'})
            continue
        if pivot_ts != bar['timestamp_utc']:
            errors.append({'pivot_id': pivot['pivot_id'], 'error': 'PIVOT_TIMESTAMP_BAR_MISMATCH',
                           'pivot_timestamp_utc': pivot_ts, 'bar_timestamp_utc': bar['timestamp_utc']})
            continue
        price = pivot['price']
        if not (bar['low'] <= price <= bar['high']):
            errors.append({'pivot_id': pivot['pivot_id'], 'error': 'PIVOT_PRICE_OUTSIDE_SOURCE_BAR_RANGE',
                           'pivot_price': price, 'bar_low': bar['low'], 'bar_high': bar['high']})
            continue
        checked += 1
    return {'status': 'FAIL' if errors else 'PASS' if checked == len(pivots) else 'UNTESTABLE',
            'errors': errors, 'outside_observation_window': missing_window, 'checked_count': checked, 'pivot_count': len(pivots),
            'authority': 'CONTENT_BOUND_BAR_COMPATIBILITY_ONLY_NOT_PIVOT_DISCOVERY_AUTHORITY'}


def _row_pcl15(rule_id, result, evidence, *, severity='HARD', note=None, source_page=None, qow=None):
    chapter_page, physical = source_page or ('6-7', 259)
    row = {
        'rule_id': rule_id, 'result': result, 'severity': severity, 'evidence': evidence,
        'source': {'authority': SOURCE_AUTHORITY['authority'], 'printed_page': chapter_page,
                   'physical_pdf_page': physical,
                   'qow_interpretations': [QOW_AUTHORITY[x] for x in (qow or [])]},
    }
    if note:
        row['note'] = note
    return row


def _evaluate_terminal_standard_child(parent, bars_by_candidate=None):
    """Evaluate every explicitly linked terminal Standard child without selecting one."""
    singular = parent.get('terminal_standard_child_candidate')
    plural = parent.get('terminal_standard_child_candidates')
    children = list(plural) if isinstance(plural, (list, tuple)) else []
    if isinstance(singular, Mapping):
        children.insert(0, singular)
    if not children:
        _post = parent.get('post_pattern') if isinstance(parent.get('post_pattern'), Mapping) else {}
        return _row_pcl15('CH6-C-COMPLEX-TERMINAL-STANDARD', 'PENDING',
                          {'identity_errors': ['TERMINAL_STANDARD_CHILD_MISSING'],
                           'required_child_role': 'TERMINAL_STANDARD_CORRECTION',
                           'caller_terminal_standard_correction_confirmed_ignored': _post.get('terminal_standard_correction_confirmed'),
                           'preserved_child_alternatives': []}, source_page=('6-3', 255))

    source_valid, source_ch4 = _source_ch4_record_valid(parent)
    scalar_ids = [source_ch4.get('terminal_standard_child_candidate_id'),
                  source_ch4.get('terminal_standard_candidate_id')] if source_valid else []
    list_ids = []
    if source_valid:
        for key in ('terminal_standard_child_candidate_ids', 'terminal_standard_candidate_ids'):
            value = source_ch4.get(key)
            if isinstance(value, (list, tuple)):
                list_ids.extend(value)
    declared_ids = {str(x) for x in scalar_ids + list_ids if x not in (None, '')}
    evaluations = []
    seen_ids = set()
    for child in children:
        child_id = str(child.get('candidate_id') or '') if isinstance(child, Mapping) else ''
        valid, errors = _linked_child_valid(parent, child, 'TERMINAL_STANDARD_CORRECTION')
        if not child_id or child_id in seen_ids:
            evaluations.append({'candidate_id': child_id or None, 'status': 'UNTESTABLE',
                                'reason': 'DUPLICATE_OR_EMPTY_CHILD_ID', 'identity_errors': errors})
            continue
        seen_ids.add(child_id)
        if not valid:
            evaluations.append({'candidate_id': child_id, 'status': 'UNTESTABLE',
                                'reason': 'CHILD_LINEAGE_INVALID', 'identity_errors': errors})
            continue
        if not source_valid or child_id not in declared_ids:
            evaluations.append({'candidate_id': child_id, 'status': 'UNTESTABLE',
                                'reason': 'CH4_CHILD_NOT_AUTHORIZED_BY_CONTENT_HASH_BOUND_RECORD',
                                'source_ch4_record_hash_valid': source_valid,
                                'declared_child_ids': sorted(declared_ids)})
            continue
        family = _norm(child.get('pattern_family', child.get('family')))
        if family not in ('FLAT', 'ZIGZAG'):
            evaluations.append({'candidate_id': child_id, 'status': 'FAIL',
                                'reason': 'TERMINAL_CHILD_NOT_STANDARD_FLAT_OR_ZIGZAG',
                                'child_family': family})
            continue
        child_result = evaluate_candidate(child)
        stages = {r.get('rule_id'): r.get('result') for r in child_result.get('rules', [])}
        stage_ids = (RULE_IDS['CORRECTION_B_SHORT'], RULE_IDS['CORRECTION_B_SHORT_STAGE2'],
                     RULE_IDS['CORRECTION_B_LONG'], RULE_IDS['CORRECTION_B_LONG_STAGE2'],
                     RULE_IDS['CORRECTION_STAGE_ORDER'])
        relevant = [stages.get(x) for x in stage_ids if x in stages]
        alignment_row = next((r for r in child_result.get('rules', [])
                              if r.get('rule_id') == 'CH6-OHLC-PIVOT-BAR-ALIGNMENT'), None)
        alignment_ok = isinstance(alignment_row, Mapping) and alignment_row.get('result') == 'PASS'
        child_hard_blockers = list(child_result.get('hard_blockers') or [])
        passed = (len(relevant) == 3 and all(x == 'PASS' for x in relevant)
                  and alignment_ok and not child_hard_blockers)
        failed = any(x == 'FAIL' for x in relevant) or (isinstance(alignment_row, Mapping) and alignment_row.get('result') == 'FAIL')
        status = 'PASS' if passed else 'FAIL' if failed else 'UNTESTABLE'
        evaluations.append({'candidate_id': child_id, 'status': status, 'child_family': family,
                            'child_ch6_rule_results': {k: stages.get(k) for k in stage_ids if k in stages},
                            'child_ohlc_pivot_alignment': alignment_row,
                            'child_hard_blockers': child_hard_blockers,
                            'child_audit_sha256': child_result.get('audit_sha256'),
                            'child_content_authority': 'UNVERIFIED_UPSTREAM_CANDIDATE'})

    count = len(evaluations)
    if count > 1:
        aggregate = 'CONTEXTUAL' if any(x.get('status') == 'PASS' for x in evaluations) else 'UNTESTABLE'
    elif count == 1:
        aggregate = evaluations[0]['status']
    else:
        aggregate = 'UNTESTABLE'
    evidence = {
        'parent_candidate_id': parent.get('candidate_id'),
        'source_ch4_record_hash_valid': source_valid,
        'source_ch4_record_authentication': 'CONTENT_HASH_ONLY_NOT_UPSTREAM_CH4_AUTHENTICATION; MDA_2_1_REQUIRED',
        'source_ch4_declared_terminal_standard_child_ids': sorted(declared_ids),
        'preserved_child_alternatives': evaluations,
        'child_alternative_count': len(evaluations),
        'canonical_terminal_child_selection': 'NONE',
        'caller_terminal_standard_confirmation_ignored': (parent.get('post_pattern') or {}).get('terminal_standard_correction_confirmed') if isinstance(parent.get('post_pattern'), Mapping) else None,
    }
    # Retain the legacy singular-child evidence keys when exactly one child was
    # supplied. This is schema compatibility only; plural alternatives are never
    # collapsed into a preferred child.
    if len(evaluations) == 1:
        single = evaluations[0]
        evidence['identity_errors'] = single.get('identity_errors', [])
        if 'child_ch6_rule_results' in single:
            evidence['child_ch6_rule_results'] = single.get('child_ch6_rule_results')
            evidence['child_ohlc_pivot_alignment'] = single.get('child_ohlc_pivot_alignment')
            evidence['child_hard_blockers'] = single.get('child_hard_blockers')
        if single.get('candidate_id'):
            evidence['child_candidate_id'] = single.get('candidate_id')
    return _row_pcl15('CH6-C-COMPLEX-TERMINAL-STANDARD', aggregate, evidence, source_page=('6-3', 255),
       note='Every CH4-listed terminal Standard child is evaluated independently. Multiple child alternatives remain preserved; no passing child is selected as canonical.')


def _evaluate_pcl15_extra(candidate, base_result):
    c = dict(candidate)
    fam = _norm(c.get('pattern_family', c.get('family')))
    post = c.get('post_pattern') if isinstance(c.get('post_pattern'), Mapping) else {}
    bars, path_context = _observed_path(c, post)
    rows = []
    reassessment = []

    # 1. Standard Impulse versus Terminal exceptions (QOWs remain separate from
    # the original Chapter 6 rules).
    if fam == 'MOTIVE':
        rows.append(_row_pcl15('CH6-I-MOTIVE-FAMILY-UNRESOLVED','UNTESTABLE',
            {'declared_family':'MOTIVE','required_alternatives':['STANDARD_IMPULSE','TERMINAL_IMPULSE'],
             'selection':'NONE'},severity='HARD',source_page=('6-1',253),
            note='Motive is not silently collapsed into Standard or Terminal Impulse. Preserve separately identified structural alternatives.'))

    if fam in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE', 'TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION'):
        p0, p2, p3, p4, p5 = (_ep(c, x) for x in ('0', 2, 3, 4, 5))
        complete_geometry = all(x is not None for x in (p0, p2, p3, p4, p5))
        direction = 'UP' if complete_geometry and _price(p5) > _price(p0) else 'DOWN'
        if complete_geometry and bars is not None:
            w3_start, w3_end = _idx(p2), _idx(p3)
            b02 = _line_breaches(bars, p0, p2, w3_start, w3_end, 'BELOW' if direction == 'UP' else 'ABOVE')
            b24 = _line_breaches(bars, p2, p4, w3_start, w3_end, 'BELOW' if direction == 'UP' else 'ABOVE')
        else:
            b02 = b24 = None
        if fam in ('TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION'):
            measured_lines = complete_geometry and bars is not None and b02 is not None and b24 is not None
            any_breach = bool(b02 or b24) if measured_lines else None
            evidence_ready = measured_lines and _ch5_identity_valid(c)
            result = 'NOT_APPLICABLE' if measured_lines and not any_breach else 'CONTEXTUAL' if evidence_ready else 'UNTESTABLE'
            rows.append(_row_pcl15('CH6-QOW924-TERMINAL-WAVE3-LINE-EXCEPTION', result, {
                'qow': 'QOW-924', 'wave3_0_2_breaches': b02, 'wave3_2_4_breaches': b24,
                'breach_count': (len(b02 or []) + len(b24 or [])),
                'ch5_identity_valid': _ch5_identity_valid(c),
                'interpretation': 'TERMINAL_WAVE3_MAY_BREAK_BASELINES; CONTEXTUAL_ONLY',
                'does_not_waive_ch6_stage1_or_stage2': True}, severity='CONTEXTUAL',
                source_page=('6-1', 253), qow=['QOW-924'],
                note='Later QOW exception is kept separate from the 1990 Chapter 6 rule and cannot itself confirm the Terminal.'))
        elif fam in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE', 'MOTIVE'):
            if b02 is None or b24 is None:
                result = 'UNTESTABLE'
            else:
                result = 'FAIL' if b02 or b24 else 'PASS'
            rows.append(_row_pcl15('CH6-QOW924-STANDARD-WAVE3-BASELINE-INTEGRITY', result, {
                'wave3_0_2_breaches': b02, 'wave3_2_4_breaches': b24,
                'breach_count': None if b02 is None or b24 is None else len(b02)+len(b24),
                'required': 'NO_0_2_OR_2_4_BASELINE_BREAK_DURING_STANDARD_WAVE3',
                'qow': 'QOW-924'}, source_page=('6-1', 253), qow=['QOW-924']))

        # QOW 1544: Terminal fifth-wave subdivision exception. The baseline
        # break must occur DURING the parent Wave-5 formation interval (P4->P5),
        # after the Wave-5 price extreme. A break after P5 belongs to the
        # post-pattern reaction and is not this exception.
        if fam in ('TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION') and complete_geometry and bars is not None:
            up = direction == 'UP'
            p4_index, p5_index = _idx(p4), _idx(p5)
            w5_path = (_bars_between(bars, p4_index, p5_index, inclusive=False)
                       if p4_index is not None and p5_index is not None and p5_index > p4_index else None)
            line_breaches = (_line_breaches(bars, p2, p4, p4_index, p5_index,
                                            'BELOW' if up else 'ABOVE')
                             if w5_path is not None else None)
            child = c.get('terminal_wave5_subdivision_candidate')
            child_ok, child_errors = _linked_child_valid(c, child, 'TERMINAL_WAVE5_SUBDIVISION')
            if line_breaches == []:
                rows.append(_row_pcl15('CH6-QOW1544-TERMINAL-W5-SUBDIVISION-EXCEPTION', 'NOT_APPLICABLE', {
                    'wave5_2_4_break_observed': False,
                    'qow_1544_break_window': 'P4_TO_P5_WAVE5_FORMATION',
                    'wave5_ohlc_window': {'start_bar_index': p4_index, 'end_bar_index': p5_index,
                                           'bar_count': len(w5_path) if w5_path else 0},
                    'post_wave5_external_market_reaction_excluded': True,
                    'qow': 'QOW-1544'}, severity='CONTEXTUAL', source_page=('6-2', 254), qow=['QOW-1544']))
            elif line_breaches is None:
                rows.append(_row_pcl15('CH6-QOW1544-TERMINAL-W5-SUBDIVISION-EXCEPTION', 'UNTESTABLE', {
                    'wave5_2_4_break_observed': None,
                    'qow_1544_break_window': 'P4_TO_P5_WAVE5_FORMATION',
                    'wave5_ohlc_window_complete': False,
                    'wave5_ohlc_window': {'start_bar_index': p4_index, 'end_bar_index': p5_index},
                    'child_identity_errors': child_errors,
                    'qow': 'QOW-1544'}, severity='CONTEXTUAL', source_page=('6-2', 254), qow=['QOW-1544'],
                    note='The complete Wave-5 observation window or its chronological B-D evidence is unavailable.'))
            else:
                line_break = line_breaches[0]
                extreme = child.get('wave5_extreme_pivot') if isinstance(child, Mapping) else None
                subdivision_start = child.get('subdivision_start_pivot') if isinstance(child, Mapping) else None
                subdivision_end = child.get('subdivision_end_pivot') if isinstance(child, Mapping) else None
                extreme_ok, extreme_bar, extreme_error = _observed_pivot_matches_bar(extreme, bars)
                end_ok, end_bar, end_error = _observed_pivot_matches_bar(subdivision_end, bars)
                start_ok, start_bar, start_error = _observed_pivot_matches_bar(subdivision_start, bars)
                p4_price, p5_price = _price(p4), _price(p5)
                start_matches_wave4 = bool(start_ok and p4 is not None
                                           and subdivision_start.get('pivot_id') == p4.get('pivot_id')
                                           and _idx(subdivision_start) == p4_index
                                           and _price(subdivision_start) == p4_price)
                end_matches_parent_wave5_end = bool(end_ok and p5 is not None
                                                    and subdivision_end.get('pivot_id') == p5.get('pivot_id')
                                                    and _idx(subdivision_end) == p5_index
                                                    and _price(subdivision_end) == p5_price)
                extreme_index = _idx(extreme) if isinstance(extreme, Mapping) else None
                extreme_price = _price(extreme) if isinstance(extreme, Mapping) else None
                measured_w5_extreme = (max(b['high'] for b in w5_path) if up else min(b['low'] for b in w5_path))
                extreme_bar_matches_claim = bool(extreme_ok and extreme_bar is not None
                                                 and extreme_price == (extreme_bar['high'] if up else extreme_bar['low']))
                extreme_matches_global = bool(extreme_bar_matches_claim and extreme_index is not None
                                               and extreme_price == measured_w5_extreme)
                extreme_precedes_break = bool(extreme_matches_global and extreme_index < line_break['bar_index'])
                # Include the break candle: the source condition prohibits any
                # subsequent portion of Wave-5 from crossing Wave-4 termination.
                post_break_w5 = _bars_between(bars, line_break['bar_index'] - 1, p5_index, inclusive=False)
                no_w4_violation = None
                if post_break_w5 is not None and p4_price is not None:
                    no_w4_violation = all((b['low'] >= p4_price if up else b['high'] <= p4_price)
                                          for b in post_break_w5)
                child_window_valid = bool(start_matches_wave4 and end_matches_parent_wave5_end
                                          and w5_path is not None and p5_index > line_break['bar_index'])
                all_ok = (child_ok and child_window_valid and extreme_precedes_break
                          and no_w4_violation is True)
                missing_evidence = (not child_ok or not start_ok or not end_ok or not extreme_ok
                                    or w5_path is None or post_break_w5 is None
                                    or p4_price is None or p5_index <= line_break['bar_index'])
                result = 'CONTEXTUAL' if all_ok else 'UNTESTABLE' if missing_evidence else 'FAIL'
                rows.append(_row_pcl15('CH6-QOW1544-TERMINAL-W5-SUBDIVISION-EXCEPTION', result, {
                    'qow': 'QOW-1544', 'measured_2_4_break': line_break,
                    'qow_1544_break_window': 'INSIDE_P4_TO_P5_WAVE5_FORMATION',
                    'terminal_wave5_subdivision_child_id': child.get('candidate_id') if isinstance(child, Mapping) else None,
                    'child_identity_errors': child_errors,
                    'subdivision_start_matches_wave4_terminal': start_matches_wave4,
                    'subdivision_start_error': start_error,
                    'subdivision_end_matches_parent_wave5_end': end_matches_parent_wave5_end,
                    'subdivision_end_error': end_error,
                    'subdivision_end_index': p5_index,
                    'wave5_extreme_index': extreme_index, 'wave5_extreme_price': extreme_price,
                    'measured_entire_wave5_extreme_price': measured_w5_extreme,
                    'wave5_extreme_matches_source_bar_extreme': extreme_bar_matches_claim,
                    'wave5_extreme_matches_entire_wave5_global_price_extreme': extreme_matches_global,
                    'wave5_extreme_precedes_break': extreme_precedes_break,
                    'no_subsequent_wave5_part_violates_wave4_termination': no_w4_violation,
                    'post_break_wave5_bar_count': len(post_break_w5) if post_break_w5 else 0,
                    'post_wave5_external_market_reaction_excluded': True,
                    'exception_is_contextual_not_canonical': True}, severity='CONTEXTUAL',
                    source_page=('6-2', 254), qow=['QOW-1544'],
                    note='The 2-4 break must occur inside the identity-bound Wave-5 subdivision after its measured global extreme; all prices from the break candle through the Wave-5 end must respect the Wave-4 termination.'))

    # 2. Complete W1/W3/W5 extension conditions.
    if fam in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE', 'TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION'):
        ext = _extension(c)
        p0, p1, p2, p3, p4, p5 = (_ep(c, x) for x in ('0', 1, 2, 3, 4, 5))
        if ext in ('1', 'FIRST', '1ST'):
            w4_zone = _wave_zone(bars, p3, p4) if bars is not None and p3 is not None and p4 is not None else None
            exact_w4_return = (_first_level_touch(bars, p5, _price(p4), 'DOWN' if _price(p5) > _price(p0) else 'UP')
                               if bars is not None and p5 is not None and p4 is not None and p0 is not None else None)
            w2_zone = _wave_zone(bars, p1, p2) if bars is not None and p1 is not None and p2 is not None else None
            position = _norm(c.get('larger_degree_position'))
            w2_expected = True if position in ('WAVE_1', '1', 'WAVE_5', '5') else False if position in ('WAVE_3', '3') else None
            w2_return = _first_zone_intersection(bars, p5, w2_zone) if w2_expected and w2_zone else None
            beyond_w2 = (_first_level_beyond(bars, p5, _price(p2), 'DOWN' if _price(p5) > _price(p0) else 'UP')
                         if bars is not None and p5 is not None and p2 is not None and p0 is not None else None)
            result = 'PASS' if exact_w4_return is not None else 'UNTESTABLE' if w4_zone is None else 'PENDING'
            rows.append(_row_pcl15('CH6-I-W1X-RETURN-TO-WAVE4-TERMINATION', result, {
                'measured_return_to_wave4_termination': exact_w4_return,
                'wave4_termination_price': _price(p4) if p4 else None,
                'wave4_zone': w4_zone,
                'wave2_zone': w2_zone,
                'larger_degree_position': position or None,
                'wave2_zone_expected_by_source_context': w2_expected,
                'wave2_zone_expectation_state': 'EXPECTED' if w2_expected is True else 'NOT_EXPECTED_FOR_WAVE3_EXTENSION' if w2_expected is False else 'UNRESOLVED_LARGER_DEGREE_POSITION',
                'measured_return_to_wave2_zone': w2_return,
                'move_beyond_wave2_termination': beyond_w2,
                'higher_degree_impulse_or_correction_implication': beyond_w2 is not None,
            }, source_page=('6-2', 254), note='The exact wave-4 termination return is the hard condition. Wave-2 zone behaviour is contextual and degree-position dependent.'))
            if beyond_w2 is not None:
                rows.append(_row_pcl15('CH6-I-W1X-BEYOND-WAVE2-IMPLICATION', 'CONTEXTUAL', {
                    'measured_beyond_wave2_termination': beyond_w2,
                    'alternatives': ['LARGER_DEGREE_IMPULSION_COMPLETED', 'LARGER_DEGREE_CORRECTION_COMPLETED']
                }, severity='CONTEXTUAL', source_page=('6-2', 254)))
        elif ext in ('3', 'THIRD', '3RD'):
            w4_zone = _wave_zone(bars, p3, p4) if bars is not None and p3 is not None and p4 is not None else None
            zone_touch = _first_zone_intersection(bars, p5, w4_zone) if w4_zone else None
            adverse = _post_pattern_adverse_extreme(c, bars)
            ratio = None
            if adverse and adverse['entire_pattern_length'] > 0:
                ratio = adverse['retracement_distance'] / adverse['entire_pattern_length']
            higher_degree = None if ratio is None else ratio > 0.618
            result = 'PASS' if zone_touch is not None else 'UNTESTABLE' if w4_zone is None else 'PENDING'
            rows.append(_row_pcl15('CH6-I-W3X-RETURN-TO-WAVE4-ZONE', result, {
                'wave4_internal_zone': w4_zone, 'measured_post_pattern_zone_intersection': zone_touch,
                'wave4_termination_price': _price(p4) if p4 else None,
                'distance_from_wave4_termination_at_return': None if zone_touch is None or p4 is None else (0.0 if zone_touch['bar_low'] <= _price(p4) <= zone_touch['bar_high'] else min(abs(zone_touch['bar_low']-_price(p4)), abs(zone_touch['bar_high']-_price(p4)))),
                'near_termination_tolerance': 'NOT_INVENTED; DESCRIPTIVE_ONLY'
            }, source_page=('6-2', 254)))
            rows.append(_row_pcl15('CH6-I-W3X-WHOLE-PATTERN-61_8-HIGHER-DEGREE',
                'CONTEXTUAL' if higher_degree else 'PENDING' if higher_degree is None else 'NOT_TRIGGERED', {
                    'measured_retracement_ratio_of_entire_pattern': ratio,
                    'strict_threshold': 0.618, 'condition': 'RATIO_STRICTLY_GREATER_THAN_0_618',
                    'higher_degree_impulse_completion_implication': higher_degree,
                    'adverse_extreme': adverse,
                }, severity='CONTEXTUAL', source_page=('6-2', 254)))
        elif ext in ('5', 'FIFTH', '5TH'):
            base_rows = [r for r in base_result.get('rules', []) if r.get('rule_id') == RULE_IDS['IMPULSE_W5X']]
            measured = base_rows[0].get('evidence', {}) if base_rows else {}
            full = measured.get('wave5_complete_retrace')
            if base_rows and full is False and measured.get('retracement_ratio') is not None and measured.get('retracement_ratio') < 0.618:
                base_rows[0]['result'] = 'PENDING'
                base_rows[0].setdefault('evidence', {})['finite_window_status'] = '61_8_PERCENT_NOT_YET_OBSERVED; NO_DEADLINE_IN_CHAPTER_6'
            ratio = measured.get('retracement_ratio')
            if full is True:
                base_rows[0]['result'] = 'CONTEXTUAL'
                rows.append(_row_pcl15('CH6-I-W5X-FULL-RETRACE-ALTERNATIVES', 'CONTEXTUAL', {
                    'measured_full_wave5_retrace': True,
                    'alternatives': ['LARGER_IMPULSE_WHICH_IS_ALSO_A_FIFTH_EXTENSION', 'C_WAVE_OF_FLAT_OR_ZIGZAG'],
                    'canonical_alternative_selection': 'NONE'
                }, severity='CONTEXTUAL', source_page=('6-2', 254)))
            elif ratio is not None and ratio >= 0.618:
                rows.append(_row_pcl15('CH6-I-W5X-MINIMUM_61_8_MEASURED', 'PASS', {
                    'measured_wave5_retracement_ratio': ratio, 'minimum': 0.618,
                    'full_wave5_retrace': False,
                    'trend_continuation_condition_met': True
                }, source_page=('6-2', 254)))
            elif ratio is not None:
                rows.append(_row_pcl15('CH6-I-W5X-MINIMUM_61_8_MEASURED', 'PENDING', {
                    'measured_wave5_retracement_ratio': ratio, 'minimum': 0.618,
                    'full_wave5_retrace': False,
                    'interpretation': 'THRESHOLD_NOT_YET_OBSERVED_WITHIN_SUPPLIED_WINDOW; NOT_A_CONFIRMED_FAILURE'
                }, severity='CONTEXTUAL', source_page=('6-2', 254)))

    # 3. Contracting-Triangle Stage 2: source-bound Triangle extremes, linked
    # post-E Impulse, duration and CH4 Non-Limiting subtype.
    if fam in ('TRIANGLE_CONTRACTING', 'CONTRACTING_TRIANGLE') or (
            fam == 'TRIANGLE' and _norm(c.get('triangle_mode')) == 'CONTRACTING'):
        pa, pb, pc, pd, pe = (_ep(c, x) for x in ('a', 'b', 'c', 'd', 'e'))
        geometry_ok = all(x is not None for x in (pa, pb, pc, pd, pe))
        a_i, e_i = (_idx(pa), _idx(pe)) if geometry_ok else (None, None)
        tri_path = _bars_between(bars, a_i, e_i, inclusive=True) if geometry_ok and bars is not None else None
        if tri_path:
            tri_high = max(b['high'] for b in tri_path)
            tri_low = min(b['low'] for b in tri_path)
        else:
            tri_high = tri_low = None
        linked_thrust = post.get('following_thrust_candidate')
        link_ok, link_errors = _linked_child_valid(c, linked_thrust, 'POST_TRIANGLE_THRUST')
        # Thrust child starts exactly at E. Identity match must be by pivot id,
        # not merely equal endpoint price.
        child_origin = _ep(linked_thrust, '0') if isinstance(linked_thrust, Mapping) else None
        e_pivot_id = pe.get('pivot_id') if isinstance(pe, Mapping) else None
        origin_matches = isinstance(child_origin, Mapping) and child_origin.get('pivot_id') == e_pivot_id
        thrust_alignment = (_validate_pivots_against_observed_bars(linked_thrust, bars)
                            if isinstance(linked_thrust, Mapping) and bars is not None
                            else {'status':'UNTESTABLE','errors':['THRUST_CHILD_OHLC_PATH_MISSING']})
        if isinstance(linked_thrust, Mapping) and link_ok and origin_matches and bars is not None and thrust_alignment.get('status') == 'PASS':
            child_end = _ep(linked_thrust, '5')
            end_i = _idx(child_end) if child_end is not None else None
            thrust_path = _bars_between(bars, e_i, end_i, inclusive=False) if end_i is not None and end_i > e_i else None
            child_start_price = _price(child_origin)
            child_end_price = _price(child_end) if child_end is not None else None
            thrust_up = child_end_price > child_start_price if None not in (child_start_price, child_end_price) else None
            breaks_extreme = None if not thrust_path or tri_high is None or tri_low is None or thrust_up is None else (
                max(b['high'] for b in thrust_path) > tri_high if thrust_up else min(b['low'] for b in thrust_path) < tri_low)
            triangle_duration = e_i - a_i if None not in (a_i, e_i) else None
            thrust_duration = end_i - e_i if None not in (end_i, e_i) else None
        else:
            thrust_path = None; breaks_extreme = None; triangle_duration = None; thrust_duration = None
            end_i = None; thrust_up = None
        source_valid, source_ch4 = _source_ch4_record_valid(c)
        subtype = _norm(source_ch4.get('triangle_subtype', source_ch4.get('subtype', ''))) if source_valid else ''
        declared_nonlimiting = subtype in ('NON_LIMITING', 'NONLIMITING', 'NON_LIMITING_TRIANGLE')
        if subtype in ('LIMITING', 'LIMITING_TRIANGLE'):
            time_pass = None if thrust_duration is None or triangle_duration is None else thrust_duration < 0.5 * triangle_duration
            nonlimiting_state = 'LIMITING'
        elif declared_nonlimiting:
            time_pass = True if thrust_duration is not None and triangle_duration is not None else None
            nonlimiting_state = 'NON_LIMITING_EXEMPTION_BOUND_TO_CH4_RECORD'
        else:
            time_pass = None
            nonlimiting_state = 'SUBTYPE_UNRESOLVED'
        if breaks_extreme is False:
            thrust_result = 'FAIL'
        elif breaks_extreme is None or time_pass is None:
            thrust_result = 'UNTESTABLE'
        elif breaks_extreme is True and time_pass is True:
            thrust_result = 'PASS'
        elif breaks_extreme is True and time_pass is False:
            thrust_result = 'FAIL'
        else:
            thrust_result = 'UNTESTABLE'
        rows.append(_row_pcl15('CH6-T-CONTRACTING-THRUST-TIME', thrust_result, {
            'triangle_high_from_ohlc': tri_high, 'triangle_low_from_ohlc': tri_low,
            'triangle_path_bar_count': len(tri_path) if tri_path else None,
            'thrust_candidate_id': linked_thrust.get('candidate_id') if isinstance(linked_thrust, Mapping) else None,
            'thrust_link_valid': link_ok, 'thrust_link_errors': link_errors,
            'thrust_child_ohlc_pivot_alignment': thrust_alignment,
            'thrust_origin_matches_wave_e_pivot_id': origin_matches,
            'thrust_direction': 'UP' if thrust_up is True else 'DOWN' if thrust_up is False else None,
            'thrust_exceeds_triangle_extreme': breaks_extreme,
            'triangle_duration_bars': triangle_duration, 'thrust_duration_bars_from_e_end': thrust_duration,
            'strict_time_limit': 'LESS_THAN_50_PERCENT_OF_TRIANGLE_DURATION',
            'non_limiting_classification': nonlimiting_state, 'source_ch4_record_sha256_verified': source_valid,
            'source_ch4_record_authentication': 'CONTENT_HASH_ONLY_NOT_UPSTREAM_CH4_AUTHENTICATION; MDA_2_1_REQUIRED',
            'source_ch4_subtype': subtype or None,
            'caller_thrust_exceeds_triangle_extreme_ignored': post.get('thrust_exceeds_triangle_extreme'),
            'caller_non_limiting_triangle_ignored': post.get('non_limiting_triangle'),
        }, source_page=('6-6', 258), note='Non-Limiting exemption removes only the 50% timing constraint; it does not remove the thrust price-extreme requirement.'))

    # 4. Running Correction implication: following move length must be >= 161.8%
    # of the preceding same-degree wave/group. "Very explosive" remains a
    # distinct qualitative requirement with no invented velocity threshold.
    if fam in ('RUNNING_CORRECTION', 'DOUBLE_THREE_RUNNING_CORRECTION', 'TRIPLE_THREE_RUNNING_CORRECTION'):
        preceding = c.get('preceding_wave_group')
        following = post.get('following_impulse_candidate')
        preceding_declared = isinstance(preceding, Mapping)
        spt = preceding.get('start_pivot') if preceding_declared else None
        ept = preceding.get('end_pivot') if preceding_declared else None
        _running_origin = _ep(c, '0')
        preceding_identity_ok = bool(
            preceding_declared
            and preceding.get('parent_candidate_id') == c.get('candidate_id')
            and preceding.get('degree', preceding.get('degree_label')) == c.get('degree', c.get('degree_label'))
            and preceding.get('timeframe') == c.get('timeframe')
            and isinstance(spt, Mapping) and isinstance(ept, Mapping)
            and spt.get('pivot_id') and ept.get('pivot_id')
            and _price(spt) is not None and _price(ept) is not None
            and isinstance(_running_origin, Mapping)
            and ept.get('pivot_id') == _running_origin.get('pivot_id')
            and _idx(spt) is not None and _idx(ept) is not None and _idx(spt) < _idx(ept)
        )
        if preceding_identity_ok:
            preceding_start_ok, preceding_start_bar, preceding_start_error = _observed_pivot_matches_bar(spt, bars)
            preceding_end_ok, preceding_end_bar, preceding_end_error = _observed_pivot_matches_bar(ept, bars)
        else:
            preceding_start_ok = preceding_end_ok = False
            preceding_start_bar = preceding_end_bar = None
            preceding_start_error = preceding_end_error = 'PRECEDING_GROUP_IDENTITY_OR_CHRONOLOGY_INVALID'
        preceding_ok = bool(preceding_identity_ok and preceding_start_ok and preceding_end_ok)
        preceding_alignment = {
            'status': 'PASS' if preceding_ok else 'UNTESTABLE',
            'start_pivot_matches_observed_bar': preceding_start_ok,
            'start_pivot_error': preceding_start_error,
            'end_pivot_matches_observed_bar': preceding_end_ok,
            'end_pivot_error': preceding_end_error,
            'chronological_start_before_end': bool(_idx(spt) is not None and _idx(ept) is not None and _idx(spt) < _idx(ept)),
            'parent_candidate_id_matches': bool(preceding_declared and preceding.get('parent_candidate_id') == c.get('candidate_id')),
            'same_degree': bool(preceding_declared and preceding.get('degree', preceding.get('degree_label')) == c.get('degree', c.get('degree_label'))),
            'same_timeframe': bool(preceding_declared and preceding.get('timeframe') == c.get('timeframe')),
            'terminal_pivot_matches_correction_origin': bool(isinstance(_running_origin, Mapping) and isinstance(ept, Mapping) and ept.get('pivot_id') == _running_origin.get('pivot_id')),
            'authority': 'CONTENT_BOUND_OHLC_COMPATIBILITY_ONLY_NOT_PIVOT_DISCOVERY_AUTHORITY',
        }
        follow_ok, follow_errors = _linked_child_valid(c, following, 'RUNNING_CORRECTION_FOLLOWING_IMPULSE')
        if isinstance(following, Mapping):
            follow_family = _norm(following.get('pattern_family', following.get('family')))
            follow_endpoints = following.get('endpoints') if isinstance(following.get('endpoints'), Mapping) else {}
            required_roles = ('0', '1', '2', '3', '4', '5')
            missing_roles = [role for role in required_roles if _ep(following, role) is None]
            if follow_family not in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE'):
                follow_ok = False; follow_errors = list(follow_errors) + ['FOLLOWING_CANDIDATE_NOT_STANDARD_IMPULSE']
            if following.get('pattern_complete') is not True:
                follow_ok = False; follow_errors = list(follow_errors) + ['FOLLOWING_IMPULSE_NOT_COMPLETE']
            if missing_roles:
                follow_ok = False; follow_errors = list(follow_errors) + ['FOLLOWING_IMPULSE_ENDPOINT_ROLES_MISSING:' + ','.join(missing_roles)]
        f0, f5 = (_ep(following, x) for x in ('0', '5')) if isinstance(following, Mapping) else (None, None)
        corr_end = _ep(c, 'c')
        contiguous = bool(f0 and corr_end and f0.get('pivot_id') == corr_end.get('pivot_id'))
        preceding_length = abs(_price(ept)-_price(spt)) if preceding_ok else None
        _follow_alignment = _validate_pivots_against_observed_bars(following, bars) if isinstance(following, Mapping) and bars is not None else {'status':'UNTESTABLE','errors':['FOLLOWING_CHILD_OHLC_PATH_MISSING']}
        following_length = abs(_price(f5)-_price(f0)) if f0 and f5 and _price(f0) is not None and _price(f5) is not None else None
        ratio = (following_length / preceding_length if follow_ok and contiguous and preceding_ok and _follow_alignment.get('status') == 'PASS' and preceding_length not in (None, 0) and following_length is not None else None)
        threshold_pass = None if ratio is None else ratio >= 1.618
        numeric_result = 'PASS' if threshold_pass is True else 'FAIL' if threshold_pass is False else 'UNTESTABLE'
        rows.append(_row_pcl15('CH6-GENERAL-RUNNING-CORRECTION-161_8', numeric_result, {
            'preceding_group_identity_valid': preceding_ok,
            'preceding_group_structural_identity_valid': preceding_identity_ok,
            'preceding_group_observed_pivot_alignment': preceding_alignment,
            'preceding_group_candidate_id': preceding.get('candidate_id') if isinstance(preceding, Mapping) else None,
            'preceding_group_length': preceding_length,
            'following_impulse_candidate_id': following.get('candidate_id') if isinstance(following, Mapping) else None,
            'following_impulse_identity_valid': follow_ok,
            'following_impulse_identity_errors': follow_errors,
            'following_impulse_observed_bar_alignment': _follow_alignment,
            'following_impulse_origin_matches_correction_terminal': contiguous,
            'following_impulse_length': following_length,
            'measured_ratio': ratio, 'required_ratio': 1.618, 'inclusive_threshold': True,
            'caller_next_move_length_ignored': post.get('next_move_length'),
            'caller_next_move_impulsive_ignored': post.get('next_move_impulsive'),
            'caller_preceding_wave_or_group_length_ignored': post.get('preceding_wave_or_group_length'),
        }, source_page=('6-7', 259)))
        rows.append(_row_pcl15('CH6-G-RUNNING-CORRECTION-VERY-EXPLOSIVE-QUALITY', 'UNTESTABLE', {
            'qualitative_requirement': 'VERY_EXPLOSIVE',
            'numeric_velocity_threshold_in_source': None,
            'caller_next_move_impulsive_ignored': post.get('next_move_impulsive'),
            'review_required': 'SOURCE_ADJUDICATION_OR_DOCUMENTED_ANALYST_REVIEW',
        }, severity='CONTEXTUAL', source_page=('6-7', 259),
            note='The source provides no numerical velocity threshold. A 161.8% distance result cannot fabricate the separate qualitative explosive-strength condition.'))

    # 5. A complex correction can only be confirmed through its exact terminal
    # Standard child candidate. Replace the PCL-1.2 placeholder row.
    if ('DOUBLE' in fam or 'TRIPLE' in fam or 'COMBINATION' in fam or c.get('is_complex_correction') is True):
        rows.append(_evaluate_terminal_standard_child(c))

    return rows, reassessment


def evaluate_candidate(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    base = _evaluate_candidate_pcl12(candidate)
    extra, reassessment = _evaluate_pcl15_extra(candidate, base)
    result = dict(base)
    rules = list(base.get('rules') or [])
    upstream_identity = validate_ch3_ch4_ch5_identity(candidate)
    if candidate.get('candidate_origin') in {'CH3_CH4_CH5_SPECIALIST_BRANCH', 'CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE'}:
        upstream_rule = 'PASS' if upstream_identity.get('valid') is True else 'FAIL'
        rules.append(_row_pcl15('CH6-CH3-CH4-CH5-IMMUTABLE-CANDIDATE-IDENTITY', upstream_rule,
            upstream_identity, severity='HARD', source_page=('6-1',253),
            note='The exact composite source identity is recomputed. This is content integrity, not provider authentication.'))
    else:
        upstream_identity = {**upstream_identity, 'status':'UNBOUND_EXTERNAL_BRANCH', 'valid':False,
                             'errors':list(upstream_identity.get('errors') or []) + ['EXTERNAL_BRANCH_HAS_NO_CH3_CH4_CH5_IDENTITY']}
        rules.append(_row_pcl15('CH6-CH3-CH4-CH5-IMMUTABLE-CANDIDATE-IDENTITY','UNTESTABLE',
            upstream_identity, severity='HARD', source_page=('6-1',253),
            note='External candidates remain preserved but cannot claim CH3-to-CH5 lineage.'))
    fam = _norm(candidate.get('pattern_family', candidate.get('family')))
    ext = _extension(candidate)
    # Replace PCL-1.2 placeholders with the source-bound PCL-1.5 rows.
    replace_ids = set()
    if fam in ('IMPULSE', 'STANDARD_IMPULSE', 'IMPULSION', 'TRENDING_IMPULSE', 'TERMINAL', 'TERMINAL_IMPULSE', 'TERMINAL_IMPULSION'):
        if ext in ('1', 'FIRST', '1ST'):
            replace_ids.add(RULE_IDS['IMPULSE_W1X'])
        if ext in ('3', 'THIRD', '3RD'):
            replace_ids.add(RULE_IDS['IMPULSE_W3X'])
    if fam in ('TRIANGLE_CONTRACTING', 'CONTRACTING_TRIANGLE') or (fam == 'TRIANGLE' and _norm(candidate.get('triangle_mode')) == 'CONTRACTING'):
        replace_ids.add(RULE_IDS['TRIANGLE_CONTRACTING_STAGE2'])
    if fam in ('RUNNING_CORRECTION', 'DOUBLE_THREE_RUNNING_CORRECTION', 'TRIPLE_THREE_RUNNING_CORRECTION'):
        replace_ids.add(RULE_IDS['RUNNING_1618'])
    if ('DOUBLE' in fam or 'TRIPLE' in fam or 'COMBINATION' in fam or candidate.get('is_complex_correction') is True):
        replace_ids.add('CH6-C-COMPLEX-TERMINAL-STANDARD')
    if replace_ids:
        rules = [r for r in rules if r.get('rule_id') not in replace_ids]
    # Verify pivot-to-source-bar identity for every observed-path calculation.
    p = candidate.get('post_pattern') if isinstance(candidate.get('post_pattern'), Mapping) else {}
    bars, path_ctx = _observed_path(candidate, p)
    if bars is not None:
        alignment = _validate_pivots_against_observed_bars(candidate, bars)
        extra.append(_row_pcl15('CH6-OHLC-PIVOT-BAR-ALIGNMENT', alignment['status'], alignment,
                                severity='HARD', source_page=('6-1', 253)))
    behavior_failures = [
        r for r in (list(base.get('rules') or []) + list(extra))
        if r.get('severity') == 'HARD' and r.get('result') == 'FAIL'
        and str(r.get('rule_id', '')).startswith(('CH6-I-', 'CH6-C-', 'CH6-T-', 'CH6-G-'))
    ]
    if behavior_failures:
        failed_ids = sorted(set(str(r.get('rule_id')) for r in behavior_failures))
        reassessment.append('PROGRESS_LABEL_REVIEW_WITHOUT_AUTOMATIC_MUTATION')
        extra.append(_row_pcl15('CH6-REASSESSMENT-PROGRESS-LABEL-REVIEW', 'CONTEXTUAL', {
            'triggering_failed_rule_ids': failed_ids,
            'source_guidance': 'Review Progress Labels and nearby structural interpretation before discarding the entire wave count; return to Chapter 3 only if local reassessment is insufficient.',
            'preserve_original_candidate_and_alternatives': True,
            'permitted_review_actions': ['LOCAL_PROGRESS_LABEL_REVIEW', 'WAVE4_COMPLETION_OR_TERMINAL_DEVELOPMENT_REASSESSMENT', 'CH3_REASSESSMENT_IF_NEEDED'],
            'automatic_progress_label_mutation': False,
            'automatic_canonical_replacement': False,
        }, severity='CONTEXTUAL', source_page=('6-3', 255),
            note='This is a reassessment instruction, not permission to rewrite labels or discard competing counts.'))
    rules.extend(extra)
    blockers = list(base.get('hard_blockers') or [])
    pending = list(base.get('pending_rules') or [])
    for row in extra:
        rid, status = row.get('rule_id'), row.get('result')
        if status == 'FAIL' and row.get('severity') == 'HARD':
            blockers.append(rid)
        elif status in ('PENDING', 'UNTESTABLE', 'CONTEXTUAL'):
            pending.append(rid)
    blockers = sorted(set(blockers))
    pending = sorted(set(pending))
    result['engine'] = ENGINE_VERSION
    result['candidate_branch'] = _candidate_branch_descriptor(candidate)
    result['alternative_preservation'] = {'input_branch_retained': True, 'selection': 'NONE',
        'deduplicated': False, 'ranked': False, 'structural_mutation_allowed': False}
    result['rules'] = rules
    result['upstream_candidate_identity_binding'] = upstream_identity
    if candidate.get('candidate_origin') in {'CH3_CH4_CH5_SPECIALIST_BRANCH', 'CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE'} and not upstream_identity.get('valid'):
        blockers = sorted(set(blockers + ['CH6_CH3_CH4_CH5_IMMUTABLE_IDENTITY_INVALID']))
    elif candidate.get('candidate_origin') not in {'CH3_CH4_CH5_SPECIALIST_BRANCH', 'CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE'}:
        pending = sorted(set(pending + ['CH6_CH3_CH4_CH5_IDENTITY_NOT_BOUND_EXTERNAL_BRANCH']))
    result['hard_blockers'] = blockers
    result['pending_rules'] = pending
    result['reassessment_triggers'] = sorted(set(list(base.get('reassessment_triggers') or []) + reassessment))
    result['status'] = 'BLOCKED' if blockers else 'PENDING' if pending else 'PASS'
    result['certification_authority'] = 'NONE'
    result['canonical_selection'] = 'NONE'
    result['structural_mutation_allowed'] = False
    result['final_lock_permitted'] = False
    result['audit_sha256'] = _hash({'base': base.get('audit_sha256'), 'rules': rules,
                                   'candidate_branch': result['candidate_branch'],
                                   'upstream_candidate_identity_binding': upstream_identity,
                                   'pcl15_reassessment': reassessment})
    return result


CH6_AGGREGATE_SCHEMA = 'NEOWAVE_CH6_AGGREGATE_RESULT_V2'
CH6_AGGREGATE_REQUIRED_FIELDS = (
    'schema', 'engine', 'source_authority', 'status',
    'candidate_count', 'input_candidate_count', 'evaluated_candidate_count',
    'rejected_candidate_count', 'invalid_candidate_count',
    'candidate_evaluation_error_count', 'candidate_status_counts',
    'candidates', 'rejected_candidates', 'candidate_evaluation_errors',
    'alternative_sets', 'alternatives_preserved', 'alternative_preservation_policy',
    'candidate_id_collisions', 'hard_blockers', 'pending_rules', 'warnings',
    'certification_holds', 'final_lock_permitted', 'final_lock_permission',
    'canonical_selection', 'structural_mutation_allowed',
    'certification_authority', 'determinism_sha256',
)


def _aggregate_candidate_failure(candidate: Mapping[str, Any], input_index: int, exc: Exception) -> Dict[str, Any]:
    """Represent an evaluation exception as a visible failed row, never drop it."""
    candidate_id = candidate.get('candidate_id')
    failure = {
        'candidate_id': candidate_id,
        'candidate_input_index': input_index,
        'pattern_family': candidate.get('pattern_family', candidate.get('family')),
        'status': 'BLOCKED',
        'evaluation_status': 'FAILED_VALIDATION',
        'rules': [],
        'hard_blockers': ['CH6_CANDIDATE_EVALUATION_EXCEPTION'],
        'pending_rules': [],
        'warnings': [],
        'reassessment_triggers': [],
        'certification_authority': 'NONE',
        'canonical_selection': 'NONE',
        'structural_mutation_allowed': False,
        'final_lock_permitted': False,
        'error': {'type': type(exc).__name__, 'message': str(exc)[:1000]},
    }
    failure['audit_sha256'] = _hash({k: v for k, v in failure.items() if k != 'audit_sha256'})
    return failure


def _aggregate_status_counts(rows):
    counts = {'PASS': 0, 'PENDING': 0, 'BLOCKED': 0, 'FAILED_VALIDATION': 0, 'OTHER': 0}
    for row in rows:
        status = str(row.get('status') or 'OTHER').upper()
        if status in counts:
            counts[status] += 1
        else:
            counts['OTHER'] += 1
        if row.get('evaluation_status') == 'FAILED_VALIDATION' and status != 'FAILED_VALIDATION':
            counts['FAILED_VALIDATION'] += 1
    return counts


def refresh_aggregate_result_contract(result: Mapping[str, Any]) -> Dict[str, Any]:
    """Normalize a CH6 aggregate after the full-stack caller appends holds.

    This boundary is intentionally non-certifying: no candidate or aggregate
    status can grant Chapter 6 final-lock authority.
    """
    out = dict(result) if isinstance(result, Mapping) else {}
    rows = [dict(r) for r in (out.get('candidates') or []) if isinstance(r, Mapping)]
    # Candidate-level PASS is an evaluation result, not final-lock authority.
    for row in rows:
        row['final_lock_permitted'] = False
        row['certification_authority'] = 'NONE'
        row['canonical_selection'] = 'NONE'
        row['structural_mutation_allowed'] = False
    out['candidates'] = rows

    rejected = [dict(x) for x in (out.get('rejected_candidates') or []) if isinstance(x, Mapping)]
    errors = [dict(x) for x in (out.get('candidate_evaluation_errors') or []) if isinstance(x, Mapping)]
    holds = [dict(x) for x in (out.get('certification_holds') or []) if isinstance(x, Mapping)]
    blockers = sorted(set(str(x) for x in (out.get('hard_blockers') or []) if x))
    pending = set(str(x) for x in (out.get('pending_rules') or []) if x)
    warnings = list(out.get('warnings') or [])

    for hold_row in holds:
        pending.update(str(x) for x in (hold_row.get('pending_rules') or []) if x)
    for row in rows:
        blockers.extend(str(x) for x in (row.get('hard_blockers') or []) if x)
        pending.update(str(x) for x in (row.get('pending_rules') or []) if x)
        warnings.extend(x for x in (row.get('warnings') or []) if x not in warnings)
        if row.get('status') != 'PASS' or row.get('final_lock_permitted') is not True:
            hold = {
                'candidate_id': row.get('candidate_id'),
                'candidate_input_index': row.get('candidate_input_index'),
                'status': row.get('status', 'NOT_EVALUATED'),
                'pending_rules': sorted(set(list(row.get('pending_rules') or []) +
                                            ['CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED'])),
                'final_lock_permitted': False,
            }
            if not any(h.get('candidate_id') == hold['candidate_id'] and
                       h.get('candidate_input_index') == hold['candidate_input_index'] and
                       h.get('status') == hold['status'] for h in holds):
                holds.append(hold)

    # The non-certifying boundary is an explicit aggregate hold on every path,
    # including a single candidate whose individual rule rows all PASS.
    authority_hold = {
        'code': 'CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED',
        'status': 'NOT_AUTHORIZED',
        'pending_rules': ['CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED'],
        'reason': 'Chapter 6 is an evidence evaluator and cannot grant final Level Lock authority.',
        'final_lock_permitted': False,
    }
    if not any(h.get('code') == authority_hold['code'] for h in holds):
        holds.append(authority_hold)
    pending.add('CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED')

    candidate_count = len(rows)
    input_count = int(out.get('input_candidate_count', candidate_count + len(rejected)))
    invalid_count = int(out.get('invalid_candidate_count', len(rejected)))
    evaluation_error_count = int(out.get('candidate_evaluation_error_count', len(errors)))
    blockers = sorted(set(blockers))
    pending_list = sorted(pending)
    status = 'BLOCKED' if blockers else 'PENDING'

    out.update({
        'schema': CH6_AGGREGATE_SCHEMA,
        'engine': out.get('engine', ENGINE_VERSION),
        'source_authority': out.get('source_authority', SOURCE_AUTHORITY),
        'status': status,
        'candidate_count': candidate_count,
        'input_candidate_count': input_count,
        'evaluated_candidate_count': candidate_count,
        'rejected_candidate_count': len(rejected),
        'invalid_candidate_count': invalid_count,
        'candidate_evaluation_error_count': evaluation_error_count,
        'candidate_status_counts': _aggregate_status_counts(rows),
        'candidates': rows,
        'rejected_candidates': rejected,
        'candidate_evaluation_errors': errors,
        'alternative_sets': list(out.get('alternative_sets') or []),
        'alternatives_preserved': list(out.get('alternatives_preserved') or [r.get('candidate_branch') for r in rows]),
        'alternative_preservation_policy': out.get('alternative_preservation_policy', 'NO_DEDUPE_NO_RANK_NO_CANONICAL_SELECTION'),
        'candidate_id_collisions': list(out.get('candidate_id_collisions') or []),
        'hard_blockers': blockers,
        'pending_rules': pending_list,
        'warnings': warnings,
        'certification_holds': holds,
        'final_lock_permitted': False,
        'final_lock_permission': {
            'permitted': False,
            'decision': 'NOT_AUTHORIZED',
            'authority': 'NONE',
            'reason_codes': ['CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED'],
            'required_external_authority': 'V4_17_FINAL_AUTHORITY_CONTROLLER',
        },
        'canonical_selection': 'NONE',
        'structural_mutation_allowed': False,
        'certification_authority': 'NONE',
    })
    digest_payload = {k: v for k, v in out.items() if k != 'determinism_sha256'}
    out['determinism_sha256'] = _hash(digest_payload)
    # Guard the public contract: this assertion is deterministic and prevents
    # future return paths from omitting a required aggregate field unnoticed.
    missing = [key for key in CH6_AGGREGATE_REQUIRED_FIELDS if key not in out]
    if missing:
        raise RuntimeError('CH6_AGGREGATE_SCHEMA_INCOMPLETE:' + ','.join(missing))
    return out


def empty_aggregate_result(reason_code: str = 'CH6_NO_STRUCTURED_CANDIDATES', *, error: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Return the same complete aggregate schema for caller-side empty/error paths."""
    rejected = []
    errors = []
    result = {
        'engine': ENGINE_VERSION,
        'source_authority': SOURCE_AUTHORITY,
        'input_candidate_count': 0,
        'candidate_count': 0,
        'evaluated_candidate_count': 0,
        'rejected_candidate_count': 0,
        'invalid_candidate_count': 0,
        'candidate_evaluation_error_count': 0,
        'candidate_status_counts': _aggregate_status_counts([]),
        'candidates': [], 'rejected_candidates': rejected, 'candidate_evaluation_errors': errors,
        'alternative_sets': [], 'alternatives_preserved': [],
        'alternative_preservation_policy': 'NO_DEDUPE_NO_RANK_NO_CANONICAL_SELECTION',
        'candidate_id_collisions': [], 'hard_blockers': [reason_code],
        'pending_rules': [], 'warnings': [], 'certification_holds': [],
        'final_lock_permitted': False,
        'canonical_selection': 'NONE', 'structural_mutation_allowed': False,
        'certification_authority': 'NONE',
    }
    if error:
        result['aggregate_error'] = dict(error)
    return refresh_aggregate_result_contract(result)


def evaluate_candidates(candidates):
    """Return a schema-complete, fail-closed aggregate; preserve every input branch."""
    rejected = []
    collection_valid = True
    if isinstance(candidates, Mapping):
        raw = [candidates]
    elif isinstance(candidates, (list, tuple)):
        raw = list(candidates)
    else:
        raw = []
        collection_valid = False
        rejected.append({'input_index': None, 'rejection_code': 'CH6_CANDIDATE_COLLECTION_INVALID',
                         'input_type': type(candidates).__name__,
                         'reason': 'Expected one candidate mapping or an ordered list/tuple of candidate mappings.'})

    rows = []
    errors = []
    blockers = []
    for input_index, candidate in enumerate(raw):
        if not isinstance(candidate, Mapping):
            rejected.append({'input_index': input_index, 'rejection_code': 'CH6_MALFORMED_CANDIDATE_INPUT',
                             'input_type': type(candidate).__name__,
                             'reason': 'Candidate entry is not a mapping; raw value is not copied into the result.'})
            blockers.append('CH6_MALFORMED_CANDIDATE_INPUT')
            continue
        try:
            evaluated = evaluate_candidate(candidate)
            if not isinstance(evaluated, Mapping):
                raise TypeError('evaluate_candidate returned a non-mapping result')
            evaluated = dict(evaluated)
        except Exception as exc:
            evaluated = _aggregate_candidate_failure(candidate, input_index, exc)
            errors.append({'candidate_id': candidate.get('candidate_id'), 'input_index': input_index,
                           'error_type': type(exc).__name__, 'error_message': str(exc)[:1000],
                           'rejection_code': 'CH6_CANDIDATE_EVALUATION_EXCEPTION'})
            blockers.append('CH6_CANDIDATE_EVALUATION_EXCEPTION')
        evaluated['candidate_input_index'] = input_index  # diagnostic provenance only; never a join key
        # Seal the exact immutable input envelope into the evaluated row. CH7
        # consumes this copy and its digest; it never dereferences the caller's
        # array by candidate name or index.
        try:
            _source_envelope = json.loads(json.dumps(candidate, sort_keys=True, separators=(',', ':'), default=str, allow_nan=False))
            evaluated['upstream_candidate_evidence_envelope'] = _source_envelope
            evaluated['upstream_candidate_evidence_envelope_sha256'] = _candidate_evidence_sha256(_source_envelope)
        except (TypeError, ValueError):
            evaluated['upstream_candidate_evidence_envelope'] = None
            evaluated['upstream_candidate_evidence_envelope_sha256'] = None
            evaluated.setdefault('hard_blockers', []).append('CH6_UPSTREAM_CANDIDATE_EVIDENCE_ENVELOPE_NOT_CANONICAL')
            evaluated['status'] = 'BLOCKED'
        # No evaluator callback, injected candidate or future branch can grant
        # authority at the aggregate boundary.
        evaluated['final_lock_permitted'] = False
        evaluated['certification_authority'] = 'NONE'
        evaluated['canonical_selection'] = 'NONE'
        evaluated['structural_mutation_allowed'] = False
        rows.append(evaluated)

    if not rows:
        blockers.append('CH6_NO_STRUCTURED_CANDIDATES')
    if not collection_valid:
        blockers.append('CH6_CANDIDATE_COLLECTION_INVALID')

    by_id = {}
    id_collisions = []
    for row in rows:
        cid = str(row.get('candidate_id') or '')
        if not cid:
            continue
        evidence_sha = row.get('upstream_candidate_evidence_envelope_sha256')
        branch_hash = (row.get('candidate_branch') or {}).get('branch_identity_sha256') if isinstance(row.get('candidate_branch'), Mapping) else None
        if cid in by_id:
            prior = by_id[cid]
            if prior.get('evidence_sha256') != evidence_sha:
                code = 'DISPLAY_ID_COLLISION_DISTINCT_EVIDENCE_RETAINED'
            else:
                code = 'DUPLICATE_EXACT_EVIDENCE_BRANCH_RETAINED'
            id_collisions.append({'candidate_id': cid, 'status': code,
                                  'first_evidence_envelope_sha256': prior.get('evidence_sha256'),
                                  'later_evidence_envelope_sha256': evidence_sha,
                                  'first_branch_identity_sha256': prior.get('branch_identity_sha256'),
                                  'later_branch_identity_sha256': branch_hash,
                                  'first_input_index': prior.get('input_index'),
                                  'later_input_index': row.get('candidate_input_index')})
        else:
            by_id[cid] = {'evidence_sha256': evidence_sha, 'branch_identity_sha256': branch_hash,
                          'input_index': row.get('candidate_input_index')}

    groups = {}
    for row in rows:
        descriptor = row.get('candidate_branch') or {}
        if not isinstance(descriptor, Mapping):
            continue
        group_id = descriptor.get('alternative_set_id')
        if not group_id:
            continue
        groups.setdefault(group_id, []).append({
            'input_index': descriptor.get('input_index', row.get('candidate_input_index')),
            'candidate_id': row.get('candidate_id'),
            'branch_kind': descriptor.get('branch_kind'),
            'pattern_family': descriptor.get('pattern_family'),
            'triangle_mode': descriptor.get('triangle_mode'),
            'correction_variant': descriptor.get('correction_variant'),
            'extension': descriptor.get('extension'),
            'status': row.get('status'),
            'audit_sha256': row.get('audit_sha256'),
        })
    alternative_sets = [
        {'alternative_set_id': group_id, 'branch_count': len(branches), 'branches': branches,
         'selection': 'NONE', 'status': 'ALTERNATIVES_PRESERVED' if len(branches) > 1 else 'SINGLE_EXPLICIT_BRANCH'}
        for group_id, branches in groups.items()
    ]
    # Display-name collisions are diagnostic metadata only. Distinct immutable
    # evidence envelopes remain independent alternatives and are never collapsed.

    holds = []
    for row in rows:
        if row.get('status') != 'PASS' or row.get('final_lock_permitted') is not True:
            holds.append({'candidate_id': row.get('candidate_id'),
                          'candidate_input_index': row.get('candidate_input_index'),
                          'status': row.get('status'),
                          'pending_rules': sorted(set(list(row.get('pending_rules') or []) +
                                                      ['CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED'])),
                          'final_lock_permitted': False})
    if len(rows) > 1:
        holds.append({'candidate_id': None, 'status': 'MULTIPLE_CANDIDATE_BRANCHES_RETAINED',
                      'candidate_ids_in_input_order': [r.get('candidate_id') for r in rows],
                      'pending_rules': ['CH6_CANONICAL_SELECTION_NOT_AUTHORIZED']})
    if id_collisions:
        holds.append({'candidate_id': None, 'status': 'DISPLAY_ID_COLLISIONS_NON_BINDING_METADATA',
                      'collisions': id_collisions,
                      'pending_rules': ['CH6_CANDIDATE_ID_IS_NOT_AN_IDENTITY_KEY']})

    result = {
        'engine': ENGINE_VERSION,
        'source_authority': SOURCE_AUTHORITY,
        'input_candidate_count': len(raw),
        'candidate_count': len(rows),
        'evaluated_candidate_count': len(rows),
        'rejected_candidate_count': len(rejected),
        'invalid_candidate_count': len(rejected),
        'candidate_evaluation_error_count': len(errors),
        'candidate_status_counts': _aggregate_status_counts(rows),
        'candidates': rows,
        'rejected_candidates': rejected,
        'candidate_evaluation_errors': errors,
        'alternative_sets': alternative_sets,
        'alternatives_preserved': [r.get('candidate_branch') for r in rows],
        'alternative_preservation_policy': 'NO_DEDUPE_NO_RANK_NO_CANONICAL_SELECTION',
        'candidate_id_collisions': id_collisions,
        'hard_blockers': sorted(set(blockers + [b for row in rows for b in (row.get('hard_blockers') or [])])),
        'pending_rules': sorted(set(p for row in rows for p in (row.get('pending_rules') or []))),
        'warnings': [w for row in rows for w in (row.get('warnings') or [])],
        'certification_holds': holds,
        'final_lock_permitted': False,
        'canonical_selection': 'NONE',
        'structural_mutation_allowed': False,
        'certification_authority': 'NONE',
    }
    return refresh_aggregate_result_contract(result)
