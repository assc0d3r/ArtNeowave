# Local exchange-calendar overrides

`engine/milestone3/current_layer/exchange_sessions.py` contains the bundled 2026 NSE equities calendar. To configure another officially verified calendar year, create `NSE.json` in this directory:

```json
{
  "years": {
    "2027": ["YYYY-MM-DD", "YYYY-MM-DD"]
  }
}
```

Replace the placeholders with the complete official equity-segment trading holiday dates for that year. When a year key is present, that list replaces the bundled list for that year. The override is not authenticated automatically; maintainers should verify it against official exchange notices before use. Unsupported years or exchanges fail closed for forecast ETA and never cause the system to guess timestamps.
