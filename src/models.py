import json
import os
from typing import List, Dict, Any, Tuple, Optional, Set

class InputInstance:
    """
    Represents a full problem instance consisting of teams, parameters, travel matrix,
    broadcaster bids, and blackouts.
    """
    def __init__(
        self,
        teams: List[Dict[str, Any]],
        parameters: Dict[str, Any],
        travel_matrix: Dict[str, Dict[str, List[float]]],
        broadcaster_bids: List[Dict[str, Any]],
        blackouts: List[Dict[str, Any]]
    ):
        self.teams = teams
        self.parameters = parameters
        self.travel_matrix = travel_matrix
        self.broadcaster_bids = broadcaster_bids
        self.blackouts = blackouts

        # Caches for fast lookup
        self.team_codes: Set[str] = {t["code"] for t in teams}
        self.team_by_code: Dict[str, Dict[str, Any]] = {t["code"]: t for t in teams}
        self.venues: Set[str] = set()
        for t in teams:
            if t["home_venue"]:
                self.venues.add(t["home_venue"])
            if t["alt_venue"]:
                self.venues.add(t["alt_venue"])

        # Also add all venues from the travel matrix keys just in case
        for u in travel_matrix.keys():
            self.venues.add(u)
            for v in travel_matrix[u].keys():
                self.venues.add(v)

        # Broadcaster bids indexed by unordered pair tuple
        self.bids_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for bid in broadcaster_bids:
            t1, t2 = bid["team_a"], bid["team_b"]
            pair = tuple(sorted([t1, t2]))
            self.bids_map[pair] = bid

        # Blackout dates indexed by (venue, day)
        self.blackouts_set: Set[Tuple[str, int]] = {
            (b["venue"], b["day"]) for b in blackouts
        }

    @classmethod
    def load_from_dir(cls, directory_path: str) -> "InputInstance":
        """Loads a full problem instance from a directory containing the 5 JSON files."""
        if not os.path.isdir(directory_path):
            raise ValueError(f"Directory does not exist: {directory_path}")

        files = {
            "teams": "teams.json",
            "parameters": "parameters.json",
            "travel_matrix": "travel_matrix.json",
            "broadcaster_bids": "broadcaster_bids.json",
            "blackouts": "blackouts.json"
        }

        data = {}
        for key, filename in files.items():
            path = os.path.join(directory_path, filename)
            if not os.path.exists(path):
                raise FileNotFoundError(f"Required file {filename} not found in {directory_path}")
            with open(path, "r") as f:
                try:
                    data[key] = json.load(f)
                except json.JSONDecodeError as e:
                    raise ValueError(f"Error parsing JSON in {filename}: {e}")

        # Basic validations
        cls._validate_teams(data["teams"])
        cls._validate_parameters(data["parameters"])
        cls._validate_travel_matrix(data["travel_matrix"])
        cls._validate_broadcaster_bids(data["broadcaster_bids"])
        cls._validate_blackouts(data["blackouts"])

        return cls(
            teams=data["teams"],
            parameters=data["parameters"],
            travel_matrix=data["travel_matrix"],
            broadcaster_bids=data["broadcaster_bids"],
            blackouts=data["blackouts"]
        )

    @staticmethod
    def _validate_teams(teams: Any):
        if not isinstance(teams, list):
            raise TypeError("teams.json must be a JSON array.")
        required_keys = {"code", "name", "home_venue", "alt_venue", "alt_bonus_cr"}
        for i, team in enumerate(teams):
            if not isinstance(team, dict):
                raise TypeError(f"Team entry at index {i} must be a JSON object.")
            missing = required_keys - set(team.keys())
            if missing:
                raise KeyError(f"Team entry at index {i} is missing required fields: {missing}")
            if not isinstance(team["code"], str) or not team["code"]:
                raise ValueError(f"Team entry at index {i} must have a non-empty string code.")
            if not isinstance(team["name"], str):
                raise ValueError(f"Team entry at index {i} must have a string name.")
            if not isinstance(team["home_venue"], str) or not team["home_venue"]:
                raise ValueError(f"Team entry at index {i} must have a non-empty home_venue.")
            if team["alt_venue"] is not None and not isinstance(team["alt_venue"], str):
                raise ValueError(f"Team entry at index {i} alt_venue must be string or null.")
            if not isinstance(team["alt_bonus_cr"], (int, float)):
                raise ValueError(f"Team entry at index {i} alt_bonus_cr must be a number.")

    @staticmethod
    def _validate_parameters(params: Any):
        if not isinstance(params, dict):
            raise TypeError("parameters.json must be a JSON object.")
        required_keys = {
            "kappa", "p_exponent", "D0_limit_km", "eta", "q_exponent", "x0_limit_days",
            "delta_0_rust_cr", "delta_2_tired_cr", "delta_3_cooked_cr", "tau_star_days",
            "a_low_cr", "a_high_cr", "lambda_eq", "delta_0_disparity_km", "g_multiplier"
        }
        missing = required_keys - set(params.keys())
        if missing:
            raise KeyError(f"parameters.json is missing required fields: {missing}")
        for key in required_keys - {"g_multiplier"}:
            if not isinstance(params[key], (int, float)):
                raise ValueError(f"Parameter {key} must be a number.")
        if not isinstance(params["g_multiplier"], list) or len(params["g_multiplier"]) != 8:
            raise ValueError("Parameter g_multiplier must be an array of exactly 8 numbers.")
        for i, val in enumerate(params["g_multiplier"]):
            if not isinstance(val, (int, float)):
                raise ValueError(f"g_multiplier index {i} must be a number.")

    @staticmethod
    def _validate_travel_matrix(matrix: Any):
        if not isinstance(matrix, dict):
            raise TypeError("travel_matrix.json must be a JSON object.")
        for u, row in matrix.items():
            if not isinstance(row, dict):
                raise TypeError(f"travel_matrix row for {u} must be a JSON object.")
            for v, val in row.items():
                if not isinstance(val, list) or len(val) != 2:
                    raise ValueError(f"travel_matrix cell [{u}][{v}] must be a list of 2 numbers: [distance, cost].")
                if not isinstance(val[0], (int, float)) or not isinstance(val[1], (int, float)):
                    raise ValueError(f"travel_matrix cell [{u}][{v}] must contain numeric distance and cost.")

    @staticmethod
    def _validate_broadcaster_bids(bids: Any):
        if not isinstance(bids, list):
            raise TypeError("broadcaster_bids.json must be a JSON array.")
        required_keys = {"team_a", "team_b", "alpha_cr", "beta_cr", "gamma_cr", "preferred_days"}
        for i, bid in enumerate(bids):
            if not isinstance(bid, dict):
                raise TypeError(f"Broadcaster bid at index {i} must be a JSON object.")
            missing = required_keys - set(bid.keys())
            if missing:
                raise KeyError(f"Broadcaster bid at index {i} is missing fields: {missing}")
            if not isinstance(bid["team_a"], str) or not bid["team_a"]:
                raise ValueError(f"Broadcaster bid at index {i} team_a must be a non-empty string.")
            if not isinstance(bid["team_b"], str) or not bid["team_b"]:
                raise ValueError(f"Broadcaster bid at index {i} team_b must be a non-empty string.")
            for k in ["alpha_cr", "beta_cr", "gamma_cr"]:
                if not isinstance(bid[k], (int, float)):
                    raise ValueError(f"Broadcaster bid at index {i} {k} must be a number.")
            if not isinstance(bid["preferred_days"], list):
                raise ValueError(f"Broadcaster bid at index {i} preferred_days must be a list.")
            for d in bid["preferred_days"]:
                if not isinstance(d, int):
                    raise ValueError(f"Broadcaster bid at index {i} preferred day '{d}' must be an integer.")

    @staticmethod
    def _validate_blackouts(blackouts: Any):
        if not isinstance(blackouts, list):
            raise TypeError("blackouts.json must be a JSON array.")
        for i, b in enumerate(blackouts):
            if not isinstance(b, dict):
                raise TypeError(f"Blackout entry at index {i} must be a JSON object.")
            if "venue" not in b or "day" not in b:
                raise KeyError(f"Blackout entry at index {i} must have 'venue' and 'day'.")
            if not isinstance(b["venue"], str) or not b["venue"]:
                raise ValueError(f"Blackout entry at index {i} venue must be a non-empty string.")
            if not isinstance(b["day"], int):
                raise ValueError(f"Blackout entry at index {i} day must be an integer.")


class Schedule:
    """Represents a submitted schedule containing matches."""
    def __init__(self, matches: List[Dict[str, Any]]):
        self.matches = matches

    @classmethod
    def load_from_file(cls, filepath: str) -> "Schedule":
        """Loads and performs schema/type checking on a schedule file."""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Schedule file not found: {filepath}")

        with open(filepath, "r") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"Error parsing schedule JSON: {e}")

        if not isinstance(data, dict):
            raise TypeError("schedule.json must be a JSON object.")
        if "matches" not in data:
            raise KeyError("schedule.json must contain a top-level 'matches' key.")
        matches = data["matches"]
        if not isinstance(matches, list):
            raise TypeError("schedule.json 'matches' must be a JSON array.")

        required_keys = {"day", "home_team", "away_team", "is_alt_venue"}
        for i, match in enumerate(matches):
            if not isinstance(match, dict):
                raise TypeError(f"Match entry at index {i} must be a JSON object.")
            missing = required_keys - set(match.keys())
            if missing:
                raise KeyError(f"Match entry at index {i} is missing required fields: {missing}")
            if not isinstance(match["day"], int):
                raise ValueError(f"Match entry at index {i} 'day' must be an integer.")
            if not isinstance(match["home_team"], str) or not match["home_team"]:
                raise ValueError(f"Match entry at index {i} 'home_team' must be a non-empty string.")
            if not isinstance(match["away_team"], str) or not match["away_team"]:
                raise ValueError(f"Match entry at index {i} 'away_team' must be a non-empty string.")
            if not isinstance(match["is_alt_venue"], bool):
                raise ValueError(f"Match entry at index {i} 'is_alt_venue' must be a boolean.")

        return cls(matches=matches)
