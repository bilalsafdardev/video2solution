import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import pipeline  # noqa: E402


class RecordPersistenceTests(unittest.TestCase):
    def test_parallel_record_updates_preserve_every_slug(self):
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp) / "data" / "records.json"
            with patch.object(pipeline, "RECORDS", records):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(lambda i: pipeline.record(f"item-{i}", stage="ready"),
                                  range(32)))
                rows = pipeline.load_records()["records"]
        self.assertEqual({row["slug"] for row in rows},
                         {f"item-{i}" for i in range(32)})


if __name__ == "__main__":
    unittest.main()
