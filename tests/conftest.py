from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data_store import DataStore
from app.main import create_app

SEED_SOURCE = Path(__file__).resolve().parent.parent / "data_seed"


@pytest.fixture()
def isolated_store(tmp_path: Path) -> DataStore:
    data_dir = tmp_path / "data"
    seed_dir = tmp_path / "data_seed"
    data_dir.mkdir(parents=True, exist_ok=True)
    seed_dir.mkdir(parents=True, exist_ok=True)
    for src in SEED_SOURCE.glob("*.json"):
        shutil.copyfile(src, data_dir / src.name)
        shutil.copyfile(src, seed_dir / src.name)
    (data_dir / "actions_log.jsonl").touch()
    return DataStore(data_dir=data_dir, seed_dir=seed_dir)


@pytest.fixture()
def client(isolated_store: DataStore) -> TestClient:
    app = create_app(store=isolated_store)
    return TestClient(app)
