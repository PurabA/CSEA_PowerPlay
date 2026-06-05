import unittest
import os
import sys

# Ensure we can import from src/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.models import InputInstance, Schedule
from src.validator import score_schedule, is_weekend
from src.generator import ScheduleGenerator

class TestScoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.inst_path = os.path.join(cls.workspace_dir, "instances", "inst_1")
        cls.instance = InputInstance.load_from_dir(cls.inst_path)
        
        # Load the generated sample schedule
        cls.schedule_path = os.path.join(cls.workspace_dir, "submissions", "sample_team", "inst_1", "schedule.json")
        cls.schedule = Schedule.load_from_file(cls.schedule_path)
        cls.details = score_schedule(cls.instance, cls.schedule)

    def test_weekend_calculator(self):
        # Sunday is day 1, Saturday is day 7.
        self.assertTrue(is_weekend(1))   # Sun
        self.assertTrue(is_weekend(7))   # Sat
        self.assertTrue(is_weekend(8))   # Sun
        self.assertTrue(is_weekend(14))  # Sat
        self.assertFalse(is_weekend(2))  # Mon
        self.assertFalse(is_weekend(6))  # Fri

    def test_broadcaster_revenue_R1(self):
        # Verify broadcaster revenue R1 matches the sum of bids in detail logs
        r1_sum = sum(entry["revenue"] for entry in self.details["r1_breakdown"])
        self.assertAlmostEqual(r1_sum, self.details["r1_revenue"], places=4)
        
        # Verify preferred vs weekend vs other assignments
        for entry in self.details["r1_breakdown"]:
            day = entry["day"]
            matchup = entry["matchup"]
            teams = matchup.split(" vs ")
            pair = tuple(sorted(teams))
            bid = self.instance.bids_map[pair]
            
            if day in bid["preferred_days"]:
                self.assertEqual(entry["revenue"], bid["alpha_cr"])
                self.assertEqual(entry["tier"], "PREFERRED")
            elif is_weekend(day):
                self.assertEqual(entry["revenue"], bid["beta_cr"])
                self.assertEqual(entry["tier"], "WEEKEND")
            else:
                self.assertEqual(entry["revenue"], bid["gamma_cr"])
                self.assertEqual(entry["tier"], "OTHER")

    def test_alt_venue_bonus_R2(self):
        # Verify alternate venue bonus R2 matches
        r2_sum = sum(entry["bonus"] for entry in self.details["r2_breakdown"])
        self.assertAlmostEqual(r2_sum, self.details["r2_bonus"], places=4)
        
        # Verify specific bonuses added
        for entry in self.details["r2_breakdown"]:
            team = entry["team"]
            team_data = self.instance.team_by_code[team]
            self.assertEqual(entry["bonus"], team_data["alt_bonus_cr"])

    def test_travel_cost_C1(self):
        # Check that C-1 costs are computed with correct weekly multipliers
        for team_code, metrics in self.details["team_metrics"].items():
            travel_log = metrics["travel_log"]
            for log in travel_log:
                week = log["week"]
                mult = self.instance.parameters["g_multiplier"][week - 1]
                self.assertEqual(log["multiplier"], mult)
                self.assertAlmostEqual(log["cost"], log["base_cost"] * mult, places=4)

    def test_distance_fatigue_C2(self):
        # Distance penalty formula: kappa * (max(0, distance - D0))^p
        kappa = self.instance.parameters["kappa"]
        p = self.instance.parameters["p_exponent"]
        D0 = self.instance.parameters["D0_limit_km"]
        
        for team_code, metrics in self.details["team_metrics"].items():
            dist = metrics["distance_km"]
            expected = kappa * (max(0.0, dist - D0) ** p)
            self.assertAlmostEqual(metrics["distance_fatigue"], expected, places=4)

    def test_stay_penalty_C3(self):
        # Stay penalty formula: eta * (max(0, stay - x0))^q
        eta = self.instance.parameters["eta"]
        q = self.instance.parameters["q_exponent"]
        x0 = self.instance.parameters["x0_limit_days"]
        
        for team_code, metrics in self.details["team_metrics"].items():
            expected_total = 0.0
            for log in metrics["stay_log"]:
                days = log["days"]
                cost = eta * (max(0.0, float(days) - x0) ** q)
                self.assertAlmostEqual(log["penalty"], cost, places=4)
                expected_total += cost
            self.assertAlmostEqual(metrics["stay_penalty"], expected_total, places=4)

    def test_density_penalty_C4(self):
        # Rust = delta_0, Tired = delta_2, Cooked = delta_3
        d0 = self.instance.parameters["delta_0_rust_cr"]
        d2 = self.instance.parameters["delta_2_tired_cr"]
        d3 = self.instance.parameters["delta_3_cooked_cr"]
        
        for team_code, metrics in self.details["team_metrics"].items():
            expected_total = 0.0
            for log in metrics["density_log"]:
                cnt = log["prior_matches"]
                if cnt == 0:
                    cost = d0
                elif cnt == 1:
                    cost = 0.0
                elif cnt == 2:
                    cost = d2
                else:
                    cost = d3
                self.assertEqual(log["penalty"], cost)
                expected_total += cost
            self.assertAlmostEqual(metrics["density_penalty"], expected_total, places=4)

    def test_gap_penalty_C5(self):
        # Gap penalty formula
        tau_star = self.instance.parameters["tau_star_days"]
        a_low = self.instance.parameters["a_low_cr"]
        a_high = self.instance.parameters["a_high_cr"]
        
        for team_code, metrics in self.details["team_metrics"].items():
            expected_total = 0.0
            for log in metrics["gap_log"]:
                gap = log["gap"]
                if gap <= tau_star:
                    cost = a_low * ((tau_star - gap) ** 2)
                else:
                    cost = a_high * ((gap - tau_star) ** 2)
                self.assertAlmostEqual(log["penalty"], cost, places=4)
                expected_total += cost
            self.assertAlmostEqual(metrics["gap_penalty"], expected_total, places=4)

    def test_travel_equity_C6(self):
        # Equity formula: lambda_eq * max(0, D_max - D_min - Delta_0)
        all_dists = [self.details["team_metrics"][t]["distance_km"] for t in self.instance.team_codes]
        d_max = max(all_dists)
        d_min = min(all_dists)
        
        lambda_eq = self.instance.parameters["lambda_eq"]
        delta_0_disp = self.instance.parameters["delta_0_disparity_km"]
        
        expected = lambda_eq * max(0.0, d_max - d_min - delta_0_disp)
        self.assertAlmostEqual(self.details["c6_equity_penalty"], expected, places=4)

if __name__ == "__main__":
    unittest.main()
