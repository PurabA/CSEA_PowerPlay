import unittest
import os
import sys

# Ensure we can import from src/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models import InputInstance, Schedule
from src.validator import validate_schedule
from src.generator import generate_invalid_schedules, ScheduleGenerator

class TestValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Locate the instances path
        cls.workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.inst_path = os.path.join(cls.workspace_dir, "instances", "inst_1")
        cls.instance = InputInstance.load_from_dir(cls.inst_path)

    def test_valid_schedule(self):
        # Generate a valid schedule
        gen = ScheduleGenerator(self.instance)
        schedule = gen.find_valid_schedule()
        self.assertIsNotNone(schedule, "Failed to generate valid schedule for test.")
        
        violations = validate_schedule(self.instance, schedule)
        self.assertEqual(len(violations), 0, f"Expected 0 violations on valid schedule, found: {violations}")

    def test_invalid_schedules(self):
        # Generate invalid schedules violating specific constraints
        invalid_dict = generate_invalid_schedules(self.instance)
        
        # Test H4 (Mandatory Rest)
        self.assertIn("violation_H4", invalid_dict)
        h4_violations = validate_schedule(self.instance, invalid_dict["violation_H4"])
        self.assertTrue(any("H4" in v for v in h4_violations), f"Expected H4 violation, got: {h4_violations}")

        # Test H5 (Alt Venue Limit)
        self.assertIn("violation_H5", invalid_dict)
        h5_violations = validate_schedule(self.instance, invalid_dict["violation_H5"])
        self.assertTrue(any("H5" in v for v in h5_violations), f"Expected H5 violation, got: {h5_violations}")

        # Test H6 (Blackout Dates)
        self.assertIn("violation_H6", invalid_dict)
        h6_violations = validate_schedule(self.instance, invalid_dict["violation_H6"])
        self.assertTrue(any("H6" in v or "black" in v.lower() for v in h6_violations), f"Expected H6 violation, got: {h6_violations}")

        # Test H1 (Duplicate Matchup / Pair Balance)
        self.assertIn("violation_H1", invalid_dict)
        h1_violations = validate_schedule(self.instance, invalid_dict["violation_H1"])
        self.assertTrue(any("H1" in v or "Matchup" in v for v in h1_violations), f"Expected H1 violation, got: {h1_violations}")

        # Test H2 (Daily Allocation / Duplicate Day)
        self.assertIn("violation_H2", invalid_dict)
        h2_violations = validate_schedule(self.instance, invalid_dict["violation_H2"])
        self.assertTrue(any("H2" in v for v in h2_violations), f"Expected H2 violation, got: {h2_violations}")

if __name__ == "__main__":
    unittest.main()
