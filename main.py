import json
import os
import subprocess
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# When frozen by PyInstaller, __file__ is inside a temp dir; use the exe's
# own directory so presets and charts persist across runs.
_BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
PRESETS_FILE = _BASE / "presets.json"
CHARTS_DIR = _BASE / "charts"


# --- Preset model ---

@dataclass
class Preset:
    name: str
    directory: str

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Preset":
        return Preset(name=d["name"], directory=d["directory"])


# --- Preset persistence ---

def load_presets() -> list[Preset]:
    if not PRESETS_FILE.exists():
        return []
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        return [Preset.from_dict(p) for p in data]
    except (json.JSONDecodeError, KeyError):
        print("(Warning: could not parse presets file, starting fresh.)")
        return []


def save_presets(presets: list[Preset]) -> None:
    PRESETS_FILE.write_text(
        json.dumps([p.to_dict() for p in presets], indent=2),
        encoding="utf-8",
    )


# --- Git parsing ---

# (date, {ext: delta}) per commit, newest-first from git
def _run_git_numstat(directory: str) -> str:
    result = subprocess.run(
        ["git", "log", "--numstat", "--format=COMMIT %aI", "--diff-filter=ACDMR"],
        cwd=directory,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def get_git_line_history(directory: str) -> dict[str, list[tuple[datetime, int]]]:
    """
    Returns {extension: [(date, cumulative_lines), ...]} sorted chronologically.
    All extensions seen in git history are included automatically.
    """
    try:
        raw = _run_git_numstat(directory)
    except subprocess.CalledProcessError as e:
        print(f"git error: {e.stderr.strip()}")
        return {}
    except FileNotFoundError:
        print("git not found in PATH.")
        return {}

    # Parse into per-commit buckets: [(date, {ext: net_delta})]
    commits: list[tuple[datetime, dict[str, int]]] = []
    current_date: Optional[datetime] = None
    current_deltas: dict[str, int] = {}

    for line in raw.splitlines():
        if line.startswith("COMMIT "):
            if current_date is not None:
                commits.append((current_date, current_deltas))
            current_date = datetime.fromisoformat(line[7:].strip())
            current_deltas = {}
        elif line and current_date is not None:
            parts = line.split("\t")
            if len(parts) == 3:
                added_str, removed_str, filepath = parts
                ext = Path(filepath).suffix.lower()
                if not ext:
                    continue
                try:
                    delta = int(added_str) - int(removed_str)
                    current_deltas[ext] = current_deltas.get(ext, 0) + delta
                except ValueError:
                    pass  # binary files use "-"

    if current_date is not None:
        commits.append((current_date, current_deltas))

    if not commits:
        return {}

    commits.reverse()  # chronological

    # Collect all extensions
    all_exts: set[str] = set()
    for _, deltas in commits:
        all_exts.update(deltas.keys())

    # Build cumulative series per extension
    cumulative: dict[str, int] = {ext: 0 for ext in all_exts}
    history: dict[str, list[tuple[datetime, int]]] = {ext: [] for ext in all_exts}

    for date, deltas in commits:
        for ext in all_exts:
            cumulative[ext] += deltas.get(ext, 0)
            history[ext].append((date, cumulative[ext]))

    return history


# --- Chart ---

def generate_chart(preset: Preset, history: dict[str, list[tuple[datetime, int]]]) -> Path:
    # Sort extensions by final line count descending for legend ordering
    sorted_exts = sorted(history.keys(), key=lambda e: history[e][-1][1], reverse=True)

    fig, ax = plt.subplots(figsize=(13, 6))

    for ext in sorted_exts:
        series = history[ext]
        dates = [s[0] for s in series]
        counts = [s[1] for s in series]
        final = counts[-1]
        ax.plot(dates, counts, linewidth=1.8, marker="o", markersize=2,
                label=f"{ext}  ({final:,})")

    ax.set_title(f"{preset.name} — lines over time by extension", fontsize=14, pad=12)
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative lines")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator())
    fig.autofmt_xdate()
    ax.legend(title="Extension (current)", fontsize=8, title_fontsize=8)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()

    CHARTS_DIR.mkdir(exist_ok=True)
    out_path = CHARTS_DIR / f"{preset.name}.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def open_image(path: Path) -> None:
    os.startfile(str(path))


# --- CLI ---

def run_preset(project: Preset) -> None:
    print(f"\nAnalysing '{project.name}' in {project.directory} ...")
    history = get_git_line_history(project.directory)
    if not history:
        print("No data found. Make sure the directory is a git repo with commits.")
        return
    n_commits = len(next(iter(history.values())))
    total = sum(v[-1][1] for v in history.values())
    print(f"  {n_commits} commits  |  {len(history)} extensions  |  {total:,} total lines")
    chart_path = generate_chart(project, history)
    print(f"  Chart saved to {chart_path}")
    open_image(chart_path)


def create_project() -> Optional[Preset]:
    name = input("Project name: ").strip()
    if not name:
        return None
    directory = input("Git repo directory: ").strip()
    if not Path(directory).is_dir():
        print("Directory does not exist.")
        return None
    return Preset(name=name, directory=directory)


def print_menu(presets: list[Preset]) -> None:
    W = 10
    print("\n ░▒▓ devtally ▓▒░")
    print(f"  {'h:':{W}} command list")
    print()
    if presets:
        print("  Projects:")
        for i, p in enumerate(presets, 1):
            print(f"  {f'{i}:':{W}} {p.name}  —  {p.directory}")
    else:
        print("  (No projects yet — type 'n' to add one.)")
    print()


def print_help() -> None:
    W = 10
    print("\n ░▒▓ devtally — commands ▓▒░")
    print(f"  {'n:':{W}} add project")
    print(f"  {'-d x:':{W}} delete project x")
    print(f"  {'q:':{W}} quit  (or Ctrl+C)")
    print()


def main() -> None:
    presets = load_presets()

    while True:
        print_menu(presets)
        response = input("> ").strip().lower()

        if response == "q":
            break

        elif response == "h":
            print_help()

        elif response == "n":
            project = create_project()
            if project:
                presets.append(project)
                save_presets(presets)
                print(f"Added project '{project.name}'.")
                run_preset(project)

        elif response.startswith("-d "):
            idx_str = response[3:].strip()
            if idx_str.isdigit():
                idx = int(idx_str) - 1
                if 0 <= idx < len(presets):
                    removed = presets.pop(idx)
                    save_presets(presets)
                    print(f"Removed project '{removed.name}'.")
                else:
                    print("Project not found.")
            else:
                print("Usage: -d <number>")

        elif response.isdigit():
            idx = int(response) - 1
            if 0 <= idx < len(presets):
                run_preset(presets[idx])
            else:
                print("Project not found.")

        else:
            print("Unknown command — type 'h' for help.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()  # clean newline after ^C

