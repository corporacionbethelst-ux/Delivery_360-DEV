"""A clean fixture process must resolve all mapper relationships without app startup."""

import os
from pathlib import Path
import subprocess
import sys


def test_capacity_fixture_worker_resolves_models_in_a_fresh_process():
    fixture_path = (
        Path(__file__).resolve().parents[2] / "scripts/rider_capacity_fixture.py"
    )
    code = """
import importlib.util,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('capacity_fixture_worker',Path(sys.argv[1]))
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
# Run the actual worker's model imports, without main(), app.main or test fixtures.
prefix=module.SCRIPT.split('async def main():')[0]
exec(compile(prefix,'capacity_fixture_imports','exec'),{})
from sqlalchemy.orm import configure_mappers
configure_mappers()
print('MAPPERS_READY')
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(fixture_path)],
        cwd=fixture_path.parents[1] / "backend",
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert (
        result.returncode == 0
    ), "The isolated capacity worker could not initialize its ORM models"
    assert result.stdout.strip() == "MAPPERS_READY"
