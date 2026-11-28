"""Generated models must load in both the oracle and the engine reader (M0)."""
import json
import os
import subprocess
import tempfile

import pytest

import gen
import oracle as O

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FTA = os.environ.get("FTA_BIN", os.path.join(ROOT, "build", "dev", "vibefta"))


@pytest.mark.parametrize("seed", range(40))
def test_generated_model_loads_everywhere(seed):
    d = gen.random_model(seed)
    m = O.load(d)
    p = O.probability(m)
    assert 0 <= p <= 1
    if not os.path.exists(FTA):
        pytest.skip("engine binary not built")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(d, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "validate", path], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    finally:
        os.unlink(path)
