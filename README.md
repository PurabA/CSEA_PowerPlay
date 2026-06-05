# IITG CSEA Hackathon '26 — Optimisation Track (PowerPlay)

This repository contains the official evaluation checker, validator, and scorecard reporting tool for the **PowerPlay — T20 Cricket League Scheduling Problem** (IIT Guwahati CSEA Hackathon '26 Optimisation Track).

---

## ⚡ Quick Start & Setup

The tool is written in **pure Python** (using only the standard library) to ensure 100% portability. No additional pip packages are required.

1. **Clone the repository**:
   ```bash
   git clone https://github.com/PurabA/CSEA_PowerPlay.git
   cd CSEA_PowerPlay
   ```

2. **Run the evaluation**:
   Simply run the central script:
   ```bash
   python3 manage.py
   ```

---

## 🏁 Submission Folder Format

Team submissions should be placed inside the `submissions/` directory. Under each team's folder:
1. Provide a `team_info.json` file containing metadata (team name, members, roll numbers, and repository URL).
2. Provide a presentation file (e.g., `presentation.pdf`).
3. Create subfolders for each instance containing the respective `schedule.json` solution.

**Structure**:
```
submissions/
├── team_alpha/
│   ├── team_info.json      # Metadata on team members and links
│   ├── presentation.pdf    # Solution presentation slides
│   ├── inst_1/
│   │   └── schedule.json   # Solution for inst_1
│   └── inst_2/
│       └── schedule.json   # Solution for inst_2
└── ...
```

### `team_info.json` Format
```json
{
  "team_name": "Team Alpha",
  "github_repo": "https://github.com/team-alpha/powerplay-solver",
  "members": [
    {
      "name": "Jane Doe",
      "roll_no": "220101003"
    },
    {
      "name": "John Smith",
      "roll_no": "220101004"
    }
  ]
}
```

---

## 🛠️ CLI Usage & Powers

`manage.py` accepts two primary optional arguments: `--instance` and `--team`. It automatically selects the correct evaluation mode depending on which arguments are provided:

### 1. Detailed Breakdown for a Specific Solution (Both specified)
To see a detailed component breakdown (R-1, R-2, and C-1 to C-5 penalties) split by franchise team for a specific team submission and test instance:
```bash
python3 manage.py --instance inst_1 --team sample_team
```
*Outputs a breakdown table where rows are the 8 franchise teams, along with global C-6 Travel Equity penalties and feasibility checks.*

### 2. Compare All Teams on a Single Instance (Only `--instance` specified)
To compare all team submissions side-by-side for a specific test case:
```bash
python3 manage.py --instance inst_1
```
*Outputs a scorecard table sorted by score descending (feasible first), showing R1, R2, C1-C6, Net Score, and Feasibility. Infeasible submissions automatically show `N/A` for all components.*

### 3. Track a Team's Performance Across All Instances (Only `--team` specified)
To see how a specific team performed across all different test cases:
```bash
python3 manage.py --team sample_team
```
*Outputs a table showing the team's scores and penalties across all instances, sorted by instance name.*

### 4. Evaluate Everything (Neither specified)
To run a complete evaluation sweep:
```bash
python3 manage.py
```
*Evaluates all submissions across all instances, prints side-by-side comparative scorecards for each instance, and prints a final leaderboards summary at the end.*

---

## 📐 Scoring & Constraints Reference

Schedules are evaluated on **Total League Earnings ($\mathcal{J}$)**:
$$\mathcal{J} = \sum_{m} R(m) + \sum_{m} B_{\text{alt}}(m) - \sum_{T} \Bigl[ \text{Travel}(T) + \text{Distance}(T) + \text{Stay}(T) + \text{Density}(T) + \text{Gap}(T) \Bigr] - \lambda_{\text{eq}} \cdot \text{Equity}$$

### Hard Constraints (H1 - H6)
- **H1 (Pair Balance)**: Exactly two matches between every pair of teams, one home and one away (Total 56 matches).
- **H2 (Daily Allocation)**: Exactly one match scheduled per day ($d \in [1, 56]$).
- **H3 (Progressive Balance)**: Disparity in match counts between any two teams must be $\leq 4$ at all times.
- **H4 (Mandatory Rest)**: Rest gap between any team's matches must be $\geq 2$ days (no back-to-back matches).
- **H5 (Alt Venue Limit)**: At most 2 home matches per team at their alternate venue. No alternate matches if none is defined.
- **H6 (Blackout Dates)**: No matches scheduled at venue $V$ on restricted day $d$.
