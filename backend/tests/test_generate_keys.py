"""Key bootstrap contract used by the Docker CI one-shot container.

The API mounts its key directory read-only, so the CI command runs the
generator with a separate, writable mount and points ``JWT_KEYS_DIR`` at it.
This test locks in that the script actually honours the override instead of
always writing next to the source tree.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_generate_keys_honours_jwt_keys_dir(tmp_path: Path) -> None:
    env = {**os.environ, "JWT_KEYS_DIR": str(tmp_path)}

    result = subprocess.run(
        [sys.executable, "scripts/generate_keys.py"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "jwt_private.pem").is_file()
    assert (tmp_path / "jwt_public.pem").is_file()
