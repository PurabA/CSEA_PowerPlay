#!/usr/bin/env python
import argparse
import sys
import os
import json
import traceback
from typing import List, Dict, Any

# Ensure we can import from src/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.models import InputInstance, Schedule
from src.validator import score_schedule
from src.reporter import (
    generate_instance_scorecard,
    generate_instance_wise_scorecard,
    generate_team_scorecard_across_instances,
    generate_leaderboard,
    format_ascii_table
)

def get_subfolders(directory: str) -> List[str]:
    """Helper to get list of subdirectories in a directory."""
    if not os.path.exists(directory):
        return []
    return [name for name in os.listdir(directory) if os.path.isdir(os.path.join(directory, name))]

def get_instances(instances_dir: str) -> List[str]:
    """Retrieves list of instance directories under instances_dir, ensuring parameters.json exists."""
    candidates = get_subfolders(instances_dir)
    valid_instances = []
    for c in candidates:
        inst_path = os.path.join(instances_dir, c)
        if os.path.exists(os.path.join(inst_path, "parameters.json")):
            valid_instances.append(c)
    return sorted(valid_instances)

def run_both_specified(team: str, instance: str, submissions_dir: str, instances_dir: str):
    """
    Case 1: Both --team and --instance are specified.
    Runs detailed analysis for the specific team submission on the specific instance.
    """
    inst_path = os.path.join(instances_dir, instance)
    if not os.path.exists(inst_path):
        # Fallback to direct path check
        if os.path.exists(instance):
            inst_path = instance
        else:
            print(f"Error: Instance directory '{instance}' not found.", file=sys.stderr)
            sys.exit(1)

    team_path = os.path.join(submissions_dir, team)
    if not os.path.exists(team_path):
        if os.path.exists(team):
            team_path = team
        else:
            print(f"Error: Team submission directory '{team}' not found.", file=sys.stderr)
            sys.exit(1)

    schedule_path = os.path.join(team_path, os.path.basename(inst_path), "schedule.json")
    if not os.path.exists(schedule_path):
        # Fallback: check directly inside the team path in case they put it there
        schedule_path = os.path.join(team_path, "schedule.json")
        if not os.path.exists(schedule_path):
            print(f"Error: No schedule.json found for team '{team}' under '{os.path.basename(inst_path)}'.", file=sys.stderr)
            sys.exit(1)

    try:
        inst_data = InputInstance.load_from_dir(inst_path)
        sched_data = Schedule.load_from_file(schedule_path)
        details = score_schedule(inst_data, sched_data)
        
        title = f"Detailed Breakdown: {os.path.basename(team_path)} on {os.path.basename(inst_path)}"
        print(generate_instance_scorecard(details, title=title))
        
        if not details["feasible"]:
            sys.exit(1)
        sys.exit(0)
    except Exception as e:
        print(f"Error evaluating submission: {e}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(2)

def run_only_instance_specified(instance: str, submissions_dir: str, instances_dir: str):
    """
    Case 2: Only --instance is specified.
    Runs on all team submissions for this instance and prints a comparative table.
    """
    inst_path = os.path.join(instances_dir, instance)
    if not os.path.exists(inst_path):
        if os.path.exists(instance):
            inst_path = instance
        else:
            print(f"Error: Instance directory '{instance}' not found.", file=sys.stderr)
            sys.exit(1)

    teams = get_subfolders(submissions_dir)
    if not teams:
        print(f"No team submissions found in '{submissions_dir}'.", file=sys.stderr)
        sys.exit(1)

    try:
        instance_data = InputInstance.load_from_dir(inst_path)
    except Exception as e:
        print(f"Error loading instance: {e}", file=sys.stderr)
        sys.exit(2)

    team_results = []
    inst_name = os.path.basename(inst_path)

    for team in sorted(teams):
        schedule_path = os.path.join(submissions_dir, team, inst_name, "schedule.json")
        entry = {
            "team_name": team,
            "feasible": False,
            "error": None
        }

        if os.path.exists(schedule_path):
            try:
                schedule_data = Schedule.load_from_file(schedule_path)
                details = score_schedule(instance_data, schedule_data)
                entry.update({
                    "feasible": details["feasible"],
                    "r1_revenue": details["r1_revenue"],
                    "r2_bonus": details["r2_bonus"],
                    "c1_travel_cost": details["c1_travel_cost"],
                    "c2_distance_fatigue": details["c2_distance_fatigue"],
                    "c3_stay_penalty": details["c3_stay_penalty"],
                    "c4_density_penalty": details["c4_density_penalty"],
                    "c5_gap_penalty": details["c5_gap_penalty"],
                    "c6_equity_penalty": details["c6_equity_penalty"],
                    "net_score": details["net_score"]
                })
                if not details["feasible"]:
                    entry["error"] = "Rule violation: " + "; ".join(details["violations"][:2])
            except Exception as e:
                entry["error"] = str(e)
        else:
            entry["error"] = "Missing schedule.json"

        team_results.append(entry)

    # Sort: Feasible first, then sorted by net_score descending
    def sort_key(x):
        is_feas = x["feasible"]
        score = x.get("net_score", float("-inf"))
        if not is_feas or score is None:
            score = float("-inf")
        return (is_feas, score)

    team_results.sort(key=sort_key, reverse=True)
    print(generate_instance_wise_scorecard(inst_name, team_results))
    sys.exit(0)

def run_only_team_specified(team: str, submissions_dir: str, instances_dir: str):
    """
    Case 3: Only --team is specified.
    Runs on all instances for this team and prints a comparative table.
    """
    team_path = os.path.join(submissions_dir, team)
    if not os.path.exists(team_path):
        if os.path.exists(team):
            team_path = team
        else:
            print(f"Error: Team submission directory '{team}' not found.", file=sys.stderr)
            sys.exit(1)

    instances = get_instances(instances_dir)
    if not instances:
        print(f"No test instances found in '{instances_dir}'.", file=sys.stderr)
        sys.exit(1)

    instance_results = []
    team_name = os.path.basename(team_path)

    for inst in sorted(instances):
        inst_path = os.path.join(instances_dir, inst)
        schedule_path = os.path.join(team_path, inst, "schedule.json")
        
        entry = {
            "instance_name": inst,
            "feasible": False,
            "error": None
        }

        if os.path.exists(schedule_path):
            try:
                instance_data = InputInstance.load_from_dir(inst_path)
                schedule_data = Schedule.load_from_file(schedule_path)
                details = score_schedule(instance_data, schedule_data)
                entry.update({
                    "feasible": details["feasible"],
                    "r1_revenue": details["r1_revenue"],
                    "r2_bonus": details["r2_bonus"],
                    "c1_travel_cost": details["c1_travel_cost"],
                    "c2_distance_fatigue": details["c2_distance_fatigue"],
                    "c3_stay_penalty": details["c3_stay_penalty"],
                    "c4_density_penalty": details["c4_density_penalty"],
                    "c5_gap_penalty": details["c5_gap_penalty"],
                    "c6_equity_penalty": details["c6_equity_penalty"],
                    "net_score": details["net_score"]
                })
                if not details["feasible"]:
                    entry["error"] = "Rule violation"
            except Exception as e:
                entry["error"] = str(e)
        else:
            entry["error"] = "Missing schedule.json"

        instance_results.append(entry)

    print(generate_team_scorecard_across_instances(team_name, instance_results))
    sys.exit(0)

def run_none_specified(submissions_dir: str, instances_dir: str):
    """
    Case 4: Both --team and --instance are missing.
    Runs all team submissions on all instances, printing instance-wise tables and a summary leaderboard.
    """
    instances = get_instances(instances_dir)
    teams = get_subfolders(submissions_dir)

    if not instances:
        print(f"No instances found in '{instances_dir}'.", file=sys.stderr)
        sys.exit(1)
    if not teams:
        print(f"No team submissions found in '{submissions_dir}'.", file=sys.stderr)
        sys.exit(1)

    leaderboard_data = []
    
    # Pre-populate leaderboard structure
    for team in sorted(teams):
        leaderboard_data.append({
            "team": team,
            "instances": {}
        })

    for inst in instances:
        inst_path = os.path.join(instances_dir, inst)
        try:
            instance_data = InputInstance.load_from_dir(inst_path)
        except Exception as e:
            print(f"Error loading instance '{inst}': {e}", file=sys.stderr)
            continue

        team_results = []
        for team_idx, team in enumerate(sorted(teams)):
            schedule_path = os.path.join(submissions_dir, team, inst, "schedule.json")
            entry = {
                "team_name": team,
                "feasible": False,
                "error": None
            }

            if os.path.exists(schedule_path):
                try:
                    schedule_data = Schedule.load_from_file(schedule_path)
                    details = score_schedule(instance_data, schedule_data)
                    entry.update({
                        "feasible": details["feasible"],
                        "r1_revenue": details["r1_revenue"],
                        "r2_bonus": details["r2_bonus"],
                        "c1_travel_cost": details["c1_travel_cost"],
                        "c2_distance_fatigue": details["c2_distance_fatigue"],
                        "c3_stay_penalty": details["c3_stay_penalty"],
                        "c4_density_penalty": details["c4_density_penalty"],
                        "c5_gap_penalty": details["c5_gap_penalty"],
                        "c6_equity_penalty": details["c6_equity_penalty"],
                        "net_score": details["net_score"]
                    })
                    # Add to leaderboard summary mapping
                    leaderboard_data[team_idx]["instances"][inst] = {
                        "feasible": details["feasible"],
                        "net_score": details["net_score"]
                    }
                except Exception as e:
                    entry["error"] = str(e)
                    leaderboard_data[team_idx]["instances"][inst] = {
                        "feasible": False,
                        "net_score": float("-inf")
                    }
            else:
                entry["error"] = "Missing schedule.json"
                leaderboard_data[team_idx]["instances"][inst] = {
                    "feasible": False,
                    "net_score": float("-inf")
                }
            team_results.append(entry)

        # Sort instance table: feasible first, net_score descending
        def sort_key(x):
            is_feas = x["feasible"]
            score = x.get("net_score", float("-inf"))
            if not is_feas or score is None:
                score = float("-inf")
            return (is_feas, score)

        team_results.sort(key=sort_key, reverse=True)
        print(generate_instance_wise_scorecard(inst, team_results))
        print("\n" + "="*120 + "\n")

    # Render overall leaderboard summary at the very end
    print(generate_leaderboard(leaderboard_data))
    sys.exit(0)

def main():
    parser = argparse.ArgumentParser(
        description="PowerPlay Checker: Simplified Evaluation CLI for T20 Scheduling Hacks."
    )
    parser.add_argument(
        "--instance", 
        help="Name of the test instance folder under instances/ (e.g. 'inst_1') or direct path."
    )
    parser.add_argument(
        "--team", 
        help="Name of the team folder under submissions/ (e.g. 'sample_team') or direct path."
    )
    parser.add_argument(
        "--submissions-dir", 
        default="submissions", 
        help="Custom path to the submissions directory (default: 'submissions')."
    )
    parser.add_argument(
        "--instances-dir", 
        default="instances", 
        help="Custom path to the instances directory (default: 'instances')."
    )

    args = parser.parse_args()

    # Determine execution mode based on provided arguments
    if args.team and args.instance:
        run_both_specified(args.team, args.instance, args.submissions_dir, args.instances_dir)
    elif args.instance:
        run_only_instance_specified(args.instance, args.submissions_dir, args.instances_dir)
    elif args.team:
        run_only_team_specified(args.team, args.submissions_dir, args.instances_dir)
    else:
        run_none_specified(args.submissions_dir, args.instances_dir)

if __name__ == "__main__":
    main()
