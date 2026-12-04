"""Home Assistant shadow diagnostics."""
from time import monotonic, time
from .const import DOMAIN

async def async_get_config_entry_diagnostics(hass, entry):
    runtime = hass.data[DOMAIN][entry.entry_id]
    records = runtime["journal"].export(time())["records"]
    summary = runtime["comparison"].snapshot(include_records=False)
    receipts = runtime["receipt_shadow"].snapshot()
    return {"comparison_summary": {**summary, "receipt_counts": receipts["counts"],
            "unmatched_receipts": receipts["unmatched_receipts"],
            "coverage_note": "Comparison and receipts persist across restarts after this version is installed.",},
            "frigate_availability": runtime["availability"],
            "snapshot": runtime["collector"].diagnostics(monotonic()),
            "notification_receipts_shadow": runtime["receipt_shadow"].snapshot(),
            "record_count": len(records), "journal_compacted_on_restore": runtime["journal"].compacted_on_restore, "records": records,
            "comparison": runtime["comparison"].snapshot()}
