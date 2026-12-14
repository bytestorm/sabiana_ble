"""Constants for the Sabiana BLE integration."""
from datetime import timedelta

DOMAIN = "sabiana_ble"

CONF_KEY = "key"

UPDATE_INTERVAL = timedelta(seconds=15)
# How long the integration trusts a command it sent over a status that disagrees.
# The status read follows panel changes (tested 2026-12-14), so a short hold is enough.
PENDING_HOLD = timedelta(seconds=45)
# The app waits this long between the write and the read of the reply.
REPLY_DELAY = 0.6
