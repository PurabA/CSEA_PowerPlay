from typing import List, Dict, Any, Tuple, Set
from src.models import InputInstance, Schedule

def is_weekend(day: int) -> bool:
    """
    Returns True if the day is a weekend.
    Day 1 is Sunday, Day 2 is Monday, ..., Day 7 is Saturday.
    Weekends are Saturday (d % 7 == 0) and Sunday (d % 7 == 1).
    """
    return (day % 7) in (0, 1)

def get_match_venue(match: Dict[str, Any], instance: InputInstance) -> str:
    """Helper to get the venue for a scheduled match."""
    home_code = match["home_team"]
    home_team_data = instance.team_by_code.get(home_code)
    if not home_team_data:
        raise ValueError(f"Unknown team code: {home_code}")
    
    if match["is_alt_venue"]:
        alt = home_team_data["alt_venue"]
        if not alt:
            raise ValueError(f"Team {home_code} has no alternate venue defined but is_alt_venue is True.")
        return alt
    else:
        return home_team_data["home_venue"]

def validate_schedule(instance: InputInstance, schedule: Schedule) -> List[str]:
    """
    Validates a schedule against all hard constraints (H1 - H6).
    Returns a list of violation messages. If empty, the schedule is valid.
    """
    violations = []
    matches = schedule.matches

    # -------------------------------------------------------------
    # Basic Schema Integrity Checks
    # -------------------------------------------------------------
    if len(matches) != 56:
        violations.append(f"H1/H2 Violation: Schedule must have exactly 56 matches (found {len(matches)}).")

    # Check team codes validity
    for i, m in enumerate(matches):
        h, a = m["home_team"], m["away_team"]
        if h not in instance.team_codes:
            violations.append(f"Invalid Team Code: Match {i} has unknown home team '{h}'.")
        if a not in instance.team_codes:
            violations.append(f"Invalid Team Code: Match {i} has unknown away team '{a}'.")
        if h == a:
            violations.append(f"Invalid Match: Match {i} has same home and away team '{h}'.")

    if violations:
        # If basic integrity is broken, stop further checks to avoid KeyErrors
        return violations

    # -------------------------------------------------------------
    # H1: Pair Balance
    # Each pair plays exactly twice, once at each home ground.
    # -------------------------------------------------------------
    matchups_count: Dict[Tuple[str, str], int] = {}
    for m in matches:
        h, a = m["home_team"], m["away_team"]
        pair = (h, a)
        matchups_count[pair] = matchups_count.get(pair, 0) + 1

    for t1 in instance.team_codes:
        for t2 in instance.team_codes:
            if t1 == t2:
                continue
            count = matchups_count.get((t1, t2), 0)
            if count != 1:
                violations.append(f"H1 Violation: Matchup {t1} (home) vs {t2} (away) must occur exactly once (found {count}).")

    # -------------------------------------------------------------
    # H2: Daily Allocation
    # Exactly one match is played on each of the 56 days.
    # -------------------------------------------------------------
    day_counts: Dict[int, int] = {}
    for m in matches:
        day = m["day"]
        day_counts[day] = day_counts.get(day, 0) + 1

    for day in range(1, 57):
        count = day_counts.get(day, 0)
        if count != 1:
            violations.append(f"H2 Violation: Day {day} must have exactly 1 match (found {count}).")
    for day in day_counts:
        if day < 1 or day > 56:
            violations.append(f"H2 Violation: Day {day} is out of valid range [1, 56].")

    # -------------------------------------------------------------
    # Sort matches chronologically for subsequent sequence checks
    # -------------------------------------------------------------
    sorted_matches = sorted(matches, key=lambda x: x["day"])

    # -------------------------------------------------------------
    # H3: Progressive Balance
    # All teams stay within 4 matches of each other at all times.
    # -------------------------------------------------------------
    # Track completed matches for each team day-by-day
    completed_matches: Dict[str, int] = {code: 0 for code in instance.team_codes}
    
    # We evaluate after each day d from 1 to 56
    # Note: since there is exactly one match per day under H2, we can just step day by day.
    # Even if H2 is violated, we can compute it based on actual days.
    # Let's map days to matches
    matches_by_day: Dict[int, List[Dict[str, Any]]] = {}
    for m in matches:
        matches_by_day.setdefault(m["day"], []).append(m)

    for day in range(1, 57):
        for m in matches_by_day.get(day, []):
            completed_matches[m["home_team"]] += 1
            completed_matches[m["away_team"]] += 1
        
        counts = list(completed_matches.values())
        max_c = max(counts)
        min_c = min(counts)
        if max_c - min_c > 4:
            violations.append(
                f"H3 Violation: On Day {day}, team match counts are too unbalanced. "
                f"Max matches: {max_c}, Min matches: {min_c} (Disparity {max_c - min_c} > 4). "
                f"Details: {dict(completed_matches)}"
            )

    # -------------------------------------------------------------
    # H4: Mandatory Rest & H5: Alt Venue Limit & H6: Blackouts
    # -------------------------------------------------------------
    # Track match days per team to check H4
    team_match_days: Dict[str, List[int]] = {code: [] for code in instance.team_codes}
    # Track alternate home matches per team to check H5
    alt_home_counts: Dict[str, int] = {code: 0 for code in instance.team_codes}

    for m in matches:
        day = m["day"]
        h, a = m["home_team"], m["away_team"]
        
        team_match_days[h].append(day)
        team_match_days[a].append(day)

        if m["is_alt_venue"]:
            alt_home_counts[h] += 1
            # Check if home team actually has an alternate venue
            home_team_data = instance.team_by_code.get(h)
            if home_team_data and not home_team_data["alt_venue"]:
                violations.append(f"H5 Violation: Match on Day {day} hosted by {h} specified is_alt_venue=true, but {h} has no alternate venue defined.")

        # Check H6: Blackout dates
        try:
            venue = get_match_venue(m, instance)
            if (venue, day) in instance.blackouts_set:
                violations.append(f"H6 Violation: Match on Day {day} scheduled at {venue} which is blacked out for this day.")
        except ValueError as e:
            violations.append(f"Schema Violation in match on Day {day}: {e}")

    # Verify H4 (Mandatory Rest)
    for code, days in team_match_days.items():
        sorted_days = sorted(days)
        for i in range(len(sorted_days) - 1):
            gap = sorted_days[i+1] - sorted_days[i]
            if gap < 2:
                violations.append(f"H4 Violation: Team {code} plays back-to-back on consecutive days {sorted_days[i]} and {sorted_days[i+1]}.")

    # Verify H5 (Alt Venue Limit)
    for code, count in alt_home_counts.items():
        if count > 2:
            violations.append(f"H5 Violation: Team {code} has {count} home matches at their alternate venue (limit is 2).")

    return violations


def score_schedule(instance: InputInstance, schedule: Schedule) -> Dict[str, Any]:
    """
    Computes the score breakdown for a schedule.
    Returns a dictionary of individual components and the net objective value J.
    """
    matches = schedule.matches
    violations = validate_schedule(instance, schedule)
    feasible = (len(violations) == 0)

    # 1. Broadcaster Revenue (R-1) and Alt Venue Bonus (R-2)
    r1_total = 0.0
    r2_total = 0.0
    
    r1_breakdown: List[Dict[str, Any]] = []
    r2_breakdown: List[Dict[str, Any]] = []

    for m in matches:
        day = m["day"]
        h, a = m["home_team"], m["away_team"]
        
        # Calculate R-1 Broadcaster Revenue
        pair = tuple(sorted([h, a]))
        bid = instance.bids_map.get(pair)
        r1_val = 0.0
        tier = "OTHER"
        if bid:
            if day in bid["preferred_days"]:
                r1_val = bid["alpha_cr"]
                tier = "PREFERRED"
            elif is_weekend(day):
                r1_val = bid["beta_cr"]
                tier = "WEEKEND"
            else:
                r1_val = bid["gamma_cr"]
                tier = "OTHER"
        r1_total += r1_val
        r1_breakdown.append({
            "day": day,
            "matchup": f"{h} vs {a}",
            "revenue": r1_val,
            "tier": tier
        })

        # Calculate R-2 Alt Venue Bonus
        r2_val = 0.0
        if m["is_alt_venue"]:
            home_team_data = instance.team_by_code.get(h)
            if home_team_data:
                r2_val = home_team_data["alt_bonus_cr"]
        r2_total += r2_val
        if r2_val > 0:
            r2_breakdown.append({
                "day": day,
                "team": h,
                "bonus": r2_val
            })

    # Group matches by team and sort chronologically to compute sequence-based costs/penalties
    team_matches: Dict[str, List[Dict[str, Any]]] = {code: [] for code in instance.team_codes}
    for m in matches:
        team_matches[m["home_team"]].append(m)
        team_matches[m["away_team"]].append(m)

    # Sort each team's matches chronologically
    for code in team_matches:
        team_matches[code].sort(key=lambda x: x["day"])

    # 2. C-1 Travel Cost, C-2 Distance Fatigue, C-3 Stay Penalty, C-4 Match Density, C-5 Gap Penalty
    # We will compute these per team
    c1_total = 0.0
    c2_total = 0.0
    c3_total = 0.0
    c4_total = 0.0
    c5_total = 0.0

    team_metrics: Dict[str, Dict[str, Any]] = {}

    params = instance.parameters
    kappa = params["kappa"]
    p_exp = params["p_exponent"]
    D0_limit = params["D0_limit_km"]
    eta = params["eta"]
    q_exp = params["q_exponent"]
    x0_limit = params["x0_limit_days"]
    delta_0 = params["delta_0_rust_cr"]
    delta_2 = params["delta_2_tired_cr"]
    delta_3 = params["delta_3_cooked_cr"]
    tau_star = params["tau_star_days"]
    a_low = params["a_low_cr"]
    a_high = params["a_high_cr"]
    g_mult = params["g_multiplier"]

    for code in instance.team_codes:
        t_matches = team_matches[code]
        if not t_matches:
            # Team has no matches scheduled (should be caught by H1, but handles gracefully)
            team_metrics[code] = {
                "travel_cost": 0.0, "distance_km": 0.0, "distance_fatigue": 0.0,
                "stay_penalty": 0.0, "density_penalty": 0.0, "gap_penalty": 0.0,
                "total_penalty": 0.0
            }
            continue

        # Get sequence of venues visited
        # Length of t_matches should be 14 if H1/H2 are satisfied
        venues_visited = []
        for tm in t_matches:
            try:
                venues_visited.append(get_match_venue(tm, instance))
            except ValueError:
                # If venue is invalid (e.g. invalid team code), fallback to home venue
                venues_visited.append(instance.team_by_code[code]["home_venue"])

        # C-1 Travel Cost and C-2 Distance
        travel_cost = 0.0
        distance_km = 0.0
        travel_log = []

        for k in range(len(venues_visited) - 1):
            v_curr = venues_visited[k]
            v_next = venues_visited[k+1]
            
            if v_curr != v_next:
                # Retrieve from travel matrix
                cell = instance.travel_matrix.get(v_curr, {}).get(v_next)
                if not cell:
                    # In case of missing matrix entry, default to 0
                    dist_val, cost_val = 0.0, 0.0
                else:
                    dist_val, cost_val = cell[0], cell[1]
                
                # Week of match k+1 (d_next)
                day_next = t_matches[k+1]["day"]
                week_next = ((day_next - 1) // 7) + 1
                week_next = max(1, min(8, week_next)) # Clamp between 1 and 8
                multiplier = g_mult[week_next - 1]

                seg_cost = cost_val * multiplier
                travel_cost += seg_cost
                distance_km += dist_val

                travel_log.append({
                    "from": v_curr, "to": v_next, "week": week_next,
                    "base_cost": cost_val, "multiplier": multiplier, "cost": seg_cost,
                    "distance": dist_val
                })

        # Calculate C-2 Distance Fatigue (Convex penalty)
        distance_fatigue = kappa * (max(0.0, distance_km - D0_limit) ** p_exp)

        # C-3 Stay Penalty
        # Daily location array starting from day of first match to day of last match
        day_start = t_matches[0]["day"]
        day_end = t_matches[-1]["day"]
        
        # Build day-by-day location map
        day_location: Dict[int, str] = {}
        # On day_start, the team is at venue_visited[0]
        day_location[day_start] = venues_visited[0]
        # For each transition, the team travels immediately the next day and stays at the next venue
        for k in range(len(t_matches) - 1):
            d_curr = t_matches[k]["day"]
            d_next = t_matches[k+1]["day"]
            v_next = venues_visited[k+1]
            for day in range(d_curr + 1, d_next + 1):
                day_location[day] = v_next

        # Group into contiguous runs
        runs: List[Tuple[str, int]] = [] # list of (venue, consecutive_days)
        curr_venue = None
        curr_len = 0
        
        for day in range(day_start, day_end + 1):
            loc = day_location[day]
            if curr_venue is None:
                curr_venue = loc
                curr_len = 1
            elif loc == curr_venue:
                curr_len += 1
            else:
                runs.append((curr_venue, curr_len))
                curr_venue = loc
                curr_len = 1
        if curr_venue is not None:
            runs.append((curr_venue, curr_len))

        # Calculate stay penalties for runs at non-home venues
        stay_penalty = 0.0
        stay_log = []
        home_venue = instance.team_by_code[code]["home_venue"]

        for venue, run_days in runs:
            if venue != home_venue:
                seg_penalty = eta * (max(0.0, float(run_days) - x0_limit) ** q_exp)
                stay_penalty += seg_penalty
                if run_days > x0_limit:
                    stay_log.append({
                        "venue": venue, "days": run_days, "penalty": seg_penalty
                    })

        # C-4 Match Density Penalty
        # For each match, count how many matches this team had in the 7 days prior
        density_penalty = 0.0
        density_log = []
        for idx, tm in enumerate(t_matches):
            d_match = tm["day"]
            # Count other matches in [d_match - 7, d_match - 1]
            prior_count = 0
            for tm_other in t_matches:
                if d_match - 7 <= tm_other["day"] < d_match:
                    prior_count += 1
            
            # Map count to penalty
            if prior_count == 0:
                cost = delta_0
                status = "rust"
            elif prior_count == 1:
                cost = 0.0
                status = "optimal"
            elif prior_count == 2:
                cost = delta_2
                status = "tired"
            else:
                cost = delta_3
                status = "cooked"

            density_penalty += cost
            density_log.append({
                "match_idx": idx + 1, "day": d_match, "prior_matches": prior_count,
                "status": status, "penalty": cost
            })

        # C-5 Gap Penalty
        # For consecutive matches k-1 and k (1-indexed indices 2 to 14)
        gap_penalty = 0.0
        gap_log = []
        for k in range(len(t_matches) - 1):
            d_curr = t_matches[k]["day"]
            d_next = t_matches[k+1]["day"]
            tau = float(d_next - d_curr)
            
            if tau <= tau_star:
                val = a_low * ((tau_star - tau) ** 2)
            else:
                val = a_high * ((tau - tau_star) ** 2)
            
            gap_penalty += val
            gap_log.append({
                "match_pair": f"{k+1} -> {k+2}",
                "days": [d_curr, d_next],
                "gap": tau,
                "penalty": val
            })

        # Sum up local penalties for this team
        c1_total += travel_cost
        c2_total += distance_fatigue
        c3_total += stay_penalty
        c4_total += density_penalty
        c5_total += gap_penalty

        team_metrics[code] = {
            "travel_cost": travel_cost,
            "distance_km": distance_km,
            "distance_fatigue": distance_fatigue,
            "stay_penalty": stay_penalty,
            "density_penalty": density_penalty,
            "gap_penalty": gap_penalty,
            "total_penalty": travel_cost + distance_fatigue + stay_penalty + density_penalty + gap_penalty,
            "travel_log": travel_log,
            "stay_log": stay_log,
            "density_log": density_log,
            "gap_log": gap_log
        }

    # 3. C-6 Travel Equity Penalty
    # Max/Min distance across all teams
    all_distances = [team_metrics[code]["distance_km"] for code in instance.team_codes]
    if all_distances:
        d_max = max(all_distances)
        d_min = min(all_distances)
    else:
        d_max, d_min = 0.0, 0.0
    
    delta_0_disparity = params["delta_0_disparity_km"]
    equity_disparity = max(0.0, d_max - d_min - delta_0_disparity)
    c6_total = params["lambda_eq"] * equity_disparity

    # Calculate net objective J
    total_revenue = r1_total + r2_total
    total_local_penalties = c1_total + c2_total + c3_total + c4_total + c5_total
    net_score = total_revenue - total_local_penalties - c6_total

    return {
        "feasible": feasible,
        "violations": violations,
        "total_revenue": total_revenue,
        "r1_revenue": r1_total,
        "r2_bonus": r2_total,
        "total_penalty": total_local_penalties + c6_total,
        "c1_travel_cost": c1_total,
        "c2_distance_fatigue": c2_total,
        "c3_stay_penalty": c3_total,
        "c4_density_penalty": c4_total,
        "c5_gap_penalty": c5_total,
        "c6_equity_penalty": c6_total,
        "equity_max_distance_km": d_max,
        "equity_min_distance_km": d_min,
        "equity_disparity_km": d_max - d_min,
        "net_score": net_score,
        "team_metrics": team_metrics,
        "r1_breakdown": r1_breakdown,
        "r2_breakdown": r2_breakdown
    }
