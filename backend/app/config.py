"""Runtime settings. Every value can be overridden with an environment variable."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.getenv("VEG_DATA_DIR", BACKEND_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("VEG_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'vegdischarge.db').as_posix()}")
CHECKPOINT_DB = os.getenv("VEG_CHECKPOINT_DB", str(DATA_DIR / "checkpoints.db"))
RULES_PATH = Path(os.getenv("VEG_RULES_PATH", PROJECT_DIR / "rules" / "irdai.yaml"))

# Department confirmation SLA. 900 s = 15 min in production; set e.g. 20 for a stage demo.
ESCALATION_AFTER_SECONDS = int(os.getenv("VEG_ESCALATION_AFTER_SECONDS", "900"))
# IRDAI final-discharge TAT (Master Circular 2024, para 16a): 3 hours.
IRDAI_TAT_SECONDS = int(os.getenv("VEG_IRDAI_TAT_SECONDS", str(3 * 3600)))
# Housekeeping turnaround used for the ER bed-release ETA.
HOUSEKEEPING_MINUTES = int(os.getenv("VEG_HOUSEKEEPING_MINUTES", "30"))
PATIENT_EXIT_MINUTES = int(os.getenv("VEG_PATIENT_EXIT_MINUTES", "15"))
WATCHDOG_INTERVAL_SECONDS = float(os.getenv("VEG_WATCHDOG_INTERVAL_SECONDS", "2"))

HOSPITAL = {"id": "HOSP-DEMO-01", "name": "Demo Multispeciality Hospital"}
