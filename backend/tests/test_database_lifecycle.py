from pathlib import Path

from app.repositories.transfer_repository import TransferRepository


def test_database_is_created_and_recreated_with_synthetic_seed(tmp_path: Path) -> None:
    data = Path(__file__).resolve().parents[1] / "app" / "data" / "hospitals.json"
    database = tmp_path / "state" / "carerelay.db"
    repository = TransferRepository(database, data)
    assert database.exists()
    assert repository.capacities_for("HOSP-GMCH")

    database.unlink()
    recreated = TransferRepository(database, data)
    assert recreated.capacities_for("HOSP-GMCH")
