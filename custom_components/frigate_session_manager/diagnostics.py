"""Home Assistant shadow diagnostics."""
from time import monotonic, time
from .const import DOMAIN

async def async_get_config_entry_diagnostics(hass, entry):
    runtime = hass.data[DOMAIN][entry.entry_id]
    records = runtime["journal"].export(time())["records"]
    return {"frigate_availability": runtime["availability"],
            "snapshot": runtime["collector"].diagnostics(monotonic()),
            "notification_receipts_shadow": runtime["receipt_shadow"].snapshot(),
            "record_count": len(records), "records": records,
            "comparison": runtime["comparison"].snapshot()}
