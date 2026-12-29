"""Konstanten für Darts-WM Live."""

from datetime import timedelta

DOMAIN = "darts_wm"

TOURNAMENTS_URL = "https://tournaments.darts.web.gc.pdcservices.co.uk/v2/"
FIRESTORE_URL = (
    "https://firestore.googleapis.com/v1/projects/professional-darts-corporation"
    "/databases/(default)/documents/tournaments/"
)
WORLD_CHAMPIONSHIP_TYPE = "1"

# Abfrage-Takt: nur während eines Spiels schnell, sonst so selten wie möglich.
INTERVAL_LIVE = timedelta(seconds=3)
INTERVAL_WAITING = timedelta(seconds=30)
INTERVAL_IDLE = timedelta(minutes=15)

# So lange vor dem angesetzten Beginn wird auf den Anwurf gewartet.
PRE_MATCH = timedelta(minutes=10)
# Danach gilt ein nie gestartetes Spiel nicht mehr als "gleich".
MAX_DELAY = timedelta(hours=8)
# Ein offenes Live-Dokument ohne Änderung ist nach dieser Zeit verwaist.
LIVE_STALE = timedelta(hours=1)

SCHEDULE_TTL = timedelta(minutes=15)
SCHEDULE_TTL_WAITING = timedelta(minutes=2)
DISCOVERY_TTL = timedelta(hours=12)

# Kurze Aussetzer überbrücken: erst nach so vielen Fehlern und so langer Zeit melden.
MAX_SOFT_FAILURES = 3
MAX_SOFT_OUTAGE = timedelta(seconds=30)

# Verzögerung der Anzeige in Sekunden (TV-Streams hängen den Live-Daten hinterher)
DEFAULT_DELAY = 25
MAX_DISPLAY_DELAY = 180
