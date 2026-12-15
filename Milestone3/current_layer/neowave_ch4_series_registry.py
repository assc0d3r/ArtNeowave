"""Single Chapter 4 Figure 4-3 registry shared by grouping and evaluation.

Source: Mastering Elliott Wave, Figure 4-3, physical PDF page 173,
printed footer 000161, chapter-relative page 4-2. A question-mark slot in
the printed table means any Position Indicator legally allowed before the
specified base Structure class. Corrective series without final L compact
to :3 and continue through a Non-Standard pattern, per footnote 1.
"""
from __future__ import annotations

ENGINE_VERSION = "CH4-FIG43-SERIES-REGISTRY-1.2-VISUALLY-ATTESTED-STRICT-TOKENS"
SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE_LOCATOR = {"chapter_relative_page":"4-2", "physical_pdf_page":173, "printed_footer":"000161", "figure":"4-3"}
# Token grammar is the exact token union extracted from ch03_source_parity_registry.json -> position_indicator_inventory.
LEGAL_TOKENS = {"3", "5", "F3", "c3", "s5", "L3", "L5", "sL3", "x:c3"}
SERIES = (
  {"id":"CH4-F43-A", "name":"IMPULSION", "class":"IMPULSIVE", "slots":["5","F3","ANY5","F3","L5"], "length":5, "compacted_base_structure":":5"},
  {"id":"CH4-F43-B", "name":"ZIGZAG", "class":"CORRECTIVE", "slots":["5","F3","ANY5"], "length":3, "corrective":True, "compacted_base_structure":":3"},
  {"id":"CH4-F43-C", "name":"FLAT", "class":"CORRECTIVE", "slots":["F3","c3","ANY5"], "length":3, "corrective":True, "compacted_base_structure":":3"},
  {"id":"CH4-F43-D", "name":"TRIANGLE", "class":"CORRECTIVE", "slots":["F3","c3","c3","ANY3","ANY3"], "length":5, "corrective":True, "compacted_base_structure":":3"},
  {"id":"CH4-F43-E", "name":"TERMINAL", "class":"CONCLUSIVE", "slots":["F3","c3","c3","ANY3","L3"], "length":5, "compacted_base_structure":":5"},
)

def normalize_token(value):
  """Normalize only the source token with at most one optional leading colon.

  Repeated colons, embedded whitespace, and unknown case variants are not
  normalized away; malformed source labels stay visible as invalid evidence.
  """
  if not isinstance(value, str): return None
  raw=value.strip()
  if not raw or any(ch.isspace() for ch in raw): return None
  if raw == "X:C3": raw="x:c3"
  if raw.startswith(":"):
    raw=raw[1:]
    if raw.startswith(":"): return None
  return raw if raw in LEGAL_TOKENS else None

def base_class(token):
  t=normalize_token(token)
  if t == "x:c3": return "3"
  if not t: return None
  return "3" if t.endswith("3") else "5" if t.endswith("5") else None

def has_L_position(token):
  t=normalize_token(token)
  if not t: return False
  return t.startswith("L") or t.startswith("sL")

def match_series(tokens, compacted_indices=()):
  """Return every exact/wildcard Figure 4-3 match; compacted bases substitute same class only."""
  observed=[normalize_token(x) for x in tokens]
  compacted={int(x) for x in (compacted_indices or []) if isinstance(x,int) and not isinstance(x,bool)}
  if not observed or any(x is None or x == "x:c3" for x in observed): return []
  matches=[]
  for row in SERIES:
    slots=row["slots"]
    if len(observed) != len(slots): continue
    ok=True
    for i,(got,want) in enumerate(zip(observed, slots)):
      if want.startswith("ANY"):
        cls=want[3]
        if base_class(got) != cls: ok=False; break
        if want.endswith("NON_L") and has_L_position(got): ok=False; break
      elif got != want:
        if i in compacted and base_class(got)==base_class(want):
          continue
        ok=False; break
    if ok: matches.append(row["name"])
  return matches


def validate_tokens(tokens):
  normalized=[normalize_token(x) for x in (tokens or [])]
  if not normalized: return {"status":"UNTESTABLE", "invalid_tokens":[], "normalized":[]}
  invalid=[str(raw) for raw,norm in zip(tokens, normalized) if norm is None]
  return {"status":"FAIL" if invalid else "PASS", "invalid_tokens":invalid, "normalized":normalized}
