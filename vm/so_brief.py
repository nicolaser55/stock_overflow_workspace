#!/usr/bin/env python3
"""
vm/so_brief.py (2026-12-02, roadmap R5, fourth R5 pull request): build the planner's numbers-free brief and install it in
/home/so_planner/planner/brief/. Run as nico on so-vm from nico's clone, after the records pull request of a run or a
change of the idea list is merged and pulled:

    cd ~/workspace && git pull --ff-only
    python3 -I vm/so_brief.py                                  # build into ~/brief_stage, print the changes and BRIEF_HASH
    python3 -I vm/so_brief.py --apply --expect-hash <12 chars>  # the same build, installed only if its hash is the one read

Why (design sections 6.4, 6.5 and 8; roadmap R5 decision 4): the planner never sees a number about a result of our runs,
only grades and failed parts in words. Its brief is generated, never hand-copied, so nothing slips in:
  IDEAS.md          docs/IDEA_LIST.md without the parts marked for Nicolas only (<!-- nicolas-only --> ...
                    <!-- /nicolas-only -->), each idea entry rewritten in the idea-entry format of
                    docs/agents/FILE_FORMATS.md (only its fields; an unknown field stops the build)
  FAMILIES.md       the budget from records/family_ledger.csv: ideas used per family (at most 3), versions used per idea
                    (at most 5); FAMILY_LEDGER.csv is the ledger itself
  RUNS.md           every graded run, one block per experiment and protocol version (decided 2026-12-02: reruns of the
                    same design are not new attempts; the ledger is the only count): the latest run's grade, reason, and
                    every failed part as fixed sentences from so/runner/grade.py (REASON_DICT has no digits,
                    tests/test_grades.py), the look-ahead status, the audit state, and the other runs of the same design
  research/         the research briefs named by the ideas' "Research brief:" fields, copied unchanged
  README.md         what each file is, the commit it was built from
  PLANNER_LESSONS.md   the planner's accepted lessons (design 8): created empty once, then edited by Nicolas only; this
                    script never rewrites it and it is not in the hash
It reads the grades (visible/grades), and of each graded run only the named true/false fields of report.json and the
version and failed list of manifest.json; no number of a report is ever written. Every generated file then goes through a
scan for text that looks like a result of our runs (a plus-signed percentage, a percentage next to an experiment name,
"N =", a count of random draws or designs, a deflated Sharpe probability); any hit stops the build: move that text into a
nicolas-only block of the idea list. If PLANNER_LESSONS.md exists in the brief folder, it is also scanned for
result-like text, percentages, decimals, counts and metric numbers (2026-12-10, audit M11-05), reporting line numbers
and reasons only. Nicolas reads the staged files and the diff before --apply, and --apply installs only
the build whose hash he read (like --expect-commit of so_deploy.py).

Refuses unless the account is nico, the clone has no change to tracked files, and HEAD = origin/main after a fetch (the
brief describes main, which the deployed judge follows). --apply also refuses, before and after writing, unless the
brief folder and research/ carry setgid and everything in them has the brief folder's group (so_planner): nico is not in
that group, so a chmod by nico would drop setgid and files would get group nico, which the planner cannot read
(2026-12-07).
Never touches the judge, the queue or the service; needs no STOP.
Standard library only (so/runner/grade.py is loaded by its path: it imports nothing).
"""

import argparse
import csv
import difflib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# THE VM'S PATHS (vm/setup_vm.sh)
DATA_STR = "/srv/so/data"
BRIEF_STR = "/home/so_planner/planner/brief"
STAGE_STR = os.path.expanduser("~/brief_stage")
NICO_ACCOUNT_STR = "nico"
WORKSPACE_PATH = Path(__file__).resolve().parents[1]
# THE INPUTS IN THE CLONE
IDEA_LIST_REL_STR = "docs/IDEA_LIST.md"
LEDGER_REL_STR = "records/family_ledger.csv"
GRADE_MODULE_REL_STR = "so/runner/grade.py"
# THE FILES THIS SCRIPT OWNS IN THE BRIEF (research/ HOLDS THE COPIED RESEARCH BRIEFS); THE LESSONS FILE IS NICOLAS'S
OWNED_FILE_LIST = ["README.md", "IDEAS.md", "FAMILIES.md", "FAMILY_LEDGER.csv", "RUNS.md"]
RESEARCH_FOLDER_STR = "research"
LESSONS_FILE_STR = "PLANNER_LESSONS.md"
# THE BRIEF'S MODES: nico WRITES, so_planner (THE FOLDER'S setgid GROUP) READS, NOBODY ELSE. A NEW FOLDER IS MADE UNDER
# THIS UMASK AND NEVER chmod'ED: IT INHERITS setgid AND THE GROUP FROM ITS PARENT (A chmod BY nico, NOT IN so_planner,
# WOULD CLEAR setgid; FOUND 2026-12-07)
FILE_MODE_INT = 0o640
FOLDER_UMASK_INT = 0o027
# THE NICOLAS-ONLY MARKERS OF THE IDEA LIST
OPEN_MARK_STR = "<!-- nicolas-only -->"
CLOSE_MARK_STR = "<!-- /nicolas-only -->"
PLACEHOLDER_STR = "\x00"
# THE FIELDS OF AN IDEA ENTRY (docs/agents/FILE_FORMATS.md SECTION 1), IN ORDER; THE LABEL BEFORE " (" COUNTS
IDEA_FIELD_LIST = ["Status", "Mechanism", "Rule sketch", "Time out", "Data", "Evidence", "Caveats", "Research brief"]
# AN ENTRY'S HEADER (ONE LINE ONCE A LINE ENDING IN "·" IS JOINED WITH THE NEXT) AND A FIELD LINE
ENTRY_HEADER_PATTERN = re.compile(r"^\*\*([A-Z]\d+)\. (.+?)\*\* · key `([^`]+)` · \*\*Promise: ([^*]+)\*\*\s*$")
FIELD_PATTERN = re.compile(r"^- \*([A-Za-z][^*]*?):\* ?(.*)$")
# WHAT LOOKS LIKE A RESULT OF OUR RUNS (THE SCAN; PUBLISHED FIGURES WITH THEIR SAMPLE ARE ALLOWED, DECIDED 2026-12-02)
RESULT_PATTERN_LIST = [
    (re.compile(r"\+\s?\d[\d.,]*\s?%"), "a plus-signed percentage"),
    (re.compile(r"\bN\s*=\s*\d"), "a count of designs (N =)"),
    (re.compile(r"\b\d+ (?:of|out of) \d+ (?:random|draws)", re.IGNORECASE), "a count of random-timing draws"),
    (re.compile(r"\d[\d,]* designs (?:counted|tried)", re.IGNORECASE), "a count of designs tried"),
    (re.compile(r"deflated Sharpe (?:probability|ratio) (?:was|of|is) \d", re.IGNORECASE), "a deflated Sharpe value"),
]
EXPERIMENT_PATTERN = re.compile(r"(?<![\w/-])exp\d{2}(?![\d-])")
PERCENT_PATTERN = re.compile(r"\d\s?%")
# EXTRA PATTERNS FOR THE HAND-EDITED PLANNER_LESSONS.md (2026-12-10, AUDIT M11-05)
LESSONS_PATTERN_LIST = [
    (PERCENT_PATTERN, "a percentage"),
    (re.compile(r"(?<![\w.])[-+]?\d+\.\d+(?![\w.]*\d)"), "a decimal number"),
    (re.compile(r"\b\d+ (?:of|out of) \d+\b", re.IGNORECASE), "a count"),
    (re.compile(r"\b(?:sharpe|drawdown|rank|ranked)\b\D{0,25}(?<![\w-])\d+(?![\w-])", re.IGNORECASE),
     "a metric with a number"),
]
VERSION_PATTERN = re.compile(r"^PROTOCOL_VERSION\s*=\s*[\"']([^\"']+)[\"']", re.MULTILINE)
# THE VERDICT PARTS (so.runner.verdict: failed_list), IN THE VERDICT'S ORDER, AND HOW EACH IS NAMED
# THE REASONS OF A RUN WITHOUT A VERDICT (so/runner/grade.py): NO FAILED PARTS TO LIST
NO_VERDICT_CODE_LIST = ["crashed", "timeout", "judge_changed", "gave_up", "no_verdict"]
# A FAILED PART WHOSE REPORT DOES NOT SAY WHICH WAY IT FAILED (AN OLDER REPORT); NO DIGITS, LIKE grade.REASON_DICT
GENERIC_PART_DICT = {"consistency": "the consistency check failed (this report does not say which way)",
                     "baselines": "the baseline check failed (this report does not say which baseline)"}
PART_NAME_DICT = {"return": "return", "consistency": "consistency", "baselines": "baselines",
                  "look-ahead": "look-ahead", "multiple-testing": "multiple testing"}


# CLASS: A STOP WITH ITS MESSAGE
class BriefStop(Exception):
    """A check failed; the message says what to do."""


# FUNCTION: LOAD so/runner/grade.py BY ITS PATH (NO PACKAGE IMPORT: so.runner IMPORTS THE ENGINES)
def load_grade_module(workspace_path_in):
    """
    Args:
        workspace_path_in (Path): The clone

    Returns:
        module: so/runner/grade.py (REASON_DICT, get_zero_slippage_row_dict, get_run_grade_dict)
    """
    # THE FILE IMPORTS NOTHING, SO IT LOADS WITH THE STANDARD LIBRARY ALONE
    spec = importlib.util.spec_from_file_location("so_brief_grade", str(Path(workspace_path_in, GRADE_MODULE_REL_STR)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# FUNCTION: THE TEXT WITHOUT ITS NICOLAS-ONLY BLOCKS
def get_public_text_dict(text_str_in):
    """
    Args:
        text_str_in (str): Markdown with <!-- nicolas-only --> ... <!-- /nicolas-only --> blocks (inline or across lines)

    Returns:
        dict: text_str (blocks removed; a line left empty by a removal dropped), problem_list (unbalanced markers)
    """
    # EACH BLOCK BECOMES ONE PLACEHOLDER; MARKERS MUST PAIR, IN ORDER, WITHOUT NESTING
    problem_list = []
    piece_list, position_int = [], 0
    while True:
        open_int = text_str_in.find(OPEN_MARK_STR, position_int)
        close_int = text_str_in.find(CLOSE_MARK_STR, position_int)
        if open_int < 0 or (0 <= close_int < open_int) or close_int < 0:
            if open_int >= 0 or close_int >= 0:
                bad_int = min(index_int for index_int in [open_int, close_int] if index_int >= 0)
                problem_list.append(f"an unpaired nicolas-only marker near line {text_str_in.count(chr(10), 0, bad_int) + 1}")
            piece_list.append(text_str_in[position_int:])
            break
        next_open_int = text_str_in.find(OPEN_MARK_STR, open_int + len(OPEN_MARK_STR))
        if 0 <= next_open_int < close_int:
            problem_list.append(f"nested nicolas-only markers near line {text_str_in.count(chr(10), 0, next_open_int) + 1}")
        piece_list.append(text_str_in[position_int:open_int] + PLACEHOLDER_STR)
        position_int = close_int + len(CLOSE_MARK_STR)
    # A LINE THAT HELD A BLOCK: PLACEHOLDER OUT, SPACES CLOSED UP, DROPPED WHEN NOTHING IS LEFT; OTHER LINES UNTOUCHED
    line_list = []
    for line_str in "".join(piece_list).split("\n"):
        if PLACEHOLDER_STR in line_str:
            line_str = line_str.replace(PLACEHOLDER_STR, "")
            line_str = re.sub(r"(?<=\S) {2,}(?=\S)", " ", line_str)
            line_str = re.sub(r" +([,.;:)])", r"\1", line_str).rstrip()
            if not line_str.strip():
                continue
        line_list.append(line_str)
    return {"text_str": "\n".join(line_list), "problem_list": problem_list}


# FUNCTION: THE IDEA LIST REWRITTEN FOR THE PLANNER
def get_ideas_dict(text_str_in):
    """
    Args:
        text_str_in (str): docs/IDEA_LIST.md

    Returns:
        dict: text_str (IDEAS.md), entry_count, research_brief_list (paths named by entries), problem_list
    """
    # 1. DROP THE NICOLAS-ONLY BLOCKS
    public_dict = get_public_text_dict(text_str_in)
    problem_list = list(public_dict["problem_list"])
    # 2. JOIN A HEADER LINE THAT ENDS IN "·" WITH THE NEXT LINE
    raw_list = public_dict["text_str"].splitlines()
    line_list, index_int = [], 0
    while index_int < len(raw_list):
        line_str = raw_list[index_int]
        if line_str.startswith("**") and line_str.rstrip().endswith("·") and index_int + 1 < len(raw_list):
            line_list.append(line_str.rstrip() + " " + raw_list[index_int + 1].strip())
            index_int += 2
            continue
        line_list.append(line_str)
        index_int += 1
    # 3. REWRITE EACH ENTRY: ITS HEADER, THEN ITS FIELDS IN THE FORMAT'S ORDER
    out_list, entry_count, research_brief_list = [], 0, []
    index_int = 0
    while index_int < len(line_list):
        header_match = ENTRY_HEADER_PATTERN.match(line_list[index_int])
        if not header_match:
            if line_list[index_int].startswith("**") and " · key `" in line_list[index_int]:
                problem_list.append(f"an entry header not in the expected form: {line_list[index_int][:80]}")
            out_list.append(line_list[index_int])
            index_int += 1
            continue
        id_str, title_str, key_str, promise_str = header_match.groups()
        entry_count += 1
        # THE FIELDS: "- *Label:* text" WITH CONTINUATION LINES INDENTED BY TWO SPACES, UNTIL A BLANK LINE
        field_list = []
        index_int += 1
        while index_int < len(line_list) and line_list[index_int].strip():
            field_match = FIELD_PATTERN.match(line_list[index_int])
            if field_match:
                field_list.append([field_match.group(1).strip(), field_match.group(2).strip()])
            elif line_list[index_int].startswith("  ") and field_list:
                field_list[-1][1] = (field_list[-1][1] + " " + line_list[index_int].strip()).strip()
            else:
                problem_list.append(f"{id_str}: a line that is not a field: {line_list[index_int][:80]}")
            index_int += 1
        # ONLY THE FORMAT'S FIELDS; AN UNKNOWN ONE STOPS THE BUILD (IT MAY HOLD WHAT THE PLANNER MUST NOT SEE)
        kept_list = []
        for label_str, value_str in field_list:
            base_str = label_str.split(" (", 1)[0].strip()
            if base_str not in IDEA_FIELD_LIST:
                problem_list.append(f"{id_str}: unknown field '{label_str}' (allowed: {', '.join(IDEA_FIELD_LIST)}; "
                                    f"put Nicolas-only text in a nicolas-only block)")
                continue
            if not value_str:
                continue
            kept_list.append((IDEA_FIELD_LIST.index(base_str), label_str, value_str))
            if base_str == "Research brief":
                research_brief_list.append(value_str.strip("` "))
        out_list.append(f"### {id_str}. {title_str} · key `{key_str}` · Promise: {promise_str.strip()}")
        for _, label_str, value_str in sorted(kept_list, key=lambda row: row[0]):
            out_list.append(f"- {label_str}: {value_str}")
    text_str = "\n".join(out_list).rstrip() + "\n"
    return {"text_str": text_str, "entry_count": entry_count, "research_brief_list": research_brief_list,
            "problem_list": problem_list}


# FUNCTION: THE LINES OF A TEXT THAT LOOK LIKE A RESULT OF OUR RUNS
def get_result_problem_list(text_str_in, name_str_in):
    """
    Args:
        text_str_in (str): A generated file
        name_str_in (str): Its name (for the messages)

    Returns:
        list[str]: One problem per suspicious line ([] = clean)
    """
    # EACH PATTERN, AND A PERCENTAGE ON A LINE THAT NAMES ONE OF OUR EXPERIMENTS
    problem_list = []
    for line_int, line_str in enumerate(text_str_in.splitlines(), start=1):
        reason_list = [reason_str for pattern, reason_str in RESULT_PATTERN_LIST if pattern.search(line_str)]
        # A SENTENCE THAT NAMES ONE OF OUR EXPERIMENTS (NOT A BRANCH NAME) AND HOLDS A PERCENTAGE
        for sentence_str in re.split(r"(?<=[.;])\s+", line_str):
            if EXPERIMENT_PATTERN.search(sentence_str) and PERCENT_PATTERN.search(sentence_str):
                reason_list.append("a percentage next to one of our experiments")
                break
        if reason_list:
            problem_list.append(f"{name_str_in} line {line_int}: {'; '.join(reason_list)}: {line_str.strip()[:100]}")
    return problem_list


# FUNCTION: THE LINES OF PLANNER_LESSONS.md THAT MAY HOLD A RESULT NUMBER (NEVER PRINTS THE LINE TEXT)
def get_lessons_problem_list(text_str_in):
    """
    Args:
        text_str_in (str): PLANNER_LESSONS.md

    Returns:
        list[str]: One problem per suspicious line (line number and reasons only, never the line's text)
    """
    # EACH LINE IS SCANNED; ONLY THE LINE NUMBER AND THE REASONS ARE KEPT
    problem_list = []
    for line_int, line_str in enumerate(text_str_in.splitlines(), start=1):
        reason_list = []
        if get_result_problem_list(line_str, LESSONS_FILE_STR):
            reason_list.append("text that looks like a result of our runs")
        reason_list += [reason_str for pattern, reason_str in LESSONS_PATTERN_LIST if pattern.search(line_str)]
        if reason_list:
            problem_list.append(f"{LESSONS_FILE_STR} line {line_int}: {'; '.join(reason_list)}")
    return problem_list


# FUNCTION: THE FAMILY BUDGET FROM THE LEDGER
def get_families_dict(ledger_text_str_in, idea_text_str_in):
    """
    Args:
        ledger_text_str_in (str): records/family_ledger.csv
        idea_text_str_in (str): docs/IDEA_LIST.md (the family names: "#### <name> (<letter>)")

    Returns:
        dict: text_str (FAMILIES.md), ledger_dict ((experiment, version) -> row dict), problem_list
    """
    # THE LEDGER'S ROWS AND THE FAMILY NAMES
    problem_list = []
    row_list = list(csv.DictReader(io.StringIO(ledger_text_str_in)))
    if row_list and list(row_list[0].keys()) != ["family", "idea", "experiment", "protocol_version", "variant"]:
        problem_list.append(f"{LEDGER_REL_STR}: unexpected columns {list(row_list[0].keys())}")
    name_dict = {}
    for match in re.finditer(r"^#### (.+?) \(([A-Z])\)", idea_text_str_in, re.MULTILINE):
        name_dict.setdefault(match.group(2), match.group(1).strip())
    ledger_dict = {(row["experiment"], row["protocol_version"]): row for row in row_list}
    # ONE SECTION PER FAMILY (EVERY FAMILY OF THE LEDGER OR OF THE IDEA LIST), IDEAS WITH THEIR VERSIONS
    family_list = sorted(set(name_dict) | {row["family"] for row in row_list})
    out_list = ["# Family budget", "",
                "From records/family_ledger.csv (FAMILY_LEDGER.csv here). At most 3 ideas per family and 5 versions",
                "(variants) per idea; a family with 3 ideas is closed. Reruns of a version are not new variants.", ""]
    for family_str in family_list:
        idea_dict = {}
        for row in row_list:
            if row["family"] == family_str:
                idea_dict.setdefault(row["idea"], []).append(row)
        state_str = "closed" if len(idea_dict) >= 3 else f"{3 - len(idea_dict)} idea slot(s) left"
        out_list.append(f"## {family_str}: {name_dict.get(family_str, '(no name in the idea list)')} ({len(idea_dict)} of 3 ideas used, {state_str})")
        if not idea_dict:
            out_list.append("- no idea used yet")
        for idea_str, idea_row_list in sorted(idea_dict.items()):
            version_str = ", ".join(f"{row['experiment']} v{row['protocol_version']} (variant {row['variant']})"
                                    for row in sorted(idea_row_list, key=lambda row: int(row["variant"])))
            out_list.append(f"- idea {idea_str}: {len(idea_row_list)} of 5 variants used: {version_str}")
        out_list.append("")
    return {"text_str": "\n".join(out_list).rstrip() + "\n", "ledger_dict": ledger_dict, "problem_list": problem_list}


# FUNCTION: THE SENTENCES OF EVERY FAILED PART OF A REPORT (ONLY ITS TRUE/FALSE FIELDS ARE READ)
def get_failed_part_list(report_dict_in, grade_module_in):
    """
    The same branches as grade.get_run_grade_dict, for every failed part, not only the first. A detail is named only
    when the report states it (an older report may lack a field): a missing field is never read as a failure.

    Args:
        report_dict_in (dict): A report.json payload (so.runner.verdict.get_report_payload_dict, with cost_sensitivity_list)
        grade_module_in (module): so/runner/grade.py

    Returns:
        list[tuple[str, list[str]]]: (part, sentences) per failed part in the verdict's order; the sentences are
        grade.REASON_DICT's, or GENERIC_PART_DICT's when the report does not say which way the part failed
    """
    # THE PARTS THE VERDICT FAILED (failed_list), EACH WITH WHAT THE REPORT STATES
    reason_dict = grade_module_in.REASON_DICT
    failed_set = set(report_dict_in.get("failed_list") or [])
    part_list = []
    for part_str in ["return", "consistency", "baselines", "look-ahead", "multiple-testing"]:
        if part_str not in failed_set:
            continue
        code_list = []
        if part_str == "return":
            zero_row_dict = grade_module_in.get_zero_slippage_row_dict(report_dict_in.get("cost_sensitivity_list"))
            if zero_row_dict is None:
                code_list = ["return_below_buy_hold_no_cost_check"]
            elif zero_row_dict.get("return_pass_bool") is True:
                code_list = ["return_passes_only_without_slippage"]
            elif str(zero_row_dict.get("return_reason_str", "")) == "comparable_without_secondary":
                code_list = ["return_comparable_without_secondary"]
            elif str(zero_row_dict.get("return_reason_str", "")) == "comparable_with_secondary":
                code_list = ["return_comparable_with_secondary"]
            else:
                code_list = ["return_below_comparable"]
        elif part_str == "consistency":
            enough_value = (report_dict_in.get("consistency_dict") or {}).get("enough_decisive_bool")
            code_list = {False: ["too_few_decisive_windows"], True: ["behind_in_too_many_windows"]}.get(enough_value, [])
        elif part_str == "baselines":
            baseline_dict = report_dict_in.get("baseline_dict") or {}
            if baseline_dict.get("constant_pass_bool") is False:
                code_list.append("not_above_constant_exposure")
            if baseline_dict.get("random_pass_bool") is False:
                code_list.append("not_above_random_timing")
        elif part_str == "look-ahead":
            status_str = str((report_dict_in.get("look_ahead_dict") or {}).get("status_str", ""))
            code_list = ["look_ahead_failed"] if status_str == "fail" else ["look_ahead_not_run"]
        else:
            multiple_dict = report_dict_in.get("multiple_testing_dict") or {}
            if multiple_dict.get("dsr_pass_bool") is False:
                code_list.append("deflated_sharpe_below_bar")
            if multiple_dict.get("random_pass_bool") is False:
                code_list.append("random_timing_count_above_bar")
            code_list = code_list or ["multiple_testing_failed"]
        sentence_list = [reason_dict[code_str][1] for code_str in code_list] or [GENERIC_PART_DICT[part_str]]
        part_list.append((part_str, sentence_list))
    return part_list


# FUNCTION: THE PROTOCOL VERSION OF A DESIGN AT ITS COMMIT (FOR A RUN WITHOUT A MANIFEST)
def get_commit_version_str(workspace_path_in, commit_str_in, design_str_in):
    """
    Args:
        workspace_path_in (Path): The clone
        commit_str_in (str): The design commit of the run
        design_str_in (str): The experiment folder name

    Returns:
        str: PROTOCOL_VERSION of the experiment at that commit, or "" when it cannot be read. Every experiment sets it in
        config.py (design.py only imports it, experiments/_template); design.py is read second for an older layout
    """
    # git show OF ONE FILE; A MISSING COMMIT OR FILE IS AN EMPTY ANSWER
    if not re.match(r"^[0-9a-f]{7,40}$", commit_str_in or "") or not re.match(r"^exp\d+_[A-Za-z0-9_]+$", design_str_in or ""):
        return ""
    for file_str in ["config.py", "design.py"]:
        result = subprocess.run(["git", "show", f"{commit_str_in}:experiments/{design_str_in}/{file_str}"],
                                cwd=str(workspace_path_in), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        match = VERSION_PATTERN.search(result.stdout) if result.returncode == 0 else None
        if match:
            return match.group(1)
    return ""


# FUNCTION: ONE RECORD PER GRADED RUN (IDENTIFIERS, GRADE, VERSION, FAILED PARTS)
def get_run_record_list(data_str_in, workspace_path_in, grade_module_in):
    """
    Args:
        data_str_in (str): The data root
        workspace_path_in (Path): The clone (for the version of a run without a manifest)
        grade_module_in (module): so/runner/grade.py

    Returns:
        dict: record_list (run_id, design, version, finished_ts, grade, reason_code, reason, audit, part_list,
              look_ahead_str, check_str), problem_list, note_list (a grade file the report would not give: shown to
              Nicolas, does not stop the build: the grade file is what the planner reads)
    """
    # THE GRADES ARE THE LIST OF RUNS; THE RUN FOLDER GIVES THE VERSION AND THE FAILED PARTS
    zone_str = os.path.join(data_str_in, "store04_experiments")
    grade_folder_str = os.path.join(zone_str, "visible", "grades")
    if not os.path.isdir(grade_folder_str):
        raise BriefStop(f"no grade folder at {grade_folder_str}")
    record_list, problem_list, note_list = [], [], []
    for name_str in sorted(os.listdir(grade_folder_str)):
        if not name_str.endswith(".json"):
            continue
        with open(os.path.join(grade_folder_str, name_str), "r", encoding="utf-8") as grade_file:
            grade_dict = json.load(grade_file)
        run_id_str = str(grade_dict.get("run_id") or name_str[:-5])
        if not re.match(r"^exp\d+_[A-Za-z0-9_]+$", run_id_str):
            problem_list.append(f"{name_str}: run id '{run_id_str[:60]}' is not a run id")
            continue
        run_folder_str = os.path.join(zone_str, "runs", run_id_str)
        manifest_dict, report_dict = {}, None
        for file_str, setter_str in [("manifest.json", "manifest"), ("report.json", "report")]:
            path_str = os.path.join(run_folder_str, file_str)
            if os.path.isfile(path_str):
                with open(path_str, "r", encoding="utf-8") as run_file:
                    loaded_dict = json.load(run_file)
                if setter_str == "manifest":
                    manifest_dict = loaded_dict
                else:
                    report_dict = loaded_dict
        # THE GRADE FILE NAMES THE DESIGN BY ITS FOLDER ("experiments/<name>"); THE LEDGER AND THE MANIFEST BY ITS NAME
        design_str = str(grade_dict.get("design") or (manifest_dict.get("design") or {}).get("experiment_name") or "")
        design_str = design_str.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        version_str = str((manifest_dict.get("design") or {}).get("protocol_version") or "")
        if not version_str:
            version_str = get_commit_version_str(workspace_path_in, str(grade_dict.get("design_commit") or ""), design_str)
        if not version_str:
            problem_list.append(f"{run_id_str}: no protocol version (no manifest, and neither config.py nor design.py "
                                f"at its design commit {str(grade_dict.get('design_commit') or '')[:12]} sets PROTOCOL_VERSION)")
        # THE FAILED PARTS (ONLY A RUN WITH A REPORT HAS A VERDICT) AND A CHECK AGAINST THE GRADE FILE
        part_list, look_ahead_str, check_str = [], "", ""
        if report_dict is not None and str(grade_dict.get("reason_code", "")) not in NO_VERDICT_CODE_LIST:
            part_list = get_failed_part_list(report_dict, grade_module_in)
            look_ahead_str = str((report_dict.get("look_ahead_dict") or {}).get("status_str", ""))
            regraded_dict = grade_module_in.get_run_grade_dict(report_dict, report_dict.get("cost_sensitivity_list"))
            if regraded_dict["reason_code_str"] != grade_dict.get("reason_code"):
                check_str = (f"the report gives reason {regraded_dict['reason_code_str']}, the grade file "
                             f"{grade_dict.get('reason_code')} (an older report?): read this run's failed parts")
                note_list.append(f"{run_id_str}: {check_str}")
        record_list.append({"run_id": run_id_str, "design": design_str, "version": version_str or "unknown",
                            "finished_ts": str(grade_dict.get("finished_ts") or ""), "grade": str(grade_dict.get("grade") or ""),
                            "reason_code": str(grade_dict.get("reason_code") or ""), "reason": str(grade_dict.get("reason") or ""),
                            "audit": str(grade_dict.get("audit") or ""), "part_list": part_list,
                            "look_ahead_str": look_ahead_str, "check_str": check_str})
    return {"record_list": record_list, "problem_list": problem_list, "note_list": note_list}


# FUNCTION: RUNS.md FROM THE RECORDS
def get_runs_text_str(record_list_in, ledger_dict_in, grade_module_in):
    """
    Args:
        record_list_in (list[dict]): get_run_record_list's records
        ledger_dict_in (dict): (experiment, version) -> ledger row
        grade_module_in (module): so/runner/grade.py (the reason sentences)

    Returns:
        str: RUNS.md
    """
    # ONE BLOCK PER EXPERIMENT AND VERSION; THE LATEST RUN IS THE RECORD, THE OTHERS ARE RERUNS OF THE SAME DESIGN
    group_dict = {}
    for record_dict in record_list_in:
        group_dict.setdefault((record_dict["design"], record_dict["version"]), []).append(record_dict)
    out_list = ["# Graded runs", "",
                "Every graded run in words: one block per experiment and protocol version. The latest run is the record;",
                "the other runs of the same version are reruns of the same design (after a judge change or a technical",
                "failure), not new attempts: the family ledger is the only count. Failed parts are listed in the verdict's",
                "order; the grade names the first one that decides it (design section 6.5).", ""]
    for (design_str, version_str), group_list in sorted(group_dict.items()):
        group_list = sorted(group_list, key=lambda record: (record["finished_ts"], record["run_id"]))
        latest_dict = group_list[-1]
        ledger_row = ledger_dict_in.get((design_str, version_str))
        ledger_str = (f"family {ledger_row['family']}, idea {ledger_row['idea']}, variant {ledger_row['variant']} of 5"
                      if ledger_row else "not in the family ledger")
        out_list.append(f"## {design_str} v{version_str} ({ledger_str})")
        out_list.append(f"- Grade: {latest_dict['grade']} (run {latest_dict['run_id']}, finished {latest_dict['finished_ts'][:10]})")
        out_list.append(f"- Reason: {latest_dict['reason']}")
        if latest_dict["part_list"]:
            out_list.append("- Failed parts:")
            for part_str, sentence_list in latest_dict["part_list"]:
                out_list.append(f"  - {PART_NAME_DICT.get(part_str, part_str)}: {'; '.join(sentence_list)}")
        elif latest_dict["grade"] == grade_module_in.GRADE_PASS_STR:
            out_list.append("- Failed parts: none")
        else:
            out_list.append("- Failed parts: no verdict (the run has no report)")
        if latest_dict["look_ahead_str"]:
            out_list.append(f"- Look-ahead check: {latest_dict['look_ahead_str']}")
        out_list.append(f"- Audit: {latest_dict['audit']}")
        other_list = group_list[:-1]
        if other_list:
            out_list.append("- Other runs of the same design:")
            for record_dict in other_list:
                same_str = "same grade" if record_dict["grade"] == latest_dict["grade"] else f"{record_dict['grade']}: {record_dict['reason']}"
                out_list.append(f"  - {record_dict['run_id']} (finished {record_dict['finished_ts'][:10]}): {same_str}")
        out_list.append("")
    if not group_dict:
        out_list.append("No graded run yet.")
    return "\n".join(out_list).rstrip() + "\n"


# FUNCTION: README.md OF THE BRIEF
def get_readme_text_str(commit_str_in, research_name_list_in):
    """
    Args:
        commit_str_in (str): The commit the brief was built from
        research_name_list_in (list[str]): The research briefs copied

    Returns:
        str: README.md
    """
    # WHAT EACH FILE IS; NO DATE (THE SAME INPUTS GIVE THE SAME BRIEF AND THE SAME HASH)
    research_str = ", ".join(research_name_list_in) if research_name_list_in else "none yet"
    return "\n".join([
        "# The planner's brief",
        "",
        f"Built by Nicolas with vm/so_brief.py from workspace commit {commit_str_in[:12]} and the runner's grades. Read-only",
        "for you; Nicolas rebuilds it after each records pull request and each graded run. It holds no number about any",
        "result of our runs, by design.",
        "",
        "| File | What it is |",
        "|---|---|",
        "| `IDEAS.md` | The idea list (idea-entry format of FILE_FORMATS.md section 1), the constraints, the ideas not recommended, the sources |",
        "| `FAMILIES.md`, `FAMILY_LEDGER.csv` | The family budget: ideas used per family (at most 3), variants used per idea (at most 5) |",
        "| `RUNS.md` | Every graded run in words: grade, reason, every failed part, look-ahead status, audit, reruns |",
        f"| `research/` | Research briefs named by the ideas' \"Research brief:\" fields ({research_str}) |",
        "| `PLANNER_LESSONS.md` | Your accepted lessons (FILE_FORMATS.md section 4); propose new ones in ~/planner/plans/ |",
        "",
        "The grade files themselves are in /srv/so/data/store04_experiments/visible/grades/.",
        ""])


# FUNCTION: THE EMPTY LESSONS FILE (CREATED ONCE)
def get_lessons_text_str():
    """
    Returns:
        str: PLANNER_LESSONS.md before any lesson
    """
    # THE FORMAT IS IN FILE_FORMATS.md SECTION 4
    return "\n".join(["# Planner lessons", "",
                      "Accepted by Nicolas from the planner's proposals (design section 8). Format: FILE_FORMATS.md section 4",
                      "(### PL-YYYYMMDD-NN). Each cites its runs; revisited when the judge, the data or the costs change; under",
                      "about 300 lines.", "", "No lesson yet.", ""])


# FUNCTION: THE HASH OF A BUILD (FILE NAMES AND CONTENTS; THE LESSONS FILE EXCLUDED)
def get_build_hash_str(file_dict_in):
    """
    Args:
        file_dict_in (dict): relative path -> text

    Returns:
        str: SHA-256 hex
    """
    # SORTED NAMES, EACH NAME AND ITS BYTES
    digest = hashlib.sha256()
    for rel_str in sorted(file_dict_in):
        digest.update(rel_str.encode("utf-8") + b"\0" + file_dict_in[rel_str].encode("utf-8") + b"\0")
    return digest.hexdigest()


# FUNCTION: BUILD THE BRIEF'S FILES IN MEMORY
def get_build_dict(workspace_path_in, data_str_in, commit_str_in):
    """
    Args:
        workspace_path_in (Path): The clone
        data_str_in (str): The data root
        commit_str_in (str): HEAD

    Returns:
        dict: file_dict (relative path -> text), problem_list, note_list, hash_str, entry_count, run_count
    """
    # THE INPUTS
    idea_text_str = Path(workspace_path_in, IDEA_LIST_REL_STR).read_text(encoding="utf-8")
    ledger_text_str = Path(workspace_path_in, LEDGER_REL_STR).read_text(encoding="utf-8")
    grade_module = load_grade_module(workspace_path_in)
    # THE FILES
    ideas_dict = get_ideas_dict(idea_text_str)
    families_dict = get_families_dict(ledger_text_str, idea_text_str)
    runs_dict = get_run_record_list(data_str_in, workspace_path_in, grade_module)
    problem_list = ideas_dict["problem_list"] + families_dict["problem_list"] + runs_dict["problem_list"]
    file_dict = {"IDEAS.md": ideas_dict["text_str"], "FAMILIES.md": families_dict["text_str"],
                 "FAMILY_LEDGER.csv": ledger_text_str,
                 "RUNS.md": get_runs_text_str(runs_dict["record_list"], families_dict["ledger_dict"], grade_module)}
    research_name_list = []
    for rel_str in ideas_dict["research_brief_list"]:
        path = Path(workspace_path_in, rel_str)
        if rel_str.startswith("/") or ".." in Path(rel_str).parts or not path.is_file():
            problem_list.append(f"research brief '{rel_str}' is not a file in the clone")
            continue
        name_str = "_".join(Path(rel_str).parts[-2:])
        research_name_list.append(name_str)
        file_dict[f"{RESEARCH_FOLDER_STR}/{name_str}"] = path.read_text(encoding="utf-8")
    file_dict["README.md"] = get_readme_text_str(commit_str_in, research_name_list)
    # THE SCAN OF EVERY GENERATED FILE (THE LEDGER IS IDENTIFIERS AND COUNTS OF VERSIONS ONLY)
    for rel_str, text_str in sorted(file_dict.items()):
        if rel_str != "FAMILY_LEDGER.csv":
            problem_list += get_result_problem_list(text_str, rel_str)
    return {"file_dict": file_dict, "problem_list": problem_list, "note_list": runs_dict["note_list"],
            "hash_str": get_build_hash_str(file_dict), "entry_count": ideas_dict["entry_count"],
            "run_count": len(runs_dict["record_list"])}


# FUNCTION: THE FILES NOW IN A BRIEF FOLDER (OWNED ONES ONLY)
def get_installed_dict(brief_str_in):
    """
    Args:
        brief_str_in (str): A brief folder

    Returns:
        dict: relative path -> text of the files this script owns that exist there
    """
    # THE OWNED FILES AND research/
    installed_dict = {}
    for rel_str in OWNED_FILE_LIST:
        path = Path(brief_str_in, rel_str)
        if path.is_file():
            installed_dict[rel_str] = path.read_text(encoding="utf-8")
    research_path = Path(brief_str_in, RESEARCH_FOLDER_STR)
    if research_path.is_dir():
        for path in sorted(research_path.iterdir()):
            if path.is_file():
                installed_dict[f"{RESEARCH_FOLDER_STR}/{path.name}"] = path.read_text(encoding="utf-8")
    return installed_dict


# FUNCTION: THE DIFF FROM THE INSTALLED BRIEF TO A BUILD
def get_diff_text_str(installed_dict_in, file_dict_in):
    """
    Args:
        installed_dict_in (dict): What is installed
        file_dict_in (dict): The build

    Returns:
        str: A unified diff of every changed, new or removed file ("" = no change)
    """
    # ONE UNIFIED DIFF PER FILE
    out_list = []
    for rel_str in sorted(set(installed_dict_in) | set(file_dict_in)):
        old_str, new_str = installed_dict_in.get(rel_str, ""), file_dict_in.get(rel_str, "")
        if old_str != new_str:
            out_list += difflib.unified_diff(old_str.splitlines(True), new_str.splitlines(True),
                                             f"installed/{rel_str}", f"build/{rel_str}")
    return "".join(out_list)


# FUNCTION: WRITE A BUILD INTO A FOLDER (REPLACE EACH FILE WHOLE; REMOVE OWNED FILES THE BUILD NO LONGER HAS)
def write_brief_list(file_dict_in, folder_str_in):
    """
    Args:
        file_dict_in (dict): relative path -> text
        folder_str_in (str): The folder (the brief or the stage)

    Returns:
        list[str]: What was written or removed
    """
    # THE FOLDERS, THEN EACH FILE THROUGH A TEMPORARY NAME IN THE SAME FOLDER
    done_list = []
    for sub_str in ["", RESEARCH_FOLDER_STR]:
        path = Path(folder_str_in, sub_str)
        if not path.is_dir():
            old_umask_int = os.umask(FOLDER_UMASK_INT)
            try:
                path.mkdir()
            finally:
                os.umask(old_umask_int)
    installed_dict = get_installed_dict(folder_str_in)
    for rel_str, text_str in sorted(file_dict_in.items()):
        if installed_dict.get(rel_str) == text_str:
            continue
        target_path = Path(folder_str_in, rel_str)
        temp_path = target_path.with_name(f".{target_path.name}.new")
        temp_path.write_text(text_str, encoding="utf-8", newline="\n")
        os.chmod(temp_path, FILE_MODE_INT)
        os.replace(temp_path, target_path)
        done_list.append(f"wrote {rel_str}")
    for rel_str in sorted(set(installed_dict) - set(file_dict_in)):
        os.remove(Path(folder_str_in, rel_str))
        done_list.append(f"removed {rel_str}")
    # THE LESSONS FILE: CREATED ONCE, NEVER REWRITTEN
    lessons_path = Path(folder_str_in, LESSONS_FILE_STR)
    if not lessons_path.exists():
        lessons_path.write_text(get_lessons_text_str(), encoding="utf-8", newline="\n")
        os.chmod(lessons_path, FILE_MODE_INT)
        done_list.append(f"created {LESSONS_FILE_STR} (empty)")
    return done_list


# FUNCTION: THE GROUP CHECK OF THE INSTALLED BRIEF (setgid FOLDERS, ONE GROUP FOR EVERYTHING IN THEM)
def get_group_problem_list(brief_str_in):
    """
    Args:
        brief_str_in (str): The planner's brief folder

    Returns:
        list[str]: One line per folder without setgid or entry with another group than the brief folder's; empty if fine
    """
    # THE BRIEF FOLDER'S GROUP IS THE REFERENCE; EVERY FOLDER NEEDS setgid, EVERY ENTRY THAT GROUP
    import stat
    problem_list = []
    brief_path = Path(brief_str_in)
    group_int = brief_path.stat().st_gid
    folder_list = [brief_path] + sorted(path for path in brief_path.rglob("*")
                                        if path.is_dir() and not path.is_symlink())
    for folder_path in folder_list:
        if not folder_path.stat().st_mode & stat.S_ISGID:
            problem_list.append(f"{folder_path} has no setgid")
    for path in sorted(brief_path.rglob("*")):
        if path.lstat().st_gid != group_int:
            problem_list.append(f"{path} has group id {path.lstat().st_gid}, not the brief folder's {group_int}")
    return problem_list


# FUNCTION: THE GROUP CHECK AS A STOP WITH THE REPAIR LINES
def check_group_list(brief_str_in, when_str_in):
    """
    Args:
        brief_str_in (str): The planner's brief folder
        when_str_in (str): "before writing" or "after writing"

    Returns:
        None (raises BriefStop on a problem)
    """
    # THE REPAIR NEEDS ROOT: NICOLAS RUNS IT, THEN THE APPLY AGAIN
    problem_list = get_group_problem_list(brief_str_in)
    if problem_list:
        import grp
        group_str = grp.getgrgid(Path(brief_str_in).stat().st_gid).gr_name
        raise BriefStop(f"group check {when_str_in}:\n  " + "\n  ".join(problem_list) +
                        f"\nrepair: sudo chgrp -R {group_str} {brief_str_in} && sudo find {brief_str_in} -type d "
                        f"-exec chmod g+s {{}} +   (then run the same --apply again)")


# FUNCTION: RUN git IN THE CLONE, FIRST LINE OR ""
def get_git_line_str(argument_list_in, workspace_path_in):
    """
    Args:
        argument_list_in (list[str]): git arguments
        workspace_path_in (Path): The clone

    Returns:
        str: The first output line, or "" on a failure
    """
    # A FAILURE IS AN EMPTY ANSWER
    result = subprocess.run(["git"] + argument_list_in, cwd=str(workspace_path_in), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    line_list = result.stdout.splitlines()
    return line_list[0].strip() if result.returncode == 0 and line_list else ""


# FUNCTION: BUILD, SHOW, AND INSTALL WHEN ASKED
def run_brief(apply_bool_in, expect_hash_str_in, workspace_path_in, data_str_in, brief_str_in, stage_str_in):
    """
    Args:
        apply_bool_in (bool): Install into the brief
        expect_hash_str_in (str): The start of BRIEF_HASH from the dry run (required with apply)
        workspace_path_in (Path): nico's clone
        data_str_in (str): The data root
        brief_str_in (str): The planner's brief folder
        stage_str_in (str): Where the dry run writes the build

    Returns:
        int: 0 (raises BriefStop on any problem)
    """
    # 1. THE ACCOUNT, A CLEAN CLONE, HEAD = origin/main
    import pwd
    user_str = pwd.getpwuid(os.geteuid()).pw_name
    if user_str != NICO_ACCOUNT_STR:
        raise BriefStop(f"run as {NICO_ACCOUNT_STR} (this is {user_str})")
    if subprocess.run(["git", "fetch", "--quiet", "origin"], cwd=str(workspace_path_in)).returncode != 0:
        raise BriefStop("git fetch origin failed")
    status_str = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=str(workspace_path_in),
                                stdout=subprocess.PIPE, text=True).stdout.strip()
    if status_str:
        raise BriefStop(f"uncommitted changes in {workspace_path_in}:\n{status_str}")
    head_str = get_git_line_str(["rev-parse", "HEAD"], workspace_path_in)
    origin_main_str = get_git_line_str(["rev-parse", "--verify", "origin/main^{commit}"], workspace_path_in)
    if not head_str or head_str != origin_main_str:
        raise BriefStop("HEAD is not origin/main. Run: git checkout main && git pull --ff-only")
    if apply_bool_in and len(expect_hash_str_in or "") < 12:
        raise BriefStop("--apply needs --expect-hash with at least the first 12 characters of BRIEF_HASH from a dry run")
    # 2. BUILD AND SCAN
    build_dict = get_build_dict(workspace_path_in, data_str_in, head_str)
    lessons_path = Path(brief_str_in, LESSONS_FILE_STR)
    if lessons_path.is_file():
        build_dict["problem_list"] += get_lessons_problem_list(lessons_path.read_text(encoding="utf-8"))
    print(f"built from {head_str[:12]}: {build_dict['entry_count']} idea entries, {build_dict['run_count']} graded runs, "
          f"{len(build_dict['file_dict'])} files")
    for note_str in build_dict["note_list"]:
        print(f"NOTE  {note_str}")
    if build_dict["problem_list"]:
        print("\nPROBLEMS (nothing written or installed):")
        for problem_str in build_dict["problem_list"]:
            print(f"  {problem_str}")
        raise BriefStop(f"{len(build_dict['problem_list'])} problem(s): fix the idea list (a nicolas-only block) or "
                        f"the inputs; a PLANNER_LESSONS.md line is fixed by hand with nano")
    # 3. THE CHANGES AGAINST WHAT IS INSTALLED
    installed_dict = get_installed_dict(brief_str_in)
    diff_str = get_diff_text_str(installed_dict, build_dict["file_dict"])
    changed_list = sorted(rel_str for rel_str in set(installed_dict) | set(build_dict["file_dict"])
                          if installed_dict.get(rel_str) != build_dict["file_dict"].get(rel_str))
    print(f"changed against {brief_str_in}: {', '.join(changed_list) if changed_list else 'nothing'}")
    print(f"BRIEF_HASH={build_dict['hash_str']}")
    # 4. A DRY RUN WRITES THE STAGE AND THE DIFF FOR READING
    if not apply_bool_in:
        if os.path.isdir(stage_str_in):
            shutil.rmtree(stage_str_in)
        write_brief_list(build_dict["file_dict"], stage_str_in)
        diff_path_str = stage_str_in.rstrip("/") + ".diff"
        Path(diff_path_str).write_text(diff_str, encoding="utf-8", newline="\n")
        print(f"\nstaged in {stage_str_in}; the diff ({len(diff_str.splitlines())} lines) in {diff_path_str}")
        print(f"read them, then: python3 -I vm/so_brief.py --apply --expect-hash {build_dict['hash_str'][:12]}")
        return 0
    # 5. APPLY: ONLY THE BUILD WHOSE HASH WAS READ
    if not build_dict["hash_str"].startswith(expect_hash_str_in.strip().lower()):
        raise BriefStop(f"this build's hash {build_dict['hash_str'][:12]} is not the one given ({expect_hash_str_in}): "
                        f"the inputs changed since the dry run. Run the dry run again and read it")
    if not os.path.isdir(brief_str_in):
        raise BriefStop(f"no brief folder at {brief_str_in} (vm/setup_vm.sh makes it)")
    check_group_list(brief_str_in, "before writing")
    for line_str in write_brief_list(build_dict["file_dict"], brief_str_in):
        print(f"  {line_str}")
    check_group_list(brief_str_in, "after writing")
    print(f"installed in {brief_str_in} (BRIEF_HASH={build_dict['hash_str'][:12]})")
    return 0


# RUN FROM THE COMMAND LINE
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the planner's numbers-free brief (dry run unless --apply).")
    parser.add_argument("--apply", action="store_true", help="install into the brief folder")
    parser.add_argument("--expect-hash", default="", help="the first 12+ characters of BRIEF_HASH from the dry run")
    parser.add_argument("--data", default=DATA_STR)
    parser.add_argument("--brief", default=BRIEF_STR)
    parser.add_argument("--stage", default=STAGE_STR)
    argument_namespace = parser.parse_args()
    try:
        sys.exit(run_brief(argument_namespace.apply, argument_namespace.expect_hash, WORKSPACE_PATH,
                           argument_namespace.data, argument_namespace.brief, argument_namespace.stage))
    except BriefStop as stop:
        print(f"\nSTOP: {stop}", file=sys.stderr)
        sys.exit(1)
