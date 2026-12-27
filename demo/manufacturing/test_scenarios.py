# SPDX-License-Identifier: Apache-2.0
"""Focused validation tests for the offline manufacturing snapshot."""

import copy
from datetime import datetime, timedelta
import json
from pathlib import Path
import unittest

from scenarios import validate


class SnapshotValidationTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(
            Path(__file__).with_name("scenarios.json").read_text(encoding="utf-8")
        )
        self.original = copy.deepcopy(self.snapshot)

    def tearDown(self):
        self.assertEqual(self.snapshot, self.original)

    def test_valid_snapshot(self):
        validate(self.snapshot)

    def test_duplicate_equipment_across_lines(self):
        changed = copy.deepcopy(self.snapshot)
        first = changed["lines"][0]["equipment"][0]["equipmentId"]
        self.assertNotEqual(
            changed["lines"][0]["productionLineId"],
            changed["lines"][1]["productionLineId"],
        )
        changed["lines"][1]["equipment"][0]["equipmentId"] = first
        with self.assertRaises(ValueError) as error:
            validate(changed)
        self.assertEqual(str(error.exception), f"Duplicate equipment or future reading for {first}")

    def test_future_measurement(self):
        changed = copy.deepcopy(self.snapshot)
        asset = changed["lines"][0]["equipment"][0]
        after = datetime.fromisoformat(changed["asOf"].replace("Z", "+00:00")) + timedelta(seconds=1)
        asset["measuredAt"] = after.isoformat().replace("+00:00", "Z")
        with self.assertRaises(ValueError) as error:
            validate(changed)
        self.assertEqual(
            str(error.exception), f"Duplicate equipment or future reading for {asset['equipmentId']}"
        )

    def test_monitor_only_cannot_have_order(self):
        changed = copy.deepcopy(self.snapshot)
        asset = next(
            asset
            for line in changed["lines"]
            for asset in line["equipment"]
            if asset["mode"] == "Monitor"
        )
        asset["order"] = {"workOrderId": "TEST-ORDER"}
        with self.assertRaises(ValueError) as error:
            validate(changed)
        self.assertEqual(str(error.exception), f"Monitoring only for {asset['equipmentId']}")


if __name__ == "__main__":
    unittest.main()
