import json
import random
import os
from typing import List, Dict, Any, Tuple, Optional, Set
from src.models import InputInstance, Schedule
from src.validator import get_match_venue, validate_schedule

class ScheduleGenerator:
    """
    Backtracking solver and generator to construct valid schedules and pathological instances.
    """
    def __init__(self, instance: InputInstance):
        self.instance = instance

    def find_valid_schedule(self, max_restarts: int = 100) -> Optional[Schedule]:
        """
        Attempts to find a valid schedule satisfying all hard constraints (H1-H6)
        using randomized backtracking with chronological day assignment and restarts.
        """
        # Prepare list of 56 matches that must be scheduled
        # Each team plays all other 7 teams: once home, once away.
        # Home games can be primary or alternate.
        # We need to decide home/away and is_alt for each match.
        # Let's generate the 56 required matchups.
        required_matches = []
        for home in self.instance.team_codes:
            for away in self.instance.team_codes:
                if home == away:
                    continue
                # For teams with alternate venues, we can try both is_alt_venue=True and False.
                # Since we are allowed at most 2 alt venue matches per team, let's explicitly
                # set is_alt_venue=False by default, and dynamically toggle some to True.
                required_matches.append({
                    "home_team": home,
                    "away_team": away,
                    "is_alt_venue": False
                })

        for attempt in range(max_restarts):
            # Shuffle the matches to explore different paths
            random.shuffle(required_matches)
            schedule_list = [None] * 56
            
            # State tracking for backtracking
            # Match counts per team: day -> team -> count
            match_counts = {t: 0 for t in self.instance.team_codes}
            # Alt venue counts per team
            alt_counts = {t: 0 for t in self.instance.team_codes}
            # Last day a team played
            last_played = {t: -2 for t in self.instance.team_codes}

            # We'll assign day-by-day (day 1 to 56)
            if self._backtrack(1, required_matches, [False]*56, schedule_list, match_counts, alt_counts, last_played):
                # We found a valid assignment!
                # Clean up formatting
                final_matches = []
                for day, match in enumerate(schedule_list, 1):
                    final_matches.append({
                        "day": day,
                        "home_team": match["home_team"],
                        "away_team": match["away_team"],
                        "is_alt_venue": match["is_alt_venue"]
                    })
                return Schedule(matches=final_matches)

        return None

    def _backtrack(
        self,
        day: int,
        matches: List[Dict[str, Any]],
        assigned_flags: List[bool],
        schedule_list: List[Optional[Dict[str, Any]]],
        match_counts: Dict[str, int],
        alt_counts: Dict[str, int],
        last_played: Dict[str, int]
    ) -> bool:
        if day > 56:
            return True

        # Try to assign a match to this day
        # To avoid checking all 56 matches, let's filter matches that could work
        # H4: Neither home nor away team can have played on day - 1
        # H3: After this match, the disparity in matches played cannot violate progressive balance.
        # Since we are at day 'day', and scheduling 1 match per day, the total matches played by all teams
        # after scheduling this match will be 2 * day.
        # The average matches played per team is (2 * day) / 8 = day / 4.
        # Thus, each team's match count must stay close to day / 4.
        # Specifically, max(counts) - min(counts) <= 4.
        
        # Let's collect candidates
        candidates = []
        for idx, match in enumerate(matches):
            if assigned_flags[idx]:
                continue
            
            h, a = match["home_team"], match["away_team"]
            
            # Constraint H4: Mandatory rest
            if last_played[h] == day - 1 or last_played[a] == day - 1:
                continue

            # Let's try both is_alt_venue = False, and if team has alt venue and alt count < 2, try is_alt_venue = True
            options = [False]
            home_team_data = self.instance.team_by_code.get(h)
            if home_team_data and home_team_data["alt_venue"] and alt_counts[h] < 2:
                options.append(True)

            for is_alt in options:
                # Check H6: Blackout
                venue = home_team_data["alt_venue"] if is_alt else home_team_data["home_venue"]
                if (venue, day) in self.instance.blackouts_set:
                    continue

                # Check H3: Progressive Balance
                # Simulate counts
                temp_counts = match_counts.copy()
                temp_counts[h] += 1
                temp_counts[a] += 1
                
                # We need to ensure that the difference between max and min counts is <= 4.
                # However, since we are only scheduling day 'day', and other teams haven't played their matches for this round,
                # some teams will have fewer matches.
                # Specifically, at day 'day', 2 * day matches are completed in total.
                # The minimum matches a team could have at day 'day' is bounded.
                # Let's check if the disparity is already > 4.
                max_c = max(temp_counts.values())
                min_c = min(temp_counts.values())
                if max_c - min_c > 4:
                    continue

                candidates.append((idx, is_alt))

        # Sort candidates to prioritize matches for teams that have played fewer matches
        # (heuristic: helps satisfy H3)
        def candidate_sort_key(item):
            idx, is_alt = item
            m = matches[idx]
            h, a = m["home_team"], m["away_team"]
            # Prioritize scheduling teams with lower match counts to keep progressive balance
            return match_counts[h] + match_counts[a]

        candidates.sort(key=candidate_sort_key)

        # Try candidates
        for idx, is_alt in candidates[:10]: # Limit branching factor for speed
            match = matches[idx]
            h, a = match["home_team"], match["away_team"]
            
            # Make assignment
            assigned_flags[idx] = True
            schedule_list[day - 1] = {
                "home_team": h,
                "away_team": a,
                "is_alt_venue": is_alt
            }
            
            prev_last_h = last_played[h]
            prev_last_a = last_played[a]
            last_played[h] = day
            last_played[a] = day
            
            match_counts[h] += 1
            match_counts[a] += 1
            
            if is_alt:
                alt_counts[h] += 1

            # Recurse
            if self._backtrack(day + 1, matches, assigned_flags, schedule_list, match_counts, alt_counts, last_played):
                return True

            # Backtrack
            assigned_flags[idx] = False
            schedule_list[day - 1] = None
            last_played[h] = prev_last_h
            last_played[a] = prev_last_a
            match_counts[h] -= 1
            match_counts[a] -= 1
            if is_alt:
                alt_counts[h] -= 1

        return False


def generate_invalid_schedules(instance: InputInstance) -> Dict[str, Schedule]:
    """
    Generates a set of schedules where each schedule violates exactly ONE hard constraint (H1 - H6).
    Used for testing the validator.
    """
    # 1. Start with a valid schedule base
    gen = ScheduleGenerator(instance)
    valid_schedule = gen.find_valid_schedule()
    if not valid_schedule:
        raise RuntimeError("Failed to generate a valid base schedule to build invalid test cases.")

    base_matches = [m.copy() for m in valid_schedule.matches]
    invalid_schedules = {}

    # Violation H4: Mandatory rest
    # Swap matches so a team plays on consecutive days.
    # E.g., if Team X plays on Day A and Day B (B > A+1), find Team Y's match on Day A+1 and swap Y out or move X's match to Day A+1.
    h4_matches = [m.copy() for m in base_matches]
    # Let's find two matches and make home_team of match 1 play in match 2.
    m1 = h4_matches[0] # Day 1
    m2 = h4_matches[1] # Day 2
    # Change Day 2 away team to be Day 1 home team (which is m1["home_team"])
    # Ensure they are distinct
    old_away = m2["away_team"]
    m2["away_team"] = m1["home_team"]
    if m2["home_team"] == m2["away_team"]:
        m2["home_team"] = old_away
    invalid_schedules["violation_H4"] = Schedule(matches=h4_matches)

    # Violation H5: Alt Venue Limit (team hosts > 2 matches at alternate venue)
    h5_matches = [m.copy() for m in base_matches]
    # Find home matches for a team that has an alternate venue and set is_alt_venue=True for 3 of them.
    # Find a team with alt venue:
    target_team = None
    for t in instance.teams:
        if t["alt_venue"]:
            target_team = t["code"]
            break
    
    if target_team:
        count = 0
        for m in h5_matches:
            if m["home_team"] == target_team:
                m["is_alt_venue"] = True
                count += 1
                if count >= 3:
                    break
        invalid_schedules["violation_H5"] = Schedule(matches=h5_matches)

    # Violation H6: Blackout dates
    h6_matches = [m.copy() for m in base_matches]
    if instance.blackouts:
        # Find a blackout rule and force a match to happen at that venue on that day
        black = instance.blackouts[0]
        b_venue = black["venue"]
        b_day = black["day"]
        
        # Modify the match on b_day to be hosted by a team whose home venue is b_venue, and set is_alt=False
        # Or if b_venue is an alternate venue, set home team and is_alt=True
        # Let's find which team owns this venue
        owner_team = None
        is_alt = False
        for t in instance.teams:
            if t["home_venue"] == b_venue:
                owner_team = t["code"]
                is_alt = False
                break
            if t["alt_venue"] == b_venue:
                owner_team = t["code"]
                is_alt = True
                break
        
        if owner_team:
            for m in h6_matches:
                if m["day"] == b_day:
                    m["home_team"] = owner_team
                    m["is_alt_venue"] = is_alt
                    # Make sure away team is different
                    if m["away_team"] == owner_team:
                        m["away_team"] = "CSK" if owner_team != "CSK" else "MI"
                    break
            invalid_schedules["violation_H6"] = Schedule(matches=h6_matches)

    # Violation H1: Duplicate matchup (Pair Balance)
    h1_matches = [m.copy() for m in base_matches]
    # Replace last match with a duplicate of the first match (adjusting day)
    m_first = h1_matches[0]
    m_last = h1_matches[-1]
    m_last["home_team"] = m_first["home_team"]
    m_last["away_team"] = m_first["away_team"]
    m_last["is_alt_venue"] = m_first["is_alt_venue"]
    invalid_schedules["violation_H1"] = Schedule(matches=h1_matches)

    # Violation H2: Missing day
    h2_matches = [m.copy() for m in base_matches]
    h2_matches[-1]["day"] = h2_matches[0]["day"] # Duplicate day 1, missing day 56
    invalid_schedules["violation_H2"] = Schedule(matches=h2_matches)

    return invalid_schedules



