#!/usr/bin/env python3
"""
vm/so_plan.py (2026-12-10, roadmap R-4a, audit M11-06 and M10-01): check and approve a planner plan for the coder.
Run as nico on so-vm from nico's clone, replacing the hand-run awk / grep / install steps of vm/README.md:

    cd ~/workspace && git pull --ff-only
    python3 -I vm/so_plan.py P-20261210-02_R1.md                                  # check; changes nothing in approved/
    python3 -I vm/so_plan.py P-20261210-02_R1.md --approve --expect-hash <12>     # approve exactly what was read
    python3 -I vm/so_plan.py P-20261210-02_R1.md --edited ~/plan_edit/P-20261210-02_R1.md ...

Why: the planner's account is untrusted, and the coder must never read section 1 (grades of earlier runs) or any grade
or result number anywhere else in the plan. This script reads the plan safely (no symlink, regular file only, size
limit, strict UTF-8, no control characters), checks the header, sections, idea status, family ledger and designing
models, strips section 1, scans the approved text for grade vocabulary, grade sentences, run ids and result-like text
(including across line wraps, and grades in free wording: an outcome word such as "failed" in a sentence that points at
earlier runs, ideas or keys, 2026-12-12), stages the approved text in ~/plan_stage/ for Nicolas to read, and with --approve
installs only the exact hash read into /srv/so/plans/approved/ without overwriting, appending one row to APPROVALS.csv.

Refuses unless the account is nico, the clone has no change to tracked files, and HEAD = origin/main after a fetch.
Never touches the judge, the queue or the service; needs no STOP.
Standard library only (vm/so_brief.py and so/runner/grade.py are loaded by path).
"""

import argparse
import csv
import datetime
import hashlib
import importlib.util
import io
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path

# THE VM'S PATHS (vm/setup_vm.sh)
PLANS_STR = "/home/so_planner/planner/plans"
APPROVED_STR = "/srv/so/plans/approved"
STAGE_STR = os.path.expanduser("~/plan_stage")
NICO_ACCOUNT_STR = "nico"
WORKSPACE_PATH = Path(__file__).resolve().parents[1]
# THE INPUTS IN THE CLONE
IDEA_LIST_REL_STR = "docs/IDEA_LIST.md"
LEDGER_REL_STR = "records/family_ledger.csv"
DESIGNING_MODELS_REL_STR = "records/designing_models.csv"
BRIEF_MODULE_REL_STR = "vm/so_brief.py"
GRADE_MODULE_REL_STR = "so/runner/grade.py"
# THE APPROVAL RECORD AND LIMITS
APPROVALS_FILE_STR = "APPROVALS.csv"
APPROVALS_HEADER_LIST = ["approved_utc", "plan", "file", "sha256", "planner_sha256", "edited", "workspace_commit"]
MAX_PLAN_BYTES_INT = 100000
FILE_MODE_INT = 0o640
STAGE_MODE_INT = 0o700
# HEADER FIELDS AND PATTERNS
PLAN_NAME_PATTERN = re.compile(r"^(P-\d{8}-\d{2})_([A-Z]\d+)\.md\Z")
REQUIRED_HEADER_LIST = ["Plan", "Date", "Idea", "Family", "Purpose", "Derived from", "Designed by", "Coder model"]
OPTIONAL_HEADER_SET = {"Edited by Nicolas"}
ALLOWED_HEADER_SET = set(REQUIRED_HEADER_LIST) | OPTIONAL_HEADER_SET
HEADER_KV_PATTERN = re.compile(r"^([A-Za-z][A-Za-z0-9 ]*):(.*)$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
IDEA_FIELD_PATTERN = re.compile(r"^([A-Z]\d+)\s+\(key\s+`?([A-Z]):([A-Za-z0-9_-]+)`?\)\Z")
FAMILY_FIELD_PATTERN = re.compile(r"^([A-Z]),\s+idea\s+([A-Z]\d+),\s+variant\s+(\d+)\s+of\s+5\Z")
PURPOSE_SET = {"research", "pipeline learning"}
CODER_MODEL_SET = {"sonnet", "opus (shared module)"}
DERIVED_FROM_PATTERN = re.compile(r"^exp\d{2}_[A-Za-z0-9_]+(?:\s+[^;]+)?(?:;\s*chosen after its results were seen)?\Z")
DESIGNED_BY_ENTRY_PATTERN = re.compile(r"^(planner|chat)\s+([a-z0-9][a-z0-9.-]*)\s+\(trained to (\d{4}-\d{2})\)\Z")
SECTION_HEADING_PATTERN = re.compile(r"^## (\d+)\. \S")
BRIEF_PATH_PATTERN = re.compile(r"docs/research_briefs/[A-Za-z0-9_.-]+\.md")
IDEA_ENTRY_HEADING_PATTERN = re.compile(r"^### ([A-Z]\d+)\. .+? · key `([^`]+)` · Promise:")
IDEA_STATUS_PATTERN = re.compile(r"^- Status(?:\s*\([^)]*\))?:\s*(.+)$")
TABLE_SEP_PATTERN = re.compile(r"^\|\s*[-:]+(?:\s*\|\s*[-:]+)*\s*\|?\s*$")
LIST_ITEM_PATTERN = re.compile(r"^(?:[-*+]|\d+[.)])\s+\S")
# BLINDING PATTERNS ON THE APPROVED TEXT (SECTION 1 REMOVED)
BLINDING_WORD_PATTERN = re.compile(
    r"\bgrade[sd]?\b|passed all checks|failed:|not better than buy-and-hold|"
    r"gain disappears|inconsistent over time|could be luck|technical problem",
    re.IGNORECASE,
)
RUN_ID_PATTERN = re.compile(r"exp\d{2}_\w+_\d{20}")
# GRADES IN FREE WORDING (2026-12-12): AN OUTCOME WORD IN THE SAME SENTENCE AS A WORD THAT POINTS AT EARLIER WORK, E.G.
# "a similar bet already failed under several keys" (P-20261210-03, removed by hand). Present-tense predictions ("fails
# even with zero slippage") and stop rules ("stop if the look-ahead test failed") have no such word and stay clean.
OUTCOME_WORD_PATTERN = re.compile(
    r"\b(?:failed|passed|succeeded|worked|lost|underperformed|outperformed|failures?|successes|successful|unsuccessful|"
    r"no better than|did not (?:work|pass|beat|survive|hold up)|didn't (?:work|pass|beat|survive|hold up))\b",
    re.IGNORECASE,
)
EARLIER_WORK_PATTERN = re.compile(
    r"\bexp\d{2}\b|\b[A-Z]\d{1,2}\b|\b(?:earlier|previous|previously|prior|already|so far|last time|again|similar|"
    r"experiments?|ideas?|keys?|family|families|cycles?|history|historically|tried)\b",
    re.IGNORECASE,
)
SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?;])\s+")


# CLASS: A STOP WITH ITS MESSAGE
class PlanStop(Exception):
    """A check failed; the message says what to do."""


# FUNCTION: LOAD A REPOSITORY PYTHON FILE BY ITS PATH
def load_module(module_name_str_in, path_in):
    """
    Args:
        module_name_str_in (str): Module name for importlib
        path_in (str | Path): Absolute path to the .py file

    Returns:
        module: Loaded Python module
    """
    # LOAD DIRECTLY BY PATH SO NO PACKAGE IMPORT IS NEEDED
    spec = importlib.util.spec_from_file_location(module_name_str_in, str(path_in))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# FUNCTION: REPLACE NON-PRINTABLE CHARACTERS BEFORE PRINTING TEXT FROM A PLAN
def get_safe_print_str(text_str_in):
    """
    Args:
        text_str_in (str): Text that may come from an untrusted file

    Returns:
        str: Text with non-printable characters replaced by '?'
    """
    # KEEP PRINTABLE CHARACTERS ONLY SO TERMINAL ESCAPES CANNOT BE PRINTED
    return "".join(char_str if char_str.isprintable() else "?" for char_str in str(text_str_in))


# FUNCTION: READ A PLAN FILE SAFELY (NO SYMLINK, REGULAR FILE ONLY, SIZE LIMIT)
def read_plan_bytes(path_in):
    """
    Args:
        path_in (str | Path): Plan file path

    Returns:
        bytes: Raw bytes of the file (raises PlanStop on symlink, non-regular file, or size over MAX_PLAN_BYTES_INT)
    """
    # OPEN WITHOUT FOLLOWING SYMLINKS OR BLOCKING ON A FIFO; CHECK fstat BEFORE READING
    path_str = str(path_in)
    if os.path.islink(path_str):
        raise PlanStop(f"refusing symlink: {get_safe_print_str(path_str)}")
    flag_int = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd_int = os.open(path_str, flag_int)
    except OSError as exc:
        raise PlanStop(f"cannot open plan file {get_safe_print_str(path_str)}: {exc}") from exc
    try:
        stat_obj = os.fstat(fd_int)
        if not stat.S_ISREG(stat_obj.st_mode):
            raise PlanStop(f"plan path is not a regular file: {get_safe_print_str(path_str)}")
        if stat_obj.st_size > MAX_PLAN_BYTES_INT:
            raise PlanStop(f"plan file exceeds {MAX_PLAN_BYTES_INT} bytes: {get_safe_print_str(path_str)}")
        chunk_list = []
        total_int = 0
        while True:
            chunk_bytes = os.read(fd_int, 16384)
            if not chunk_bytes:
                break
            total_int += len(chunk_bytes)
            if total_int > MAX_PLAN_BYTES_INT:
                raise PlanStop(f"plan file exceeds {MAX_PLAN_BYTES_INT} bytes: {get_safe_print_str(path_str)}")
            chunk_list.append(chunk_bytes)
        return b"".join(chunk_list)
    finally:
        os.close(fd_int)


# FUNCTION: DECODE PLAN BYTES TO STRICT UTF-8 TEXT WITHOUT CONTROL CHARACTERS
def decode_plan_text_str(raw_bytes_in, label_str_in):
    """
    Args:
        raw_bytes_in (bytes): Raw bytes from read_plan_bytes
        label_str_in (str): Label for error messages

    Returns:
        str: Normalized text (CRLF -> LF, ending with exactly one newline)
    """
    # STRICT UTF-8, CRLF -> LF, NO NUL OR CONTROL CHARACTERS EXCEPT NEWLINE AND TAB
    try:
        text_str = raw_bytes_in.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PlanStop(f"{get_safe_print_str(label_str_in)}: invalid UTF-8 ({exc})") from exc
    text_str = text_str.replace("\r\n", "\n")
    for char_str in text_str:
        if unicodedata.category(char_str) == "Cc" and char_str not in ("\n", "\t"):
            raise PlanStop(f"{get_safe_print_str(label_str_in)}: contains disallowed control character U+{ord(char_str):04X}")
    return text_str.rstrip("\n") + "\n"


# FUNCTION: DROP SECTION 1 FROM A PLAN AND COMPUTE THE APPROVED HASH
def get_approved_text_dict(text_str_in):
    """
    Args:
        text_str_in (str): Normalized plan text

    Returns:
        dict: text_str (without section 1), hash_str (sha256 hex), problem_list
    """
    # FIND HEADINGS "## 1. ..." AND "## 2. ..."; EACH MUST APPEAR EXACTLY ONCE, IN ORDER
    line_list = text_str_in.splitlines()
    idx1_list = [idx_int for idx_int, line_str in enumerate(line_list) if re.match(r"^## 1\. \S", line_str)]
    idx2_list = [idx_int for idx_int, line_str in enumerate(line_list) if re.match(r"^## 2\. \S", line_str)]
    problem_list = []
    if len(idx1_list) == 0:
        problem_list.append("missing '## 1. ...' heading")
    elif len(idx1_list) > 1:
        problem_list.append("repeated '## 1. ...' heading")
    if len(idx2_list) == 0:
        problem_list.append("missing '## 2. ...' heading")
    elif len(idx2_list) > 1:
        problem_list.append("repeated '## 2. ...' heading")
    if not problem_list and idx2_list[0] <= idx1_list[0]:
        problem_list.append("'## 2. ...' appears before '## 1. ...'")
    if problem_list:
        return {"text_str": "", "hash_str": "", "problem_list": problem_list}
    kept_list = line_list[:idx1_list[0]] + line_list[idx2_list[0]:]
    approved_text_str = "\n".join(kept_list).rstrip("\n") + "\n"
    hash_str = hashlib.sha256(approved_text_str.encode("utf-8")).hexdigest()
    return {"text_str": approved_text_str, "hash_str": hash_str, "problem_list": []}


# FUNCTION: SCAN ONE LINE OR JOINED PARAGRAPH FOR BLINDING VIOLATIONS (REASONS ONLY)
def get_blinding_reason_list(text_str_in, grade_phrase_list_in, reason_phrase_list_in, brief_module_in):
    """
    Args:
        text_str_in (str): One line or one space-joined paragraph
        grade_phrase_list_in (list[str]): Lowercased, space-collapsed grade labels
        reason_phrase_list_in (list[str]): Lowercased, space-collapsed reason sentences
        brief_module_in (module): vm/so_brief.py

    Returns:
        list[str]: Distinct reason strings (never contains any text from the input)
    """
    # CHECK RESULT-LIKE TEXT, GRADE LABELS, REASON SENTENCES, GRADE WORDS AND RUN IDS
    reason_list = []
    if brief_module_in.get_result_problem_list(text_str_in, "plan"):
        reason_list.append("text that looks like a result of our runs")
    norm_str = " ".join(text_str_in.lower().split())
    if any(phrase_str in norm_str for phrase_str in grade_phrase_list_in):
        reason_list.append("a grade label")
    if any(phrase_str in norm_str for phrase_str in reason_phrase_list_in):
        reason_list.append("a grade reason sentence")
    if BLINDING_WORD_PATTERN.search(text_str_in):
        reason_list.append("grade vocabulary")
    if RUN_ID_PATTERN.search(text_str_in):
        reason_list.append("a run id")
    if any(OUTCOME_WORD_PATTERN.search(sentence_str) and EARLIER_WORK_PATTERN.search(sentence_str)
           for sentence_str in SENTENCE_SPLIT_PATTERN.split(text_str_in)):
        reason_list.append("an outcome word next to earlier work (a grade in free wording)")
    return reason_list


# FUNCTION: BLINDING SCAN ON THE APPROVED TEXT (PER LINE AND PER JOINED PARAGRAPH; NO TABLE JOINING)
def get_blinding_problem_list(approved_text_str_in, grade_module_in, brief_module_in):
    """
    Args:
        approved_text_str_in (str): Approved plan text (section 1 already removed)
        grade_module_in (module): so/runner/grade.py
        brief_module_in (module): vm/so_brief.py

    Returns:
        list[str]: Deduplicated problem lines (line number and reason only, never the text)
    """
    # NORMALIZE GRADE LABELS AND REASON SENTENCES ONCE
    grade_phrase_list = [" ".join(str(label_str).lower().split()) for label_str in grade_module_in.GRADE_LIST]
    reason_phrase_list = [" ".join(str(pair_tuple[1]).lower().split()) for pair_tuple in grade_module_in.REASON_DICT.values()]
    line_list = approved_text_str_in.splitlines()
    hit_list = []
    line_reason_dict = {}
    # 1. SCAN EACH LINE INDIVIDUALLY
    for line_int, line_str in enumerate(line_list, start=1):
        reason_list = get_blinding_reason_list(line_str, grade_phrase_list, reason_phrase_list, brief_module_in)
        if reason_list:
            line_reason_dict[line_int] = set(reason_list)
            for reason_str in reason_list:
                hit_list.append((line_int, reason_str))
    # 2. SCAN EACH MULTI-LINE PARAGRAPH JOINED WITH SPACES (NEVER JOIN TABLE LINES)
    para_start_int = 0
    para_line_list = []

    def flush_paragraph():
        if len(para_line_list) > 1:
            joined_str = " ".join(line_str.strip() for line_str in para_line_list)
            reason_list = get_blinding_reason_list(joined_str, grade_phrase_list, reason_phrase_list, brief_module_in)
            seen_in_para_set = set()
            for idx_int in range(para_start_int, para_start_int + len(para_line_list)):
                seen_in_para_set |= line_reason_dict.get(idx_int, set())
            for reason_str in reason_list:
                if reason_str not in seen_in_para_set:
                    hit_list.append((para_start_int, reason_str))

    for line_int, line_str in enumerate(line_list, start=1):
        if not line_str.strip() or line_str.lstrip().startswith("|"):
            flush_paragraph()
            para_start_int = 0
            para_line_list = []
            continue
        if not para_line_list:
            para_start_int = line_int
        para_line_list.append(line_str)
    flush_paragraph()
    # 3. DEDUPLICATE WHILE PRESERVING ORDER
    problem_list = []
    seen_set = set()
    for line_int, reason_str in hit_list:
        key_tuple = (line_int, reason_str)
        if key_tuple not in seen_set:
            seen_set.add(key_tuple)
            problem_list.append(f"approved text line {line_int}: {reason_str}")
    return problem_list


# FUNCTION: PARSE HEADER LINES BEFORE THE FIRST "## " HEADING
def get_header_dict(line_list_in):
    """
    Args:
        line_list_in (list[str]): Plan lines

    Returns:
        dict: first_line_str, field_dict, count_dict, problem_list
    """
    # COLLECT LINES BEFORE THE FIRST "## " HEADING
    first_section_int = next((idx_int for idx_int, line_str in enumerate(line_list_in) if line_str.startswith("## ")),
                             len(line_list_in))
    header_line_list = line_list_in[:first_section_int]
    first_line_str = header_line_list[0] if header_line_list else ""
    field_dict = {}
    count_dict = {}
    problem_list = []
    for offset_int, line_str in enumerate(header_line_list[1:], start=2):
        if not line_str.strip():
            continue
        kv_match = HEADER_KV_PATTERN.match(line_str)
        if not kv_match:
            problem_list.append(f"header line {offset_int} is not a 'Key: value' line")
            continue
        key_str = kv_match.group(1)
        value_str = kv_match.group(2).strip()
        if key_str not in ALLOWED_HEADER_SET:
            problem_list.append(f"unknown header field '{get_safe_print_str(key_str)}'")
            continue
        count_dict[key_str] = count_dict.get(key_str, 0) + 1
        field_dict[key_str] = value_str
        if not value_str:
            problem_list.append(f"header field '{key_str}' is empty")
    return {"first_line_str": first_line_str, "field_dict": field_dict, "count_dict": count_dict,
            "problem_list": problem_list}


# FUNCTION: COUNT CANDIDATE ROWS IN SECTION 4 (FOR A NOTE, NEVER A PROBLEM)
def get_section4_candidate_count_int(body_line_list_in):
    """
    Args:
        body_line_list_in (list[str]): Lines of section 4 (without the heading)

    Returns:
        int: Count of markdown table data rows (excluding header and separator), else top-level list items
    """
    # PREFER MARKDOWN TABLE ROWS IF PRESENT, OTHERWISE TOP-LEVEL LIST ITEMS
    table_line_list = [line_str.strip() for line_str in body_line_list_in if line_str.lstrip().startswith("|")]
    if table_line_list:
        sep_idx_int = next((idx_int for idx_int, line_str in enumerate(table_line_list)
                            if TABLE_SEP_PATTERN.match(line_str)), -1)
        if sep_idx_int >= 0:
            return sum(1 for line_str in table_line_list[sep_idx_int + 1:] if not TABLE_SEP_PATTERN.match(line_str))
        return max(0, len(table_line_list) - 1)
    return sum(1 for line_str in body_line_list_in if LIST_ITEM_PATTERN.match(line_str))


# FUNCTION: ALL PURE CHECKS ON A PLAN (NO FILE I/O, NO GIT)
def get_plan_problem_dict(plan_text_str_in, file_name_str_in, idea_list_text_str_in, ledger_text_str_in,
                          designing_models_text_str_in, grade_module_in, approve_bool_in, brief_module_in,
                          existing_brief_set_in=None, edited_bool_in=False, planner_text_str_in=None):
    """
    Args:
        plan_text_str_in (str): Plan text to check (planner's or edited copy)
        file_name_str_in (str): Bare plan file name (P-YYYYMMDD-NN_<idea>.md)
        idea_list_text_str_in (str): Contents of docs/IDEA_LIST.md
        ledger_text_str_in (str): Contents of records/family_ledger.csv
        designing_models_text_str_in (str): Contents of records/designing_models.csv
        grade_module_in (module): so/runner/grade.py
        approve_bool_in (bool): True in --approve mode, False in check mode
        brief_module_in (module): vm/so_brief.py
        existing_brief_set_in (set[str] | None): Existing docs/research_briefs/<name>.md paths in the clone
        edited_bool_in (bool): True when checking an --edited copy
        planner_text_str_in (str | None): Planner's plan text when edited_bool_in is True

    Returns:
        dict: problem_list, note_list, approved_text_str, hash_str, plan_id_str, idea_id_str, idea_state_str
    """
    # 1. FILE NAME
    problem_list = []
    note_list = []
    existing_brief_set = set(existing_brief_set_in or set())
    name_match = PLAN_NAME_PATTERN.match(file_name_str_in)
    if not name_match:
        return {"problem_list": [f"file name '{get_safe_print_str(file_name_str_in)}' does not match P-YYYYMMDD-NN_<idea>.md"],
                "note_list": [], "approved_text_str": "", "hash_str": "", "plan_id_str": "", "idea_id_str": "",
                "idea_state_str": ""}
    file_plan_id_str, file_idea_id_str = name_match.groups()
    line_list = plan_text_str_in.splitlines()
    # 2. HEADER
    header_info_dict = get_header_dict(line_list)
    problem_list += header_info_dict["problem_list"]
    field_dict = header_info_dict["field_dict"]
    count_dict = header_info_dict["count_dict"]
    first_line_str = header_info_dict["first_line_str"]
    expected_title_prefix_str = f"# Plan {file_plan_id_str}: "
    if not first_line_str.startswith(expected_title_prefix_str) or not first_line_str[len(expected_title_prefix_str):].strip():
        problem_list.append(f"first line must start with '{expected_title_prefix_str}' followed by a title")
    for key_str in REQUIRED_HEADER_LIST:
        key_count_int = count_dict.get(key_str, 0)
        if key_count_int == 0:
            problem_list.append(f"missing header field '{key_str}'")
        elif key_count_int > 1:
            problem_list.append(f"repeated header field '{key_str}'")
    if count_dict.get("Edited by Nicolas", 0) > 1:
        problem_list.append("repeated header field 'Edited by Nicolas'")
    # PLAN ID AND DATE
    if field_dict.get("Plan") and field_dict["Plan"] != file_plan_id_str:
        problem_list.append(f"header Plan '{get_safe_print_str(field_dict['Plan'])}' does not equal file plan id '{file_plan_id_str}'")
    date_str = field_dict.get("Date", "")
    if date_str:
        if not DATE_PATTERN.match(date_str):
            problem_list.append("header Date must be YYYY-MM-DD")
        else:
            try:
                datetime.date.fromisoformat(date_str)
            except ValueError:
                problem_list.append(f"header Date '{get_safe_print_str(date_str)}' is not a real calendar date")
            else:
                if date_str.replace("-", "") != file_plan_id_str[2:10]:
                    problem_list.append(f"header Date '{date_str}' does not match plan id date '{file_plan_id_str[2:10]}'")
    # IDEA AND FAMILY
    idea_family_str, idea_key_str = "", ""
    idea_val_str = field_dict.get("Idea", "")
    if idea_val_str:
        idea_match = IDEA_FIELD_PATTERN.match(idea_val_str)
        if not idea_match:
            problem_list.append("header Idea must be '<id> (key <letter>:<mechanism>)'")
        else:
            hdr_idea_id_str, idea_family_str, mech_str = idea_match.groups()
            idea_key_str = f"{idea_family_str}:{mech_str}"
            if hdr_idea_id_str != file_idea_id_str:
                problem_list.append(f"header Idea id '{hdr_idea_id_str}' does not equal file idea id '{file_idea_id_str}'")
    family_letter_str, variant_int = "", None
    family_val_str = field_dict.get("Family", "")
    if family_val_str:
        family_match = FAMILY_FIELD_PATTERN.match(family_val_str)
        if not family_match:
            problem_list.append("header Family must be '<letter>, idea <id>, variant <k> of 5'")
        else:
            family_letter_str, fam_idea_str, var_str = family_match.groups()
            variant_int = int(var_str)
            if not (1 <= variant_int <= 5):
                problem_list.append(f"header Family variant {variant_int} must be from 1 to 5")
                variant_int = None
            if idea_family_str and family_letter_str != idea_family_str:
                problem_list.append(f"header Family letter '{family_letter_str}' disagrees with Idea key family '{idea_family_str}'")
            if fam_idea_str != file_idea_id_str:
                problem_list.append(f"header Family idea '{fam_idea_str}' does not equal file idea id '{file_idea_id_str}'")
    # PURPOSE, CODER MODEL, DERIVED FROM
    if field_dict.get("Purpose") and field_dict["Purpose"] not in PURPOSE_SET:
        problem_list.append("header Purpose must be 'research' or 'pipeline learning'")
    if field_dict.get("Coder model") and field_dict["Coder model"] not in CODER_MODEL_SET:
        problem_list.append("header Coder model must be 'sonnet' or 'opus (shared module)'")
    derived_str = field_dict.get("Derived from", "")
    if derived_str:
        if derived_str == "none":
            if variant_int is not None and variant_int > 1:
                problem_list.append(f"variant {variant_int} may not have 'Derived from: none'")
        elif not DERIVED_FROM_PATTERN.match(derived_str):
            problem_list.append("header Derived from must be 'none' or '<expNN...>[ candidate][; chosen after its results were seen]'")
    # DESIGNED BY AGAINST records/designing_models.csv
    model_dict = {}
    for row_dict in csv.DictReader(io.StringIO(designing_models_text_str_in)):
        model_dict[str(row_dict["model_id"]).strip()] = str(row_dict["trained_to"]).strip()
    designed_by_str = field_dict.get("Designed by", "")
    if designed_by_str:
        planner_count_int = 0
        seen_designer_set = set()
        for part_str in [piece_str.strip() for piece_str in designed_by_str.split(",")]:
            if not part_str:
                problem_list.append("header Designed by has an empty entry")
                continue
            if part_str == "Nicolas":
                if ("person", "Nicolas") in seen_designer_set:
                    problem_list.append("header Designed by repeats 'Nicolas'")
                seen_designer_set.add(("person", "Nicolas"))
                continue
            entry_match = DESIGNED_BY_ENTRY_PATTERN.match(part_str)
            if not entry_match:
                problem_list.append(f"header Designed by entry '{get_safe_print_str(part_str)}' is not 'Nicolas' or "
                                    f"'<planner|chat> <model id> (trained to YYYY-MM)'")
                continue
            role_str, model_str, cutoff_str = entry_match.groups()
            if role_str == "planner":
                planner_count_int += 1
            if (role_str, model_str) in seen_designer_set:
                problem_list.append(f"header Designed by repeats '{role_str} {model_str}'")
            seen_designer_set.add((role_str, model_str))
            if model_str not in model_dict:
                problem_list.append(f"header Designed by model '{model_str}' is not in {DESIGNING_MODELS_REL_STR}")
            elif model_dict[model_str] != cutoff_str:
                problem_list.append(f"header Designed by model '{model_str}' has cutoff '{cutoff_str}', "
                                    f"expected '{model_dict[model_str]}'")
        if planner_count_int < 1:
            problem_list.append("header Designed by must include at least one planner entry")
    # 3. SECTIONS (1 TO 10 IN ORDER, ONCE EACH, NO OTHER "## ", NONE EMPTY)
    section_pos_list = []
    for idx_int, line_str in enumerate(line_list):
        if line_str.startswith("## "):
            sec_match = SECTION_HEADING_PATTERN.match(line_str)
            if not sec_match:
                problem_list.append(f"unexpected '## ' heading at line {idx_int + 1}")
                section_pos_list.append((None, idx_int))
            else:
                section_pos_list.append((int(sec_match.group(1)), idx_int))
    numbered_list = [num_int for num_int, _ in section_pos_list if num_int is not None]
    if numbered_list != list(range(1, 11)):
        problem_list.append(f"sections must be 1 to 10 in order, once each (found {numbered_list})")
    section_body_dict = {}
    for pos_int, (num_int, start_idx_int) in enumerate(section_pos_list):
        end_idx_int = section_pos_list[pos_int + 1][1] if pos_int + 1 < len(section_pos_list) else len(line_list)
        body_list = line_list[start_idx_int + 1:end_idx_int]
        if num_int is not None:
            if not any(body_line_str.strip() for body_line_str in body_list):
                problem_list.append(f"section {num_int} is empty")
            section_body_dict.setdefault(num_int, body_list)
    # SECTION 2 RESEARCH BRIEF PATH
    if 2 in section_body_dict:
        sec2_text_str = "\n".join(section_body_dict[2])
        brief_path_list = sorted(set(BRIEF_PATH_PATTERN.findall(sec2_text_str)))
        if not brief_path_list:
            problem_list.append("section 2 names no research brief path (docs/research_briefs/<name>.md)")
        else:
            for brief_path_str in brief_path_list:
                if brief_path_str not in existing_brief_set:
                    if approve_bool_in:
                        problem_list.append(f"section 2 research brief '{brief_path_str}' is not a file in the clone")
                    else:
                        note_list.append(f"section 2 research brief '{brief_path_str}' is not in the clone yet")
    # SECTION 4 CANDIDATE COUNT NOTE (NEVER A PROBLEM)
    if 4 in section_body_dict:
        cand_count_int = get_section4_candidate_count_int(section_body_dict[4])
        if cand_count_int == 0:
            note_list.append("section 4: 0 candidate rows found (count the candidates by hand)")
        elif not (3 <= cand_count_int <= 5):
            note_list.append(f"section 4: {cand_count_int} candidate rows found (expected 3 to 5; count the candidates by hand)")
    # 4. IDEA ENTRY AND FAMILY LEDGER
    ideas_dict = brief_module_in.get_ideas_dict(idea_list_text_str_in)
    idea_entry_dict = {}
    idea_lines_list = ideas_dict["text_str"].splitlines()
    idx_int = 0
    while idx_int < len(idea_lines_list):
        head_match = IDEA_ENTRY_HEADING_PATTERN.match(idea_lines_list[idx_int])
        if not head_match:
            idx_int += 1
            continue
        entry_id_str, entry_key_str = head_match.groups()
        status_str = ""
        idx_int += 1
        while idx_int < len(idea_lines_list) and idea_lines_list[idx_int].strip() and not idea_lines_list[idx_int].startswith("#"):
            status_match = IDEA_STATUS_PATTERN.match(idea_lines_list[idx_int])
            if status_match and not status_str:
                status_str = status_match.group(1).replace("**", "").strip()
            idx_int += 1
        idea_entry_dict[entry_id_str] = {"key_str": entry_key_str, "status_str": status_str}
    ledger_row_list = list(csv.DictReader(io.StringIO(ledger_text_str_in)))
    idea_state_str = ""
    if file_idea_id_str not in idea_entry_dict:
        problem_list.append(f"idea '{file_idea_id_str}' does not exist in {IDEA_LIST_REL_STR}")
    else:
        entry_dict = idea_entry_dict[file_idea_id_str]
        if idea_key_str and entry_dict["key_str"] != idea_key_str:
            problem_list.append(f"idea '{file_idea_id_str}' has key '{entry_dict['key_str']}' in {IDEA_LIST_REL_STR}, "
                                f"not '{idea_key_str}'")
        status_clean_str = entry_dict["status_str"]
        status_low_str = status_clean_str.lower()
        check_family_str = family_letter_str or idea_family_str
        idea_rows_list = [row for row in ledger_row_list if row["family"] == check_family_str and row["idea"] == file_idea_id_str]
        exact_rows_list = [row for row in idea_rows_list if variant_int is not None and row["variant"] == str(variant_int)]
        family_idea_set = {row["idea"] for row in ledger_row_list if row["family"] == check_family_str}
        if status_low_str.startswith("selected") and re.search(
            rf"(?<![A-Za-z0-9-]){re.escape(file_plan_id_str)}(?![A-Za-z0-9-])", status_clean_str
        ):
            idea_state_str = "selected"
            if variant_int is not None and len(exact_rows_list) != 1:
                problem_list.append(f"ledger must hold exactly one row for family {check_family_str}, idea {file_idea_id_str}, "
                                    f"variant {variant_int} (found {len(exact_rows_list)})")
        elif approve_bool_in:
            problem_list.append(f"idea '{file_idea_id_str}' status is '{get_safe_print_str(status_clean_str[:80])}': "
                                f"merge the selection pull request first")
        elif status_low_str.startswith("eligible") or status_low_str.startswith("used"):
            idea_state_str = "pre_selection"
            if variant_int is not None:
                if exact_rows_list:
                    problem_list.append(f"ledger already holds a row for family {check_family_str}, idea {file_idea_id_str}, "
                                        f"variant {variant_int}")
                if variant_int != len(idea_rows_list) + 1:
                    problem_list.append(f"variant {variant_int} does not equal existing rows + 1 ({len(idea_rows_list) + 1}) "
                                        f"for idea {file_idea_id_str}")
            if len(family_idea_set | {file_idea_id_str}) > 3:
                problem_list.append(f"family {check_family_str} already has {len(family_idea_set)} ideas (limit 3)")
            if status_low_str.startswith("eligible") and "needs data" in status_low_str:
                note_list.append(f"idea '{file_idea_id_str}' status says 'needs data': Nicolas must supply and register it first")
        else:
            problem_list.append(f"idea '{file_idea_id_str}' status '{get_safe_print_str(status_clean_str[:80])}' "
                                f"is not eligible for this plan")
    # 5. APPROVED TEXT (SECTION 1 DROPPED) AND BLINDING SCAN
    approved_dict = get_approved_text_dict(plan_text_str_in)
    if approved_dict["problem_list"]:
        problem_list += approved_dict["problem_list"]
    else:
        problem_list += get_blinding_problem_list(approved_dict["text_str"], grade_module_in, brief_module_in)
    # 6. EDITED COPY CHECK
    if not edited_bool_in:
        if count_dict.get("Edited by Nicolas", 0) > 0:
            problem_list.append("planner file must not hold 'Edited by Nicolas:' (only Nicolas writes it, through --edited)")
    elif planner_text_str_in is not None:
        planner_header_dict = get_header_dict(planner_text_str_in.splitlines())
        if planner_header_dict["count_dict"].get("Edited by Nicolas", 0) > 0:
            problem_list.append("planner file must not hold 'Edited by Nicolas:' (only Nicolas writes it, through --edited)")
        planner_approved_dict = get_approved_text_dict(planner_text_str_in)
        if not approved_dict["problem_list"] and not planner_approved_dict["problem_list"]:
            if approved_dict["text_str"] != planner_approved_dict["text_str"] and count_dict.get("Edited by Nicolas", 0) == 0:
                problem_list.append("edited copy differs from the planner's approved text and must include 'Edited by Nicolas:'")
    return {"problem_list": problem_list, "note_list": note_list, "approved_text_str": approved_dict["text_str"],
            "hash_str": approved_dict["hash_str"], "plan_id_str": file_plan_id_str, "idea_id_str": file_idea_id_str,
            "idea_state_str": idea_state_str}


# FUNCTION: INSTALL THE APPROVED TEXT INTO approved/ AND APPEND ONE ROW TO APPROVALS.csv
def install_approved_plan_dict(name_str_in, plan_id_str_in, approved_text_str_in, hash_str_in, planner_sha256_str_in,
                               edited_bool_in, head_str_in, approved_str_in, expected_owner_str_in=None):
    """
    Args:
        name_str_in (str): Bare plan file name
        plan_id_str_in (str): Plan id (P-YYYYMMDD-NN)
        approved_text_str_in (str): Approved plan text (section 1 already dropped)
        hash_str_in (str): SHA-256 hex of approved_text_str_in UTF-8 bytes
        planner_sha256_str_in (str): SHA-256 hex of the planner's raw bytes
        edited_bool_in (bool): True when --edited was used
        head_str_in (str): Workspace HEAD commit SHA
        approved_str_in (str): Destination folder (/srv/so/plans/approved)
        expected_owner_str_in (str | None): Required owner account on POSIX (None skips owner name check)

    Returns:
        dict: installed_path_str, sha256_str, already_installed_bool, row_added_bool, row_dict
    """
    # 1. DESTINATION FOLDER CHECKS (REAL FOLDER, OWNER, REFERENCE GROUP)
    approved_path = Path(approved_str_in)
    if approved_path.is_symlink() or not approved_path.is_dir():
        raise PlanStop(f"{approved_str_in} is not a real folder")
    ref_gid_int = None
    if os.name == "posix":
        folder_stat = approved_path.stat()
        ref_gid_int = folder_stat.st_gid
        if expected_owner_str_in is not None:
            import pwd
            owner_str = pwd.getpwuid(folder_stat.st_uid).pw_name
            if owner_str != expected_owner_str_in:
                raise PlanStop(f"{approved_str_in} is owned by {owner_str}, expected {expected_owner_str_in}")
    # CHECK EXISTING APPROVALS.csv HEADER BEFORE WRITING ANY FILE (STEP 4 REQUIREMENT)
    approvals_path = approved_path / APPROVALS_FILE_STR
    existing_row_list = []
    if approvals_path.exists() or approvals_path.is_symlink():
        if approvals_path.is_symlink() or not approvals_path.is_file():
            raise PlanStop(f"{approvals_path} is not a regular file")
        with open(approvals_path, "r", encoding="utf-8", newline="") as csv_file:
            reader = csv.reader(csv_file)
            header_list = next(reader, None)
            if header_list != APPROVALS_HEADER_LIST:
                raise PlanStop(f"{approvals_path} has unexpected header {header_list}")
            for raw_row_list in reader:
                if len(raw_row_list) == len(APPROVALS_HEADER_LIST):
                    existing_row_list.append(dict(zip(APPROVALS_HEADER_LIST, raw_row_list)))
    # 2. CHECK EXISTING FILES IN approved/: LEFTOVER .new, SAME PLAN ID UNDER ANOTHER NAME, OR EXISTING TARGET
    temp_name_str = f".{name_str_in}.new"
    for entry_path in sorted(approved_path.iterdir()):
        if entry_path.name == temp_name_str:
            raise PlanStop(f"leftover temporary file exists: {entry_path}")
        if entry_path.name == name_str_in:
            continue
        other_match = PLAN_NAME_PATTERN.match(entry_path.name)
        if other_match and other_match.group(1) == plan_id_str_in:
            raise PlanStop(f"another file in {approved_str_in} already has plan id {plan_id_str_in}: {entry_path.name}")
    approved_bytes = approved_text_str_in.encode("utf-8")
    target_path = approved_path / name_str_in
    already_installed_bool = False
    if target_path.exists() or target_path.is_symlink():
        if target_path.is_symlink() or not target_path.is_file():
            raise PlanStop(f"{target_path} is not a regular file")
        if target_path.read_bytes() == approved_bytes:
            already_installed_bool = True
        else:
            raise PlanStop(f"{target_path} already exists with different bytes: a changed plan needs a new plan number")
    # 3. WRITE VIA O_CREAT | O_EXCL TEMP FILE, FSYNC, CHMOD 0640, GROUP CHECK, LINK (NO OVERWRITE), UNLINK TEMP
    if not already_installed_bool:
        temp_path = approved_path / temp_name_str
        open_flags_int = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        try:
            fd_int = os.open(str(temp_path), open_flags_int, FILE_MODE_INT)
        except FileExistsError as exc:
            raise PlanStop(f"leftover temporary file exists: {temp_path}") from exc
        try:
            view = memoryview(approved_bytes)
            written_int = 0
            while written_int < len(view):
                written_int += os.write(fd_int, view[written_int:])
            os.fsync(fd_int)
        finally:
            os.close(fd_int)
        try:
            os.chmod(temp_path, FILE_MODE_INT)
            if os.name == "posix":
                got_gid_int = temp_path.lstat().st_gid
                if got_gid_int != ref_gid_int:
                    temp_path.unlink()
                    raise PlanStop(f"{temp_path} got group id {got_gid_int}, expected {ref_gid_int} "
                                   f"(check setgid on {approved_str_in})")
            os.link(temp_path, target_path)
            temp_path.unlink()
        except PlanStop:
            raise
        except OSError as exc:
            if temp_path.exists():
                temp_path.unlink()
            raise PlanStop(f"could not install {target_path}: {exc}") from exc
    # 4. RECORD IN APPROVALS.csv UNLESS A ROW WITH THE SAME PLAN AND SHA256 ALREADY EXISTS
    matching_row = next((row for row in existing_row_list
                         if row["plan"] == plan_id_str_in and row["sha256"] == hash_str_in), None)
    row_added_bool = False
    if matching_row is not None:
        row_dict = matching_row
    else:
        row_dict = {
            "approved_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "plan": plan_id_str_in,
            "file": name_str_in,
            "sha256": hash_str_in,
            "planner_sha256": planner_sha256_str_in,
            "edited": "yes" if edited_bool_in else "no",
            "workspace_commit": head_str_in,
        }
        if not approvals_path.exists():
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=APPROVALS_HEADER_LIST, lineterminator="\n")
            writer.writeheader()
            writer.writerow(row_dict)
            open_flags_int = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            fd_int = os.open(str(approvals_path), open_flags_int, FILE_MODE_INT)
            try:
                os.write(fd_int, buf.getvalue().encode("utf-8"))
                os.fsync(fd_int)
            finally:
                os.close(fd_int)
            os.chmod(approvals_path, FILE_MODE_INT)
            if os.name == "posix":
                got_gid_int = approvals_path.lstat().st_gid
                if got_gid_int != ref_gid_int:
                    approvals_path.unlink()
                    raise PlanStop(f"{approvals_path} got group id {got_gid_int}, expected {ref_gid_int}")
        else:
            if os.name == "posix" and approvals_path.lstat().st_gid != ref_gid_int:
                raise PlanStop(f"{approvals_path} has group id {approvals_path.lstat().st_gid}, expected {ref_gid_int}")
            with open(approvals_path, "a", encoding="utf-8", newline="") as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=APPROVALS_HEADER_LIST, lineterminator="\n")
                writer.writerow(row_dict)
                csv_file.flush()
                os.fsync(csv_file.fileno())
        row_added_bool = True
    # 5. READ BACK AND VERIFY SHA-256
    readback_sha256_str = hashlib.sha256(target_path.read_bytes()).hexdigest()
    if readback_sha256_str != hash_str_in:
        raise PlanStop(f"read-back sha256 mismatch on {target_path}: {readback_sha256_str[:12]} != {hash_str_in[:12]}")
    return {"installed_path_str": str(target_path), "sha256_str": readback_sha256_str,
            "already_installed_bool": already_installed_bool, "row_added_bool": row_added_bool, "row_dict": row_dict}


# FUNCTION: CHECK ACCOUNT AND CLEAN CLONE AT origin/main (AS IN so_brief.run_brief)
def check_preconditions_str(workspace_path_in, brief_module_in):
    """
    Args:
        workspace_path_in (Path): nico's clone
        brief_module_in (module): vm/so_brief.py

    Returns:
        str: HEAD commit SHA (raises PlanStop on any precondition failure)
    """
    # ACCOUNT IS nico, CLEAN TRACKED FILES, HEAD = origin/main AFTER FETCH
    import pwd
    user_str = pwd.getpwuid(os.geteuid()).pw_name
    if user_str != NICO_ACCOUNT_STR:
        raise PlanStop(f"run as {NICO_ACCOUNT_STR} (this is {user_str})")
    if subprocess.run(["git", "fetch", "--quiet", "origin"], cwd=str(workspace_path_in)).returncode != 0:
        raise PlanStop("git fetch origin failed")
    status_str = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=str(workspace_path_in),
                                stdout=subprocess.PIPE, text=True).stdout.strip()
    if status_str:
        raise PlanStop(f"uncommitted changes in {workspace_path_in}:\n{status_str}")
    head_str = brief_module_in.get_git_line_str(["rev-parse", "HEAD"], workspace_path_in)
    origin_main_str = brief_module_in.get_git_line_str(["rev-parse", "--verify", "origin/main^{commit}"], workspace_path_in)
    if not head_str or head_str != origin_main_str:
        raise PlanStop("HEAD is not origin/main. Run: git checkout main && git pull --ff-only")
    return head_str


# FUNCTION: EXECUTE CHECK OR APPROVE AFTER ACCOUNT AND GIT PRECONDITIONS (TESTABLE WITH TEMP FOLDERS)
def run_plan_action(name_str_in, approve_bool_in, expect_hash_str_in, edited_str_in, head_str_in, workspace_path_in,
                    plans_str_in, approved_str_in, stage_str_in, expected_owner_str_in=None,
                    brief_module_in=None, grade_module_in=None):
    """
    Args:
        name_str_in (str): Bare plan file name (P-YYYYMMDD-NN_<idea>.md)
        approve_bool_in (bool): Approve and install into approved_str_in
        expect_hash_str_in (str): First 12+ chars of PLAN_HASH (required with approve_bool_in)
        edited_str_in (str): Path to Nicolas's edited copy ("" when unused)
        head_str_in (str): Workspace HEAD commit SHA
        workspace_path_in (Path): Workspace clone containing docs/ and records/
        plans_str_in (str): Planner's plans folder
        approved_str_in (str): Approved plans destination folder
        stage_str_in (str): Staging folder for check mode
        expected_owner_str_in (str | None): Expected POSIX owner of approved_str_in (None skips check)
        brief_module_in (module | None): Loaded vm/so_brief.py (None loads from WORKSPACE_PATH)
        grade_module_in (module | None): Loaded so/runner/grade.py (None loads from WORKSPACE_PATH)

    Returns:
        int: 0 (raises PlanStop on any problem)
    """
    # 1. VALIDATE BARE FILE NAME AND --expect-hash LENGTH
    if not PLAN_NAME_PATTERN.match(name_str_in or ""):
        raise PlanStop(f"plan name '{get_safe_print_str(name_str_in)}' must be a bare file name matching P-YYYYMMDD-NN_<idea>.md")
    if approve_bool_in and len((expect_hash_str_in or "").strip()) < 12:
        raise PlanStop("--approve needs --expect-hash with at least the first 12 characters of PLAN_HASH from a check run")
    # 2. READ PLANNER'S FILE (AND EDITED COPY WHEN GIVEN) SAFELY
    planner_path = Path(plans_str_in, name_str_in)
    planner_raw_bytes = read_plan_bytes(planner_path)
    planner_sha256_str = hashlib.sha256(planner_raw_bytes).hexdigest()
    planner_text_str = decode_plan_text_str(planner_raw_bytes, str(planner_path))
    edited_bool = bool(edited_str_in)
    if edited_bool:
        edited_path = Path(edited_str_in).expanduser()
        if edited_path.name != name_str_in:
            raise PlanStop(f"--edited file base name '{get_safe_print_str(edited_path.name)}' must equal '{name_str_in}'")
        active_raw_bytes = read_plan_bytes(edited_path)
        active_text_str = decode_plan_text_str(active_raw_bytes, str(edited_path))
        source_label_str = str(edited_path)
    else:
        active_text_str = planner_text_str
        source_label_str = str(planner_path)
    # 3. LOAD WORKSPACE INPUTS AND MODULES
    brief_module = brief_module_in or load_module("so_plan_brief", Path(WORKSPACE_PATH, BRIEF_MODULE_REL_STR))
    grade_module = grade_module_in or load_module("so_plan_grade", Path(WORKSPACE_PATH, GRADE_MODULE_REL_STR))
    idea_list_text_str = Path(workspace_path_in, IDEA_LIST_REL_STR).read_text(encoding="utf-8")
    ledger_text_str = Path(workspace_path_in, LEDGER_REL_STR).read_text(encoding="utf-8")
    designing_models_text_str = Path(workspace_path_in, DESIGNING_MODELS_REL_STR).read_text(encoding="utf-8")
    brief_dir_path = Path(workspace_path_in, "docs", "research_briefs")
    existing_brief_set = set()
    if brief_dir_path.is_dir():
        for path in brief_dir_path.iterdir():
            if path.is_file():
                existing_brief_set.add(f"docs/research_briefs/{path.name}")
    # 4. RUN ALL CHECKS
    result_dict = get_plan_problem_dict(
        active_text_str, name_str_in, idea_list_text_str, ledger_text_str, designing_models_text_str,
        grade_module, approve_bool_in, brief_module, existing_brief_set_in=existing_brief_set,
        edited_bool_in=edited_bool, planner_text_str_in=planner_text_str if edited_bool else None,
    )
    print(f"file: {get_safe_print_str(source_label_str)}")
    print(f"plan: {result_dict['plan_id_str']}")
    if result_dict["hash_str"]:
        print(f"PLAN_HASH={result_dict['hash_str']}")
    for note_str in result_dict["note_list"]:
        print(f"NOTE  {get_safe_print_str(note_str)}")
    if result_dict["problem_list"]:
        print("\nPROBLEMS:")
        for problem_str in result_dict["problem_list"]:
            print(f"  {get_safe_print_str(problem_str)}")
        raise PlanStop(f"{len(result_dict['problem_list'])} problem(s)")
    # 5. CHECK MODE: STAGE APPROVED TEXT FOR READING
    if not approve_bool_in:
        stage_path = Path(stage_str_in)
        stage_path.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(stage_path, STAGE_MODE_INT)
        staged_file_path = stage_path / name_str_in
        staged_file_path.write_text(result_dict["approved_text_str"], encoding="utf-8", newline="\n")
        print(f"\nread the approved text (section 1 removed) in: {staged_file_path}")
        if result_dict["idea_state_str"] == "selected":
            edited_arg_str = f" --edited {edited_str_in}" if edited_bool else ""
            print(f"next: python3 -I vm/so_plan.py {name_str_in}{edited_arg_str} --approve "
                  f"--expect-hash {result_dict['hash_str'][:12]}")
        else:
            print("next: the selection pull request, then check again")
        return 0
    # 6. APPROVE MODE: VERIFY HASH, INSTALL, RECORD
    if not result_dict["hash_str"].startswith(expect_hash_str_in.strip().lower()):
        raise PlanStop("the plan changed since you read it; check it again")
    install_dict = install_approved_plan_dict(
        name_str_in, result_dict["plan_id_str"], result_dict["approved_text_str"], result_dict["hash_str"],
        planner_sha256_str, edited_bool, head_str_in, approved_str_in, expected_owner_str_in=expected_owner_str_in,
    )
    if install_dict["already_installed_bool"]:
        print(f"already installed with identical bytes: {install_dict['installed_path_str']}")
    else:
        print(f"installed: {install_dict['installed_path_str']}")
    print(f"sha256: {install_dict['sha256_str']}")
    row_dict = install_dict["row_dict"]
    row_line_str = ",".join(row_dict[col_str] for col_str in APPROVALS_HEADER_LIST)
    row_state_str = "appended" if install_dict["row_added_bool"] else "already recorded"
    print(f"APPROVALS.csv ({row_state_str}): {row_line_str}")
    print(f"Plan: {name_str_in} sha256 {install_dict['sha256_str']}")
    return 0


# FUNCTION: TOP-LEVEL ENTRY POINT WITH ACCOUNT AND GIT PRECONDITIONS
def run_plan(name_str_in, approve_bool_in, expect_hash_str_in, edited_str_in, workspace_path_in=WORKSPACE_PATH,
             plans_str_in=PLANS_STR, approved_str_in=APPROVED_STR, stage_str_in=STAGE_STR):
    """
    Args:
        name_str_in (str): Bare plan file name (P-YYYYMMDD-NN_<idea>.md)
        approve_bool_in (bool): Approve and install
        expect_hash_str_in (str): First 12+ chars of PLAN_HASH (required with --approve)
        edited_str_in (str): Path to Nicolas's edited copy ("" when unused)
        workspace_path_in (Path): nico's clone
        plans_str_in (str): Planner's plans folder
        approved_str_in (str): Approved plans folder
        stage_str_in (str): Staging folder for check mode

    Returns:
        int: 0 (raises PlanStop on any problem)
    """
    # CHECK ACCOUNT AND CLONE STATE, THEN RUN CHECK OR APPROVE
    brief_module = load_module("so_plan_brief", Path(workspace_path_in, BRIEF_MODULE_REL_STR))
    head_str = check_preconditions_str(workspace_path_in, brief_module)
    return run_plan_action(name_str_in, approve_bool_in, expect_hash_str_in, edited_str_in, head_str,
                           workspace_path_in, plans_str_in, approved_str_in, stage_str_in,
                           expected_owner_str_in=NICO_ACCOUNT_STR)


# RUN FROM THE COMMAND LINE
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check or approve a planner plan for the coder.")
    parser.add_argument("name", help="bare plan file name (P-YYYYMMDD-NN_<idea>.md)")
    parser.add_argument("--approve", action="store_true", help="install into /srv/so/plans/approved/")
    parser.add_argument("--expect-hash", default="", help="the first 12+ characters of PLAN_HASH from check mode")
    parser.add_argument("--edited", default="", help="path to Nicolas's edited copy of the plan")
    argument_namespace = parser.parse_args()
    try:
        sys.exit(run_plan(argument_namespace.name, argument_namespace.approve, argument_namespace.expect_hash,
                          argument_namespace.edited))
    except PlanStop as stop:
        print(f"\nSTOP: {stop}", file=sys.stderr)
        sys.exit(1)
