import os
import tempfile

# Runs before any test module imports app.config, so every test uses a throwaway data dir.
os.environ.update({
    "VEG_DATA_DIR": tempfile.mkdtemp(prefix="veg-test-"),
    "VEG_ESCALATION_AFTER_SECONDS": "1",
    "VEG_WATCHDOG_INTERVAL_SECONDS": "0.2",
    # Tests never call the network: the LLM layer is off and every AI step takes its deterministic path.
    # test_ai.py exercises the LLM path with a stubbed model instead.
    "VEG_LLM_ENABLED": "0",
})
