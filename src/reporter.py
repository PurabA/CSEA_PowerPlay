from typing import List, Dict, Any

def format_ascii_table(headers: List[str], rows: List[List[Any]], title: str = "") -> str:
    """
    Formats a list of headers and rows into a premium, aligned ASCII table.
    """
    # Convert all cells to strings
    str_rows = [[str(cell) for cell in row] for row in rows]
    
    # Calculate column widths
    widths = [len(h) for h in headers]
    for row in str_rows:
        for idx, cell in enumerate(row):
            if idx < len(widths):
                widths[idx] = max(widths[idx], len(cell))
            else:
                widths.append(len(cell))
                
    # Header format
    border = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    
    lines = []
    if title:
        total_w = sum(widths) + 3 * len(widths) - 1
        lines.append("=" * total_w)
        lines.append(f" {title.upper()} ".center(total_w, " "))
        lines.append("=" * total_w)
        
    lines.append(border)
    header_line = "| " + " | ".join(f"{h:<{widths[idx]}}" for idx, h in enumerate(headers)) + " |"
    lines.append(header_line)
    lines.append(border.replace("-", "="))
    
    for row in str_rows:
        row_line = "| " + " | ".join(f"{cell:<{widths[idx]}}" for idx, cell in enumerate(row)) + " |"
        lines.append(row_line)
        
    lines.append(border)
    return "\n".join(lines)


def generate_instance_scorecard(score_details: Dict[str, Any], title: str = "") -> str:
    """
    Generates a complete component-wise scorecard for an instance.
    Rows represent each team, columns represent R1, R2, C1, C2, C3, C4, C5, and team total.
    Includes global penalties (C-6) and final net league score at the bottom.
    """
    headers = ["Team", "R-1 (Bids)", "R-2 (Alt)", "C-1 (Trv)", "C-2 (Dist)", "C-3 (Stay)", "C-4 (Dns)", "C-5 (Gap)", "Net Contrib"]
    
    team_metrics = score_details["team_metrics"]
    sorted_teams = sorted(team_metrics.keys())
    
    rows = []
    sum_r1 = 0.0
    sum_r2 = 0.0
    sum_c1 = 0.0
    sum_c2 = 0.0
    sum_c3 = 0.0
    sum_c4 = 0.0
    sum_c5 = 0.0
    sum_contrib = 0.0
    
    # Group R1 and R2 by team (since scoring engines computed totals, let's extract them)
    # We can calculate each team's matches to attribute R-1 and R-2
    # R-1 is split 50/50 between the two playing teams for that matchup, or we can attribute it based on
    # home/away split. Let's attribute the match broadcaster revenue R-1 50/50 to each team.
    # R-2 goes 100% to the home team.
    team_r1: Dict[str, float] = {t: 0.0 for t in sorted_teams}
    team_r2: Dict[str, float] = {t: 0.0 for t in sorted_teams}
    
    for r1_entry in score_details.get("r1_breakdown", []):
        m_teams = r1_entry["matchup"].split(" vs ")
        val = r1_entry["revenue"]
        if len(m_teams) == 2:
            team_r1[m_teams[0]] += val / 2.0
            team_r1[m_teams[1]] += val / 2.0

    for r2_entry in score_details.get("r2_breakdown", []):
        t = r2_entry["team"]
        val = r2_entry["bonus"]
        team_r2[t] += val

    for team in sorted_teams:
        m = team_metrics[team]
        r1 = team_r1[team]
        r2 = team_r2[team]
        c1 = m["travel_cost"]
        c2 = m["distance_fatigue"]
        c3 = m["stay_penalty"]
        c4 = m["density_penalty"]
        c5 = m["gap_penalty"]
        contrib = r1 + r2 - (c1 + c2 + c3 + c4 + c5)
        
        sum_r1 += r1
        sum_r2 += r2
        sum_c1 += c1
        sum_c2 += c2
        sum_c3 += c3
        sum_c4 += c4
        sum_c5 += c5
        sum_contrib += contrib
        
        rows.append([
            team,
            f"{r1:.4f}",
            f"{r2:.4f}",
            f"{c1:.4f}",
            f"{c2:.4f}",
            f"{c3:.4f}",
            f"{c4:.4f}",
            f"{c5:.4f}",
            f"{contrib:.4f}"
        ])
        
    # Append Total Row
    rows.append([
        "TOTAL (SUM)",
        f"{sum_r1:.4f}",
        f"{sum_r2:.4f}",
        f"{sum_c1:.4f}",
        f"{sum_c2:.4f}",
        f"{sum_c3:.4f}",
        f"{sum_c4:.4f}",
        f"{sum_c5:.4f}",
        f"{sum_contrib:.4f}"
    ])
    
    table_str = format_ascii_table(headers, rows, title=title)
    
    # Global metrics
    feasibility = "FEASIBLE (PASSED)" if score_details["feasible"] else "INFEASIBLE (FAILED)"
    violations_str = ""
    if not score_details["feasible"]:
        violations_str = "\nHARD CONSTRAINT VIOLATIONS:\n" + "\n".join(f" - {v}" for v in score_details["violations"])

    summary_info = (
        f"\nFeasibility:             {feasibility}"
        f"{violations_str}\n"
        f"Sum of Team Net Contribs:  {sum_contrib:.4f} Cr\n"
        f"C-6 Travel Equity Penalty: -{score_details['c6_equity_penalty']:.4f} Cr (Disparity: {score_details['equity_disparity_km']:.1f} km, Limit: {score_details['equity_max_distance_km'] - score_details['equity_min_distance_km'] - score_details['equity_disparity_km']:.1f} + Threshold)\n"
        f"--------------------------------------------------\n"
        f"NET LEAGUE SCORE (J):       {score_details['net_score']:.4f} Cr\n"
    )
    
    return table_str + "\n" + summary_info


def generate_team_report(team_code: str, score_details: Dict[str, Any]) -> str:
    """
    Generates a detailed diagnostic report for a specific team, showing travel,
    stay, density, and gap details.
    """
    team_metrics = score_details["team_metrics"].get(team_code)
    if not team_metrics:
        return f"No metrics found for team: {team_code}"

    lines = []
    lines.append("=" * 80)
    lines.append(f" DIAGNOSTIC REPORT: {team_code} ".center(80, "="))
    lines.append("=" * 80)
    
    lines.append(f"Total Distance Traveled: {team_metrics['distance_km']:.2f} km")
    lines.append(f"C-1 Travel Cost:          {team_metrics['travel_cost']:.4f} Cr")
    lines.append(f"C-2 Distance Fatigue:     {team_metrics['distance_fatigue']:.4f} Cr")
    lines.append(f"C-3 Stay Penalty:         {team_metrics['stay_penalty']:.4f} Cr")
    lines.append(f"C-4 Match Density Pen:    {team_metrics['density_penalty']:.4f} Cr")
    lines.append(f"C-5 Gap Spacing Pen:      {team_metrics['gap_penalty']:.4f} Cr")
    lines.append(f"TOTAL PENALTY INCURRED:   {team_metrics['total_penalty']:.4f} Cr")
    lines.append("-" * 80)

    # Travel log
    lines.append("\nTRAVEL LOG:")
    if not team_metrics["travel_log"]:
        lines.append(" No travel required (all matches at same venue).")
    else:
        tr_headers = ["From", "To", "Week", "Base Cost", "Multiplier", "Final Cost", "Distance (km)"]
        tr_rows = []
        for log in team_metrics["travel_log"]:
            tr_rows.append([
                log["from"], log["to"], log["week"], f"{log['base_cost']:.4f}",
                f"{log['multiplier']}x", f"{log['cost']:.4f}", f"{log['distance']:.1f}"
            ])
        lines.append(format_ascii_table(tr_headers, tr_rows))

    # Stay log
    lines.append("\nSTAY PENALTY LOG (Non-Home Stays Exceeding Limit):")
    if not team_metrics["stay_log"]:
        lines.append(" No stay penalties incurred.")
    else:
        st_headers = ["Venue", "Stay Duration (Days)", "Stay Penalty (Cr)"]
        st_rows = []
        for log in team_metrics["stay_log"]:
            st_rows.append([log["venue"], log["days"], f"{log['penalty']:.4f}"])
        lines.append(format_ascii_table(st_headers, st_rows))

    # Density log
    lines.append("\nMATCH DENSITY LOG (Preceding 7 Days Counts):")
    dn_headers = ["Match #", "Day", "Prior Matches (7d)", "Status", "Penalty (Cr)"]
    dn_rows = []
    for log in team_metrics["density_log"]:
        dn_rows.append([
            log["match_idx"], log["day"], log["prior_matches"], log["status"].upper(), f"{log['penalty']:.4f}"
        ])
    lines.append(format_ascii_table(dn_headers, dn_rows))

    # Gap log
    lines.append("\nGAP SPACING LOG:")
    gp_headers = ["Match Transition", "Days", "Gap (Days)", "Penalty (Cr)"]
    gp_rows = []
    for log in team_metrics["gap_log"]:
        gp_rows.append([
            log["match_pair"], f"{log['days'][0]} -> {log['days'][1]}", log["gap"], f"{log['penalty']:.4f}"
        ])
    lines.append(format_ascii_table(gp_headers, gp_rows))
    
    return "\n".join(lines)


def generate_leaderboard(leaderboard_data: List[Dict[str, Any]]) -> str:
    """
    Generates a leaderboard showing all teams' results across different instances.
    Each row is a team, each column is their net score on that instance.
    """
    # Identify all instances
    instances = sorted(list({inst for entry in leaderboard_data for inst in entry["instances"]}))
    
    headers = ["Team Submission"] + [f"{inst} J (Cr)" for inst in instances] + ["Avg Feasible J", "Feasible count"]
    rows = []
    
    # Sort teams by average score descending
    for entry in leaderboard_data:
        team_name = entry["team"]
        row = [team_name]
        
        scores_sum = 0.0
        feasible_count = 0
        
        for inst in instances:
            status = entry["instances"].get(inst)
            if status is None:
                row.append("N/A")
            else:
                score = status["net_score"]
                feas = "F" if status["feasible"] else "INF"
                row.append(f"{score:.4f} ({feas})")
                if status["feasible"]:
                    scores_sum += score
                    feasible_count += 1
        
        avg_score = scores_sum / feasible_count if feasible_count > 0 else 0.0
        row.append(f"{avg_score:.4f}")
        row.append(f"{feasible_count}/{len(instances)}")
        
        rows.append(row)
        
    # Sort by Avg Feasible J descending, then feasible count descending
    # Helper key: (feasible_count, avg_score)
    rows.sort(key=lambda x: (int(x[-1].split("/")[0]), float(x[-2])), reverse=True)
    
    return format_ascii_table(headers, rows, title="Leaderboard Summary")


def generate_instance_wise_scorecard(instance_name: str, team_results: List[Dict[str, Any]]) -> str:
    """
    Generates a scorecard for a specific instance, showing all team submissions as rows
    and their respective scores/penalties as columns, sorted by net score.
    """
    headers = [
        "Submission Name", "R-1 (Bids)", "R-2 (Alt)", "C-1 (Trv)", 
        "C-2 (Dist)", "C-3 (Stay)", "C-4 (Dns)", "C-5 (Gap)", 
        "C-6 (Eq)", "Net Score (J)", "Feasible"
    ]
    
    rows = []
    for entry in team_results:
        team_name = entry["team_name"]
        if entry.get("error"):
            rows.append([
                team_name, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "ERROR", "NO"
            ])
        elif not entry["feasible"]:
            rows.append([
                team_name, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "FAILED", "NO"
            ])
        else:
            rows.append([
                team_name,
                f"{entry['r1_revenue']:.4f}",
                f"{entry['r2_bonus']:.4f}",
                f"{entry['c1_travel_cost']:.4f}",
                f"{entry['c2_distance_fatigue']:.4f}",
                f"{entry['c3_stay_penalty']:.4f}",
                f"{entry['c4_density_penalty']:.4f}",
                f"{entry['c5_gap_penalty']:.4f}",
                f"{entry['c6_equity_penalty']:.4f}",
                f"{entry['net_score']:.4f}",
                "YES"
            ])
            
    return format_ascii_table(headers, rows, title=f"Instance Scorecard: {instance_name}")


def generate_team_scorecard_across_instances(team_name: str, instance_results: List[Dict[str, Any]]) -> str:
    """
    Generates a scorecard for a specific team submission across all instances.
    """
    headers = [
        "Instance Name", "R-1 (Bids)", "R-2 (Alt)", "C-1 (Trv)", 
        "C-2 (Dist)", "C-3 (Stay)", "C-4 (Dns)", "C-5 (Gap)", 
        "C-6 (Eq)", "Net Score (J)", "Feasible"
    ]
    
    rows = []
    for entry in instance_results:
        inst_name = entry["instance_name"]
        if entry.get("error"):
            rows.append([
                inst_name, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "ERROR", "NO"
            ])
        elif not entry["feasible"]:
            rows.append([
                inst_name, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "FAILED", "NO"
            ])
        else:
            rows.append([
                inst_name,
                f"{entry['r1_revenue']:.4f}",
                f"{entry['r2_bonus']:.4f}",
                f"{entry['c1_travel_cost']:.4f}",
                f"{entry['c2_distance_fatigue']:.4f}",
                f"{entry['c3_stay_penalty']:.4f}",
                f"{entry['c4_density_penalty']:.4f}",
                f"{entry['c5_gap_penalty']:.4f}",
                f"{entry['c6_equity_penalty']:.4f}",
                f"{entry['net_score']:.4f}",
                "YES"
            ])
            
    return format_ascii_table(headers, rows, title=f"Submission Scorecard: {team_name} Across Instances")


