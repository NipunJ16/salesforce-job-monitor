import json
from pathlib import Path

DATA_PATH = Path("data/jobs.json")


def load_jobs():
    if not DATA_PATH.exists():
        return {}
    try:
        records = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        return {record["job_id"]: record for record in records if record.get("job_id")}
    except (json.JSONDecodeError, OSError):
        return {}


def save_jobs(jobs):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(
        json.dumps(list(jobs.values()), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
