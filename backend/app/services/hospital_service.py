import json
from functools import lru_cache
from pathlib import Path

from app.models.hospital import Hospital


class HospitalService:
    def __init__(self, data_path: Path) -> None:
        self._data_path = data_path

    def list_hospitals(self) -> list[Hospital]:
        with self._data_path.open(encoding="utf-8") as hospital_file:
            data = json.load(hospital_file)
        return [Hospital.model_validate(item) for item in data]

    def get_hospital(self, hospital_id: str) -> Hospital | None:
        return next(
            (hospital for hospital in self.list_hospitals() if hospital.id == hospital_id),
            None,
        )


@lru_cache(maxsize=1)
def get_hospital_service() -> HospitalService:
    data_path = Path(__file__).resolve().parents[1] / "data" / "hospitals.json"
    return HospitalService(data_path)
