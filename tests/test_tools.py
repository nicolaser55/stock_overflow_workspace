"""
Workspace Tests: operation tools (run queue, state, email, protected paths, package lock, ledger location)

Run from the workspace root:   python tests/test_tools.py   (or python tests/run_all_tests.py)
(Plain asserts, no test framework required.)

The queue lives under a temporary data root. Development runs are replaced by a function that writes a manifest;
email goes to a fake SMTP class. Git is replaced by a function that returns fixed output.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

# NO REAL HOLDOUT SETTING REACHES THIS SUITE
for _name_str in ["SO_QUARANTINE_PATH", "SO_HOLDOUT_PATH", "SO_HOLDOUT_EVALUATION_TOKEN"]:
    os.environ.pop(_name_str, None)
# A TEMPORARY DATA ROOT WHEN THE CALLER DID NOT SET ONE
if not os.environ.get("SO_DATA_PATH", "").strip():
    os.environ["SO_DATA_PATH"] = tempfile.mkdtemp(prefix="so_tools_")
# ADD THE WORKSPACE ROOT AND THE TESTS FOLDER TO THE PATH
WORKSPACE_PATH_STR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_PATH_STR)
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "tests"))
# THE DATA ROOT MUST BE INSIDE A TEMPORARY FOLDER
from temporary_data_root import assert_temporary_data_root
assert_temporary_data_root()
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "scripts"))
import run_queue
# THE WINDOWS UPDATE GUARD READS THE MACHINE'S REGISTRY (2026-11-11); THESE TESTS REPLACE IT WITH A SAFE ONE, AND
# test_queue_windows_update_guard TESTS THE REAL GUARD WITH FAKE READERS
SAFE_UPDATE_GUARD_FUNC = lambda: {"safe_bool": True, "reason_str": "test", "pause_end_str": None, "days_left": None}
run_queue.UPDATE_GUARD_FUNC = SAFE_UPDATE_GUARD_FUNC
from check_protected_paths import (get_protected_bool, get_append_only_bool, get_violation_list,
                                           read_protected_dict)
from check_environment import check_environment_list

# FORCE UTF-8 SO THE PASS MARK PRINTS ON A WINDOWS CONSOLE
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
# AN EXPERIMENT FOLDER THAT EXISTS IN THE WORKSPACE
DESIGN_STR = "experiments/exp13_e1m1_robustness"


# FIXED 40-CHARACTER COMMITS FOR THE FAKE GIT (A JOB FILE MUST HOLD A FULL HASH)
FAKE_COMMIT_STR = "c0ffee" + "0" * 34
FAKE_JUDGE_STR = "babe00" + "0" * 34
FAKE_RUN_COMMIT_STR = "feed00" + "0" * 34


# FUNCTION: A FAKE GIT THAT ACCEPTS EVERYTHING (EXISTENCE CHECKS OF THE VALIDATION)
def fake_accepting_git_func(arg_list_in, **kwarg_dict_in):
    """
    Returns:
        str: Empty output (success)
    """
    # NOTHING IS CHECKED
    return ""


# FUNCTION: RUN THE QUEUE WITH THE FAKES THAT KEEP IT OFF GIT
def run_fake_queue_list(path_dict_in, run_func_in, send_func_in, **kwarg_dict_in):
    """
    Args:
        path_dict_in (dict): Queue paths
        run_func_in, send_func_in (callable): Fake run and send
        **kwarg_dict_in: Overrides of judge_func_in, git_func_in, prepare_func_in, pid_alive_func_in

    Returns:
        list[dict]: Results
    """
    # THE JUDGE, THE EXISTENCE CHECKS AND THE RUN COMMIT ARE FIXED
    defaults_dict = {"judge_func_in": lambda: FAKE_JUDGE_STR, "git_func_in": fake_accepting_git_func,
                     "prepare_func_in": lambda job_in: FAKE_RUN_COMMIT_STR}
    return run_queue.run_queue_list(path_dict_in, run_func_in, send_func_in, **{**defaults_dict, **kwarg_dict_in})


# FUNCTION: A FAKE GIT FOR add (status output, then a fixed HEAD)
def get_git_func(status_str_in=""):
    """
    Args:
        status_str_in (str): What git status --porcelain prints

    Returns:
        callable: args -> stdout
    """
    # status, THEN rev-parse
    def git_func(arg_list_in):
        return status_str_in if arg_list_in[0] == "status" else FAKE_COMMIT_STR + "\n"
    return git_func


CLEAN_GIT_FUNC = get_git_func("")


# FUNCTION: PRINT A PASSED TEST
def passed(name_str_in):
    """
    Args:
        name_str_in (str): What was checked

    Returns:
        None
    """
    # PRINT THE CHECK
    print(f"✅ {name_str_in}")


# FUNCTION: A FAKE DEVELOPMENT RUN THAT WRITES A MANIFEST
def get_fake_run_func(path_dict_in, email_worthy_bool_in, return_code_in=0):
    """
    Args:
        path_dict_in (dict): Queue paths
        email_worthy_bool_in (bool): Verdict to write
        return_code_in (int): Exit code (non-zero writes no manifest)

    Returns:
        callable: (job, run_id, log path) -> {return_code, log_line_list}
    """
    # THE SAME OUTPUT SHAPE AS run_development_process_dict
    def run_func(job_dict_in, run_id_str_in, log_path_str_in):
        line_list = ["loaded", f"results_row | row of {run_id_str_in} |"] if return_code_in == 0 else ["Traceback", "ValueError: boom"]
        Path(log_path_str_in).write_text("\n".join(line_list), encoding="utf-8")
        if return_code_in == 0:
            run_folder = Path(path_dict_in["runs"]) / run_id_str_in
            run_folder.mkdir(parents=True, exist_ok=True)
            (run_folder / "manifest.json").write_text(json.dumps({"status": "finished", "verdict": {
                "email_worthy": email_worthy_bool_in, "label": "x", "failed_list": [], "look_ahead": "pass"}}), encoding="utf-8")
        return {"return_code": return_code_in, "log_line_list": line_list}
    return run_func


# FUNCTION: A FAKE SMTP CLASS THAT RECORDS MESSAGES
class FakeSmtp:
    """
    Context manager with starttls, login and send_message.
    """
    sent_list = []

    def __init__(self, host_in, port_in, timeout=None):
        self.host = host_in
        self.port = port_in

    def __enter__(self):
        return self

    def __exit__(self, *args_in):
        return False

    def starttls(self):
        return None

    def login(self, user_in, password_in):
        return None

    def send_message(self, message_in):
        FakeSmtp.sent_list.append(message_in)


# FUNCTION: TEST THE QUEUE
def test_queue_runs_files_and_emails():
    """
    Jobs run oldest first; a finished run is filed in done/ with its results row; an email-worthy one is emailed;
    a failed run is filed in failed/ with the log tail; state.json records the results and no running job.

    Returns:
        None
    """
    # A QUEUE UNDER A FRESH ZONE
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    try:
        run_queue.add_job_dict(path_dict, "experiments/not_a_design", git_func_in=CLEAN_GIT_FUNC)
        raise AssertionError("a folder without design.py was queued")
    except ValueError:
        pass
    # A CLONE WITH UNCOMMITTED CODE CANNOT QUEUE ITS HEAD
    try:
        run_queue.add_job_dict(path_dict, DESIGN_STR, "dirty", git_func_in=get_git_func(" M experiments/exp13_e1m1_robustness/design.py\n"))
        raise AssertionError("a dirty clone was queued")
    except ValueError as error:
        assert "uncommitted" in str(error)
    # THE SAME CLOCK FOR BOTH (A WINDOWS CLOCK TICK): TWO DISTINCT JOBS, STILL IN ADD ORDER
    import datetime as datetime_module
    same_now = datetime_module.datetime(2026, 10, 26, 12, 0, 0)
    first_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "first", now_in=same_now, git_func_in=CLEAN_GIT_FUNC)
    second_dict = run_queue.add_job_dict(path_dict, DESIGN_STR + "/", "second", now_in=same_now + datetime_module.timedelta(microseconds=1),
                                         git_func_in=CLEAN_GIT_FUNC)
    assert first_dict["job_id"] != second_dict["job_id"]
    twin_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "twin", now_in=same_now - datetime_module.timedelta(days=1),
                                       git_func_in=CLEAN_GIT_FUNC)
    twin_two_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "twin", now_in=same_now - datetime_module.timedelta(days=1),
                                           git_func_in=CLEAN_GIT_FUNC)
    assert twin_dict["job_id"] != twin_two_dict["job_id"]
    for job_dict in (twin_dict, twin_two_dict):
        os.remove(os.path.join(path_dict["pending"], f"{job_dict['job_id']}.json"))
    assert first_dict["commit"] == FAKE_COMMIT_STR and first_dict["attempt"] == 1
    assert [job["job_id"] for job in run_queue.get_pending_job_list(path_dict)] == [first_dict["job_id"], second_dict["job_id"]]
    # THE FIRST IS EMAIL-WORTHY, THE SECOND IS NOT
    sent_list = []
    def send_func(path_dict_in, run_id_str_in, subject_str_in, body_str_in):
        sent_list.append(subject_str_in)
        return {"sent_bool": True, "detail": "fake"}
    order_list = []
    def run_func(job_dict_in, run_id_str_in, log_path_str_in):
        order_list.append(job_dict_in["note"])
        return get_fake_run_func(path_dict, job_dict_in["note"] == "first")(job_dict_in, run_id_str_in, log_path_str_in)
    result_list = run_fake_queue_list(path_dict, run_func, send_func)
    assert order_list == ["first", "second"]
    assert [result["status"] for result in result_list] == ["done", "done"]
    assert sent_list == ["Stock Overflow: PASS, audit pending - exp13_e1m1_robustness", "Stock Overflow: FAIL - exp13_e1m1_robustness"], sent_list
    assert result_list[0]["results_row"].startswith("| row of exp13_e1m1_robustness_")
    assert result_list[1]["email"]["sent_bool"]
    assert not os.listdir(path_dict["pending"]) and len(os.listdir(path_dict["done"])) == 2
    # THE LOCK IS RELEASED AFTER THE PASS (A NEW acquire_runner_lock SUCCEEDS IMMEDIATELY)
    probe_lock_file = run_queue.acquire_runner_lock(path_dict)
    run_queue.release_runner_lock(probe_lock_file)
    state_dict = run_queue.read_json(path_dict["state"])
    assert state_dict["running"] is None and state_dict["pending_count"] == 0
    assert [row["job_id"] for row in state_dict["recent"]] == [second_dict["job_id"], first_dict["job_id"]]
    assert all(set(row) == {"job_id", "run_id", "status"} and row["status"] == "ran" for row in state_dict["recent"])
    # A FAILING RUN EMAILS AND IS FILED; A RETRY KEEPS ITS RUN ID AND COUNTS THE ATTEMPT
    third_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "third", git_func_in=CLEAN_GIT_FUNC)
    failed_list = run_fake_queue_list(path_dict, get_fake_run_func(path_dict, True, 1), send_func)
    assert failed_list[0]["status"] == "failed" and failed_list[0]["log_tail"][-1] == "ValueError: boom"
    assert len(os.listdir(path_dict["failed"])) == 1 and sent_list[-1].endswith("run failed")
    retry_dict = run_queue.add_retry_job_dict(path_dict, third_dict["job_id"])
    assert retry_dict["run_id"] == failed_list[0]["run_id"] and retry_dict["attempt"] == 2
    assert retry_dict["judge_commit"] == FAKE_JUDGE_STR
    retry_result_list = run_fake_queue_list(path_dict, get_fake_run_func(path_dict, False), send_func)
    assert retry_result_list[0]["run_id"] == failed_list[0]["run_id"] and retry_result_list[0]["status"] == "done"
    # THE RUN INDEX HAS ONE ROW PER ATTEMPT
    import pandas as pd
    index_pdf = pd.read_csv(path_dict["run_index"], dtype=str)
    assert list(index_pdf["status"]) == ["done", "done", "failed", "done"], list(index_pdf["status"])
    assert list(index_pdf["attempt"]) == ["1", "1", "1", "2"] and set(index_pdf["commit"]) == {FAKE_COMMIT_STR} and set(index_pdf["judge_commit"]) == {FAKE_JUDGE_STR}
    assert os.path.isdir(path_dict["running"]) and not os.listdir(path_dict["running"]) and not os.listdir(path_dict["rejected"])
    passed("queue (commit pinned, dirty clone refused, oldest first, filing, failure email, retry under the same run id and judge, run index)")
    # A SECOND RUNNER IS REFUSED WHILE ANOTHER PROCESS HOLDS THE FLOCK; A STALE FILE DOES NOT BLOCK (M12-02)
    import subprocess
    holder_code_str = (
        "import fcntl, json, os, sys; "
        "f = open(sys.argv[1], 'a+', encoding='utf-8'); "
        "fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB); "
        "f.seek(0); f.truncate(0); f.write(json.dumps({'pid': os.getpid(), 'host': 'holder'})); f.flush(); "
        "print('LOCKED', flush=True); "
        "sys.stdin.read()"
    )
    holder_proc = subprocess.Popen([sys.executable, "-c", holder_code_str, path_dict["lock"]],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder_proc.stdout.readline().strip() == "LOCKED"
        try:
            run_fake_queue_list(path_dict, run_func, send_func)
            raise AssertionError("a second runner started while flock was held")
        except SystemExit as error:
            assert "another queue runner" in str(error), str(error)
    finally:
        holder_proc.stdin.close()
        holder_proc.wait(timeout=10)
    # STALE LOCK FILE LEFT ON DISK (NO PROCESS HOLDING FLOCK) DOES NOT BLOCK
    assert os.path.exists(path_dict["lock"])
    assert run_fake_queue_list(path_dict, run_func, send_func) == []
    # THE LOCK IS RELEASED AFTER THE PASS (A NEW acquire_runner_lock SUCCEEDS IMMEDIATELY)
    probe_lock_file = run_queue.acquire_runner_lock(path_dict)
    run_queue.release_runner_lock(probe_lock_file)
    passed("queue lock (a held flock in another process refuses a second runner; a stale lock file does not block)")


# FUNCTION: A JOB OVER ITS TIME LIMIT IS KILLED WITH ITS CHILDREN
def test_queue_timeout_kills_tree():
    """
    run_logged_command_dict stops a process that starts a child and sleeps; the log records the timeout.

    Returns:
        None
    """
    # A PARENT THAT STARTS A SLEEPING CHILD
    folder_str = tempfile.mkdtemp(prefix="so_timeout_", dir=os.environ["SO_DATA_PATH"])
    log_path_str = os.path.join(folder_str, "run.log")
    script_str = ("import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                  "print('started', flush=True); time.sleep(60)")
    import time as time_module
    start_float = time_module.time()
    outcome_dict = run_queue.run_logged_command_dict([sys.executable, "-c", script_str], folder_str, dict(os.environ),
                                                     log_path_str, 3.0, "header\n")
    assert outcome_dict["timed_out_bool"] and time_module.time() - start_float < 30
    assert "TIMEOUT" in Path(log_path_str).read_text(encoding="utf-8")
    passed("queue timeout kills the run and its child processes and logs it")


# FUNCTION: TEST THE EMAIL SENDER
def test_email_outbox_and_smtp():
    """
    Without settings the message goes to the outbox. With settings it is sent through SMTP with STARTTLS.

    Returns:
        None
    """
    # NO SETTINGS
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    for name_str in ["SO_SMTP_HOST", "SO_EMAIL_TO", "SO_SMTP_USER", "SO_SMTP_PASSWORD"]:
        os.environ.pop(name_str, None)
    result_dict = run_queue.send_email_dict(path_dict, "run1", "subject", "body", FakeSmtp)
    assert not result_dict["sent_bool"] and os.path.isfile(os.path.join(path_dict["outbox"], "run1.txt"))
    # WITH SETTINGS
    os.environ.update({"SO_SMTP_HOST": "smtp.example", "SO_EMAIL_TO": "to@example.com", "SO_SMTP_USER": "from@example.com",
                       "SO_SMTP_PASSWORD": "x"})
    try:
        result_dict = run_queue.send_email_dict(path_dict, "run2", "subject", "body", FakeSmtp)
    finally:
        for name_str in ["SO_SMTP_HOST", "SO_EMAIL_TO", "SO_SMTP_USER", "SO_SMTP_PASSWORD"]:
            os.environ.pop(name_str, None)
    assert result_dict["sent_bool"] and FakeSmtp.sent_list[-1]["To"] == "to@example.com"
    passed("email (outbox without settings, SMTP with settings)")


# FUNCTION: TEST THE PROTECTED-PATH CHECK
def test_protected_paths():
    """
    The list covers the guards; folder globs cover every depth; an append-only file may only grow.

    Returns:
        None
    """
    # THE REAL LIST
    protected_dict = read_protected_dict()
    for path_str in ["so/core/holdout.py", "so/core/point_in_time.py", "so/runner/lookahead.py", "records/holdout_windows.csv",
                     "AGENTS.md", ".cursor/rules/research-integrity.mdc", "scripts/holdout_evaluate.py", "tests/test_runner_minute.py",
                     "requirements/venv_main_lock.txt", "protected_paths.txt"]:
        assert get_protected_bool(path_str, protected_dict["glob_list"]), path_str
    for path_str in ["so/core/evaluation.py", "so/core/trade_execution.py", "so/runner/guard.py", "tests/runner_guard_design.py",
                     ".github/workflows/ci.yml"]:
        assert get_protected_bool(path_str, protected_dict["glob_list"]), path_str
    for path_str in ["experiments/exp99_new/design.py", "so/features/rule_design.py", "tests/test_experiments.py", "docs/notes.md"]:
        assert not get_protected_bool(path_str, protected_dict["glob_list"]), path_str
    assert "docs/RESULTS_LOG.md" in protected_dict["append_list"]
    # DESIGN 2026-10-27: DESIGN DOCUMENTS, PIPELINE NOTEBOOKS AND THE RESULTS LOG ARE CORE; THE JUDGE IDENTITY IS PROTECTED
    for path_str in ["docs/AGENTIC_DESIGN.md", "docs/AGENTIC_DESIGN.drawio", "docs/RUNNER_DESIGN.md", "docs/DATA_SOURCES.md",
                     "pipeline/step05_TSBAR_data_collection.ipynb", "docs/RESULTS_LOG.md", "so/runner/judge_identity.py",
                     "tests/test_runner_judge.py"]:
        assert get_protected_bool(path_str, protected_dict["glob_list"]), path_str
    assert get_append_only_bool("--- a/x\n+++ b/x\n@@ -10,0 +11 @@\n+| new row |", 10)
    assert get_append_only_bool("--- a/x\n+++ b/x\n@@ -5,0 +6,2 @@\n+| row 1 |\n+| row 2 |", 5)
    assert not get_append_only_bool("--- a/x\n+++ b/x\n@@ -3 +3 @@\n-| old |\n+| edited |", 10)
    assert not get_append_only_bool("--- a/x\n+++ b/x\n@@ -2,0 +3 @@\n+| inserted between rows |", 5)
    assert not get_append_only_bool("--- a/x\n+++ b/x\n@@ -0,0 +1 @@\n+| prepended |", 5)
    # A BRANCH THAT CHANGES A GUARD, AN EXPERIMENT AND APPENDS A RESULT ROW
    base_list_str = Path(WORKSPACE_PATH_STR, "protected_paths.txt").read_text(encoding="utf-8")
    output_dict = {"merge-base": "abc\n", "--name-only": "so/core/holdout.py\nexperiments/exp99_new/design.py\ndocs/RESULTS_LOG.md\n",
                   "ls-files": "records/new.csv\n", "-U0": "@@ -5,0 +6 @@\n+| row |\n"}
    def git_func(arg_list_in):
        if "show" in arg_list_in:
            if arg_list_in[-1].endswith(":protected_paths.txt"):
                return base_list_str
            return "\n".join(f"line {i_int}" for i_int in range(5)) + "\n"
        for key_str, output_str in output_dict.items():
            if key_str in arg_list_in:
                return output_str
        raise AssertionError(arg_list_in)
    assert get_violation_list("main", git_func) == ["records/new.csv: protected", "so/core/holdout.py: protected"]
    # INSERTING BETWEEN TWO ROWS IN AN APPEND-ONLY FILE IS REFUSED (M6-05)
    output_dict["--name-only"] = "docs/RESULTS_LOG.md\n"
    output_dict["ls-files"] = ""
    output_dict["-U0"] = "@@ -2,0 +3 @@\n+| inserted |\n"
    mid_violation_list = get_violation_list("main", git_func)
    assert len(mid_violation_list) == 1 and mid_violation_list[0].startswith("docs/RESULTS_LOG.md:"), mid_violation_list
    # THE LIST COMES FROM THE BASE: A BRANCH THAT DROPS so/core/evaluation.py FROM ITS OWN COPY IS STILL CAUGHT
    output_dict["--name-only"] = "protected_paths.txt\nso/core/evaluation.py\n"
    output_dict["ls-files"] = ""
    violation_list = get_violation_list("main", git_func)
    assert "so/core/evaluation.py: protected" in violation_list and "protected_paths.txt: protected" in violation_list, violation_list
    # A RENAMED AND EDITED PROTECTED FILE IS REPORTED UNDER ITS OLD PATH (M6-01)
    import subprocess
    rename_repo_str = tempfile.mkdtemp(prefix="so_rename_prot_")
    def rename_git_func(arg_list_in):
        return subprocess.check_output(["git"] + arg_list_in, cwd=rename_repo_str, text=True, encoding="utf-8")
    rename_git_func(["init"])
    rename_git_func(["config", "user.name", "Test"])
    rename_git_func(["config", "user.email", "test@example.invalid"])
    Path(rename_repo_str, "protected_paths.txt").write_text("so/core/holdout.py\n", encoding="utf-8")
    Path(rename_repo_str, "so", "core").mkdir(parents=True)
    Path(rename_repo_str, "so", "core", "holdout.py").write_text(
        "\n".join(f"line_{i_int} = {i_int}" for i_int in range(20)) + "\n", encoding="utf-8")
    rename_git_func(["add", "-A"])
    rename_git_func(["commit", "-m", "base"])
    base_sha_str = rename_git_func(["rev-parse", "HEAD"]).strip()
    Path(rename_repo_str, "experiments").mkdir(parents=True)
    rename_git_func(["mv", "so/core/holdout.py", "experiments/moved_holdout.py"])
    with open(os.path.join(rename_repo_str, "experiments", "moved_holdout.py"), "a", encoding="utf-8") as moved_file:
        moved_file.write("extra_line = 99\n")
    rename_git_func(["add", "-A"])
    rename_git_func(["commit", "-m", "rename and edit"])
    rename_violation_list = get_violation_list(base_sha_str, rename_git_func)
    assert "so/core/holdout.py: protected" in rename_violation_list, rename_violation_list
    # EVERY so/ MODULE THAT PROTECTED CODE IMPORTS IS PROTECTED (AUDIT B4)
    from check_protected_paths import get_unprotected_closure_list
    assert get_unprotected_closure_list() == [], get_unprotected_closure_list()
    reduced_glob_list = [glob_str for glob_str in protected_dict["glob_list"] if glob_str != "so/core/evaluation.py"]
    assert "so/core/evaluation.py" in get_unprotected_closure_list(reduced_glob_list)
    # CODEOWNERS NAMES EVERY PROTECTED GLOB, SO A PROTECTED CHANGE NEEDS NICOLAS'S REVIEW ON GITHUB
    owner_text_str = Path(WORKSPACE_PATH_STR, ".github", "CODEOWNERS").read_text(encoding="utf-8")
    owner_pattern_set = {line_str.split()[0] for line_str in owner_text_str.splitlines() if line_str.strip() and not line_str.startswith("#")}
    for glob_str in protected_dict["glob_list"]:
        pattern_str = "/" + (glob_str[:-2] if glob_str.endswith("/**") else glob_str)
        assert pattern_str in owner_pattern_set, f"CODEOWNERS misses {glob_str}"
    passed("protected paths (guards covered, list read from the base, import closure protected, CODEOWNERS in sync, RESULTS_LOG append-only)")


# FUNCTION: TEST THE PACKAGE LOCK CHECK
def test_environment_lock():
    """
    A missing package and a different version are reported; extra installed packages are not; no lock gives None.

    Returns:
        None
    """
    # A SMALL LOCK
    lock_path = Path(tempfile.mkdtemp(prefix="so_lock_", dir=os.environ["SO_DATA_PATH"])) / "lock.txt"
    lock_path.write_text("pandas==2.3.3\nNumPy==2.1.3\nlight_gbm==4.6.0\n# comment\n-e git+x#egg=y\n", encoding="utf-8")
    difference_list = check_environment_list(lock_path, {"pandas": "2.3.3", "numpy": "2.2.0", "extra": "1"})
    assert difference_list == ["light-gbm: locked 4.6.0, not installed", "numpy: locked 2.1.3, installed 2.2.0"], difference_list
    assert check_environment_list(lock_path, {"pandas": "2.3.3", "numpy": "2.1.3", "light-gbm": "4.6.0"}) == []
    assert check_environment_list(lock_path.parent / "missing.txt", {}) is None
    # ALWAYS THE LINUX LOCK (R-7)
    import check_environment
    assert check_environment.get_lock_path("linux").name == "venv_main_lock_linux.txt"
    assert check_environment.get_lock_path("win32").name == "venv_main_lock_linux.txt"
    assert check_environment.LOCK_PATH == check_environment.LINUX_LOCK_PATH
    assert check_environment.LINUX_LOCK_PATH.is_file()
    passed("package lock (missing and different versions reported, extras ignored; always the Linux lock)")


# FUNCTION: TEST THAT HOLDOUT RESULTS STAY OUT OF THE REPOSITORY
def test_ledger_outside_repository():
    """
    Without SO_HOLDOUT_PATH there is no evaluation ledger path, and reading or writing it raises. records/ holds no
    ledger.

    Returns:
        None
    """
    # THIS SUITE NEVER SETS SO_HOLDOUT_PATH
    from so import paths
    from so.core.holdout import read_holdout_evaluation_pdf, append_holdout_evaluation_dict
    assert not os.environ.get("SO_HOLDOUT_PATH") and paths.HOLDOUT_EVALUATIONS_FILE_PATH_STR is None
    for call_func in (lambda: read_holdout_evaluation_pdf(), lambda: append_holdout_evaluation_dict({"status": "valid"})):
        try:
            call_func()
            raise AssertionError("the ledger was reached without SO_HOLDOUT_PATH")
        except ValueError as error:
            assert "SO_HOLDOUT_PATH" in str(error)
    assert not os.path.exists(os.path.join(WORKSPACE_PATH_STR, "records", "holdout_evaluations.csv"))
    passed("holdout ledger only under SO_HOLDOUT_PATH (none in records/, unreachable without the variable)")


# FUNCTION: COMMITTED NOTEBOOKS CARRY NO OUTPUTS (AUDIT S6)
def test_notebooks_without_outputs():
    """
    Executed notebooks hold data (step 00 once showed raw bars inside the holdout window). The repository keeps the
    code only; executed copies live under the quarantine (scripts/refresh_development_view.py).

    Returns:
        None
    """
    # EVERY .ipynb UNDER THE WORKSPACE
    import json
    notebook_list = sorted(Path(WORKSPACE_PATH_STR).rglob("*.ipynb"))
    assert notebook_list, "no notebook found"
    for notebook_path in notebook_list:
        if ".ipynb_checkpoints" in notebook_path.parts:
            continue
        notebook_dict = json.loads(notebook_path.read_text(encoding="utf-8"))
        for cell_dict in notebook_dict.get("cells", []):
            assert not cell_dict.get("outputs"), f"{notebook_path.name} has committed outputs; clear them before committing"
    passed(f"committed notebooks carry no outputs ({len(notebook_list)} checked)")


# FUNCTION: A JOB'S WORKTREE IS AT ITS COMMIT AND IS REMOVED AFTERWARDS; FINISHED RUNS BECOME RESULTS-LOG ROWS
def test_queue_worktree_and_results_rows():
    """
    A throwaway git repository with two commits: the worktree of the first commit holds the first content, an unknown
    commit is refused, and removal leaves nothing. append_results_log turns a finished index row into one row, once.

    Returns:
        None
    """
    # A REPOSITORY WITH TWO COMMITS
    import subprocess
    repo_str = tempfile.mkdtemp(prefix="so_repo_")
    def git_func(arg_list_in):
        return run_queue.run_git_str(arg_list_in, repo_str)
    for arg_list in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        git_func(arg_list)
    Path(repo_str, "f.txt").write_text("one", encoding="utf-8")
    git_func(["add", "f.txt"]); git_func(["commit", "-q", "-m", "one"])
    first_commit_str = git_func(["rev-parse", "HEAD"]).strip()
    Path(repo_str, "f.txt").write_text("two", encoding="utf-8")
    git_func(["commit", "-q", "-am", "two"])
    worktree_root_str = tempfile.mkdtemp(prefix="so_worktrees_")
    os.environ["SO_QUEUE_WORKTREE_ROOT"] = worktree_root_str
    try:
        worktree_str = run_queue.make_job_worktree_str(first_commit_str, "run_a", git_func)
        assert Path(worktree_str, "f.txt").read_text(encoding="utf-8") == "one"
        run_queue.remove_job_worktree(worktree_str, git_func)
        assert not os.path.exists(worktree_str)
        try:
            run_queue.make_job_worktree_str("0" * 40, "run_b", git_func)
            raise AssertionError("an unknown commit got a worktree")
        except ValueError as error:
            assert "push it to origin" in str(error)
    finally:
        os.environ.pop("SO_QUEUE_WORKTREE_ROOT", None)
    # RESULTS-LOG ROWS FROM THE INDEX
    import pandas as pd
    from append_results_log import get_new_row_list
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    Path(path_dict["runs"], "run_x").mkdir()
    Path(path_dict["runs"], "run_x", "report.json").write_text(json.dumps({
        "experiment_name_str": "expZZ", "protocol_version_str": "1.0", "label_str": "not email-worthy",
        "failed_list": ["return"], "return_dict": {"strategy_total_return": 0.1, "buy_hold_total_return": 0.2},
        "look_ahead_dict": {"status_str": "pass"}}), encoding="utf-8")
    pd.DataFrame([{**{column_str: "" for column_str in run_queue.RUN_INDEX_COLUMN_LIST}, "run_id": "run_x", "status": "done",
                   "note": "n", "finished_ts": "2026-10-26T10:00:00"},
                  {**{column_str: "" for column_str in run_queue.RUN_INDEX_COLUMN_LIST}, "run_id": "run_y", "status": "failed"}]
                 ).to_csv(path_dict["run_index"], index=False)
    log_path = Path(zone_str, "RESULTS_LOG.md")
    log_path.write_text("| Date | ... |\n", encoding="utf-8")
    row_list = get_new_row_list(path_dict, log_path, "development")      # THE ROW FORMAT, NOT THE LIVE SWITCH
    assert row_list == ["| 2026-10-26 | expZZ | 1.0 | run_x | not email-worthy | +10.00% vs +20.00% | return | pass | n |"], row_list
    log_path.write_text("| Date | ... |\n" + row_list[0] + "\n", encoding="utf-8")
    assert get_new_row_list(path_dict, log_path, "development") == []
    passed("queue worktree at the job's commit (unknown commit refused, removed after); results-log rows from the run index, once")


# FUNCTION: EVERY SCRIPT AND MODULE COMPILES (AUDIT 2026-10-26: A BROKEN scripts/run_development.py REACHED main)
def test_every_python_file_compiles():
    """
    py_compile on every .py file of so/, scripts/, experiments/ and tests/, and an import of each script module, so a
    syntax or indentation error in a file no suite imports still fails the tests.

    Returns:
        None
    """
    # COMPILE EVERYTHING
    import importlib
    file_list = []
    for folder_str in ["so", "scripts", "experiments", "tests"]:
        file_list.extend(sorted(Path(WORKSPACE_PATH_STR, folder_str).rglob("*.py")))
    for file_path in file_list:
        if ".worktrees" in file_path.parts:
            continue
        compile(file_path.read_text(encoding="utf-8"), str(file_path), "exec")
    for module_str in ["run_development", "run_queue", "append_results_log", "check_protected_paths",
                       "check_environment", "holdout_evaluate", "holdout_window"]:
        importlib.import_module(module_str)
    # THE DEVELOPMENT ENTRY POINT LOADS EVERY EXPERIMENT BEHIND THE GUARD
    run_development_module = importlib.import_module("run_development")
    experiment_list = sorted(path.parent for path in Path(WORKSPACE_PATH_STR, "experiments").glob("exp*/design.py"))
    for experiment_path in experiment_list:
        design_module = run_development_module.load_design_module(str(experiment_path))
        assert hasattr(design_module, "get_candidate_design") and hasattr(design_module, "EXPERIMENT_NAME"), experiment_path
    passed(f"every Python file compiles ({len(file_list)}), the script modules import, and run_development loads {len(experiment_list)} experiments")


# FUNCTION: A VALID PENDING JOB FILE FOR THE VALIDATION TESTS
def get_valid_job_dict(suffix_str_in="aaaaaa", extra_dict_in=None):
    """
    Args:
        suffix_str_in (str): Six hex characters (keeps job ids apart)
        extra_dict_in (dict | None): Fields added or replaced

    Returns:
        dict: A job that passes get_clean_job_dict
    """
    # THE FIELDS add WRITES
    job_dict = {"job_id": f"20261027120000000000_{suffix_str_in}_exp13_e1m1_robustness", "design": DESIGN_STR, "note": "n",
                "commit": FAKE_COMMIT_STR, "n_jobs": None, "added_ts": "2026-10-27T12:00:00", "added_by": "so_agent", "attempt": 1}
    job_dict.update(extra_dict_in or {})
    return job_dict


# FUNCTION: A PENDING FILE IS UNTRUSTED
def test_queue_rejects_bad_pending_files():
    """
    Fields are patterns, unknown fields and a run id or judge commit without a matching failed record are refused,
    and a rejected file is moved to rejected/ with its reason without stopping the valid job behind it.

    Returns:
        None
    """
    # THE FIELD CHECKS
    base_dict = get_valid_job_dict()
    assert run_queue.get_clean_job_dict(base_dict, base_dict["job_id"])["attempt"] == 1
    bad_case_list = [
        ("job_id traversal", {"job_id": "..\\..\\victim"}), ("job_id slash", {"job_id": "20261027120000000000_aaaaaa_a/b"}),
        ("design outside experiments", {"design": "so/runner"}), ("design traversal", {"design": "experiments/../so"}),
        ("design nested", {"design": "experiments/a/b"}), ("commit name", {"commit": "HEAD"}), ("commit short", {"commit": "c0ffee"}),
        ("commit upper", {"commit": FAKE_COMMIT_STR.upper()}), ("unknown field", {"env": {"A": "b"}}),
        ("note too long", {"note": "x" * 501}), ("note not text", {"note": ["a"]}), ("n_jobs zero", {"n_jobs": 0}),
        ("n_jobs huge", {"n_jobs": 1000}), ("n_jobs bool", {"n_jobs": True}), ("attempt text", {"attempt": "1"}),
        ("run_id traversal", {"run_id": "..\\..\\victim", "retry_of": "20261027120000000000_bbbbbb_x"}),
        ("retry_of traversal", {"retry_of": "..\\x", "run_id": "r1"}), ("added_by odd", {"added_by": "a;b"})]
    for label_str, change_dict in bad_case_list:
        try:
            run_queue.get_clean_job_dict({**base_dict, **change_dict}, base_dict["job_id"])
            raise AssertionError(f"accepted: {label_str}")
        except ValueError:
            pass
    try:
        run_queue.get_clean_job_dict(base_dict, "20261027120000000000_zzzzzz_other")
        raise AssertionError("a job id that differs from the file name was accepted")
    except ValueError:
        pass
    assert "\n" not in run_queue.get_clean_job_dict({**base_dict, "note": "a\nb\tc"}, base_dict["job_id"])["note"]
    # PENDING FILES: SEVERAL BAD ONES, THEN A VALID ONE
    import time as time_module
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    def write_pending(job_dict_in, age_seconds_in=0):
        file_str = os.path.join(path_dict["pending"], f"{job_dict_in['job_id']}.json")
        Path(file_str).write_text(json.dumps(job_dict_in), encoding="utf-8")
        if age_seconds_in:
            os.utime(file_str, (time_module.time() - age_seconds_in,) * 2)
        return file_str
    write_pending(get_valid_job_dict("000001", {"commit": "main"}))
    write_pending(get_valid_job_dict("000002", {"env": "x"}))
    write_pending(get_valid_job_dict("000003", {"run_id": "run_forged"}))
    write_pending(get_valid_job_dict("000004", {"judge_commit": FAKE_JUDGE_STR}))
    write_pending(get_valid_job_dict("000005", {"retry_of": "20261027110000000000_cccccc_exp13_e1m1_robustness", "run_id": "run_forged"}))
    Path(path_dict["pending"], "20261027120000000000_000006_exp13_e1m1_robustness.json").write_text("{not json", encoding="utf-8")
    old_broken_str = Path(path_dict["pending"], "20261027120000000000_000007_exp13_e1m1_robustness.json")
    old_broken_str.write_text("{not json", encoding="utf-8")
    os.utime(old_broken_str, (time_module.time() - 7200,) * 2)
    Path(path_dict["pending"], "20261027120000000000_000008_exp13_e1m1_robustness.json").write_text(" " * 70000, encoding="utf-8")
    good_dict = get_valid_job_dict("000009")
    write_pending(good_dict)
    next_dict = run_queue.get_next_job_dict(path_dict, fake_accepting_git_func)
    assert next_dict is not None and next_dict["job_id"] == good_dict["job_id"], next_dict
    rejected_list = sorted(os.listdir(path_dict["rejected"]))
    assert len(rejected_list) == 7, rejected_list
    assert sorted(os.listdir(path_dict["pending"])) == sorted([f"{good_dict['job_id']}.json",
                                                              "20261027120000000000_000006_exp13_e1m1_robustness.json"])
    reason_str = run_queue.read_json(os.path.join(path_dict["rejected"], rejected_list[0]))["reason"]
    assert reason_str
    state_recent_list = run_queue.read_json(path_dict["state"])["recent"]
    assert len(state_recent_list) == 7 and all(row["status"] == "rejected" and "reason" not in row for row in state_recent_list)
    # THE REASON REACHES THE AGENT THROUGH ITS STATUS FILE (ROADMAP R4), NOT state.json
    status_name_list = sorted(os.listdir(path_dict["status"]))
    assert len(status_name_list) == 7 and all(run_queue.read_json(os.path.join(path_dict["status"], name_str))["status"] == "rejected"
                                              and run_queue.read_json(os.path.join(path_dict["status"], name_str))["reason"]
                                              for name_str in status_name_list)
    # A COMMIT THAT GIT DOES NOT HAVE
    import subprocess as subprocess_module
    def missing_git_func(arg_list_in, **kwarg_dict_in):
        raise subprocess_module.CalledProcessError(128, "git", output="fatal: Not a valid object name")
    try:
        run_queue.get_validated_job_dict(path_dict, good_dict, good_dict["job_id"], missing_git_func)
        raise AssertionError("a commit git does not have was accepted")
    except ValueError as error:
        assert "push it to origin" in str(error)
    # A RETRY MUST MATCH THE RUNNER'S RECORD OF THE FAILED JOB
    failed_id_str = "20261027110000000000_cccccc_exp13_e1m1_robustness"
    run_queue.write_json_atomic(os.path.join(path_dict["failed"], f"{failed_id_str}.json"), {
        "job_id": failed_id_str, "run_id": "run_real", "design": DESIGN_STR, "commit": FAKE_COMMIT_STR,
        "judge_commit": FAKE_JUDGE_STR, "attempt": 1})
    retry_base_dict = get_valid_job_dict("00000a", {"retry_of": failed_id_str, "run_id": "run_real", "attempt": 5})
    accepted_dict = run_queue.get_validated_job_dict(path_dict, retry_base_dict, retry_base_dict["job_id"], fake_accepting_git_func)
    assert accepted_dict["judge_commit"] == FAKE_JUDGE_STR and accepted_dict["attempt"] == 2
    for label_str, change_dict in [("other run id", {"run_id": "run_other"}), ("other design", {"design": "experiments/exp12_vix_fear_reentry"}),
                                   ("other commit", {"commit": "1" * 40}), ("other judge", {"judge_commit": "2" * 40})]:
        try:
            run_queue.get_validated_job_dict(path_dict, {**retry_base_dict, **change_dict}, retry_base_dict["job_id"], fake_accepting_git_func)
            raise AssertionError(f"forged retry accepted: {label_str}")
        except ValueError:
            pass
    passed("pending files are untrusted (patterns, unknown fields, forged run id / judge / retry, missing commit; rejected/ keeps the reason)")


# FUNCTION: A CRASH OR REBOOT RESUMES THE JOB UNDER ITS RUN ID AND ITS JUDGE
def test_queue_claim_resume_and_give_up():
    """
    A claimed job lives in running/. After a crash the next runner resumes it with the same run id and the judge
    commit of the first start (the judge moved on meanwhile), counts the interruption, and files a job interrupted
    too often as failed without starting a process. A refused run commit rejects the job without an email.

    Returns:
        None
    """
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    sent_list = []
    def send_func(path_dict_in, run_id_str_in, subject_str_in, body_str_in):
        sent_list.append(subject_str_in)
        return {"sent_bool": True, "detail": "fake"}
    # CLAIM, THEN "CRASH"
    first_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "crashy", git_func_in=CLEAN_GIT_FUNC)
    claimed_dict = run_queue.claim_job_dict(path_dict, first_dict, lambda: FAKE_JUDGE_STR)
    assert os.path.isfile(os.path.join(path_dict["running"], f"{first_dict['job_id']}.json"))
    assert not os.path.isfile(os.path.join(path_dict["pending"], f"{first_dict['job_id']}.json"))
    assert claimed_dict["judge_commit"] == FAKE_JUDGE_STR and claimed_dict["run_id"].startswith("exp13_e1m1_robustness_")
    seen_list = []
    def run_func(job_dict_in, run_id_str_in, log_path_str_in):
        seen_list.append(dict(job_dict_in))
        return get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
    result_list = run_fake_queue_list(path_dict, run_func, send_func, judge_func_in=lambda: "d" * 40)
    assert len(result_list) == 1 and result_list[0]["status"] == "done"
    assert seen_list[0]["run_id"] == claimed_dict["run_id"] and seen_list[0]["judge_commit"] == FAKE_JUDGE_STR
    assert seen_list[0]["attempt"] == 2 and seen_list[0]["resume_count"] == 1 and seen_list[0]["run_commit"] == FAKE_RUN_COMMIT_STR
    assert result_list[0]["log"].endswith(f"{claimed_dict['run_id']}_attempt2.log")
    assert not os.listdir(path_dict["running"]) and not os.listdir(path_dict["pending"])
    # INTERRUPTED TOO OFTEN: FILED AS FAILED, NO PROCESS, ONE FAILURE EMAIL
    second_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "unlucky", git_func_in=CLEAN_GIT_FUNC)
    run_queue.claim_job_dict(path_dict, second_dict, lambda: FAKE_JUDGE_STR)
    running_path_str = os.path.join(path_dict["running"], f"{second_dict['job_id']}.json")
    running_dict = run_queue.read_json(running_path_str)
    run_queue.write_json_atomic(running_path_str, {**running_dict, "resume_count": run_queue.MAX_RESUME_COUNT_INT})
    seen_list.clear()
    result_list = run_fake_queue_list(path_dict, run_func, send_func)
    assert seen_list == [] and result_list[0]["status"] == "failed" and "gave up" in result_list[0]["log_tail"][-1]
    assert sent_list[-1].endswith("run failed") and os.path.isfile(os.path.join(path_dict["failed"], f"{second_dict['job_id']}.json"))
    # A REFUSED RUN COMMIT IS A REJECTED JOB, NOT A FAILED ONE, AND NOBODY IS EMAILED
    third_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "refused", git_func_in=CLEAN_GIT_FUNC)
    email_count_int = len(sent_list)
    def refusing_prepare_func(job_in):
        raise ValueError("the job commit changes files outside experiments/: so/config.py")
    result_list = run_fake_queue_list(path_dict, run_func, send_func, prepare_func_in=refusing_prepare_func)
    assert result_list == [] and len(sent_list) == email_count_int and not os.listdir(path_dict["running"])
    rejected_dict = run_queue.read_json(os.path.join(path_dict["rejected"], f"{third_dict['job_id']}.json"))
    assert "outside experiments/" in rejected_dict["reason"]
    passed("queue claim and resume (same run id and judge after a crash, give-up after too many interruptions, refused commit rejected without email)")


# FUNCTION: THE HEARTBEAT, THE CHILD ENVIRONMENT
def test_queue_heartbeat_and_child_environment():
    """
    state.json is refreshed while a job runs; the child process environment lacks SMTP settings, tokens and keys.

    Returns:
        None
    """
    # A SLOW FAKE RUN WITH A SHORT HEARTBEAT
    import time as time_module
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    run_queue.add_job_dict(path_dict, DESIGN_STR, "slow", git_func_in=CLEAN_GIT_FUNC)
    seen_dict = {}
    def slow_run_func(job_dict_in, run_id_str_in, log_path_str_in):
        seen_dict["before_ns"] = os.stat(path_dict["state"]).st_mtime_ns
        time_module.sleep(0.8)
        seen_dict["after_ns"] = os.stat(path_dict["state"]).st_mtime_ns
        seen_dict["running"] = run_queue.read_json(path_dict["state"])["running"]
        return get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
    os.environ["SO_QUEUE_HEARTBEAT_SECONDS"] = "0.1"
    try:
        result_list = run_fake_queue_list(path_dict, slow_run_func, lambda *args_in: {"sent_bool": True, "detail": ""})
    finally:
        os.environ.pop("SO_QUEUE_HEARTBEAT_SECONDS", None)
    assert result_list[0]["status"] == "done" and seen_dict["after_ns"] > seen_dict["before_ns"]
    assert seen_dict["running"]["run_id"] == result_list[0]["run_id"]
    # SECRETS DO NOT REACH THE CHILD; THE REST DOES
    child_dict = run_queue.get_child_environment_dict({
        "PATH": "/bin", "SystemRoot": "C:\\Windows", "SO_DATA_PATH": "d", "SO_QUEUE_PYTHON": "py", "HOME": "/h",
        "SO_SMTP_PASSWORD": "p", "SO_SMTP_HOST": "h", "SO_EMAIL_TO": "a@b", "so_email_extra": "x", "GITHUB_TOKEN": "t",
        "GH_TOKEN": "t", "MY_API_KEY": "k", "db_password": "q", "ANTHROPIC_API_KEY": "a", "SO_HOLDOUT_EVALUATION_TOKEN": "h",
        "AWS_SECRET_ACCESS_KEY": "s"})
    assert sorted(child_dict) == ["HOME", "PATH", "SO_DATA_PATH", "SO_QUEUE_PYTHON", "SystemRoot"], sorted(child_dict)
    passed("queue heartbeat (state.json refreshed during a job) and child environment (no SMTP, token or key variables)")


# FUNCTION: A GIT REPOSITORY WITH A JUDGE ON MAIN AND TWO BRANCHES
def make_judge_test_repo():
    """
    main: so/helper.py (v1), scripts/run_development.py, experiments/exp_a. Branch design: changes experiments only.
    Then main moves on (helper v2). Branch bad_outside changes so/helper.py. Branch bad_link adds a symbolic link
    under experiments/. Branch bad_none deletes experiments/.

    Returns:
        dict: repo path, git function, commits (judge1, judge2, design, design_a (changes exp_a only), bad_outside,
            bad_link, bad_none)
    """
    # A SCRIPT THAT PRINTS WHAT THE RUN SEES
    repo_str = tempfile.mkdtemp(prefix="so_judge_repo_")
    def git_func(arg_list_in, **kwarg_dict_in):
        # WINDOWS TURNS "\n" INTO "\r\n" ON A TEXT PIPE; NO GIT INPUT OF THE QUEUE MAY DEPEND ON A NEWLINE
        assert "\n" not in (kwarg_dict_in.get("input_str_in") or ""), "git input must not contain a newline"
        return run_queue.run_git_str(arg_list_in, repo_str, **kwarg_dict_in)
    def write_file(relative_str_in, text_str_in):
        file_path = Path(repo_str, relative_str_in)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(text_str_in, encoding="utf-8")
    for arg_list in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        git_func(arg_list)
    script_str = (
        "import json, os, subprocess, sys\n"
        "from pathlib import Path\n"
        "run_id = sys.argv[sys.argv.index('--run-id') + 1]\n"
        "print('secret_visible', bool(os.environ.get('SO_SMTP_PASSWORD')))\n"
        "print('judge', Path('so/helper.py').read_text().strip())\n"
        "print('design', Path('experiments/exp_a/design.py').read_text().strip())\n"
        "print('head', subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip())\n"
        "print('dirty', repr(subprocess.check_output(['git', 'status', '--porcelain'], text=True)))\n"
        "folder = Path(os.environ['SO_TEST_RUNS_PATH'], run_id); folder.mkdir(parents=True, exist_ok=True)\n"
        "(folder / 'manifest.json').write_text(json.dumps({'status': 'finished', 'verdict': {'email_worthy': False, 'label': 'x', 'failed_list': [], 'look_ahead': 'pass'}}))\n"
        "print('results_row | ok |')\n"
        "if os.environ.get('SO_TEST_TAMPER') == '1':\n"
        "    Path('so/helper.py').write_text('tampered\\n')\n")
    write_file("protected_paths.txt", "so/**\nscripts/**\n")
    write_file("so/helper.py", "judge v1\n")
    write_file("scripts/run_development.py", script_str)
    write_file("experiments/exp_a/design.py", "design v1\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "judge1"])
    judge1_str = git_func(["rev-parse", "HEAD"]).strip()
    commit_dict = {"judge1": judge1_str}
    git_func(["checkout", "-q", "-b", "design"])
    write_file("experiments/exp_a/design.py", "design v2\n"); write_file("experiments/exp_b/design.py", "design b\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "design"])
    commit_dict["design"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "design_a", judge1_str])
    write_file("experiments/exp_a/design.py", "design v2\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "design a only"])
    commit_dict["design_a"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "bad_outside", judge1_str])
    write_file("so/helper.py", "judge forged\n"); write_file("experiments/exp_a/design.py", "design v2\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "bad outside"])
    commit_dict["bad_outside"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "bad_link", judge1_str])
    link_blob_str = git_func(["hash-object", "-w", "--stdin"], input_str_in="../so/helper.py").strip()
    git_func(["update-index", "--add", "--cacheinfo", f"120000,{link_blob_str},experiments/exp_a/link.py"])
    git_func(["commit", "-q", "-m", "bad link"])
    commit_dict["bad_link"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "unicode_ok", judge1_str])
    write_file("experiments/exp_a/é.py", "x = 1\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "unicode inside"])
    commit_dict["unicode_ok"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "unicode_outside", judge1_str])
    write_file("so/é.py", "x = 1\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "unicode outside"])
    commit_dict["unicode_outside"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "bad_none", judge1_str])
    git_func(["rm", "-r", "-q", "experiments"]); git_func(["commit", "-q", "-m", "bad none"])
    commit_dict["bad_none"] = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "main"])
    write_file("so/helper.py", "judge v2\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "judge2"])
    commit_dict["judge2"] = git_func(["rev-parse", "HEAD"]).strip()
    return {"repo": repo_str, "git": git_func, "commit": commit_dict}


# FUNCTION: A STALE JOB IS REJECTED BEFORE ANY PROCESS STARTS (B9 PART 2a, 2026-12-01; REVIEW 2026-11-17 A1)
def test_queue_stale_job_refused():
    """
    claude/RULE_2026-12-01_b9_part2a_check.md, item 1: the run takes all of experiments/ from the job commit, so (a) a
    job whose experiments/ differs from the deployed judge outside its own folder, and (b) a job commit older than the
    judge whose own folder differs from the judge's copy, are refused; a job at the judge commit, a branch that changes
    only its own folder, and an older commit whose experiments/ equals the judge's are accepted. Without a design
    folder (an old caller) only the earlier checks apply.

    Returns:
        None
    """
    # THE TEST REPOSITORY, PLUS: main CHANGES exp_a AFTER judge2 (judge3); A BRANCH THAT CHANGES ONLY exp_a
    repo_dict = make_judge_test_repo()
    git_func, commit_dict = repo_dict["git"], repo_dict["commit"]
    def write_file(relative_str_in, text_str_in):
        file_path = Path(repo_dict["repo"], relative_str_in)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(text_str_in, encoding="utf-8")
    git_func(["checkout", "-q", "main"])
    write_file("experiments/exp_a/design.py", "design v3\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "judge3"])
    judge3_str = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "-b", "only_a", judge3_str])
    write_file("experiments/exp_a/design.py", "design v4\n")
    git_func(["add", "-A"]); git_func(["commit", "-q", "-m", "only a"])
    only_a_str = git_func(["rev-parse", "HEAD"]).strip()
    git_func(["checkout", "-q", "main"])

    def refusal_str(judge_str_in, job_str_in, design_str_in):
        try:
            run_queue.make_composite_commit_str(judge_str_in, job_str_in, git_func, design_str_in=design_str_in)
        except ValueError as error:
            return str(error)
        return ""
    # ACCEPTED: THE JUDGE ITSELF, A BRANCH OF ITS OWN FOLDER, AN OLDER COMMIT WITH THE SAME experiments/ (judge1 -> judge2)
    assert refusal_str(judge3_str, judge3_str, "experiments/exp_a") == ""
    assert refusal_str(judge3_str, only_a_str, "experiments/exp_a") == ""
    assert refusal_str(commit_dict["judge2"], commit_dict["judge1"], "experiments/exp_a") == ""
    # (b) OLDER THAN THE JUDGE, ITS OWN FOLDER CHANGED SINCE: REFUSED (BEFORE 2026-12-01 IT RAN THE OLD COPY)
    assert "older than the deployed judge" in refusal_str(judge3_str, commit_dict["judge2"], "experiments/exp_a")
    assert "older than the deployed judge" in refusal_str(judge3_str, commit_dict["judge1"], "experiments/exp_a/")
    # (a) ANOTHER EXPERIMENT FOLDER DIFFERS FROM THE JUDGE'S: REFUSED (A BRANCH THAT ALSO ADDS exp_b; AN OLD COMMIT SEEN
    # FROM ANOTHER FOLDER)
    assert "outside experiments/exp_a/" in refusal_str(commit_dict["judge2"], commit_dict["design"], "experiments/exp_a")
    assert "outside experiments/exp_b/" in refusal_str(judge3_str, commit_dict["judge2"], "experiments/exp_b")
    # NO DESIGN FOLDER GIVEN: ONLY THE EARLIER CHECKS (THE OLD BEHAVIOUR, KEPT FOR THOSE CALLERS)
    run_queue.make_composite_commit_str(judge3_str, commit_dict["judge2"], git_func)
    # THE QUEUE PASSES THE JOB'S FOLDER: prepare_run_commit_str REFUSES, SO THE JOB IS REJECTED, NOT RUN
    job_dict = {"judge_commit": judge3_str, "commit": commit_dict["judge2"], "design": "experiments/exp_a", "run_id": "stale_run"}
    try:
        run_queue.prepare_run_commit_str(job_dict, git_func)
        raise AssertionError("a stale job was prepared")
    except ValueError as error:
        assert "stale job" in str(error)
    assert run_queue.prepare_run_commit_str({**job_dict, "commit": judge3_str}, git_func)
    passed("stale job: other experiment folders must equal the judge's, an older commit also its own folder (rejected "
           "before any process); the judge's own commit, an own-folder branch and an unchanged older commit accepted")


# FUNCTION: AN INDEX FAILURE LEAVES THE JOB FILED ONCE (B9 PART 2a, 2026-12-01; REVIEW 2026-11-17 A9)
def test_queue_index_failure_files_once():
    """
    claude/RULE_2026-12-01_b9_part2a_check.md, item 2: the job is filed, its claim removed, then the run-index row
    appended. When the append fails the job stays filed once (no claim left, so no resume and no second email), its
    record says the row is missing, and the next queue pass appends it once. A record whose row is already in the index
    (a stop between the append and the flag) is not appended again. add --commit looks for design.py in the commit.

    Returns:
        None
    """
    import subprocess
    import pandas as pd
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    sent_list = []
    def send_func(path_dict_in, run_id_str_in, subject_str_in, body_str_in):
        sent_list.append(subject_str_in)
        return {"sent_bool": True, "detail": "fake"}
    job_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "index fails", git_func_in=CLEAN_GIT_FUNC)
    real_append_func = run_queue.append_run_index_row
    def failing_append_func(path_dict_in, result_dict_in):
        raise OSError("run_index.csv is held open")
    run_queue.append_run_index_row = failing_append_func
    try:
        result_list = run_fake_queue_list(path_dict, get_fake_run_func(path_dict, False), send_func)
        assert len(result_list) == 1 and result_list[0]["status"] == "done" and len(sent_list) == 1
        assert not os.listdir(path_dict["running"]) and not os.listdir(path_dict["pending"])
        filed_str = os.path.join(path_dict["done"], f"{job_dict['job_id']}.json")
        assert run_queue.read_json(filed_str)[run_queue.RUN_INDEX_ROW_KEY_STR] is False
        assert not os.path.isfile(path_dict["run_index"])
        # STILL FAILING: THE NEXT PASS RESUMES NOTHING AND EMAILS NOTHING
        assert run_fake_queue_list(path_dict, get_fake_run_func(path_dict, False), send_func) == [] and len(sent_list) == 1
        assert run_queue.read_json(filed_str)[run_queue.RUN_INDEX_ROW_KEY_STR] is False
    finally:
        run_queue.append_run_index_row = real_append_func
    # THE INDEX WORKS AGAIN: THE NEXT PASS APPENDS THE ROW ONCE
    assert run_fake_queue_list(path_dict, get_fake_run_func(path_dict, False), send_func) == []
    index_pdf = pd.read_csv(path_dict["run_index"], dtype=str, keep_default_na=False)
    assert list(index_pdf["job_id"]) == [job_dict["job_id"]] and len(sent_list) == 1
    assert run_queue.read_json(filed_str)[run_queue.RUN_INDEX_ROW_KEY_STR] is True
    # A STOP BETWEEN THE APPEND AND THE FLAG: THE ROW IS NOT APPENDED TWICE
    run_queue.write_json_atomic(filed_str, {**run_queue.read_json(filed_str), run_queue.RUN_INDEX_ROW_KEY_STR: False})
    assert run_queue.append_missing_run_index_row_list(path_dict) == [job_dict["job_id"]]
    assert len(pd.read_csv(path_dict["run_index"], dtype=str, keep_default_na=False)) == 1
    assert run_queue.read_json(filed_str)[run_queue.RUN_INDEX_ROW_KEY_STR] is True
    # A RECORD FILED BEFORE THE RULE (NO FLAG) IS LEFT ALONE
    old_str = os.path.join(path_dict["done"], "20261001120000000000_aaaaaa_old_job.json")
    run_queue.write_json_atomic(old_str, {**run_queue.read_json(filed_str), "job_id": "20261001120000000000_aaaaaa_old_job",
                                          "run_id": "old_run"})
    old_dict = run_queue.read_json(old_str)
    old_dict.pop(run_queue.RUN_INDEX_ROW_KEY_STR)
    run_queue.write_json_atomic(old_str, old_dict)
    assert run_queue.append_missing_run_index_row_list(path_dict) == []
    assert len(pd.read_csv(path_dict["run_index"], dtype=str, keep_default_na=False)) == 1
    # add --commit: design.py IS LOOKED FOR IN THE COMMIT, NOT IN THE WORKING TREE
    def commit_git_func(arg_list_in):
        if arg_list_in[0] == "cat-file":
            if arg_list_in[-1].startswith(FAKE_COMMIT_STR + ":experiments/only_on_branch/"):
                return ""
            raise subprocess.CalledProcessError(1, ["git"] + arg_list_in, output="")
        return FAKE_COMMIT_STR + "\n"
    branch_dict = run_queue.add_job_dict(path_dict, "experiments/only_on_branch", "fetched branch", commit_str_in=FAKE_COMMIT_STR,
                                         git_func_in=commit_git_func)
    assert branch_dict["commit"] == FAKE_COMMIT_STR
    try:
        run_queue.add_job_dict(path_dict, DESIGN_STR, "not in that commit", commit_str_in=FAKE_COMMIT_STR, git_func_in=commit_git_func)
        raise AssertionError("a commit without the design was queued")
    except ValueError as error:
        assert "no design.py in commit" in str(error)
    passed("index failure: the job filed once with no claim (no resume, one email), the row appended once by the next pass, "
           "an old record left alone; add --commit checks the commit's own design.py")

# FUNCTION: THE RUN COMMIT TAKES THE JUDGE FROM MAIN AND THE DESIGN FROM THE JOB
def test_queue_judge_from_main_run_commit():
    """
    In a throwaway repository: the run commit has main's so/ and the branch's experiments/ (even though main moved on
    after the branch point), the same pair always gives the same commit, a job commit that changes anything outside
    experiments/, holds a link, or has no experiments/ is refused, a full queue run executes the script of the
    judge in a clean worktree with no secret variables, refs/runs/<run id> keeps the run commit, and the worktree is
    removed.

    Returns:
        None
    """
    repo_dict = make_judge_test_repo()
    git_func, commit_dict = repo_dict["git"], repo_dict["commit"]
    run_commit_str = run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict["design"], git_func)
    assert git_func(["show", f"{run_commit_str}:so/helper.py"]).strip() == "judge v2"
    assert git_func(["show", f"{run_commit_str}:experiments/exp_a/design.py"]).strip() == "design v2"
    assert git_func(["show", f"{run_commit_str}:experiments/exp_b/design.py"]).strip() == "design b"
    assert git_func(["rev-parse", f"{run_commit_str}^@"]).split() == [commit_dict["judge2"], commit_dict["design"]]
    assert run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict["design"], git_func) == run_commit_str
    run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict["unicode_ok"], git_func)
    for key_str, fragment_str in [("bad_outside", "outside experiments/"), ("bad_link", "symbolic link"), ("bad_none", "no experiments/"),
                                  ("unicode_outside", "outside experiments/")]:
        try:
            run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict[key_str], git_func)
            raise AssertionError(f"{key_str} was accepted")
        except ValueError as error:
            assert fragment_str in str(error), (key_str, str(error))
    same_commit_str = run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict["judge2"], git_func)
    assert git_func(["rev-parse", f"{same_commit_str}^@"]).split() == [commit_dict["judge2"]]
    # THE JUDGE COMMIT OF A NEW JOB: THE LOCAL REF refs/deployed, NO FETCH; THE REF CAN BE CHANGED
    call_list = []
    def fake_git_func(arg_list_in, **kwarg_dict_in):
        call_list.append(list(arg_list_in))
        return FAKE_JUDGE_STR + "\n"
    assert run_queue.get_judge_commit_str(fake_git_func) == FAKE_JUDGE_STR and call_list[-1][-1] == "refs/deployed^{commit}"
    assert not any(call[0] == "fetch" for call in call_list)
    os.environ["SO_QUEUE_JUDGE_REF"] = "refs/other"
    try:
        run_queue.get_judge_commit_str(fake_git_func)
    finally:
        os.environ.pop("SO_QUEUE_JUDGE_REF", None)
    assert call_list[-1][-1] == "refs/other^{commit}"
    # A MERGE TO main WITHOUT A DEPLOY CHANGES NO JUDGE: main IS AT judge2, refs/deployed AT judge1
    try:
        run_queue.get_judge_commit_str(git_func)
        raise AssertionError("a judge resolved before anything was deployed")
    except run_queue.NoDeployedJudgeError:
        pass
    assert run_queue.get_deployed_commit_str(git_func) == ""
    git_func(["update-ref", "refs/deployed", commit_dict["judge1"]])
    assert git_func(["rev-parse", "main"]).strip() == commit_dict["judge2"]
    assert run_queue.get_judge_commit_str(git_func) == commit_dict["judge1"]
    assert run_queue.get_deployed_commit_str(git_func) == commit_dict["judge1"]
    git_func(["update-ref", "refs/deployed", commit_dict["judge2"]])
    assert run_queue.get_judge_commit_str(git_func) == commit_dict["judge2"]
    # A FULL QUEUE RUN WITH THE REAL SCRIPT ENTRY: JOB FILE -> VALIDATION -> CLAIM -> RUN COMMIT -> WORKTREE -> PROCESS
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    # (THE JOB CHANGES exp_a ONLY: SINCE B9 PART 2a THE QUEUE REFUSES A JOB WHOSE OTHER EXPERIMENT FOLDERS DIFFER FROM THE
    # JUDGE'S, AS commit_dict["design"] DOES WITH exp_b; test_queue_stale_job_refused)
    run_commit_str = run_queue.make_composite_commit_str(commit_dict["judge2"], commit_dict["design_a"], git_func,
                                                         design_str_in="experiments/exp_a")
    job_dict = get_valid_job_dict("00000b", {"design": "experiments/exp_a", "commit": commit_dict["design_a"]})
    run_queue.write_job_file(os.path.join(path_dict["pending"], f"{job_dict['job_id']}.json"), job_dict)
    worktree_root_str = tempfile.mkdtemp(prefix="so_worktrees_")
    environment_update_dict = {"SO_QUEUE_WORKTREE_ROOT": worktree_root_str, "SO_TEST_RUNS_PATH": path_dict["runs"],
                               "SO_SMTP_PASSWORD": "hunter2"}
    os.environ.update(environment_update_dict)
    try:
        result_list = run_queue.run_queue_list(
            path_dict, lambda job_in, run_id_in, log_in: run_queue.run_development_process_dict(job_in, run_id_in, log_in, git_func),
            lambda *args_in: {"sent_bool": True, "detail": ""}, judge_func_in=lambda: commit_dict["judge2"], git_func_in=git_func)
    finally:
        for name_str in environment_update_dict:
            os.environ.pop(name_str, None)
    assert len(result_list) == 1 and result_list[0]["status"] == "done", result_list
    log_str = Path(result_list[0]["log"]).read_text(encoding="utf-8")
    assert "secret_visible False" in log_str and "judge judge v2" in log_str and "design design v2" in log_str, log_str
    assert f"head {run_commit_str}" in log_str and "dirty ''" in log_str, log_str
    assert result_list[0]["run_commit"] == run_commit_str and result_list[0]["judge_commit"] == commit_dict["judge2"]
    assert git_func(["rev-parse", f"refs/runs/{result_list[0]['run_id']}"]).strip() == run_commit_str
    assert not os.listdir(worktree_root_str) and not os.listdir(path_dict["running"])
    assert len(result_list[0]["judge_hash_before"]) == 64 and result_list[0]["judge_hash_after"] == result_list[0]["judge_hash_before"]
    assert result_list[0]["judge_problem"] is None
    # DESIGN CODE THAT CHANGES A JUDGE FILE DURING THE RUN: THE RUN IS FILED AS FAILED, WITH THE REASON
    tamper_job_dict = get_valid_job_dict("00000c", {"design": "experiments/exp_a", "commit": commit_dict["design_a"]})
    run_queue.write_job_file(os.path.join(path_dict["pending"], f"{tamper_job_dict['job_id']}.json"), tamper_job_dict)
    environment_update_dict = {"SO_QUEUE_WORKTREE_ROOT": worktree_root_str, "SO_TEST_RUNS_PATH": path_dict["runs"],
                               "SO_TEST_TAMPER": "1"}
    os.environ.update(environment_update_dict)
    try:
        tamper_list = run_queue.run_queue_list(
            path_dict, lambda job_in, run_id_in, log_in: run_queue.run_development_process_dict(job_in, run_id_in, log_in, git_func),
            lambda *args_in: {"sent_bool": True, "detail": ""}, judge_func_in=lambda: commit_dict["judge2"], git_func_in=git_func)
    finally:
        for name_str in environment_update_dict:
            os.environ.pop(name_str, None)
    assert len(tamper_list) == 1 and tamper_list[0]["status"] == "failed", tamper_list
    assert "judge changed during the run" in tamper_list[0]["judge_problem"], tamper_list[0]
    assert tamper_list[0]["judge_hash_after"] != tamper_list[0]["judge_hash_before"]
    assert any("judge changed" in line_str for line_str in tamper_list[0]["log_tail"])
    # THE REPORT'S JUDGE MUST MATCH TOO; NOTHING MEASURED, NOTHING COMPARED
    same_str = "a" * 64
    assert run_queue.get_judge_problem_str({"judge_hash_before": same_str, "judge_hash_after": same_str}, same_str) == ""
    assert "report judge" in run_queue.get_judge_problem_str({"judge_hash_before": same_str, "judge_hash_after": same_str}, "b" * 64)
    assert run_queue.get_judge_problem_str({}, "b" * 64) == ""
    passed("judge hash before and after every run (a design that changes a judge file fails the run; the report's hash "
           "must match)")
    passed("judge = the deployed commit (refs/deployed, not main: a merge without a deploy changes nothing; run commit = "
           "the judge's tree + the job's experiments/, deterministic, parents kept by refs/runs; "
           "outside changes, links and missing experiments/ refused; clean worktree, no secrets, removed afterwards)")


# FUNCTION: WITHOUT A DEPLOYED JUDGE NO JOB STARTS; EACH PASS FETCHES BEFORE IT VALIDATES
def test_queue_waits_for_deployed_judge():
    """
    Returns:
        None
    """
    # A PENDING JOB, NO DEPLOYED JUDGE: IT STAYS PENDING, NOTHING IS CLAIMED OR RUN
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    job_dict = get_valid_job_dict("00000d")
    run_queue.write_job_file(os.path.join(path_dict["pending"], f"{job_dict['job_id']}.json"), job_dict)
    def no_judge_func():
        raise run_queue.NoDeployedJudgeError("no deployed judge (test)")
    run_list = []
    result_list = run_fake_queue_list(path_dict, lambda *args_in: run_list.append(args_in), lambda *args_in: None,
                                      judge_func_in=no_judge_func)
    assert result_list == [] and run_list == []
    assert os.listdir(path_dict["pending"]) == [f"{job_dict['job_id']}.json"] and not os.listdir(path_dict["running"])
    state_dict = run_queue.read_json(path_dict["state"])
    assert "deployed_commit" in state_dict and state_dict["pending_count"] == 1
    # ONCE DEPLOYED, THE SAME JOB RUNS UNDER THAT JUDGE; THE FETCH COMES BEFORE THE FIRST EXISTENCE CHECK
    call_list = []
    def recording_git_func(arg_list_in, **kwarg_dict_in):
        call_list.append(list(arg_list_in))
        return ""
    def fake_run_func(job_in, run_id_in, log_in):
        Path(log_in).write_text("ok\n", encoding="utf-8")
        return {"return_code": 1, "log_line_list": ["ok"], "timed_out_bool": False}
    result_list = run_fake_queue_list(path_dict, fake_run_func, lambda *args_in: {"sent_bool": False, "detail": ""},
                                      git_func_in=recording_git_func)
    assert len(result_list) == 1 and result_list[0]["judge_commit"] == FAKE_JUDGE_STR
    first_fetch_int = next(index for index, call in enumerate(call_list) if call[0] == "fetch")
    first_check_int = next(index for index, call in enumerate(call_list) if call[0] == "cat-file")
    assert first_fetch_int < first_check_int, call_list
    passed("no deployed judge: pending jobs wait, nothing is claimed; after a deploy the job runs under it; each pass "
           "fetches origin before it validates pending files")


# FUNCTION: A REPLACE BLOCKED FOR A MOMENT IS RETRIED; ONE FAILED WATCH LOOP DOES NOT STOP THE WATCH (R3)
def test_queue_windows_robustness():
    """
    Returns:
        None
    """
    # os.replace FAILS TWICE WITH PermissionError (A READER HOLDS THE FILE), THEN WORKS
    target_str = os.path.join(tempfile.mkdtemp(prefix="so_replace_"), "state.json")
    real_replace = os.replace
    fail_list = [PermissionError("held by a reader"), PermissionError("held by a reader")]
    def flaky_replace(source_in, target_in):
        if fail_list:
            raise fail_list.pop(0)
        return real_replace(source_in, target_in)
    old_seconds = run_queue.REPLACE_RETRY_SECONDS
    run_queue.os.replace, run_queue.REPLACE_RETRY_SECONDS = flaky_replace, 0.0
    try:
        run_queue.write_json_atomic(target_str, {"a": 1})
        assert run_queue.read_json(target_str) == {"a": 1} and not fail_list
        # ALWAYS BLOCKED: IT RAISES AFTER THE RETRIES AND LEAVES NO TEMPORARY FILE
        def blocked_replace(source_in, target_in):
            raise PermissionError("held")
        run_queue.os.replace = blocked_replace
        try:
            run_queue.write_json_atomic(target_str, {"a": 2})
            raise AssertionError("a permanently blocked replace was accepted")
        except PermissionError:
            pass
        assert os.listdir(os.path.dirname(target_str)) == ["state.json"]
    finally:
        run_queue.os.replace, run_queue.REPLACE_RETRY_SECONDS = real_replace, old_seconds
    # THE WATCH: THE FIRST LOOP RAISES, THE SECOND RUNS THE JOB
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    job_dict = get_valid_job_dict("00000e")
    run_queue.write_job_file(os.path.join(path_dict["pending"], f"{job_dict['job_id']}.json"), job_dict)
    real_run_queue_list = run_queue.run_queue_list
    call_list = []
    def flaky_run_queue_list(*arg_tuple_in, **kwarg_dict_in):
        call_list.append(1)
        if len(call_list) == 1:
            raise OSError("a locked file (test)")
        return real_run_queue_list(*arg_tuple_in, **kwarg_dict_in)
    def fake_run_func(job_in, run_id_in, log_in):
        Path(log_in).write_text("ok\n", encoding="utf-8")
        return {"return_code": 1, "log_line_list": ["ok"], "timed_out_bool": False}
    run_queue.run_queue_list = flaky_run_queue_list
    try:
        job_count_int = run_queue.watch_queue(path_dict, 0, 2, fake_run_func, lambda *args_in: {"sent_bool": False, "detail": ""},
                                              judge_func_in=lambda: FAKE_JUDGE_STR, git_func_in=fake_accepting_git_func,
                                              prepare_func_in=lambda job_in: FAKE_RUN_COMMIT_STR)
    finally:
        run_queue.run_queue_list = real_run_queue_list
    assert len(call_list) == 2 and job_count_int == 1 and not os.listdir(path_dict["pending"])
    passed("Windows robustness: a replace blocked by a reader is retried (and fails cleanly when it never clears); "
           "a failed watch loop is logged and the next loop runs the job")


# FUNCTION: THE TAIL-CHECK SCRIPT REPRODUCES THE BASELINE'S RANDOM DRAWS (R3, AUDIT S4)
def test_random_timing_tail_script():
    """
    Returns:
        None
    """
    # SYNTHETIC BARS, AN EXPOSURE PATH WITH A FEW CASH SPELLS, THE REFEREE'S OWN BASELINE AS THE REFERENCE
    import numpy as np
    import pandas as pd
    import check_random_timing_tail as tail_script
    from so.core.trade_execution import get_ohlcv_array_dict
    from so.runner.baselines import get_runner_baseline_dict, get_random_timing_seed_list
    from synthetic_data import get_synthetic_ohlcv_pdf
    ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2010-06-01", "2010-08-31", seed_in=7))
    session_list = list(ohlcv_array_dict["session_date_list"])
    date1, date2 = session_list[0], session_list[-1]
    in_position_arr = np.ones(len(session_list), dtype=bool)
    in_position_arr[[5, 6, 7, 20, 21, 40, 41, 42, 43]] = False
    prior_only_dict = {"daily_equity_pdf": pd.DataFrame({"in_position": in_position_arr}), "metric_dict": {"total_return": 0.01}}
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, prior_only_dict, seed_count_int_in=6,
                                             realized_exposure_bool_in=True)
    exposure_arr = in_position_arr.astype(float)
    exposure_arr[-1] = np.nan
    seed_list = get_random_timing_seed_list(6)
    script_list = tail_script.get_draw_return_list(seed_list, ohlcv_array_dict, date1, date2, exposure_arr, 1)
    assert np.allclose(script_list, baseline_dict["random_timing_return_list"], rtol=0, atol=1e-12)
    pool_list = tail_script.get_draw_return_list(seed_list, ohlcv_array_dict, date1, date2, exposure_arr, 2)
    assert np.allclose(pool_list, script_list, rtol=0, atol=1e-12)
    # THE SUMMARY: A NORMAL SAMPLE GIVES ABOUT THE EXPECTED EXCEEDANCES; A HEAVY RIGHT TAIL GIVES MANY MORE
    rng = np.random.default_rng(1)
    normal_dict = tail_script.get_tail_summary_dict(list(rng.normal(0.0, 1.0, 20000)), 0.5, 20)
    assert normal_dict["draws_at_or_above_critical"] <= 1.5 * normal_dict["draws_at_or_above_critical_expected"] + 10
    heavy_dict = tail_script.get_tail_summary_dict(list(rng.standard_t(2, 20000)), 0.5, 20)
    assert heavy_dict["draws_at_or_above_critical"] > 2 * heavy_dict["draws_at_or_above_critical_expected"]
    assert "Draws at or above it" in tail_script.get_tail_markdown_str("r", heavy_dict, {"registered_count": 6, "max_abs_difference": 0.0})
    passed("tail-check script: reproduces the referee's random-timing draws (in process and with worker processes); "
           "its summary flags a heavy right tail and not a normal one")


# FUNCTION: THE DEFLATED-SHARPE TAIL SCRIPT REPRODUCES THE DRAWS, COUNTS AS DESIGNED, AND REBUILDS ON THE REPORT'S BASIS
def test_deflated_sharpe_tail_script():
    """
    Returns:
        None
    """
    # THE SAME SYNTHETIC SETUP AS THE RANDOM-TIMING TAIL TEST
    import numpy as np
    import pandas as pd
    import check_deflated_sharpe_tail as dsr_script
    import check_random_timing_tail as tail_script
    from so.core.trade_execution import get_ohlcv_array_dict
    from so.core.reentry_simulation import get_buy_and_hold_result_dict
    from so.runner.baselines import get_runner_baseline_dict, get_random_timing_seed_list
    from so.runner.verdict import get_equity_daily_return_pdf
    from so.runner.total_return import TOTAL_RETURN_BASIS_STR, PRICE_ONLY_BASIS_STR
    from synthetic_data import get_synthetic_ohlcv_pdf
    ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2010-01-04", "2010-12-31", seed_in=7))
    session_list = list(ohlcv_array_dict["session_date_list"])
    date1, date2 = session_list[0], session_list[-1]
    in_position_arr = np.ones(len(session_list), dtype=bool)
    in_position_arr[[5, 6, 7, 60, 61, 140, 141, 142, 143, 200]] = False
    prior_only_dict = {"daily_equity_pdf": pd.DataFrame({"in_position": in_position_arr}), "metric_dict": {"total_return": 0.01}}
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, prior_only_dict, seed_count_int_in=4,
                                             realized_exposure_bool_in=True)
    exposure_arr = in_position_arr.astype(float)
    exposure_arr[-1] = np.nan
    buy_hold_return_pdf = get_equity_daily_return_pdf(get_buy_and_hold_result_dict(ohlcv_array_dict, date1, date2)["daily_equity_pdf"])
    seed_list = get_random_timing_seed_list(4)
    draw_list = dsr_script.get_draw_tuple_list(seed_list, ohlcv_array_dict, date1, date2, exposure_arr, buy_hold_return_pdf, 1)
    assert np.allclose([draw[0] for draw in draw_list], baseline_dict["random_timing_return_list"], rtol=0, atol=1e-12)
    assert all(len(draw[1]) == 4 for draw in draw_list)
    pool_list = dsr_script.get_draw_tuple_list(seed_list, ohlcv_array_dict, date1, date2, exposure_arr, buy_hold_return_pdf, 2)
    assert np.allclose(np.asarray([draw[1] for draw in pool_list]), np.asarray([draw[1] for draw in draw_list]), rtol=0, atol=1e-12)
    # THE COUNT: AT N = 1 THE DSR IS THE PROBABILISTIC SHARPE RATIO, SO NORMAL NOISE PASSES ABOUT 5% OF THE TIME; A LARGE
    # COMMON HANDICAP STOPS EVERY RAW DRAW BUT NOT THE CENTERED ONES
    rng = np.random.default_rng(3)
    noise_matrix = rng.normal(0.0, 0.05, (4000, 80))
    count_dict = dsr_script.get_count_dict(noise_matrix - 0.05, 1.0 / 80, 1, 0.05)
    assert count_dict["expected_count"] == 200.0 and count_dict["raw_count"] == 0
    assert 100 <= count_dict["centered_count"] <= 400, count_dict
    # THE REPORT'S BASIS: A REPORT WITHOUT ONE (BEFORE R4b) IS REBUILT ON PRICE RETURNS; A TOTAL-RETURN REPORT ON THE BUNDLE AS IT IS
    scheduled_dict = {**ohlcv_array_dict, "dividend_per_share_arr": np.full(len(session_list), 0.1),
                      "cash_growth_arr": np.full(len(session_list), 0.0001), "total_return_basis_str": TOTAL_RETURN_BASIS_STR}
    old_dict, old_basis_str = tail_script.get_report_basis_bundle_dict(scheduled_dict, {})
    assert old_basis_str == PRICE_ONLY_BASIS_STR and not old_dict["dividend_per_share_arr"].any() and not old_dict["cash_growth_arr"].any()
    new_dict, new_basis_str = tail_script.get_report_basis_bundle_dict(scheduled_dict, {"return_basis_str": TOTAL_RETURN_BASIS_STR})
    assert new_basis_str == TOTAL_RETURN_BASIS_STR and new_dict is scheduled_dict
    markdown_str = dsr_script.get_markdown_str("r", {"return_basis_str": "price_only", "draw_count": 4000, "quarter_count": 80,
                                                     "rebuilt_return": 0.1, "registered_count": 100, "max_abs_difference": 0.0,
                                                     "report_dsr": 0.01, "report_design_count": 1, "trial_sharpe_variance": 0.0125,
                                                     "trial_sharpe_variance_source_str": "null_1_over_T", "count_list": [count_dict]})
    assert "centered / expected" in markdown_str
    passed("deflated-Sharpe tail script: reproduces the referee's draws (in process and with workers); at N = 1 normal noise "
           "passes about 5%; centering removes a common handicap; old reports are rebuilt on price returns")


# FUNCTION: AN OLD run_index.csv IS BROUGHT TO THE CURRENT COLUMNS BEFORE THE NEXT APPEND
def test_queue_run_index_upgrade():
    """
    The append refuses a header that differs from the column list, so a new column would stop every append to an
    existing index. The runner rewrites an index that only lacks columns (keeping a copy) and leaves other files alone.

    Returns:
        None
    """
    import pandas as pd
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    assert run_queue.upgrade_run_index_file(path_dict) is False
    old_column_list = [name_str for name_str in run_queue.RUN_INDEX_COLUMN_LIST if name_str not in ("judge_hash", "judge_commit", "run_commit")]
    pd.DataFrame([{name_str: f"v_{name_str}" for name_str in old_column_list}]).to_csv(path_dict["run_index"], index=False)
    assert run_queue.upgrade_run_index_file(path_dict) is True
    upgraded_pdf = pd.read_csv(path_dict["run_index"], dtype=str, keep_default_na=False)
    assert list(upgraded_pdf.columns) == run_queue.RUN_INDEX_COLUMN_LIST
    assert upgraded_pdf.loc[0, "run_id"] == "v_run_id" and upgraded_pdf.loc[0, "judge_commit"] == ""
    assert len([name_str for name_str in os.listdir(zone_str) if name_str.startswith("run_index.csv.before_")]) == 1
    assert run_queue.upgrade_run_index_file(path_dict) is False
    run_queue.append_run_index_row(path_dict, {"run_id": "run_new", "job_id": "job_new", "design": DESIGN_STR, "status": "done",
                                               "judge_commit": FAKE_JUDGE_STR})
    final_pdf = pd.read_csv(path_dict["run_index"], dtype=str, keep_default_na=False)
    assert list(final_pdf["run_id"]) == ["v_run_id", "run_new"] and final_pdf.loc[1, "judge_commit"] == FAKE_JUDGE_STR
    # A FILE WITH A COLUMN THE LIST DOES NOT KNOW IS NOT TOUCHED
    other_str = os.path.join(tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"]), "run_index.csv")
    Path(other_str).write_text("run_id,mystery\nx,y\n", encoding="utf-8")
    assert run_queue.upgrade_run_index_file({"run_index": other_str}) is False
    assert Path(other_str).read_text(encoding="utf-8") == "run_id,mystery\nx,y\n"
    passed("run index upgrade (missing columns added with a copy of the old file, unknown columns left alone, appends work afterwards)")


# FUNCTION: ONE EMAIL PER FINISHED RUN, WITH THE NUMBERS BEHIND THE VERDICT
def test_run_email_content():
    """
    A negative and a positive run both get an email; the body carries the verdict, failed parts, returns, the number
    of designs tried, the judge hash, the commits and the paths; a missing number reads "n/a".

    Returns:
        None
    """
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    Path(path_dict["runs"], "run_p").mkdir()
    Path(path_dict["runs"], "run_p", "report.json").write_text(json.dumps({
        "return_dict": {"strategy_total_return": 0.1234, "buy_hold_total_return": 0.05},
        "multiple_testing_dict": {"design_count": 12}, "judge_hash_str": "abcdef0123456789abcdef"}), encoding="utf-8")
    result_dict = {"run_id": "run_p", "design": DESIGN_STR, "note": "why", "commit": FAKE_COMMIT_STR, "judge_commit": FAKE_JUDGE_STR,
                   "run_commit": FAKE_RUN_COMMIT_STR, "log": "L.log", "results_row": "| row |"}
    negative_dict = {"verdict": {"label": "fail", "email_worthy": False, "failed_list": ["return", "baselines"], "look_ahead": "pass"}}
    subject_str, body_str = run_queue.get_finished_run_email_tuple(path_dict, result_dict, negative_dict)
    assert subject_str == "Stock Overflow: FAIL - exp13_e1m1_robustness"
    assert "Verdict fail" in body_str
    for fragment_str in ["Run run_p", "Failed parts return, baselines", "Look-ahead check pass", "Total return +12.34% vs buy-and-hold +5.00%",
                         "Designs tried (the multiple-testing N) 12", "Judge hash abcdef0123456789", f"run {FAKE_RUN_COMMIT_STR}",
                         "report.md", "Log L.log", "| row |"]:
        assert fragment_str in body_str, (fragment_str, body_str)
    assert "audit" not in body_str and "pilot included" not in body_str         # A REPORT WITHOUT THE N SCOPE (BEFORE 2026-11-10)
    Path(path_dict["runs"], "run_s").mkdir()
    Path(path_dict["runs"], "run_s", "report.json").write_text(json.dumps({
        "multiple_testing_dict": {"design_count": 260, "design_count_scope_str": "pilot_included", "current_design_count": 18}}),
        encoding="utf-8")
    scope_body_str = run_queue.get_finished_run_email_tuple(path_dict, {**result_dict, "run_id": "run_s"}, negative_dict)[1]
    assert "Designs tried (the multiple-testing N) 260 (pilot included; 18 in the trial log)" in scope_body_str, scope_body_str
    positive_dict = {"verdict": {"label": "pass", "email_worthy": True, "failed_list": [], "look_ahead": "pass"}}
    subject_str, body_str = run_queue.get_finished_run_email_tuple(path_dict, result_dict, positive_dict)
    assert subject_str == "Stock Overflow: PASS, audit pending - exp13_e1m1_robustness"
    assert "Failed parts none" in body_str and "not rejected" in body_str
    subject_str, body_str = run_queue.get_finished_run_email_tuple(path_dict, {**result_dict, "run_id": "run_none"}, negative_dict)
    assert "Total return n/a vs buy-and-hold n/a" in body_str and "Judge hash n/a" in body_str
    assert "\n" not in run_queue.get_finished_run_email_tuple(
        path_dict, result_dict, {"verdict": {"label": "a\nBcc: x@y", "failed_list": []}})[0]
    passed("run email (one per finished run: verdict, failed parts, returns, N, judge hash, commits, paths; PASS subject; no header injection)")


# FUNCTION: THE KILL SWITCH STOPS NEW WORK AND FAILS CLOSED
def test_queue_kill_switch():
    """
    While the STOP file exists no job starts and an interrupted job is not resumed (its counters stay); the running job
    is not touched; removing the file lets the work go on. An unreadable flag counts as set, a missing one (or a missing
    control folder) does not.

    Returns:
        None
    """
    control_str = tempfile.mkdtemp(prefix="so_control_")
    flag_str = os.path.join(control_str, "control", "STOP")
    os.environ["SO_STOP_FLAG_PATH"] = flag_str
    try:
        zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
        path_dict = run_queue.get_queue_path_dict(zone_str)
        run_queue.make_runner_folder_list(path_dict)
        assert path_dict["stop_flag"] == flag_str and run_queue.get_stop_flag_bool(path_dict) is False
        sent_list = []
        send_func = lambda *args_in: sent_list.append(args_in[2]) or {"sent_bool": True, "detail": ""}
        pending_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "waits", git_func_in=CLEAN_GIT_FUNC)
        crashed_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "crashed", git_func_in=CLEAN_GIT_FUNC)
        run_queue.claim_job_dict(path_dict, crashed_dict, lambda: FAKE_JUDGE_STR)
        running_path_str = os.path.join(path_dict["running"], f"{crashed_dict['job_id']}.json")
        running_before_str = Path(running_path_str).read_text(encoding="utf-8")
        # SET: NOTHING STARTS, NOTHING IS TOUCHED, THE STATE SAYS SO
        os.makedirs(os.path.dirname(flag_str))
        Path(flag_str).write_text("stop", encoding="utf-8")
        assert run_queue.get_stop_flag_bool(path_dict) is True
        called_list = []
        def run_func(job_dict_in, run_id_str_in, log_path_str_in):
            called_list.append(job_dict_in["note"])
            return get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
        assert run_fake_queue_list(path_dict, run_func, send_func) == [] and called_list == []
        assert Path(running_path_str).read_text(encoding="utf-8") == running_before_str
        assert os.path.isfile(os.path.join(path_dict["pending"], f"{pending_dict['job_id']}.json"))
        assert run_queue.read_json(path_dict["state"])["stopped"] is True
        assert run_queue.watch_queue(path_dict, 0, 2, run_func, send_func, judge_func_in=lambda: FAKE_JUDGE_STR,
                                     git_func_in=fake_accepting_git_func, prepare_func_in=lambda job_in: FAKE_RUN_COMMIT_STR) == 0
        assert called_list == [] and run_queue.read_json(path_dict["state"])["stopped"] is True
        # THE IDLE LOOP UNDER STOP WRITES NOTHING (R4d, 2026-11-12): A RESET MOVES state.json AND FOLDERS; THEY STAY GONE
        import shutil as shutil_module
        os.remove(path_dict["state"])
        shutil_module.rmtree(path_dict["outbox"], ignore_errors=True)
        run_queue.watch_queue(path_dict, 0, 2, run_func, send_func, judge_func_in=lambda: FAKE_JUDGE_STR,
                              git_func_in=fake_accepting_git_func, prepare_func_in=lambda job_in: FAKE_RUN_COMMIT_STR)
        assert not os.path.exists(path_dict["state"]) and not os.path.exists(path_dict["outbox"]) and called_list == []
        # REMOVED: THE INTERRUPTED JOB RESUMES FIRST, THEN THE PENDING ONE
        os.remove(flag_str)
        result_list = run_fake_queue_list(path_dict, run_func, send_func)
        assert called_list == ["crashed", "waits"] and [result["status"] for result in result_list] == ["done", "done"]
        assert run_queue.read_json(path_dict["state"])["stopped"] is False
        # FAILS CLOSED: A FLAG THAT CANNOT BE CHECKED COUNTS AS SET
        real_stat_func = os.stat
        def denying_stat_func(path_in, *args_in, **kwarg_dict_in):
            if str(path_in) == flag_str:
                raise PermissionError(13, "Access is denied")
            return real_stat_func(path_in, *args_in, **kwarg_dict_in)
        os.stat = denying_stat_func
        try:
            assert run_queue.get_stop_flag_bool(path_dict) is True
        finally:
            os.stat = real_stat_func
        assert run_queue.get_stop_flag_bool({"stop_flag": os.path.join(control_str, "no_such_folder", "STOP")}) is False
        assert run_queue.get_stop_flag_bool({"stop_flag": ""}) is False and run_queue.get_stop_flag_bool({}) is False
    finally:
        os.environ.pop("SO_STOP_FLAG_PATH", None)
    # THE DEFAULT PLACE IS <SO_DATA_PATH>/control/STOP
    assert run_queue.get_stop_flag_path_str() == os.path.join(os.environ["SO_DATA_PATH"], "control", "STOP")
    passed("kill switch (no job starts or resumes while STOP exists, state says stopped, the idle loop writes nothing, work resumes after removal, unreadable flag counts as set)")


# CLASS: A FAKE REGISTRY FOR THE WINDOWS UPDATE GUARD
class FakeRegistryReader:
    """values: name -> value (a missing name raises FileNotFoundError); keys: existing restart keys; error: raised by
    every read when set."""

    def __init__(self, value_dict_in, key_set_in=None, error_in=None):
        self.value_dict = dict(value_dict_in)
        self.key_set = set(key_set_in or [])
        self.error = error_in

    def get_value(self, key_str_in, name_str_in):
        if self.error is not None:
            raise self.error
        if name_str_in not in self.value_dict:
            raise FileNotFoundError(name_str_in)
        return self.value_dict[name_str_in]

    def has_key(self, key_str_in):
        if self.error is not None:
            raise self.error
        return key_str_in in self.key_set


# FUNCTION: THE WINDOWS UPDATE GUARD (2026-11-11)
def test_queue_windows_update_guard():
    """
    The guard is safe only with every pause value readable, at least 3 days left on the earliest one, and no pending
    restart; anything unreadable is not safe; off Windows it is not applicable. add refuses while it is not safe; the
    runner starts and resumes no job; the watch emails once per reason and state.json shows the guard.

    Returns:
        None
    """
    # THE GUARD ITSELF, WITH FAKE READERS (THE FORMAT OF nicodesktop ON 2026-11-11)
    import datetime as datetime_module
    now_utc = datetime_module.datetime(2026, 11, 11, 14, 0, tzinfo=datetime_module.timezone.utc)
    paused_dict = {name_str: "2026-11-30T13:59:06Z" for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST}
    safe_dict = run_queue.get_update_guard_dict(FakeRegistryReader(paused_dict), now_utc)
    assert safe_dict["safe_bool"] is True and safe_dict["pause_end_str"] == "2026-11-30T13:59:06+00:00"
    # 18.9994 DAYS, ROUNDED TO TWO DECIMALS = 19.0 (THE FIRST RUN ON nicodesktop USED < 19.0 AND FAILED, 2026-11-12)
    assert 18.9 < safe_dict["days_left"] <= 19.0
    late_now = datetime_module.datetime(2026, 11, 28, 0, 0, tzinfo=datetime_module.timezone.utc)
    late_dict = run_queue.get_update_guard_dict(FakeRegistryReader(paused_dict), late_now)
    assert late_dict["safe_bool"] is False and "ends 2026-11-30" in late_dict["reason_str"]
    early_dict = dict(paused_dict, PauseQualityUpdatesEndTime="2026-11-12T00:00:00Z")
    assert run_queue.get_update_guard_dict(FakeRegistryReader(early_dict), now_utc)["safe_bool"] is False
    missing_dict = {key_str: value for key_str, value in paused_dict.items() if key_str != "PauseUpdatesExpiryTime"}
    missing_guard = run_queue.get_update_guard_dict(FakeRegistryReader(missing_dict), now_utc)
    assert missing_guard["safe_bool"] is False and "not paused" in missing_guard["reason_str"]
    restart_reader = FakeRegistryReader(paused_dict, {run_queue.UPDATE_RESTART_KEY_LIST[0]})
    restart_dict = run_queue.get_update_guard_dict(restart_reader, now_utc)
    assert restart_dict["safe_bool"] is False and "restart is pending" in restart_dict["reason_str"]
    denied_dict = run_queue.get_update_guard_dict(FakeRegistryReader(paused_dict, error_in=PermissionError(13, "denied")), now_utc)
    assert denied_dict["safe_bool"] is False and "cannot read" in denied_dict["reason_str"]
    garbled_dict = run_queue.get_update_guard_dict(FakeRegistryReader(dict(paused_dict, PauseUpdatesExpiryTime="soon")), now_utc)
    assert garbled_dict["safe_bool"] is False and "cannot read" in garbled_dict["reason_str"]
    no_zone_dict = run_queue.get_update_guard_dict(FakeRegistryReader(dict(paused_dict, PauseUpdatesExpiryTime="2026-11-30T13:59:06")), now_utc)
    assert no_zone_dict["safe_bool"] is False
    # OFF WINDOWS (2026-11-23): LINUX READS THE HOST STATUS FILE (test_queue_host_status_guard), ANY OTHER PLATFORM IS NOT SAFE
    missing_status_str = os.path.join(tempfile.mkdtemp(prefix="so_status_", dir=os.environ["SO_DATA_PATH"]), "host_status.json")
    linux_dict = run_queue.get_update_guard_dict(platform_str_in="linux", status_path_str_in=missing_status_str)
    assert linux_dict["safe_bool"] is False and "missing" in linux_dict["reason_str"], linux_dict
    other_dict = run_queue.get_update_guard_dict(platform_str_in="darwin")
    assert other_dict["safe_bool"] is False and "darwin" in other_dict["reason_str"], other_dict
    win_dict = run_queue.get_update_guard_dict(platform_str_in="win32")
    assert win_dict["safe_bool"] is False and "win32" in win_dict["reason_str"], win_dict
    # A GUARD THAT CRASHES IS NOT SAFE
    def crashing_guard_func():
        raise RuntimeError("boom")
    run_queue.UPDATE_GUARD_FUNC = crashing_guard_func
    try:
        assert run_queue.get_checked_update_guard_dict()["safe_bool"] is False
    finally:
        run_queue.UPDATE_GUARD_FUNC = SAFE_UPDATE_GUARD_FUNC
    # THE QUEUE: add REFUSES, THE RUNNER WAITS, THE WATCH EMAILS ONCE, THE STATE SHOWS IT
    zone_str = tempfile.mkdtemp(prefix="so_zone_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    pending_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "waits", git_func_in=CLEAN_GIT_FUNC)
    unsafe_dict = {"safe_bool": False, "reason_str": "the Windows Update pause ends 2026-11-30T13:59:06+00:00 (1.0 days; at least 3 needed)",
                   "pause_end_str": None, "days_left": 1.0}
    run_queue.UPDATE_GUARD_FUNC = lambda: dict(unsafe_dict)
    try:
        try:
            run_queue.add_job_dict(path_dict, DESIGN_STR, "refused", git_func_in=CLEAN_GIT_FUNC)
            raise AssertionError("add accepted a job while the guard was not safe")
        except ValueError as error:
            assert "not adding the job" in str(error) and "Pause updates" in str(error)
        called_list, guard_mail_list = [], []
        def run_func(job_dict_in, run_id_str_in, log_path_str_in):
            called_list.append(job_dict_in["note"])
            return get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
        send_func = lambda *args_in: {"sent_bool": True, "detail": ""}
        assert run_fake_queue_list(path_dict, run_func, send_func) == [] and called_list == []
        assert os.path.isfile(os.path.join(path_dict["pending"], f"{pending_dict['job_id']}.json"))
        state_dict = run_queue.read_json(path_dict["state"])
        assert state_dict["update_guard"] == {"safe_bool": False, "reason_str": unsafe_dict["reason_str"]}
        guard_send_func = lambda *args_in: guard_mail_list.append(args_in[2]) or {"sent_bool": True, "detail": ""}
        # THE DAYS LEFT CHANGE DURING THE WATCH, THE REASON DOES NOT: ONE EMAIL
        guard_call_list = []
        def changing_guard_func():
            guard_call_list.append(1)
            days_str = "1.0" if len(guard_call_list) <= 3 else "0.9"
            return dict(unsafe_dict, reason_str=unsafe_dict["reason_str"].replace("(1.0 days", f"({days_str} days"))
        run_queue.UPDATE_GUARD_FUNC = changing_guard_func
        assert run_queue.watch_queue(path_dict, 0, 4, run_func, send_func, judge_func_in=lambda: FAKE_JUDGE_STR,
                                     git_func_in=fake_accepting_git_func, prepare_func_in=lambda job_in: FAKE_RUN_COMMIT_STR,
                                     guard_send_func_in=guard_send_func) == 0
        assert len(guard_call_list) > 3, "the guard reason never changed during the watch"
        assert called_list == [] and len(guard_mail_list) == 1 and "Windows Update guard" in guard_mail_list[0]
    finally:
        run_queue.UPDATE_GUARD_FUNC = SAFE_UPDATE_GUARD_FUNC
    # SAFE AGAIN: THE JOB RUNS
    result_list = run_fake_queue_list(path_dict, run_func, send_func)
    assert called_list == ["waits"] and [result["status"] for result in result_list] == ["done"]
    assert run_queue.read_json(path_dict["state"])["update_guard"]["safe_bool"] is True
    passed("Windows Update guard (pause end, pending restart, unreadable or garbled values not safe; Linux without the host status file and other platforms not safe; add refuses, the runner waits, the watch emails once per reason)")


# THE RESTART KEYS AND PAUSE NAMES AS THE HOST WRITES THEM, AND A SAFE OBJECT AS THE RECEIVER STORES IT
def get_host_status_dict(**change_dict_in):
    """
    Args:
        **change_dict_in: Top-level replacements (received_utc included)

    Returns:
        dict: A host status object, paused until 2026-11-30T13:59:06Z, no restart, no error, received 2026-11-23T13:28:29Z
    """
    # THE FIRST GOOD RUN ON so-vm (2026-11-23), WITH THE HOST NAME AS THE WINDOWS WRITER SENDS IT
    status_dict = {"schema": "so-host-status/1", "host": "NICODESKTOP", "written_utc": "2026-11-23T13:28:27Z",
                   "restart_pending": {key_str: False for key_str in run_queue.UPDATE_RESTART_KEY_LIST},
                   "pause": {name_str: "2026-11-30T13:59:06Z" for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST},
                   "errors": [], "received_utc": "2026-11-23T13:28:29Z"}
    status_dict.update(change_dict_in)
    return status_dict


# FUNCTION: THE UPDATE GUARD ON LINUX READS THE HOST STATUS FILE (JUDGE PR FOR so-vm, 2026-11-23)
def test_queue_host_status_guard():
    """
    On Linux the guard reads <SO_DATA_PATH>/control/host_status/host_status.json and fails closed: missing, not JSON,
    too large, a key more or less, another host (any case of nicodesktop is accepted), a host read error, received more
    than 15 minutes ago or more than 1 minute ahead. A fresh, exact file goes through the Windows rules: safe with 7 days
    of pause, not safe with a pending restart, a null pause or a pause ending within 3 days.

    Returns:
        None
    """
    # A FOLDER AND A CLOCK 2 MINUTES AFTER THE FILE WAS RECEIVED
    import datetime as datetime_module
    folder_str = tempfile.mkdtemp(prefix="so_host_status_", dir=os.environ["SO_DATA_PATH"])
    status_path_str = os.path.join(folder_str, "host_status.json")
    now_utc = datetime_module.datetime(2026, 11, 23, 13, 30, 29, tzinfo=datetime_module.timezone.utc)

    def guard_dict(content_in, now_in=now_utc):
        with open(status_path_str, "wb") as status_file:
            status_file.write(content_in if isinstance(content_in, bytes)
                              else (json.dumps(content_in, sort_keys=True, indent=1) + "\n").encode("ascii"))
        return run_queue.get_update_guard_dict(platform_str_in="linux", now_utc_in=now_in, status_path_str_in=status_path_str)

    # THE DEFAULT PLACE
    assert run_queue.get_host_status_path_str() == os.path.join(os.environ["SO_DATA_PATH"], "control", "host_status",
                                                                "host_status.json")
    # SAFE: 7 DAYS OF PAUSE, NO RESTART; THE HOST NAME IN ANY CASE
    safe_dict = guard_dict(get_host_status_dict())
    assert safe_dict["safe_bool"] is True and safe_dict["pause_end_str"] == "2026-11-30T13:59:06+00:00", safe_dict
    assert guard_dict(get_host_status_dict(host="nicodesktop"))["safe_bool"] is True
    # 15 MINUTES OLD IS STILL FRESH, 15 MINUTES AND 1 SECOND IS STALE; 60 SECONDS AHEAD IS ACCEPTED, 61 IS NOT
    received_utc = datetime_module.datetime(2026, 11, 23, 13, 28, 29, tzinfo=datetime_module.timezone.utc)
    assert guard_dict(get_host_status_dict(), received_utc + datetime_module.timedelta(minutes=15))["safe_bool"] is True
    stale_dict = guard_dict(get_host_status_dict(), received_utc + datetime_module.timedelta(minutes=15, seconds=1))
    assert stale_dict["safe_bool"] is False and "stale" in stale_dict["reason_str"], stale_dict
    assert guard_dict(get_host_status_dict(), received_utc - datetime_module.timedelta(seconds=60))["safe_bool"] is True
    ahead_dict = guard_dict(get_host_status_dict(), received_utc - datetime_module.timedelta(seconds=61))
    assert ahead_dict["safe_bool"] is False and "future" in ahead_dict["reason_str"], ahead_dict
    # THE WINDOWS RULES ON THE HOST'S FACTS
    restart_dict = get_host_status_dict()
    restart_dict["restart_pending"][run_queue.UPDATE_RESTART_KEY_LIST[1]] = True
    restart_guard = guard_dict(restart_dict)
    assert restart_guard["safe_bool"] is False and "RebootPending" in restart_guard["reason_str"], restart_guard
    null_dict = get_host_status_dict()
    null_dict["pause"]["PauseQualityUpdatesEndTime"] = None
    null_guard = guard_dict(null_dict)
    assert null_guard["safe_bool"] is False and "not paused" in null_guard["reason_str"], null_guard
    # FRESH, BUT THE PAUSE ENDS IN LESS THAN 3 DAYS
    late_guard = guard_dict(get_host_status_dict(received_utc="2026-11-27T13:58:00Z"),
                            datetime_module.datetime(2026, 11, 27, 14, 0, tzinfo=datetime_module.timezone.utc))
    assert late_guard["safe_bool"] is False and "pause ends 2026-11-30" in late_guard["reason_str"], late_guard
    # REFUSED: ANOTHER HOST, A HOST ERROR, A MALFORMED OR MISSING received_utc, A KEY MORE, NOT JSON, TOO LARGE, MISSING
    for content, reason_part_str in [
            (get_host_status_dict(host="ci"), "from 'ci'"),
            (get_host_status_dict(host="check"), "from 'check'"),
            (get_host_status_dict(errors=["PauseUpdatesExpiryTime: access denied"]), "could not read"),
            (get_host_status_dict(received_utc="2026-11-23 13:28:29"), "malformed"),
            ({key_str: value for key_str, value in get_host_status_dict().items() if key_str != "received_utc"}, "received_utc"),
            (get_host_status_dict(extra=1), "malformed"),
            (get_host_status_dict(schema="so-host-status/2"), "malformed"),
            (b"{not json", "not ASCII JSON"),
            ("café".encode("utf-8"), "not ASCII JSON"),
            (b" " * (run_queue.HOST_STATUS_MAX_BYTES + 1), "more than")]:
        refused_dict = guard_dict(content)
        assert refused_dict["safe_bool"] is False and reason_part_str in refused_dict["reason_str"], (reason_part_str, refused_dict)
    os.remove(status_path_str)
    missing_dict = run_queue.get_update_guard_dict(platform_str_in="linux", now_utc_in=now_utc, status_path_str_in=status_path_str)
    assert missing_dict["safe_bool"] is False and "missing" in missing_dict["reason_str"], missing_dict
    no_root_dict = run_queue.get_update_guard_dict(platform_str_in="linux", now_utc_in=now_utc, status_path_str_in="")
    assert no_root_dict["safe_bool"] is False and "SO_DATA_PATH" in no_root_dict["reason_str"], no_root_dict
    passed("update guard on Linux (host status file: fresh and exact is read with the Windows rules; missing, stale, ahead, "
           "malformed, oversized, another host or a host error is not safe)")


# FUNCTION: THE JUDGE'S CHECK OF THE HOST STATUS OBJECT EQUALS THE RECEIVER'S (vm/host_status_receive.py)
def test_host_status_matches_receiver():
    """
    The receiver on so-vm and the guard in run_queue.py check the same object: the same restart keys, pause names,
    schema and limits, and on a set of good and bad samples both accept or both refuse.

    Returns:
        None
    """
    # LOAD THE RECEIVER FROM ITS FILE (A STAND-IN syslog WHERE PYTHON HAS NONE: WINDOWS; get_checked_dict DOES NOT LOG)
    import importlib.util
    import types
    stub_bool = False
    try:
        importlib.import_module("syslog")
    except ImportError:
        sys.modules["syslog"] = types.ModuleType("syslog")
        stub_bool = True
    try:
        spec = importlib.util.spec_from_file_location("so_host_status_receive",
                                                      os.path.join(WORKSPACE_PATH_STR, "vm", "host_status_receive.py"))
        receiver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(receiver)
    finally:
        if stub_bool:
            sys.modules.pop("syslog", None)
    # THE SAME LISTS AND LIMITS
    assert receiver.RESTART_KEY_LIST == run_queue.UPDATE_RESTART_KEY_LIST
    assert receiver.PAUSE_VALUE_LIST == run_queue.UPDATE_PAUSE_VALUE_LIST
    assert receiver.SCHEMA_STR == run_queue.HOST_STATUS_SCHEMA_STR and receiver.TOP_KEY_SET == run_queue.HOST_STATUS_KEY_SET
    assert receiver.MAX_ERROR_COUNT_INT == run_queue.HOST_STATUS_MAX_ERROR_COUNT
    assert receiver.MAX_ERROR_CHARS_INT == run_queue.HOST_STATUS_MAX_ERROR_CHARS
    assert receiver.MAX_BYTES_INT <= run_queue.HOST_STATUS_MAX_BYTES
    for pattern_name_str, judge_pattern in [("HOST_PATTERN", run_queue.HOST_STATUS_HOST_PATTERN),
                                            ("UTC_PATTERN", run_queue.HOST_STATUS_UTC_PATTERN),
                                            ("PAUSE_PATTERN", run_queue.HOST_STATUS_PAUSE_PATTERN)]:
        assert getattr(receiver, pattern_name_str).pattern == judge_pattern.pattern, pattern_name_str
    # THE SAME VERDICT ON EVERY SAMPLE (WHAT THE HOST SENDS: THE OBJECT WITHOUT received_utc)
    def sent_dict(**change_dict_in):
        status_dict = get_host_status_dict(**change_dict_in)
        status_dict.pop("received_utc")
        return status_dict
    restart_key_str = run_queue.UPDATE_RESTART_KEY_LIST[0]
    sample_list = [sent_dict(), sent_dict(host="ci"), sent_dict(errors=["x"]),
                   sent_dict(pause={name_str: None for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST}),
                   sent_dict(pause={name_str: "2026-11-30T13:59:06.1234567+03:00" for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST}),
                   sent_dict(restart_pending={key_str: True for key_str in run_queue.UPDATE_RESTART_KEY_LIST}),
                   # REFUSED BY BOTH
                   sent_dict(schema="so-host-status/2"), sent_dict(host="-bad"), sent_dict(host="a" * 64), sent_dict(host=1),
                   sent_dict(written_utc="2026-11-23T13:28:27"), sent_dict(written_utc="2026-11-23T13:28:27+00:00"),
                   sent_dict(restart_pending={restart_key_str: False}),
                   sent_dict(restart_pending={key_str: 0 for key_str in run_queue.UPDATE_RESTART_KEY_LIST}),
                   sent_dict(restart_pending={key_str: "false" for key_str in run_queue.UPDATE_RESTART_KEY_LIST}),
                   sent_dict(pause={name_str: "2026-11-30T13:59:06" for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST}),
                   sent_dict(pause={name_str: "soon" for name_str in run_queue.UPDATE_PAUSE_VALUE_LIST}),
                   sent_dict(pause={"PauseUpdatesExpiryTime": None}),
                   sent_dict(errors="x"), sent_dict(errors=[""]), sent_dict(errors=["x" * 201]), sent_dict(errors=["a\nb"]),
                   sent_dict(errors=["x"] * 11), sent_dict(errors=[1]), sent_dict(extra=1), [], "text", None]
    no_errors_dict = sent_dict()
    no_errors_dict.pop("errors")
    sample_list.append(no_errors_dict)
    accepted_count_int = 0
    for sample in sample_list:
        try:
            receiver.get_checked_dict(json.dumps(sample).encode("ascii"))
            receiver_bool = True
        except ValueError:
            receiver_bool = False
        judge_bool = run_queue.get_host_status_problem_str(sample) is None
        assert receiver_bool == judge_bool, (sample, receiver_bool, judge_bool)
        accepted_count_int += int(judge_bool)
    assert accepted_count_int == 6, accepted_count_int
    passed(f"host status object: the receiver and the judge use the same keys, names, patterns and limits, and agree on "
           f"{len(sample_list)} samples ({accepted_count_int} accepted)")


# FUNCTION: FREEZING THE REFERENCE V (R4d, 2026-11-12)
def test_freeze_v_reference():
    """
    scripts/freeze_v_reference.py refuses without a confirmed kill switch, with a job running, or with SO_QUARANTINE_PATH
    set; a dry run writes nothing; a write keeps the previous file beside it and logs every build; the file reads back.

    Returns:
        None
    """
    # A TRIAL LOG OF SIX DESIGNS, A KILL SWITCH AND A RUNNING FOLDER OF ITS OWN
    import datetime as datetime_module
    import pandas as pd
    import freeze_v_reference
    from so.core.multiple_testing import read_v_reference_dict
    root_str = tempfile.mkdtemp(prefix="v_freeze_", dir=os.environ["SO_DATA_PATH"])
    row_list = []
    for idx in range(6):
        for fold_id in range(5):
            row_list.append({"trial_id": f"r_{idx}_{fold_id}", "logged_ts": "2026-11-11T01:00:00", "experiment": "expV",
                             "stage": "validation", "fold_id": fold_id,
                             "setting_json": json.dumps({"run_id": "run_a", "candidate": f"c{idx}"}),
                             "metric_json": json.dumps({"excess_return": 0.001 * idx + 0.002 * ((fold_id * 7 + idx) % 5)})})
    log_str = os.path.join(root_str, "trial_log.csv")
    pd.DataFrame(row_list).to_csv(log_str, index=False)
    flag_str = os.path.join(root_str, "control", "STOP")
    running_str = os.path.join(root_str, "running")
    os.makedirs(running_str)
    path_dict = {"stop_flag": flag_str, "running": running_str}
    reference_str = os.path.join(root_str, "judge", "v_reference.json")
    def freeze(confirm_bool_in, environment_dict_in=None, now_in=None):
        return freeze_v_reference.freeze_v_reference_dict(path_dict, confirm_bool_in, "test", log_str, reference_str,
                                                          environment_dict_in if environment_dict_in is not None else {},
                                                          now_in or datetime_module.datetime(2026, 11, 12, 17, 0, 0), "tester")
    refused_dict = freeze(True)
    assert "does not exist" in refused_dict["refused_str"] and not os.path.exists(reference_str)
    assert refused_dict["reference_dict"]["design_count"] == 6
    os.makedirs(os.path.dirname(flag_str))
    Path(flag_str).write_text("stop", encoding="utf-8")
    assert "SO_STOP_FLAG_PATH" in freeze(True, {"SO_STOP_FLAG_PATH": flag_str})["refused_str"]
    os.environ["SO_QUARANTINE_PATH"] = "x"
    try:
        assert "quarantine root is set" in freeze(True)["refused_str"]
    finally:
        os.environ.pop("SO_QUARANTINE_PATH", None)
    Path(running_str, "job.json").write_text("{}", encoding="utf-8")
    assert "a job is running" in freeze(True)["refused_str"] and not os.path.exists(reference_str)
    os.remove(os.path.join(running_str, "job.json"))
    dry_dict = freeze(False)
    assert dry_dict["refused_str"] == "" and not dry_dict["done_bool"] and not os.path.exists(reference_str)
    first_dict = freeze(True)
    assert first_dict["done_bool"] and first_dict["replaced_path_str"] == ""
    assert read_v_reference_dict(reference_str)["content_sha256"] == first_dict["reference_dict"]["content_sha256"]
    second_dict = freeze(True, now_in=datetime_module.datetime(2026, 11, 13, 9, 30, 0))
    assert second_dict["done_bool"] and os.path.basename(second_dict["replaced_path_str"]) == "v_reference_20261112T170000.json"
    assert read_v_reference_dict(reference_str)["built_ts"] == "2026-11-13T09:30:00"
    assert read_v_reference_dict(second_dict["replaced_path_str"])["built_ts"] == "2026-11-12T17:00:00"
    log_pdf = pd.read_csv(os.path.join(root_str, "judge", freeze_v_reference.V_REFERENCE_LOG_NAME_STR), dtype=str)
    assert len(log_pdf) == 2 and list(log_pdf["replaced_file"].fillna("")) == ["", "v_reference_20261112T170000.json"]
    passed("freeze V reference (refused without a confirmed STOP, with a job running or a quarantine variable; dry run "
           "writes nothing; a write keeps the previous file and logs each build)")


# FUNCTION: THE WATCH WRITES ITS OWN LOG (ROADMAP R7, 2026-11-05)
def test_watch_log():
    """
    Lines printed by the watch reach the original stream and, stamped, queue/logs/runner_watch.log; a partial line waits
    for its end; past the size limit the log moves to .1 and a new one starts; an unwritable log never stops the watch.

    Returns:
        None
    """
    # A TEE ON A FAKE STREAM INSIDE A TEMPORARY QUEUE
    import io
    zone_str = tempfile.mkdtemp(prefix="watch_log_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    os.makedirs(path_dict["logs"], exist_ok=True)
    log_path_str = os.path.join(path_dict["logs"], run_queue.WATCH_LOG_FILE_STR)
    fake_stream = io.StringIO()
    tee = run_queue.WatchLogTee(fake_stream, log_path_str, max_bytes_in=200)
    tee.write("warning: watch loop failed (OSError: locked)\nhalf ")
    tee.write("line\n")
    tee.flush()
    assert fake_stream.getvalue() == "warning: watch loop failed (OSError: locked)\nhalf line\n"
    log_line_list = Path(log_path_str).read_text(encoding="utf-8").splitlines()
    assert len(log_line_list) == 2 and log_line_list[0].endswith(" warning: watch loop failed (OSError: locked)")
    assert log_line_list[1].endswith(" half line") and log_line_list[0][:4].isdigit() and "T" in log_line_list[0][:20]
    # ROTATION: ONE OLD COPY, A FRESH LOG
    for index_int in range(10):
        tee.write(f"heartbeat line {index_int} with some padding to grow the file\n")
    assert os.path.isfile(log_path_str + ".1") and os.path.getsize(log_path_str) < 400
    assert not os.path.exists(log_path_str + ".2")
    # AN UNWRITABLE LOG (A FOLDER IN ITS PLACE) AND A MISSING STREAM DO NOT RAISE
    bad_tee = run_queue.WatchLogTee(None, path_dict["logs"])
    assert bad_tee.write("still running\n") == len("still running\n")
    bad_tee.flush()
    passed("watch log (stamped lines in queue/logs/runner_watch.log, partial lines wait, rotation to .1, a broken log never stops the watch)")


# FUNCTION: THE EQUIVALENCE CHECK OF TWO RUNS (DESIGN 4.4, 2026-11-05)
def test_check_equivalence():
    """
    Two synthetic run folders: identical scoring numbers with different identities are equivalent; one changed number,
    one changed decision, a missing candidate or another experiment is not; a multiple-testing change with a different
    N is explained by N, the same change with the same N is not.

    Returns:
        None
    """
    # TWO RUN FOLDERS WITH A REPORT AND ONE CANDIDATE EACH
    import copy
    import pandas as pd
    import check_equivalence
    root_str = tempfile.mkdtemp(prefix="equivalence_", dir=os.environ["SO_DATA_PATH"])
    report_dict = {"run_id_str": "exp_a_1", "experiment_name_str": "exp_a", "protocol_version_str": "v1",
                   "commit_str": "a" * 40, "code_hash_str": "b" * 64, "judge_hash_str": "c" * 64, "judge_file_count": 40,
                   "trial_id_list": ["t1"], "date1": "2010-01-04", "date2": "2020-12-31", "label_str": "not email-worthy",
                   "email_worthy_bool": False, "failed_list": ["return"],
                   "return_dict": {"strategy_total_return": 0.4321, "pass_bool": False},
                   "look_ahead_dict": {"status_str": "pass", "elapsed_seconds": 12.5, "cut_date_list": ["2015-01-02"]},
                   "multiple_testing_dict": {"design_count": 300, "deflated_sharpe_probability": 0.41,
                                             "random_timing_tail_dict": {"draw_count": 1000}},
                   "view_stamp_dict": {"window_id": "w1", "built_ts": "2026-11-01T10:00:00"},
                   "grade_dict": {"grade_str": "Not better than buy-and-hold"},
                   "cost_sensitivity_list": [{"slippage_per_share": 0.0, "total_return": float("nan")}]}

    def make_run_str(name_str_in, report_in, decision_list_in, token_list_in=("c0",)):
        folder_str = os.path.join(root_str, name_str_in)
        for token_str in token_list_in:
            os.makedirs(os.path.join(folder_str, "candidates", token_str), exist_ok=True)
            pd.DataFrame({"date": ["2010-01-04", "2010-01-05"], "target": decision_list_in}).to_pickle(
                os.path.join(folder_str, "candidates", token_str, "decisions.pkl"))
            pd.Series([0.1, float("nan")]).to_pickle(os.path.join(folder_str, "candidates", token_str, "scores.pkl"))
        Path(folder_str, "report.json").write_text(json.dumps(report_in), encoding="utf-8")
        return folder_str

    baseline_str = make_run_str("base", report_dict, [1.0, 0.0])
    # ONLY IDENTITY CHANGED: EQUIVALENT
    same_dict = copy.deepcopy(report_dict)
    same_dict.update({"run_id_str": "exp_a_2", "commit_str": "d" * 40, "judge_hash_str": "e" * 64, "judge_file_count": 41,
                      "trial_id_list": ["t9"]})
    same_dict["look_ahead_dict"]["elapsed_seconds"] = 99.0
    same_dict["view_stamp_dict"]["built_ts"] = "2026-11-05T09:00:00"
    outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, make_run_str("same", same_dict, [1.0, 0.0]))
    assert outcome_dict["equivalent_bool"], outcome_dict
    # ONE SCORING NUMBER, ONE DECISION, ONE CANDIDATE, ANOTHER EXPERIMENT: NOT EQUIVALENT
    number_dict = copy.deepcopy(same_dict)
    number_dict["return_dict"]["strategy_total_return"] = 0.4322
    outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, make_run_str("number", number_dict, [1.0, 0.0]))
    assert not outcome_dict["equivalent_bool"]
    assert outcome_dict["scoring_difference_list"] == ["return_dict.strategy_total_return: 0.4321 -> 0.4322"]
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("decision", same_dict, [1.0, 0.5]))["equivalent_bool"]
    missing_dict = check_equivalence.get_equivalence_dict(baseline_str, make_run_str("tokens", same_dict, [1.0, 0.0], ("c0", "c1")))
    assert not missing_dict["equivalent_bool"] and missing_dict["candidate_difference_list"] == ["candidates/c1: only in the new run"]
    window_dict = copy.deepcopy(same_dict)
    window_dict["view_stamp_dict"]["window_id"] = "w2"
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("window", window_dict, [1.0, 0.0]))["equivalent_bool"]
    other_dict = copy.deepcopy(same_dict)
    other_dict["experiment_name_str"] = "exp_b"
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("other", other_dict, [1.0, 0.0]))["equivalent_bool"]
    # A LARGER N: THE MULTIPLE-TESTING CHANGE IS EXPLAINED; THE SAME CHANGE WITH THE SAME N IS NOT
    n_dict = copy.deepcopy(same_dict)
    n_dict["multiple_testing_dict"].update({"design_count": 302, "deflated_sharpe_probability": 0.39})
    outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, make_run_str("n", n_dict, [1.0, 0.0]))
    assert outcome_dict["equivalent_bool"] and len(outcome_dict["n_difference_list"]) == 2 and outcome_dict["n_pair"] == (300, 302)
    same_n_dict = copy.deepcopy(same_dict)
    same_n_dict["multiple_testing_dict"]["deflated_sharpe_probability"] = 0.39
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("same_n", same_n_dict, [1.0, 0.0]))["equivalent_bool"]
    # B9 PART 1 (2026-12-01): N NEVER EXPLAINS AN OUTCOME (THE GRADE, THE FAILED PARTS, THE LABEL, THE VERDICT, THE TWO
    # MULTIPLE-TESTING PASSES) OR AN INPUT OF V; EACH IS A SCORING DIFFERENCE, THE REST OF THE N LINES STAY EXPLAINED
    outcome_case_list = [("grade", lambda d: d["grade_dict"].update({"grade_str": "Could be luck"}), "grade_dict.grade_str"),
                         ("failed", lambda d: d.update({"failed_list": ["return", "multiple-testing"]}), "failed_list"),
                         ("label", lambda d: d.update({"label_str": "email-worthy"}), "label_str"),
                         ("worthy", lambda d: d.update({"email_worthy_bool": True}), "email_worthy_bool"),
                         ("verdict", lambda d: d.update({"verdict_pass_bool": True}), "verdict_pass_bool"),
                         ("mt_pass", lambda d: d["multiple_testing_dict"].update({"pass_bool": True}), "multiple_testing_dict.pass_bool"),
                         ("dsr_pass", lambda d: d["multiple_testing_dict"].update({"dsr_pass_bool": True}), "multiple_testing_dict.dsr_pass_bool"),
                         ("v_count", lambda d: d["multiple_testing_dict"].update({"trial_sharpe_design_count": 81}), "multiple_testing_dict.trial_sharpe_design_count")]
    outcome_base_dict = copy.deepcopy(report_dict)
    outcome_base_dict.update({"verdict_pass_bool": False})
    outcome_base_dict["multiple_testing_dict"].update({"pass_bool": False, "dsr_pass_bool": False, "trial_sharpe_design_count": 80})
    outcome_baseline_str = make_run_str("outcome_base", outcome_base_dict, [1.0, 0.0])
    for name_str, change_func, path_str in outcome_case_list:
        case_dict = copy.deepcopy(outcome_base_dict)
        case_dict["multiple_testing_dict"].update({"design_count": 302, "deflated_sharpe_probability": 0.39})
        change_func(case_dict)
        case_outcome_dict = check_equivalence.get_equivalence_dict(outcome_baseline_str, make_run_str(f"outcome_{name_str}", case_dict, [1.0, 0.0]))
        assert not case_outcome_dict["equivalent_bool"], name_str
        assert [line_str for line_str in case_outcome_dict["scoring_difference_list"] if line_str.startswith(path_str + ":")], (name_str, case_outcome_dict)
        assert not [line_str for line_str in case_outcome_dict["n_difference_list"] if line_str.startswith(path_str + ":")], name_str
        assert [line_str for line_str in case_outcome_dict["n_difference_list"]
                if line_str.startswith("multiple_testing_dict.deflated_sharpe_probability")], name_str
    # --expect-n: THE NEW RUN'S N MUST BE THE STATED ONE; OTHERWISE THE N LINES BECOME DIFFERENCES, WITH A LINE THAT SAYS WHY
    n_str = os.path.join(root_str, "n")
    assert check_equivalence.get_equivalence_dict(baseline_str, n_str, expect_n_in=302)["equivalent_bool"]
    expect_dict = check_equivalence.get_equivalence_dict(baseline_str, n_str, expect_n_in=301)
    assert not expect_dict["equivalent_bool"] and expect_dict["n_difference_list"] == []
    assert expect_dict["scoring_difference_list"][0] == "multiple_testing_dict.design_count: the new run has N 302, --expect-n 301"
    assert len(expect_dict["scoring_difference_list"]) == 3, expect_dict
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("same_300", same_dict, [1.0, 0.0]),
                                                      expect_n_in=302)["equivalent_bool"]
    # V IS FROZEN (STRICT SINCE 2026-12-01): A CHANGED V INPUT IS NAMED AND MAKES THE RUNS NOT EQUIVALENT; NOTHING IS
    # "EXPLAINED BY V"; THE TRIAL LOG'S OWN COUNT STAYS INFORMATION
    v_base_dict = copy.deepcopy(report_dict)
    v_base_dict["multiple_testing_dict"].update({"trial_sharpe_design_count": 18, "current_design_count": 18,
                                                 "trial_sharpe_variance": 0.0117, "trial_sharpe_variance_source_str": "trial_log",
                                                 "dsr_pass_bool": False, "random_timing_p": 0.0045})
    v_baseline_str = make_run_str("v_base", v_base_dict, [1.0, 0.0])
    v_new_dict = copy.deepcopy(v_base_dict)
    v_new_dict.update({"run_id_str": "exp_a_3", "commit_str": "f" * 40})
    v_new_dict["multiple_testing_dict"].update({"trial_sharpe_design_count": 80, "current_design_count": 80,
                                                "trial_sharpe_variance": 0.0132, "deflated_sharpe_probability": 0.40})
    v_outcome_dict = check_equivalence.get_equivalence_dict(v_baseline_str, make_run_str("v_new", v_new_dict, [1.0, 0.0]))
    assert not v_outcome_dict["equivalent_bool"], v_outcome_dict
    assert v_outcome_dict["v_input_list"] == ["trial_sharpe_design_count: 18 -> 80"]
    assert "v_difference_list" not in v_outcome_dict and len(v_outcome_dict["information_difference_list"]) == 1
    assert len(v_outcome_dict["scoring_difference_list"]) == 3, v_outcome_dict
    no_input_dict = copy.deepcopy(v_base_dict)
    no_input_dict["multiple_testing_dict"]["trial_sharpe_variance"] = 0.0132
    no_input_outcome_dict = check_equivalence.get_equivalence_dict(v_baseline_str, make_run_str("v_none", no_input_dict, [1.0, 0.0]))
    assert not no_input_outcome_dict["equivalent_bool"] and no_input_outcome_dict["v_input_list"] == []
    # A DECLARED CHANGE (2026-11-14): ONLY ITS NAMED LINES ARE EXPLAINED; ANY OTHER DIFFERENCE STILL COUNTS
    declared_dict = copy.deepcopy(report_dict)
    declared_dict.pop("email_worthy_bool")
    declared_dict.update({"verdict_pass_bool": False, "label_str": "fail", "cash_rate_sensitivity_dict": {"spread": 0.005}})
    declared_dict["return_dict"]["comparable_with_secondary_bool"] = False
    declared_str = make_run_str("declared", declared_dict, [1.0, 0.0])
    assert not check_equivalence.get_equivalence_dict(baseline_str, declared_str)["equivalent_bool"]
    declared_outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, declared_str, "pre-research-2026-11-14")
    assert declared_outcome_dict["equivalent_bool"], declared_outcome_dict
    assert len(declared_outcome_dict["declared_difference_list"]) == 5, declared_outcome_dict["declared_difference_list"]
    wrong_label_dict = {**copy.deepcopy(declared_dict), "label_str": "pass"}
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("declared_wrong", wrong_label_dict, [1.0, 0.0]),
                                                      "pre-research-2026-11-14")["equivalent_bool"]
    number_declared_dict = copy.deepcopy(declared_dict)
    number_declared_dict["return_dict"]["strategy_total_return"] = 0.4322
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("declared_number", number_declared_dict, [1.0, 0.0]),
                                                      "pre-research-2026-11-14")["equivalent_bool"]
    # B9 PART 2b (DECLARED 2026-12-02): THE NEW BAR EXPLAINED ONCE; WITHOUT THE NAME A DIFFERENCE; A CHANGED BAR, ANOTHER
    # NEW FIELD OR A NEW FIELD ON A DIFFERENT N UNDER --expect-n STILL COUNT; THE INTRADAY COUNTS ONLY WHEN PRESENT
    part2b_str = "b9-part2b-2026-12-02"
    assert check_equivalence.DECLARED_CHANGE_DICT[part2b_str][0] == r"multiple_testing_dict\.bar_quarter_excess_sharpe: only in the new run"
    assert len(check_equivalence.DECLARED_CHANGE_DICT[part2b_str]) == 4
    bar_dict = copy.deepcopy(same_dict)
    bar_dict["multiple_testing_dict"]["bar_quarter_excess_sharpe"] = 0.6077
    bar_str = make_run_str("bar", bar_dict, [1.0, 0.0])
    assert not check_equivalence.get_equivalence_dict(baseline_str, bar_str, expect_n_in=300)["equivalent_bool"]
    bar_outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, bar_str, part2b_str, expect_n_in=300)
    assert bar_outcome_dict["equivalent_bool"], bar_outcome_dict
    assert bar_outcome_dict["declared_difference_list"] == ["multiple_testing_dict.bar_quarter_excess_sharpe: only in the new run"]
    assert check_equivalence.get_equivalence_dict(baseline_str, make_run_str("bar_same", same_dict, [1.0, 0.0]),
                                                  part2b_str)["declared_difference_list"] == []
    bar_base_str = make_run_str("bar_base", bar_dict, [1.0, 0.0])
    bar_moved_dict = copy.deepcopy(bar_dict)
    bar_moved_dict["multiple_testing_dict"]["bar_quarter_excess_sharpe"] = 0.6078
    assert not check_equivalence.get_equivalence_dict(bar_base_str, make_run_str("bar_moved", bar_moved_dict, [1.0, 0.0]),
                                                      part2b_str)["equivalent_bool"]
    bar_other_dict = copy.deepcopy(bar_dict)
    bar_other_dict["multiple_testing_dict"]["bar_other_field"] = 1.0
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("bar_other", bar_other_dict, [1.0, 0.0]),
                                                      part2b_str)["equivalent_bool"]
    bar_n_dict = copy.deepcopy(bar_dict)
    bar_n_dict["multiple_testing_dict"]["design_count"] = 301
    assert not check_equivalence.get_equivalence_dict(baseline_str, make_run_str("bar_n", bar_n_dict, [1.0, 0.0]),
                                                      part2b_str, expect_n_in=300)["equivalent_bool"]
    intraday_base_dict = copy.deepcopy(report_dict)
    intraday_base_dict["baseline_dict"] = {"random_timing_count": 100}
    intraday_new_dict = copy.deepcopy(bar_dict)
    intraday_new_dict["baseline_dict"] = {"random_timing_count": 100, "random_timing_non_base_session_count": 37,
                                          "random_timing_spell_count": 12, "random_timing_intraday_skip_count": 0}
    intraday_outcome_dict = check_equivalence.get_equivalence_dict(
        make_run_str("intraday_base", intraday_base_dict, [1.0, 0.0]), make_run_str("intraday_new", intraday_new_dict, [1.0, 0.0]),
        part2b_str)
    assert intraday_outcome_dict["equivalent_bool"] and len(intraday_outcome_dict["declared_difference_list"]) == 4
    # R4f (2026-11-15): THE LIVE V IS INFORMATION ONLY, WITH OR WITHOUT A CHANGED V INPUT
    live_base_dict = copy.deepcopy(report_dict)
    live_base_dict["multiple_testing_dict"].update({"trial_sharpe_variance": 0.0131, "v_reference_sha256": "f" * 64,
                                                    "trial_sharpe_design_count": 80, "live_trial_sharpe_variance": 0.0096,
                                                    "live_trial_sharpe_design_count": 42})
    live_new_dict = copy.deepcopy(live_base_dict)
    live_new_dict["multiple_testing_dict"].update({"live_trial_sharpe_variance": 0.0131, "live_trial_sharpe_design_count": 80})
    live_outcome_dict = check_equivalence.get_equivalence_dict(make_run_str("live_base", live_base_dict, [1.0, 0.0]),
                                                               make_run_str("live_new", live_new_dict, [1.0, 0.0]))
    assert live_outcome_dict["equivalent_bool"], live_outcome_dict
    assert len(live_outcome_dict["information_difference_list"]) == 2, live_outcome_dict["information_difference_list"]
    used_v_dict = copy.deepcopy(live_new_dict)
    used_v_dict["multiple_testing_dict"]["trial_sharpe_variance"] = 0.02          # THE V THE VERDICT USES STILL COUNTS
    assert not check_equivalence.get_equivalence_dict(make_run_str("live_base2", live_base_dict, [1.0, 0.0]),
                                                      make_run_str("used_v", used_v_dict, [1.0, 0.0]))["equivalent_bool"]
    # M6-02: A SMALLER N IS ALWAYS A DIFFERENCE (WITHOUT AND WITH --expect-n); EACH LINE APPEARS ONCE
    smaller_n_dict = copy.deepcopy(report_dict)
    smaller_n_dict["multiple_testing_dict"].update({"design_count": 298, "dsr_value": 0.42})
    smaller_n_str = make_run_str("smaller_n", smaller_n_dict, [1.0, 0.0])
    smaller_outcome_dict = check_equivalence.get_equivalence_dict(baseline_str, smaller_n_str)
    assert not smaller_outcome_dict["equivalent_bool"], smaller_outcome_dict
    assert smaller_outcome_dict["n_difference_list"] == [], smaller_outcome_dict
    assert any("N fell from 300 to 298 (N only grows)" in line_str for line_str in smaller_outcome_dict["scoring_difference_list"])
    assert len(smaller_outcome_dict["scoring_difference_list"]) == len(set(smaller_outcome_dict["scoring_difference_list"]))
    smaller_expect_dict = check_equivalence.get_equivalence_dict(baseline_str, smaller_n_str, expect_n_in=298)
    assert not smaller_expect_dict["equivalent_bool"], smaller_expect_dict
    assert smaller_expect_dict["n_difference_list"] == [], smaller_expect_dict
    assert len(smaller_expect_dict["scoring_difference_list"]) == len(set(smaller_expect_dict["scoring_difference_list"]))
    smaller_wrong_expect_dict = check_equivalence.get_equivalence_dict(baseline_str, smaller_n_str, expect_n_in=300)
    assert not smaller_wrong_expect_dict["equivalent_bool"], smaller_wrong_expect_dict
    assert smaller_wrong_expect_dict["n_difference_list"] == [], smaller_wrong_expect_dict
    assert len(smaller_wrong_expect_dict["scoring_difference_list"]) == len(set(smaller_wrong_expect_dict["scoring_difference_list"]))
    passed("equivalence check (identities ignored, any scoring number, decision or candidate difference fails, N changes "
           "explained except an outcome or a V input; --expect-n; a changed V input is named and fails (V frozen); the trial "
           "log's own count is information; a declared change explains only its own lines, B9 part 2b's included)")


# FUNCTION: THE EQUIVALENCE CHECK WITH THE TOLERANCE (2026-11-23)
def test_check_equivalence_tolerance():
    """
    Exact comparison unchanged; with the tolerance only floats may differ, by at most relative 1e-9 (absolute 1e-12 near
    zero), in report.json, scores.pkl and decisions.pkl alike. A float off by more, a NaN against a number, a changed
    type, timestamp, integer, boolean, string, length or index still fails. The command exits 0 / 2 / 1.

    Returns:
        None
    """
    # TWO RUN FOLDERS: A REPORT, A DECISIONS LIST OF DICTS (AS THE RUNNER WRITES IT) AND A SCORES FRAME
    import copy
    import subprocess
    import pandas as pd
    import numpy as np
    import check_equivalence
    root_str = tempfile.mkdtemp(prefix="equivalence_tolerance_", dir=os.environ["SO_DATA_PATH"])
    tolerance = check_equivalence.TOLERANCE_PAIR
    assert tolerance == (1e-9, 1e-12)
    report_dict = {"run_id_str": "exp_a_1", "experiment_name_str": "exp_a", "protocol_version_str": "v1",
                   "label_str": "fail", "failed_list": ["return"], "verdict_pass_bool": False,
                   "return_dict": {"strategy_total_return": 0.4321, "trade_count": 12, "pass_bool": False},
                   "multiple_testing_dict": {"design_count": 270, "deflated_sharpe_probability": 0.41},
                   "grade_dict": {"grade_str": "Not better than buy-and-hold"},
                   "cost_sensitivity_list": [{"slippage_per_share": 0.0, "total_return": float("nan")}],
                   "zero_float": 0.0}
    decision_list = [{"session": pd.Timestamp("2010-01-04"), "target_weight": 1.0, "fill_price": 113.33},
                     {"session": pd.Timestamp("2010-01-05"), "target_weight": 0.6180339887, "fill_price": 113.63}]
    score_pdf = pd.DataFrame({"period_id": [1, 2], "sharpe": [0.5123456789, float("nan")], "label": ["a", "b"]})

    def make_run_str(name_str_in, report_in=None, decision_list_in=None, score_in=None):
        folder_str = os.path.join(root_str, name_str_in)
        os.makedirs(os.path.join(folder_str, "candidates", "c0"), exist_ok=True)
        pd.to_pickle(decision_list if decision_list_in is None else decision_list_in,
                     os.path.join(folder_str, "candidates", "c0", "decisions.pkl"))
        (score_pdf if score_in is None else score_in).to_pickle(os.path.join(folder_str, "candidates", "c0", "scores.pkl"))
        Path(folder_str, "report.json").write_text(json.dumps(report_dict if report_in is None else report_in), encoding="utf-8")
        return folder_str

    def outcome_pair(new_str_in):
        exact_dict = check_equivalence.get_equivalence_dict(baseline_str, new_str_in)
        tolerant_dict = check_equivalence.get_equivalence_dict(baseline_str, new_str_in, None, tolerance)
        return exact_dict["equivalent_bool"], tolerant_dict["equivalent_bool"]

    baseline_str = make_run_str("base")
    # IDENTICAL: BOTH EQUIVALENT
    assert outcome_pair(make_run_str("same")) == (True, True)
    # LAST-DIGIT FLOAT DIFFERENCES IN ALL THREE FILES: NOT EXACT, WITHIN THE TOLERANCE
    near_report = copy.deepcopy(report_dict)
    near_report["return_dict"]["strategy_total_return"] = 0.4321 * (1 + 3e-10)
    near_report["multiple_testing_dict"]["deflated_sharpe_probability"] = 0.41 * (1 - 9e-10)
    near_report["zero_float"] = 5e-13
    near_decisions = copy.deepcopy(decision_list)
    near_decisions[1]["target_weight"] = 0.6180339887 * (1 + 1e-12)
    near_scores = score_pdf.copy()
    near_scores.loc[0, "sharpe"] = 0.5123456789 * (1 + 2e-10)
    near_str = make_run_str("near", near_report, near_decisions, near_scores)
    assert outcome_pair(near_str) == (False, True)
    for one_report, one_decisions, one_scores in [(near_report, None, None), (None, near_decisions, None), (None, None, near_scores)]:
        assert outcome_pair(make_run_str(f"near_{len(os.listdir(root_str))}", one_report, one_decisions, one_scores)) == (False, True)
    # FLOATS BEYOND THE TOLERANCE: NOT EQUIVALENT EITHER WAY
    far_report = copy.deepcopy(report_dict)
    far_report["return_dict"]["strategy_total_return"] = 0.4321 * (1 + 1e-6)
    far_decisions = copy.deepcopy(decision_list)
    far_decisions[0]["fill_price"] = 113.34
    far_scores = score_pdf.copy()
    far_scores.loc[0, "sharpe"] = 0.5123456789 * (1 + 2e-9)
    zero_report = dict(copy.deepcopy(report_dict), zero_float=2e-12)
    for name_str, args_tuple in [("far_report", (far_report, None, None)), ("far_decisions", (None, far_decisions, None)),
                                 ("far_scores", (None, None, far_scores)), ("far_zero", (zero_report, None, None))]:
        assert outcome_pair(make_run_str(name_str, *args_tuple)) == (False, False), name_str
    # NON-FLOATS STAY EXACT, EVEN WHEN EVERY FLOAT MATCHES: A TIMESTAMP, AN INTEGER, A BOOLEAN, A STRING, A LENGTH, A
    # TYPE, A NaN AGAINST A NUMBER, AN INDEX, A DTYPE
    changed_list = []
    report_case = copy.deepcopy(report_dict); report_case["return_dict"]["trade_count"] = 13; changed_list.append(("int", (report_case, None, None)))
    report_case = copy.deepcopy(report_dict); report_case["return_dict"]["pass_bool"] = True; changed_list.append(("bool", (report_case, None, None)))
    report_case = copy.deepcopy(report_dict); report_case["grade_dict"]["grade_str"] = "Could be luck"; changed_list.append(("grade", (report_case, None, None)))
    report_case = copy.deepcopy(report_dict); report_case["failed_list"] = ["return", "consistency"]; changed_list.append(("failed", (report_case, None, None)))
    report_case = copy.deepcopy(report_dict); report_case["return_dict"]["trade_count"] = 12.0; changed_list.append(("type", (report_case, None, None)))
    report_case = copy.deepcopy(report_dict); report_case["cost_sensitivity_list"][0]["total_return"] = 0.1; changed_list.append(("nan", (report_case, None, None)))
    decision_case = copy.deepcopy(decision_list); decision_case[1]["session"] = pd.Timestamp("2010-01-06"); changed_list.append(("timestamp", (None, decision_case, None)))
    changed_list.append(("length", (None, decision_list[:1], None)))
    decision_case = copy.deepcopy(decision_list); decision_case[0]["reason"] = "stop"; changed_list.append(("key", (None, decision_case, None)))
    score_case = score_pdf.copy(); score_case.loc[1, "sharpe"] = 0.0; changed_list.append(("score_nan", (None, None, score_case)))
    score_case = score_pdf.copy(); score_case["label"] = ["a", "c"]; changed_list.append(("score_label", (None, None, score_case)))
    score_case = score_pdf.copy(); score_case.index = [0, 2]; changed_list.append(("score_index", (None, None, score_case)))
    score_case = score_pdf.copy(); score_case["period_id"] = score_case["period_id"].astype(np.int32); changed_list.append(("score_dtype", (None, None, score_case)))
    for name_str, args_tuple in changed_list:
        assert outcome_pair(make_run_str(f"changed_{name_str}", *args_tuple)) == (False, False), name_str
    # NUMPY FLOATS IN A LIST OF DICTS (THE DECISIONS' FORM) ALSO GET THE TOLERANCE; A float64 AGAINST A float OF ANOTHER
    # VALUE DOES NOT; THE TOLERANCE NEVER FAILS WHAT THE EXACT COMPARISON PASSES (1 AND 1.0 ARE EQUAL IN BOTH)
    numpy_base = [{"w": np.float64(0.25)}]
    assert check_equivalence.get_frame_equal_bool(numpy_base, [{"w": np.float64(0.25 * (1 + 1e-12))}], tolerance)
    assert not check_equivalence.get_frame_equal_bool(numpy_base, [{"w": 0.25 * (1 + 1e-12)}], tolerance)
    assert not check_equivalence.get_frame_equal_bool(numpy_base, [{"w": np.float64(0.25 * (1 + 1e-12))}])
    for baseline_value, new_value in [([{"w": 1.0}], [{"w": 1}]), ([{"w": np.float64(0.25)}], [{"w": 0.25}]),
                                      (score_pdf, score_pdf.copy()), ([1.0, (2, "a")], (1.0, [2, "a"]))]:
        assert check_equivalence.get_frame_equal_bool(baseline_value, new_value)
        assert check_equivalence.get_frame_equal_bool(baseline_value, new_value, tolerance)
    assert check_equivalence.get_frame_equal_bool([np.array([1.0, np.nan])], [np.array([1.0 + 1e-12, np.nan])], tolerance)
    assert not check_equivalence.get_frame_equal_bool([np.array([1.0, np.inf])], [np.array([1.0, -np.inf])], tolerance)
    # THE COMMAND: EXIT 0 EXACT, 2 WITHIN TOLERANCE (AND ONLY WITH --tolerance), 1 OTHERWISE; THE EXACT VERDICT FIRST
    script_str = os.path.join(WORKSPACE_PATH_STR, "scripts", "check_equivalence.py")
    environment_dict = dict(os.environ, PYTHONIOENCODING="utf-8")

    def command(new_str_in, *flag_list_in):
        completed = subprocess.run([sys.executable, script_str, "--baseline", baseline_str, "--new", new_str_in, *flag_list_in],
                                   capture_output=True, text=True, env=environment_dict, timeout=300)
        return completed.returncode, completed.stdout
    code_int, out_str = command(make_run_str("cmd_same"), "--tolerance")
    assert code_int == 0 and "EQUIVALENT: every scoring number" in out_str and "with the tolerance" not in out_str, out_str
    code_int, out_str = command(near_str)
    assert code_int == 1 and "NOT EQUIVALENT" in out_str and "with the tolerance" not in out_str, out_str
    code_int, out_str = command(near_str, "--tolerance")
    assert code_int == 2 and "WITHIN TOLERANCE" in out_str and "within tolerance:  return_dict.strategy_total_return" in out_str, out_str
    # B9 PART 1 (2026-12-01; RULE 2026-11-24 DECISION 6): A FLOAT THE TOLERANCE ABSORBS IS LISTED ONCE, NEVER AS DIFFERENT
    assert out_str.startswith("not identical: compared again with the tolerance"), out_str
    assert "DIFFERENT" not in out_str and "NOT EQUIVALENT" not in out_str, out_str
    assert out_str.count("return_dict.strategy_total_return") == 1, out_str
    code_int, out_str = command(make_run_str("cmd_far", far_report), "--tolerance")
    assert code_int == 1 and "NOT EQUIVALENT, also with the tolerance" in out_str, out_str
    assert "DIFFERENT  return_dict.strategy_total_return" in out_str and "within tolerance:" not in out_str, out_str
    # --expect-n ON THE COMMAND: THE STATED N PASSES, ANOTHER FAILS (EXIT 1, ALSO WITH --tolerance)
    assert command(make_run_str("cmd_n"), "--expect-n", "270")[0] == 0
    code_int, out_str = command(make_run_str("cmd_n2"), "--expect-n", "271", "--tolerance")
    assert code_int == 1 and "the new run has N 270, --expect-n 271" in out_str, out_str
    passed("equivalence check with the tolerance (floats within relative 1e-9 / absolute 1e-12 in the report, scores and "
           "decisions; every non-float value, NaN, type, index and dtype exact; exit 0 exact, 2 within tolerance, 1 otherwise)")


# FUNCTION: TEST THE so-vm TOOLS OF 2026-11-29 (QUEUE AND DEPLOY PORTS, IMPORT CHECK, SETUP FIXES)
def test_designed_by_line():
    """
    The "Designed by:" line of a protocol (roadmap R5 decision 5, 2026-12-02; scripts/check_experiment_ready.py, not
    the judge): the template's line is valid against records/designing_models.csv; a missing line, an unknown model, a
    wrong cutoff, a malformed or repeated entry are problems; "Nicolas" alone is valid; the data no designing model saw
    starts the month after the latest cutoff. An older protocol (exp15) has no line: the check applies to new versions.

    Returns:
        None
    """
    # THE CHECK'S OWN FUNCTIONS, WITH THE REPOSITORY'S MODEL TABLE
    import check_experiment_ready
    model_dict = check_experiment_ready.get_designing_model_dict()
    assert model_dict.get("claude-opus-5-5") == "2026-06" and model_dict.get("claude-sonnet-5-5") == "2026-06"
    get_designed = lambda text_str: check_experiment_ready.get_designed_by_dict(text_str, model_dict)
    # THE TEMPLATE: VALID, CLEAN FROM JULY 2026
    template_str = Path(WORKSPACE_PATH_STR, "experiments", "_template", "PROTOCOL.md").read_text(encoding="utf-8")
    template_dict = get_designed(template_str)
    assert template_dict is not None and template_dict["problem_list"] == [], template_dict
    assert [entry_dict["role"] for entry_dict in template_dict["entry_list"]] == ["planner", "coder"]
    assert template_dict["clean_from"] == "2026-07-01"
    # NO LINE (AN OLDER PROTOCOL), AND THE FIRST LINE DECIDES
    assert get_designed(Path(WORKSPACE_PATH_STR, "experiments", "exp15_pre_tom_exit", "PROTOCOL.md").read_text(encoding="utf-8")) is None
    assert get_designed("x\nDesigned by: Nicolas\nDesigned by: coder unknown-model (trained to 2026-01)")["problem_list"] == []
    # VALID FORMS
    assert get_designed("Designed by: Nicolas")["problem_list"] == [] and get_designed("Designed by: Nicolas")["clean_from"] == ""
    both_dict = get_designed("Designed by: Nicolas, chat claude-opus-5-5 (trained to 2026-06).")
    assert both_dict["problem_list"] == [] and both_dict["clean_from"] == "2026-07-01"
    # PROBLEMS
    assert "not in records/designing_models.csv" in get_designed("Designed by: coder other-model (trained to 2026-01)")["problem_list"][0]
    assert "2026-05 here, 2026-06" in get_designed("Designed by: planner claude-opus-5-5 (trained to 2026-05)")["problem_list"][0]
    assert get_designed("Designed by: planner claude-opus-5-5 (trained to 2026-05)")["clean_from"] == "2026-07-01"
    assert "is not 'Nicolas'" in get_designed("Designed by: planner claude-opus-5-5")["problem_list"][0]
    assert "is not 'Nicolas'" in get_designed("Designed by: reviewer claude-opus-5-5 (trained to 2026-06)")["problem_list"][0]
    assert get_designed("Designed by:")["problem_list"] == ["an empty entry"]
    assert "an empty entry" in get_designed("Designed by: planner claude-opus-5-5 (trained to 2026-06),")["problem_list"]
    repeated_str = "Designed by: coder claude-sonnet-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)"
    assert get_designed(repeated_str)["problem_list"] == ["an entry is repeated"]
    # THE MONTH AFTER A CUTOFF, DECEMBER INCLUDED
    assert check_experiment_ready.get_clean_from_str("2026-12") == "2027-01-01"
    passed("Designed by line: the template's line is valid (planner and coder, clean from 2026-07-01); no line in exp15; "
           "Nicolas alone or with a chat model is valid; unknown model, wrong cutoff, malformed, empty or repeated entries "
           "are problems; the clean window uses the table's cutoff")


def test_vm_tools():
    """
    The pure checks of vm/so_queue.py and vm/so_deploy.py, the import scan of vm/check_imports.py on a made-up tree,
    and three lines of vm/setup_vm.sh found on 2026-11-24/29 (libgomp1, the 48-hour timeout, the runner's enabled
    state kept). Nothing here calls git, sudo or systemctl; it runs on Windows too.

    Returns:
        None
    """
    # LOAD THE THREE FILES FROM vm/ (NOT A PACKAGE)
    import importlib.util

    def load_module(name_str_in):
        spec = importlib.util.spec_from_file_location(f"so_vm_{name_str_in}", os.path.join(WORKSPACE_PATH_STR, "vm", f"{name_str_in}.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    so_queue, so_deploy, check_imports = load_module("so_queue"), load_module("so_deploy"), load_module("check_imports")
    check_hashes = load_module("check_hashes")
    # CHECK_HASHES: --expect-judge IS REQUIRED AND MUST BE 8-64 LOWERCASE HEX (M3-02, 2026-12-09)
    hash_parser = check_hashes.get_argument_parser()
    base_arg_list = ["--workspace", "/tmp/ws", "--data", "/tmp/data", "--out", "/tmp/out.txt"]
    for bad_arg_list in [base_arg_list, base_arg_list + ["--expect-judge", "abc"]]:
        try:
            hash_parser.parse_args(bad_arg_list)
            raise AssertionError(f"check_hashes accepted invalid args: {bad_arg_list}")
        except SystemExit:
            pass
    parsed_hash_args = hash_parser.parse_args(base_arg_list + ["--expect-judge", "089b3b90"])
    assert parsed_hash_args.expect_judge == "089b3b90"
    # THE QUEUE: ARGUMENTS AND COMMITS
    assert so_queue.get_argument_problem_str("exp16_new_idea", "first run") == ""
    assert "--experiment" in so_queue.get_argument_problem_str("16_new_idea", "first run")
    assert "--note" in so_queue.get_argument_problem_str("exp16_new_idea", "  ")
    assert "one line" in so_queue.get_argument_problem_str("exp16_new_idea", "a\nb")
    commit_a, commit_b = "a" * 40, "b" * 40
    assert so_queue.get_commit_problem_str(commit_a, commit_a, commit_a) == ""
    assert "nothing is deployed" in so_queue.get_commit_problem_str(commit_a, commit_a, "")
    assert "not origin/main" in so_queue.get_commit_problem_str(commit_a, commit_b, commit_a)
    assert "not the deployed commit" in so_queue.get_commit_problem_str(commit_a, commit_a, commit_b)
    # THE READINESS CHECK RUNS AS so_runner WITH A CLEAN ENVIRONMENT, NEVER AS nico (AUDIT M10-03, 2026-12-08)
    ready_list = so_queue.get_readiness_command_list("/opt/so/venvs/main/bin/python", "experiments/exp17_x", "/srv/so/data")
    assert ready_list[:4] == ["sudo", "-u", "so_runner", "--"] and ready_list[4:6] == ["/usr/bin/env", "-i"]
    assert "SO_DATA_PATH=/srv/so/data" in ready_list and "PYTHONDONTWRITEBYTECODE=1" in ready_list
    assert not [item_str for item_str in ready_list if item_str.startswith(("SO_QUARANTINE", "SO_HOLDOUT"))]
    assert ready_list[-3:] == ["scripts/check_experiment_ready.py", "experiments/exp17_x", "--require-trial-log"]
    assert so_queue.RUNNER_ACCOUNT_STR == "so_runner"
    # THE DEPLOY: STOP, A RUNNING JOB, THE LOCK, THEN READY
    data_str = tempfile.mkdtemp(prefix="so_vm_deploy_")
    queue_str = os.path.join(data_str, "store04_experiments", "queue")
    os.makedirs(os.path.join(queue_str, "running"))
    os.makedirs(os.path.join(data_str, "control"))
    assert "STOP is not set" in so_deploy.get_queue_problem_str(data_str)
    Path(data_str, "control", "STOP").write_text("")
    Path(queue_str, "running", "20261129_x.json").write_text("{}")
    assert "a job is running (20261129_x)" in so_deploy.get_queue_problem_str(data_str)
    os.remove(os.path.join(queue_str, "running", "20261129_x.json"))
    # A HELD FLOCK ON runner.lock BLOCKS DEPLOY; A STALE OR MISSING FILE DOES NOT (M12-02)
    import subprocess
    lock_path_str = os.path.join(queue_str, "runner.lock")
    holder_code_str = (
        "import fcntl, sys; "
        "f = open(sys.argv[1], 'a+', encoding='utf-8'); "
        "fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB); "
        "print('LOCKED', flush=True); "
        "sys.stdin.read()"
    )
    holder_proc = subprocess.Popen([sys.executable, "-c", holder_code_str, lock_path_str],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder_proc.stdout.readline().strip() == "LOCKED"
        assert "runner.lock" in so_deploy.get_queue_problem_str(data_str)
    finally:
        holder_proc.stdin.close()
        holder_proc.wait(timeout=10)
    assert os.path.exists(lock_path_str) and so_deploy.get_queue_problem_str(data_str) == ""
    os.remove(lock_path_str)
    assert so_deploy.get_queue_problem_str(data_str) == ""
    judge_dict = so_deploy.get_judge_output_dict(["NEW_JUDGE_HASH=abc", "OLD_JUDGE_HASH=abd", "JUDGE_FILE_CHANGED=scripts/x.py",
                                                  "JUDGE_FILE_ADDED=so/a.py", "JUDGE_FILE_ADDED=so/b.py",
                                                  "JUDGE_FILE_REMOVED=so/old.py",
                                                  "PROTECTED_CHANGED=vm/y.sh", "PROTECTED_CHANGED=docs/z.md", "noise"])
    assert judge_dict["NEW_JUDGE_HASH"] == "abc" and judge_dict["OLD_JUDGE_HASH"] == "abd"
    assert judge_dict["judge_file_list"] == ["scripts/x.py"] and judge_dict["protected_list"] == ["vm/y.sh", "docs/z.md"]
    assert judge_dict["judge_added_list"] == ["so/a.py", "so/b.py"] and judge_dict["judge_removed_list"] == ["so/old.py"]
    deploy_src_str = Path(WORKSPACE_PATH_STR, "vm", "so_deploy.py").read_text(encoding="utf-8")
    deploy_body_str = deploy_src_str.split("def deploy(", 1)[1].split('if __name__ == "__main__":', 1)[0]
    assert "except KeyboardInterrupt:" in deploy_body_str
    # INSTALL STATE RECORDS AND BUCKETING (M10-08 FOLLOW-UP, 2026-12-09)
    good_rec_dict = so_deploy.get_record_dict(f"commit={'a' * 40}\ndirty=no\nutc=2026-12-09T12:00:00Z\n")
    assert good_rec_dict == {"commit": "a" * 40, "dirty": "no", "utc": "2026-12-09T12:00:00Z"}
    assert so_deploy.get_record_dict("commit=abcd1234\ndirty=no\n") == {}
    assert so_deploy.get_record_dict("") == {}
    need_dict = so_deploy.get_setup_need_dict([
        "vm/so_deploy.py", "vm/so_plan.py", "vm/check_vm_access.sh", "vm/backup/sources.txt",
        "docs/agents/FILE_FORMATS.md", "vm/README.md",
    ])
    assert need_dict["none_list"] == ["vm/so_deploy.py", "vm/so_plan.py", "vm/README.md"]
    assert need_dict["backup_list"] == ["vm/backup/sources.txt"]
    assert need_dict["setup_list"] == ["vm/check_vm_access.sh", "docs/agents/FILE_FORMATS.md"]
    # THE IMPORT SCAN: THIRD-PARTY ONLY, sklearn AND scipy SUBMODULES AS WRITTEN, THE SCIPY MODULES ALWAYS
    tree_str = tempfile.mkdtemp(prefix="so_vm_imports_")
    for rel_str, text_str in [("so/core/a.py", "import os\nimport numpy as np\nfrom so.core import b\nfrom . import c\n"),
                              ("scripts/run_x.py", "import run_y\nfrom sklearn.linear_model import Ridge\nimport pandas.api\n"),
                              ("scripts/run_y.py", "import json\n"),
                              ("experiments/exp99_x/design.py", "import lightgbm\nfrom experiments import z\n")]:
        Path(tree_str, rel_str).parent.mkdir(parents=True, exist_ok=True)
        Path(tree_str, rel_str).write_text(text_str, encoding="utf-8")
    module_list = check_imports.get_third_party_module_list(tree_str)
    assert module_list == ["lightgbm", "numpy", "pandas", "scipy", "scipy.linalg", "sklearn.linear_model"], module_list
    assert "lightgbm" in check_imports.get_third_party_module_list(WORKSPACE_PATH_STR)
    line_list, fail_int = check_imports.get_import_line_list(["json", "so_no_such_module_x"])
    assert fail_int == 1 and line_list[0].startswith("OK    import json") and line_list[1].startswith("FAIL  import so_no_such_module_x")
    # THE SETUP: libgomp1, THE TIMEOUT, NO disable OF THE RUNNER
    setup_str = Path(WORKSPACE_PATH_STR, "vm", "setup_vm.sh").read_text(encoding="utf-8")
    apt_line_str = next(line for line in setup_str.splitlines() if line.startswith("apt-get install -y -qq acl "))
    assert " libgomp1 " in apt_line_str + " ", apt_line_str
    assert "\nSO_QUEUE_JOB_TIMEOUT_HOURS=48\n" in setup_str
    assert "disable --quiet so-queue-runner" not in setup_str and "disable so-queue-runner" not in setup_str
    assert "/etc/so/setup_commit.txt" in setup_str
    assert setup_str.index('step "13. Access check"') < setup_str.index("> /etc/so/setup_commit.txt.new")
    # ACCESS CHECK ADDITIONS (M10 CHECK 2, M10-05, M10-07, 2026-12-09)
    access_str = Path(WORKSPACE_PATH_STR, "vm", "check_vm_access.sh").read_text(encoding="utf-8")
    for token_str in ["ss -Hltnp", "list:$PLANNER_DIR/plans", "ls-files --others", "-H @-"]:
        assert token_str in access_str, token_str
    assert not any("agent_token" in line_str and '-H "Authorization' in line_str for line_str in access_str.splitlines())
    # MANAGED SETTINGS EXCLUDES UNTRACKED/HOME INSTRUCTION FILES (M10-05, 2026-12-09)
    managed_dict = json.loads(Path(WORKSPACE_PATH_STR, "vm", "claude", "managed-settings.json").read_text(encoding="utf-8"))
    for exclude_str in ["**/CLAUDE.local.md", "/home/so_agent/CLAUDE.md", "/home/so_agent/agent_workspace/.claude/CLAUDE.md"]:
        assert exclude_str in managed_dict.get("claudeMdExcludes", []), exclude_str
    # THE VM BACKUP (2026-11-29): restic PINNED WITH A HASH, THE TOKEN AND THE BACKUP'S OWN SECRETS EXCLUDED, THE TIMER NOT
    # ENABLED BY THE INSTALLER, EVERY SOURCE AN ABSOLUTE PATH
    import re
    version_str = Path(WORKSPACE_PATH_STR, "vm", "versions.env").read_text(encoding="utf-8")
    assert "\nRESTIC_VERSION=0.19.1\n" in version_str and re.search(r"\nRESTIC_SHA256=[0-9a-f]{64}\n", version_str)
    exclude_list = [line for line in Path(WORKSPACE_PATH_STR, "vm", "backup", "excludes.txt").read_text(encoding="utf-8").splitlines()
                    if line.strip() and not line.startswith("#")]
    assert "/etc/so/git" in exclude_list and "/etc/so/backup" in exclude_list
    source_list = [line for line in Path(WORKSPACE_PATH_STR, "vm", "backup", "sources.txt").read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.startswith("#")]
    assert source_list and all(line.startswith("/") for line in source_list) and "/srv/so/data" in source_list
    for idx_a, src_a in enumerate(source_list):
        for idx_b, src_b in enumerate(source_list):
            if idx_a != idx_b:
                assert src_a != src_b and not src_a.startswith(src_b.rstrip("/") + "/"), (src_a, src_b)
    install_str = Path(WORKSPACE_PATH_STR, "vm", "backup", "install_backup.sh").read_text(encoding="utf-8")
    assert "enable --now so-backup.timer" not in install_str and "sha256sum -c" in install_str
    assert "records.txt" in install_str
    backup_str = Path(WORKSPACE_PATH_STR, "vm", "backup", "so-backup.sh").read_text(encoding="utf-8")
    assert "RESTIC_PASSWORD_FILE" in backup_str and "--password" not in backup_str
    assert "--records" in backup_str and "restore_tests.log" in backup_str
    assert "files live but none in the latest snapshot" in backup_str and "0 files (empty)" in backup_str
    assert "record path has no files in latest snapshot" not in backup_str
    record_list = [line for line in Path(WORKSPACE_PATH_STR, "vm", "backup", "records.txt").read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.startswith("#")]
    assert record_list and all(line.startswith("/") for line in record_list)
    for rec_str in record_list:
        assert any(rec_str == src_str or rec_str.startswith(src_str.rstrip("/") + "/") for src_str in source_list), rec_str
    # B9 PART 1 (2026-12-01): THE PERMISSIONS CHECK ACCEPTS WHAT THE RUNNER'S OWN WRITES GIVE (visible/state.json AS FOUND ON
    # so-vm ON 2026-11-30: OWNER so_runner, ENTRIES rwx UNDER A rw- MASK), AND NOTHING WIDER
    acl_check = load_module("check_data_permissions")
    managed_dict = {row[0]: row for row in acl_check.read_rows(os.path.join(WORKSPACE_PATH_STR, "vm", "data_acl.conf"))}
    visible_row = managed_dict["/srv/so/data/store04_experiments/visible"]
    want_dict = acl_check.expected_dict(visible_row, False, False)
    state_set = {("user", "", "rw-"), ("group", "", "rwx"), ("group", "so_status_readers", "r--"),
                 ("group", "so_grade_readers", "r--"), ("group", "so_data", "rwx"), ("mask", "", "rw-"), ("other", "", "---")}
    assert acl_check.effective(state_set) == acl_check.effective(want_dict["access"]) and state_set != set(want_dict["access"])
    wider_set = (state_set - {("mask", "", "rw-")}) | {("mask", "", "rwx")}
    assert acl_check.effective(wider_set) != acl_check.effective(want_dict["access"])
    reader_set = (state_set - {("group", "so_status_readers", "r--")}) | {("group", "so_status_readers", "rw-")}
    assert acl_check.effective(reader_set) != acl_check.effective(want_dict["access"])
    assert acl_check.accepted_owner_set(visible_row, False) == {"nico", "so_runner"}
    assert acl_check.accepted_owner_set(visible_row, True) == {"nico"}
    assert acl_check.accepted_owner_set(managed_dict["/srv/so/data/store01_rawzone"], False) == {"nico"}
    passed("so-vm tools: queue and deploy checks (arguments, commits, STOP, running job, lock, judge added/removed lines, "
           "interrupt handling, install state records), check_hashes requires an 8-64 lowercase hex --expect-judge, import scan "
           "(third-party only, submodules of scipy/sklearn as written), setup keeps libgomp1, the 48-hour timeout, the "
           "runner's enabled state, and records its commit; access check covers listeners, planner plans, instruction files "
           "and token scopes; managed settings excludes agent CLAUDE.md paths; the VM backup pins restic, saves /srv/so/data "
           "with no overlapping sources, excludes the token and its own secrets, verifies records.txt and logs restore tests, "
           "leaves the timer off; the permissions check accepts the runner's own writes (owner, ACL by what it grants) and nothing wider")


def test_planner_brief():
    """
    vm/so_brief.py (roadmap R5, fourth R5 pull request): the nicolas-only blocks are removed (inline and across lines;
    unpaired or nested markers are problems), idea entries are rewritten in the idea-entry format with only its fields
    (an unknown field is a problem), the scan finds what looks like a result of our runs (and not a branch name), the
    real docs/IDEA_LIST.md builds without a problem, every failed part of a made-up report gets its grade.py sentences,
    reruns of a version are grouped under the latest run, and the lessons file is created once and never rewritten.
    It reads no real data; git is used only to read config.py at HEAD (the version of a run without a manifest).

    Returns:
        None
    """
    # LOAD THE SCRIPT AND grade.py BY PATH (vm/ IS NOT A PACKAGE)
    import importlib.util
    import subprocess
    spec = importlib.util.spec_from_file_location("so_vm_so_brief", os.path.join(WORKSPACE_PATH_STR, "vm", "so_brief.py"))
    so_brief = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(so_brief)
    grade_module = so_brief.load_grade_module(Path(WORKSPACE_PATH_STR))
    open_str, close_str = so_brief.OPEN_MARK_STR, so_brief.CLOSE_MARK_STR
    # MARKERS: INLINE, ACROSS LINES, A LINE LEFT EMPTY IS DROPPED, UNPAIRED AND NESTED ARE PROBLEMS
    text_str = (f"a{open_str} +5%{close_str} b.\n{open_str}whole line{close_str}\nc {open_str}x\ny{close_str} d\nkept\n")
    public_dict = so_brief.get_public_text_dict(text_str)
    assert public_dict["text_str"] == "a b.\nc d\nkept\n" and public_dict["problem_list"] == [], public_dict
    assert so_brief.get_public_text_dict(f"a {open_str} b")["problem_list"]
    assert so_brief.get_public_text_dict(f"a {close_str} b")["problem_list"]
    assert so_brief.get_public_text_dict(f"{open_str}a{open_str}b{close_str}c{close_str}")["problem_list"]
    # AN ENTRY: HEADER ON TWO LINES, FIELDS IN THE FORMAT'S ORDER, CONTINUATION LINES JOINED, AN UNKNOWN FIELD REFUSED
    idea_str = ("#### Calendar (C)\n\n**C9. A test idea** · key `C:test` ·\n**Promise: low**\n"
                "- *Caveats:* last\n- *Status (2026-12-02):* **eligible**\n- *Mechanism:* one\n  two\n"
                f"- *Data:* none new{open_str} (ours: +3%){close_str}\n\nafter\n")
    ideas_dict = so_brief.get_ideas_dict(idea_str)
    assert ideas_dict["problem_list"] == [] and ideas_dict["entry_count"] == 1, ideas_dict
    assert ("### C9. A test idea · key `C:test` · Promise: low\n- Status (2026-12-02): **eligible**\n- Mechanism: one two\n"
            "- Data: none new\n- Caveats: last\n\nafter\n") in ideas_dict["text_str"], ideas_dict["text_str"]
    unknown_dict = so_brief.get_ideas_dict(idea_str.replace("- *Caveats:*", "- *Our result:*"))
    assert any("unknown field 'Our result'" in problem_str for problem_str in unknown_dict["problem_list"])
    # THE SCAN: OUR RESULTS ARE FOUND; PUBLISHED FIGURES, DESIGN NUMBERS AND A BRANCH NAME ARE NOT
    for bad_str in ["exp15 returned +203.68% vs buy-and-hold", "the design scored 12% in exp04's run", "at N = 260",
                    "above only 54 of 100 random-timing draws", "260 designs counted so far",
                    "its deflated Sharpe probability was 0.08"]:
        assert so_brief.get_result_problem_list(bad_str, "x"), bad_str
    for good_str in ["returns were 26% lower out of sample (McLean & Pontiff 2016)", "Variants: x in {0.5%, 1%}",
                     "the brief (agent branch `agent/exp15-vrp-exit`) found timing 2.6-7.0% a year below all-equity",
                     "exp14 v1.0, fail; ahead at zero slippage", "out for 1-3 days; Time out: 50-80%."]:
        assert so_brief.get_result_problem_list(good_str, "x") == [], good_str
    # THE LESSONS SCAN (2026-12-10, AUDIT M11-05): FLAGGED LINES NEVER LEAK INPUT DIGITS; CLEAN LINES PASS
    for bad_str in ["the drawdown was 12", "it ranked 3", "beat 54 of 100", "a Sharpe ratio of 0.41",
                    "lost 3%", "exp15 returned +203.68%"]:
        msg_list = so_brief.get_lessons_problem_list("\n" * 76 + bad_str)
        assert len(msg_list) == 1 and msg_list[0].startswith("PLANNER_LESSONS.md line 77: "), (bad_str, msg_list)
        assert not any(char_str.isdigit() for char_str in msg_list[0].split(": ", 1)[1]), (bad_str, msg_list)
    for good_str in ["exp17_index_reversal v1.0 (run exp17_index_reversal_20261210133102029430)",
                     "### PL-20261210-01: A design that steps aside briefly",
                     "failed even with zero slippage", "lag-1 reversal",
                     "In section 6, say whether", "the deflated Sharpe ratio is below the bar"]:
        assert so_brief.get_lessons_problem_list(good_str) == [], good_str
    brief_src_str = Path(WORKSPACE_PATH_STR, "vm", "so_brief.py").read_text(encoding="utf-8")
    run_brief_body_str = brief_src_str.split("def run_brief(", 1)[1].split('if __name__ == "__main__":', 1)[0]
    assert "get_lessons_problem_list(" in run_brief_body_str
    # THE REAL IDEA LIST BUILDS CLEAN, AND THE FAMILIES COVER EVERY LEDGER ROW
    real_idea_str = Path(WORKSPACE_PATH_STR, "docs", "IDEA_LIST.md").read_text(encoding="utf-8")
    real_dict = so_brief.get_ideas_dict(real_idea_str)
    assert real_dict["problem_list"] == [] and real_dict["entry_count"] >= 20, real_dict["problem_list"]
    assert so_brief.get_result_problem_list(real_dict["text_str"], "IDEAS.md") == []
    assert open_str not in real_dict["text_str"] and close_str not in real_dict["text_str"]
    ledger_str = Path(WORKSPACE_PATH_STR, "records", "family_ledger.csv").read_text(encoding="utf-8")
    families_dict = so_brief.get_families_dict(ledger_str, real_idea_str)
    assert families_dict["problem_list"] == [] and len(families_dict["ledger_dict"]) == len(ledger_str.strip().splitlines()) - 1
    assert "## T: Trend (3 of 3 ideas used, closed)" in families_dict["text_str"]
    # A MADE-UP DATA ROOT: ONE VERSION RUN TWICE (A TECHNICAL FAILURE, THEN A VERDICT), EVERY PART FAILED IN THE SECOND
    data_str = tempfile.mkdtemp(prefix="so_brief_")
    zone_str = os.path.join(data_str, "store04_experiments")
    os.makedirs(os.path.join(zone_str, "visible", "grades"))
    report_dict = {"failed_list": ["return", "consistency", "baselines", "multiple-testing"],
                   "look_ahead_dict": {"status_str": "pass", "pass_bool": True},
                   "return_dict": {"pass_bool": False, "strategy_total_return": 1.5},
                   "consistency_dict": {"pass_bool": False, "enough_decisive_bool": True},
                   "baseline_dict": {"pass_bool": False, "constant_pass_bool": False, "random_pass_bool": False},
                   "multiple_testing_dict": {"pass_bool": False, "dsr_pass_bool": False, "random_pass_bool": False},
                   "cost_sensitivity_list": [{"slippage_per_share": 0.0, "return_pass_bool": True}]}
    reason_dict = grade_module.REASON_DICT
    part_list = so_brief.get_failed_part_list(report_dict, grade_module)
    assert part_list == [("return", [reason_dict["return_passes_only_without_slippage"][1]]),
                         ("consistency", [reason_dict["behind_in_too_many_windows"][1]]),
                         ("baselines", [reason_dict["not_above_constant_exposure"][1], reason_dict["not_above_random_timing"][1]]),
                         ("multiple-testing", [reason_dict["deflated_sharpe_below_bar"][1],
                                               reason_dict["random_timing_count_above_bar"][1]])], part_list
    # AN OLDER REPORT WITHOUT THE DETAIL FIELDS: NO FAILURE IS CLAIMED THAT THE REPORT DOES NOT STATE
    old_part_list = so_brief.get_failed_part_list({"failed_list": ["consistency", "baselines", "multiple-testing"]}, grade_module)
    assert old_part_list == [("consistency", [so_brief.GENERIC_PART_DICT["consistency"]]),
                             ("baselines", [so_brief.GENERIC_PART_DICT["baselines"]]),
                             ("multiple-testing", [reason_dict["multiple_testing_failed"][1]])], old_part_list
    assert not any(character_str.isdigit() for sentence_str in so_brief.GENERIC_PART_DICT.values() for character_str in sentence_str)
    for run_id_str, finished_str, reason_str, report_bool in [("exp99_x_20261201000000000001", "2026-12-01T01:00:00", "crashed", False),
                                                              ("exp99_x_20261202000000000002", "2026-12-02T01:00:00",
                                                               "return_passes_only_without_slippage", True)]:
        grade_dict = grade_module.get_grade_from_reason_dict(reason_str)
        Path(zone_str, "visible", "grades", f"{run_id_str}.json").write_text(json.dumps(
            {"run_id": run_id_str, "design": "experiments/exp99_x", "design_commit": "a" * 40, "finished_ts": finished_str,
             "grade": grade_dict["grade_str"], "reason_code": reason_str, "reason": grade_dict["reason_str"],
             "audit": grade_dict["audit_str"]}), encoding="utf-8")
        if report_bool:
            os.makedirs(os.path.join(zone_str, "runs", run_id_str))
            Path(zone_str, "runs", run_id_str, "report.json").write_text(json.dumps(report_dict), encoding="utf-8")
            Path(zone_str, "runs", run_id_str, "manifest.json").write_text(json.dumps(
                {"design": {"experiment_name": "exp99_x", "protocol_version": "1.0"}}), encoding="utf-8")
    # THE VERSION OF A RUN WITHOUT A MANIFEST COMES FROM config.py AT THE COMMIT (design.py ONLY IMPORTS IT); HEAD, SO A
    # SHALLOW CLONE WORKS; A COMMIT THAT DOES NOT EXIST GIVES ""
    head_str = subprocess.run(["git", "rev-parse", "HEAD"], cwd=WORKSPACE_PATH_STR, stdout=subprocess.PIPE, text=True).stdout.strip()
    config_text_str = Path(WORKSPACE_PATH_STR, "experiments", "exp14_last_half_hour_exit", "config.py").read_text(encoding="utf-8")
    assert so_brief.get_commit_version_str(Path(WORKSPACE_PATH_STR), head_str, "exp14_last_half_hour_exit") == \
        so_brief.VERSION_PATTERN.search(config_text_str).group(1)
    assert so_brief.get_commit_version_str(Path(WORKSPACE_PATH_STR), "0" * 40, "exp14_last_half_hour_exit") == ""
    so_brief.get_commit_version_str = lambda workspace_path_in, commit_str_in, design_str_in: "1.0"
    record_dict = so_brief.get_run_record_list(data_str, Path(WORKSPACE_PATH_STR), grade_module)
    assert record_dict["problem_list"] == [] and len(record_dict["record_list"]) == 2, record_dict
    ledger_dict = {("exp99_x", "1.0"): {"family": "C", "idea": "C9", "variant": "1"}}
    runs_str = so_brief.get_runs_text_str(record_dict["record_list"], ledger_dict, grade_module)
    assert "## exp99_x v1.0 (family C, idea C9, variant 1 of 5)" in runs_str and runs_str.count("## exp99_x") == 1
    assert "- Grade: Failed: gain disappears after costs (run exp99_x_20261202000000000002, finished 2026-12-02)" in runs_str
    assert f"  - baselines: {reason_dict['not_above_constant_exposure'][1]}; " in runs_str
    assert "  - exp99_x_20261201000000000001 (finished 2026-12-01): Failed: technical problem: " in runs_str
    assert so_brief.get_result_problem_list(runs_str, "RUNS.md") == [] and "1.5" not in runs_str
    # A GRADE FILE THE REPORT WOULD NOT GIVE IS A NOTE FOR NICOLAS (NOT A STOP); A RUN WITHOUT A VERSION IS A PROBLEM
    wrong_path = Path(zone_str, "visible", "grades", "exp99_x_20261202000000000002.json")
    wrong_dict = json.loads(wrong_path.read_text(encoding="utf-8"))
    wrong_path.write_text(json.dumps(dict(wrong_dict, reason_code="return_below_comparable")), encoding="utf-8")
    wrong_record_dict = so_brief.get_run_record_list(data_str, Path(WORKSPACE_PATH_STR), grade_module)
    assert wrong_record_dict["problem_list"] == [] and len(wrong_record_dict["note_list"]) == 1, wrong_record_dict
    so_brief.get_commit_version_str = lambda workspace_path_in, commit_str_in, design_str_in: ""
    assert "no protocol version" in so_brief.get_run_record_list(data_str, Path(WORKSPACE_PATH_STR), grade_module)["problem_list"][0]
    # WRITING: OWNED FILES REPLACED OR REMOVED, THE LESSONS FILE CREATED ONCE AND KEPT, THE HASH STABLE
    brief_str = tempfile.mkdtemp(prefix="so_brief_out_")
    file_dict = {"IDEAS.md": "a\n", "RUNS.md": "b\n", "research/C9_RESEARCH_BRIEF.md": "c\n"}
    so_brief.write_brief_list(file_dict, brief_str)
    Path(brief_str, so_brief.LESSONS_FILE_STR).write_text("### PL-20261202-01: kept\n", encoding="utf-8")
    done_list = so_brief.write_brief_list({"IDEAS.md": "a2\n", "RUNS.md": "b\n"}, brief_str)
    assert done_list == ["wrote IDEAS.md", "removed research/C9_RESEARCH_BRIEF.md"], done_list
    assert Path(brief_str, so_brief.LESSONS_FILE_STR).read_text(encoding="utf-8") == "### PL-20261202-01: kept\n"
    assert so_brief.get_installed_dict(brief_str) == {"IDEAS.md": "a2\n", "RUNS.md": "b\n"}
    assert so_brief.get_build_hash_str(file_dict) == so_brief.get_build_hash_str(dict(reversed(list(file_dict.items()))))
    assert so_brief.get_diff_text_str({"IDEAS.md": "a\n"}, {"IDEAS.md": "a\n"}) == ""
    # THE GROUP CHECK (2026-12-07): research/ MADE IN A setgid BRIEF INHERITS setgid AND THE GROUP (NO chmod); A FOLDER
    # WITHOUT setgid IS A PROBLEM AND STOPS THE APPLY (POSIX ONLY: windows-tests RUNS THIS TEST TOO)
    if os.name == "posix":
        import shutil
        import stat
        group_brief_str = tempfile.mkdtemp(prefix="so_brief_group_")
        os.chmod(group_brief_str, 0o2750)
        so_brief.write_brief_list(file_dict, group_brief_str)
        research_mode_int = Path(group_brief_str, "research").stat().st_mode
        assert research_mode_int & stat.S_ISGID, oct(research_mode_int)
        assert stat.S_IMODE(research_mode_int) & 0o777 == 0o750, oct(research_mode_int)
        assert so_brief.get_group_problem_list(group_brief_str) == []
        os.chmod(Path(group_brief_str, "research"), 0o750)
        no_setgid_str = f"{Path(group_brief_str, 'research')} has no setgid"
        assert so_brief.get_group_problem_list(group_brief_str) == [no_setgid_str]
        try:
            so_brief.check_group_list(group_brief_str, "before writing")
            raise AssertionError("the group check did not stop")
        except so_brief.BriefStop as stop:
            assert "repair: sudo chgrp -R" in str(stop)
        shutil.rmtree(group_brief_str)
    passed("planner brief: nicolas-only blocks removed (inline, across lines; unpaired or nested refused), entries in the "
           "idea-entry format with only its fields, the result scan (ours found; published figures, design numbers, branch "
           "names not), the real idea list builds clean, every failed part named with grade.py's sentences, reruns grouped "
           "under the latest run, no failure claimed that an older report does not state, a disagreeing grade file noted, a run "
           "without a version refused, the lessons file created once and kept, research/ keeps the brief's setgid "
           "group (no chmod) and a folder without setgid stops the apply")


def test_plan_approval():
    """
    vm/so_plan.py (2026-12-10, roadmap R-4a, audit M11-06 and M10-01): header, sections, idea status, family ledger,
    designing models, section-1 stripping, blinding scan (including wrapped lines and allowed zero-slippage wording),
    safe file reading, and non-overwriting approval with APPROVALS.csv on synthetic data and temporary folders.

    Returns:
        None
    """
    # LOAD vm/so_plan.py, vm/so_brief.py AND so/runner/grade.py BY PATH
    import csv
    import importlib.util
    import shutil
    import stat
    plan_spec = importlib.util.spec_from_file_location("so_vm_so_plan", os.path.join(WORKSPACE_PATH_STR, "vm", "so_plan.py"))
    so_plan = importlib.util.module_from_spec(plan_spec)
    plan_spec.loader.exec_module(so_plan)
    brief_module = so_plan.load_module("so_plan_test_brief", Path(WORKSPACE_PATH_STR, "vm", "so_brief.py"))
    grade_module = so_plan.load_module("so_plan_test_grade", Path(WORKSPACE_PATH_STR, "so", "runner", "grade.py"))
    # SYNTHETIC VALID PLAN, IDEA LIST, LEDGER AND MODEL TABLE
    plan_name_str = "P-20261210-01_C9.md"
    plan_id_str = "P-20261210-01"
    brief_rel_str = "docs/research_briefs/C9_RESEARCH_BRIEF.md"
    valid_plan_str = (
        f"# Plan {plan_id_str}: Test calendar step-aside\n"
        f"Plan: {plan_id_str}\n"
        "Date: 2026-12-10\n"
        "Idea: C9 (key `C:test_cal`)\n"
        "Family: C, idea C9, variant 1 of 5\n"
        "Purpose: research\n"
        "Derived from: none\n"
        "Designed by: planner claude-opus-5-5 (trained to 2026-06), Nicolas\n"
        "Coder model: sonnet\n"
        "\n"
        "## 1. Why this idea now\n"
        "Earlier run got grade Failed: not better than buy-and-hold.\n"
        "\n"
        "## 2. Research brief\n"
        f"Copy `{brief_rel_str}` unchanged.\n"
        "\n"
        "## 3. Rules\n"
        "Stay invested except on the single synthetic test day.\n"
        "\n"
        "## 4. Candidates\n"
        "| Candidate | Rule |\n"
        "|---|---|\n"
        "| C9a | Day 1 |\n"
        "| C9b | Day 2 |\n"
        "| C9c | Day 3 |\n"
        "\n"
        "## 5. Data sources\n"
        "SPY daily bars (close known at 16:00 ET).\n"
        "\n"
        "## 6. Prediction\n"
        "Expected direction: fails even with zero slippage, or passes at zero slippage, fails at the standard slippage.\n"
        "\n"
        "## 7. Components\n"
        "Reuse existing daily engine.\n"
        "\n"
        "## 8. Tests\n"
        "Synthetic test of rule mechanics and no look-ahead.\n"
        "\n"
        "## 9. Budget\n"
        "Variant 1 of 5 for C9; 2 ideas left in family C.\n"
        "\n"
        "## 10. Stop and ask when\n"
        "Stop if any data source is missing.\n"
    )
    eligible_idea_str = (
        "#### Calendar (C)\n\n"
        "**C9. Synthetic calendar idea** · key `C:test_cal` · **Promise: medium**\n"
        "- *Status (2026-12-10):* **eligible**\n"
        "- *Mechanism:* synthetic test mechanism.\n"
    )
    selected_idea_str = eligible_idea_str.replace(
        "- *Status (2026-12-10):* **eligible**",
        f"- *Status:* **selected: exp99_x v1.0 (plan {plan_id_str})**",
    )
    parked_idea_str = eligible_idea_str.replace("**eligible**", "**parked (family closed)**")
    empty_ledger_str = "family,idea,experiment,protocol_version,variant\n"
    selected_ledger_str = empty_ledger_str + "C,C9,exp99_x,1.0,1\n"
    models_csv_str = "model_id,trained_to,source,checked\nclaude-opus-5-5,2026-06,test,2026-12-10\n"

    def run_check(plan_str_in=valid_plan_str, name_str_in=plan_name_str, idea_str_in=eligible_idea_str,
                  ledger_str_in=empty_ledger_str, approve_bool_in=False, brief_set_in=None,
                  edited_bool_in=False, planner_str_in=None):
        return so_plan.get_plan_problem_dict(
            plan_str_in, name_str_in, idea_str_in, ledger_str_in, models_csv_str,
            grade_module, approve_bool_in, brief_module,
            existing_brief_set_in={brief_rel_str} if brief_set_in is None else brief_set_in,
            edited_bool_in=edited_bool_in, planner_text_str_in=planner_str_in,
        )

    # 1. VALID PLAN PASSES IN CHECK MODE (ELIGIBLE) AND APPROVE MODE (SELECTED + LEDGER ROW); SECTION 1 STRIPPED
    check_res_dict = run_check()
    assert check_res_dict["problem_list"] == [], check_res_dict["problem_list"]
    assert "grade" not in check_res_dict["approved_text_str"].lower()
    assert "not better than buy-and-hold" not in check_res_dict["approved_text_str"].lower()
    approve_res_dict = run_check(idea_str_in=selected_idea_str, ledger_str_in=selected_ledger_str, approve_bool_in=True)
    assert approve_res_dict["problem_list"] == [], approve_res_dict["problem_list"]
    # 2. EACH SINGLE DEFECT GIVES AT LEAST ONE PROBLEM
    defect_list = [
        ("wrong plan id", run_check(plan_str_in=valid_plan_str.replace(f"Plan: {plan_id_str}", "Plan: P-20261210-99"))),
        ("impossible date", run_check(plan_str_in=valid_plan_str.replace("Date: 2026-12-10", "Date: 2026-02-30"))),
        ("unknown idea", run_check(plan_str_in=valid_plan_str.replace("C9", "C8"), name_str_in="P-20261210-01_C8.md")),
        ("wrong key", run_check(plan_str_in=valid_plan_str.replace("C:test_cal", "C:other_key"))),
        ("wrong variant", run_check(plan_str_in=valid_plan_str.replace("variant 1 of 5", "variant 6 of 5"))),
        ("unknown purpose", run_check(plan_str_in=valid_plan_str.replace("Purpose: research", "Purpose: exploration"))),
        ("unknown coder model", run_check(plan_str_in=valid_plan_str.replace("Coder model: sonnet", "Coder model: haiku"))),
        ("unknown model", run_check(plan_str_in=valid_plan_str.replace("claude-opus-5-5", "claude-unknown-1"))),
        ("wrong cutoff", run_check(plan_str_in=valid_plan_str.replace("2026-06", "2025-12"))),
        ("variant 2 derived none", run_check(
            plan_str_in=valid_plan_str.replace("variant 1 of 5", "variant 2 of 5"),
            idea_str_in=eligible_idea_str.replace("**eligible**", "**used (exp99_x v1.0)**"),
            ledger_str_in=selected_ledger_str,
        )),
        ("missing section", run_check(plan_str_in=valid_plan_str.replace("## 9. Budget\nVariant 1 of 5 for C9; 2 ideas left in family C.\n\n", ""))),
        ("sections out of order", run_check(plan_str_in=valid_plan_str.replace(
            "## 8. Tests\nSynthetic test of rule mechanics and no look-ahead.\n\n## 9. Budget\nVariant 1 of 5 for C9; 2 ideas left in family C.",
            "## 9. Budget\nVariant 1 of 5 for C9; 2 ideas left in family C.\n\n## 8. Tests\nSynthetic test of rule mechanics and no look-ahead.",
        ))),
        ("empty section", run_check(plan_str_in=valid_plan_str.replace("Stop if any data source is missing.", ""))),
        ("parked idea", run_check(idea_str_in=parked_idea_str)),
        ("approve with eligible", run_check(approve_bool_in=True)),
        ("approve without ledger row", run_check(idea_str_in=selected_idea_str, ledger_str_in=empty_ledger_str, approve_bool_in=True)),
        ("approve without brief file", run_check(idea_str_in=selected_idea_str, ledger_str_in=selected_ledger_str, approve_bool_in=True, brief_set_in=set())),
        ("planner holds Edited by Nicolas", run_check(
            plan_str_in=valid_plan_str.replace("Coder model: sonnet\n", "Coder model: sonnet\nEdited by Nicolas: tweaked\n"),
        )),
    ]
    for label_str, defect_res_dict in defect_list:
        assert defect_res_dict["problem_list"], f"expected problem for: {label_str}"
    # 3. BLINDING: GRADE WORD IN SECTION 6, WRAPPED REASON_DICT SENTENCE, RUN ID AND RESULT TEXT (NO '203' LEAKED)
    sec6_marker_str = "Expected direction: fails even with zero slippage, or passes at zero slippage, fails at the standard slippage."
    assert run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, "Previous run got grade Failed: technical problem."))["problem_list"]
    wrapped_reason_str = "ahead of buy-and-hold in too few\nof the decisive rolling windows"
    assert run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, wrapped_reason_str))["problem_list"]
    assert run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, "See exp15_pre_tom_exit_20261118170138683759."))["problem_list"]
    leak_res_dict = run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, "exp15 returned +203.68% in backtest."))
    assert leak_res_dict["problem_list"] and all("203" not in msg_str for msg_str in leak_res_dict["problem_list"]), leak_res_dict["problem_list"]
    # 3b. GRADES IN FREE WORDING (2026-12-12): OUTCOME WORD + EARLIER WORK IN ONE SENTENCE, ALSO ACROSS A LINE WRAP
    free_flag_list = ["The planner sees that a similar bet already failed under several keys.",
                      "exp15 did not work, so this version moves the window.",
                      "Earlier ideas in this family lost to buy-and-hold.",
                      "The X1 run was no better than holding.",
                      "This mechanism already\nfailed once."]
    for free_str in free_flag_list:
        free_res_dict = run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, free_str))
        assert any("free wording" in msg_str for msg_str in free_res_dict["problem_list"]), free_str
    free_clean_list = ["Expected direction: fails even with zero slippage; the look-ahead check passes.",
                       "If the look-ahead test failed, stop and ask.",
                       "Stop and ask when a synthetic test failed twice."]
    for free_str in free_clean_list:
        assert run_check(plan_str_in=valid_plan_str.replace(sec6_marker_str, free_str))["problem_list"] == [], free_str
    # 4. SAFE READING: BAD NAMES, SYMLINK (POSIX), SIZE LIMIT, INVALID UTF-8, ESCAPE CHARACTER
    tmp_root_str = tempfile.mkdtemp(prefix="so_plan_test_")
    try:
        for bad_name_str in ["../P-20261210-01_C9.md", "sub/P-20261210-01_C9.md", "P-20261210-01_C9.txt"]:
            try:
                so_plan.run_plan_action(bad_name_str, False, "", "", "a" * 40, Path(tmp_root_str), tmp_root_str, tmp_root_str, tmp_root_str)
                raise AssertionError(f"bad name accepted: {bad_name_str}")
            except so_plan.PlanStop:
                pass
        if os.name == "posix":
            real_target_path = Path(tmp_root_str, "real.md")
            real_target_path.write_text(valid_plan_str, encoding="utf-8")
            link_path = Path(tmp_root_str, "link.md")
            os.symlink(real_target_path, link_path)
            try:
                so_plan.read_plan_bytes(link_path)
                raise AssertionError("symlink was not refused")
            except so_plan.PlanStop:
                pass
        big_path = Path(tmp_root_str, "big.md")
        big_path.write_bytes(b"a" * (so_plan.MAX_PLAN_BYTES_INT + 1))
        try:
            so_plan.read_plan_bytes(big_path)
            raise AssertionError("oversized file was not refused")
        except so_plan.PlanStop:
            pass
        for bad_bytes, label_str in [(b"\xff\xfe", "invalid UTF-8"), (b"ok\x1b[31m\n", "escape character")]:
            try:
                so_plan.decode_plan_text_str(bad_bytes, label_str)
                raise AssertionError(f"{label_str} was not refused")
            except so_plan.PlanStop:
                pass
        # 5. APPROVING INTO A TEMPORARY FOLDER (CHECK, WRONG HASH, APPROVE, IDEMPOTENT REPEAT, DIFFERENT BYTES REFUSED)
        ws_path = Path(tmp_root_str, "ws")
        Path(ws_path, "docs", "research_briefs").mkdir(parents=True)
        Path(ws_path, "records").mkdir(parents=True)
        Path(ws_path, "docs", "IDEA_LIST.md").write_text(selected_idea_str, encoding="utf-8", newline="\n")
        Path(ws_path, "records", "family_ledger.csv").write_text(selected_ledger_str, encoding="utf-8", newline="\n")
        Path(ws_path, "records", "designing_models.csv").write_text(models_csv_str, encoding="utf-8", newline="\n")
        Path(ws_path, brief_rel_str).write_text("# Synthetic brief\n", encoding="utf-8", newline="\n")
        plans_path = Path(tmp_root_str, "plans")
        stage_path = Path(tmp_root_str, "stage")
        approved_path = Path(tmp_root_str, "approved")
        bad_hash_approved_path = Path(tmp_root_str, "approved_bad_hash")
        for folder_path in [plans_path, approved_path, bad_hash_approved_path]:
            folder_path.mkdir()
        Path(plans_path, plan_name_str).write_text(valid_plan_str, encoding="utf-8", newline="\n")
        expected_approved_dict = so_plan.get_approved_text_dict(valid_plan_str)
        expected_hash_str = expected_approved_dict["hash_str"]
        # CHECK MODE STAGES ONLY
        assert so_plan.run_plan_action(plan_name_str, False, "", "", "a" * 40, ws_path,
                                       str(plans_path), str(approved_path), str(stage_path)) == 0
        assert Path(stage_path, plan_name_str).is_file() and list(approved_path.iterdir()) == []
        # WRONG --expect-hash WRITES NOTHING
        try:
            so_plan.run_plan_action(plan_name_str, True, "0" * 12, "", "a" * 40, ws_path,
                                    str(plans_path), str(bad_hash_approved_path), str(stage_path))
            raise AssertionError("wrong expect-hash did not stop")
        except so_plan.PlanStop:
            pass
        assert list(bad_hash_approved_path.iterdir()) == []
        # APPROVE INSTALLS FILE (MODE 0640 ON POSIX) AND ONE APPROVALS.csv ROW
        assert so_plan.run_plan_action(plan_name_str, True, expected_hash_str[:12], "", "a" * 40, ws_path,
                                       str(plans_path), str(approved_path), str(stage_path)) == 0
        installed_path = Path(approved_path, plan_name_str)
        assert installed_path.is_file()
        assert installed_path.read_text(encoding="utf-8") == expected_approved_dict["text_str"]
        if os.name == "posix":
            assert stat.S_IMODE(installed_path.stat().st_mode) == 0o640
        with open(Path(approved_path, so_plan.APPROVALS_FILE_STR), "r", encoding="utf-8", newline="") as csv_file:
            rows_list = list(csv.DictReader(csv_file))
        assert len(rows_list) == 1 and rows_list[0]["plan"] == plan_id_str and rows_list[0]["sha256"] == expected_hash_str
        # APPROVING THE SAME AGAIN CHANGES NOTHING AND ADDS NO ROW
        assert so_plan.run_plan_action(plan_name_str, True, expected_hash_str[:12], "", "a" * 40, ws_path,
                                       str(plans_path), str(approved_path), str(stage_path)) == 0
        with open(Path(approved_path, so_plan.APPROVALS_FILE_STR), "r", encoding="utf-8", newline="") as csv_file:
            assert len(list(csv.DictReader(csv_file))) == 1
        # DIFFERENT BYTES UNDER THE SAME NAME ARE REFUSED AND OLD FILE IS UNCHANGED
        changed_plan_str = valid_plan_str.replace("Stop if any data source is missing.", "Stop if any source is missing.")
        Path(plans_path, plan_name_str).write_text(changed_plan_str, encoding="utf-8", newline="\n")
        changed_hash_str = so_plan.get_approved_text_dict(changed_plan_str)["hash_str"]
        try:
            so_plan.run_plan_action(plan_name_str, True, changed_hash_str[:12], "", "a" * 40, ws_path,
                                    str(plans_path), str(approved_path), str(stage_path))
            raise AssertionError("different bytes under the same name were not refused")
        except so_plan.PlanStop:
            pass
        assert installed_path.read_text(encoding="utf-8") == expected_approved_dict["text_str"]
    finally:
        shutil.rmtree(tmp_root_str)
    passed("plan approval (vm/so_plan.py): valid plan passes check and approve modes, all 18 single defects rejected, "
           "section 1 stripped, blinding scan catches grade words, grades in free wording, wrapped REASON_DICT sentences, run ids and result "
           "numbers without leaking digits while allowing zero-slippage wording, safe reading refuses bad names, "
           "symlinks, oversized files, invalid UTF-8 and control characters, and approval installs mode 0640 once with "
           "one APPROVALS.csv row without overwriting")


def test_frozen_helpers():
    """
    Shared helpers are frozen once a design has run with them (roadmap R5 components, 2026-12-03). The helper hash
    (so/runner/preregistration.py) covers the whole content of the unprotected so/ files a design imports, so a byte
    changed in one of them makes the design's next run fail at the judge. This finds it in CI instead: every experiment
    whose current protocol version has helper hashes in records/legacy/registered_versions.csv still has one of them,
    and every file in such a helper hash is listed in the component catalog's "Frozen files" section.

    Returns:
        None
    """
    # THE JUDGE'S OWN HELPER HASH AND REGISTER (READ ONLY)
    import re
    from so.runner import preregistration
    registered_path_str = preregistration.get_registered_versions_path_str()
    catalog_str = Path(WORKSPACE_PATH_STR, "docs", "agents", "COMPONENT_CATALOG.md").read_text(encoding="utf-8")
    assert "\n## Frozen files\n" in catalog_str, "the component catalog has no 'Frozen files' section"
    frozen_section_str = catalog_str.split("\n## Frozen files\n", 1)[1].split("\n## ", 1)[0]
    # EACH EXPERIMENT FOLDER: ITS NAME AND VERSION FROM config.py, ITS HASH NOW AGAINST THE REGISTERED ONES
    checked_list, frozen_set = [], set()
    for config_path in sorted(Path(WORKSPACE_PATH_STR, "experiments").glob("exp*/config.py")):
        config_text_str = config_path.read_text(encoding="utf-8")
        name_match = re.search(r'^EXPERIMENT_NAME = "([^"]+)"', config_text_str, re.M)
        version_match = re.search(r'^PROTOCOL_VERSION = "([^"]+)"', config_text_str, re.M)
        assert name_match and version_match, f"{config_path}: EXPERIMENT_NAME or PROTOCOL_VERSION not found"
        _version_dict, helper_dict = preregistration.get_registered_version_tuple(registered_path_str, name_match.group(1))
        registered_set = helper_dict.get(version_match.group(1), set())
        if not registered_set:
            continue
        current_dict = preregistration.get_design_helper_dict(str(config_path.parent / "design.py"), WORKSPACE_PATH_STR)
        assert current_dict["helper_hash"] in registered_set, (
            f"{name_match.group(1)} {version_match.group(1)}: shared helper code changed after a run "
            f"({current_dict['helper_file_list']}); extend with a new module, never change a frozen file")
        checked_list.append(name_match.group(1))
        frozen_set.update(current_dict["helper_file_list"])
    # THE REGISTER COVERS THE NINE EXPERIMENTS THAT RAN WITH HELPER HASHES; THE CATALOG NAMES EVERY FROZEN FILE
    assert len(checked_list) >= 9, checked_list
    assert {"so/features/rule_design.py", "so/features/view_history.py", "so/features/barrier_labels.py"} <= frozen_set, frozen_set
    missing_list = sorted(path_str for path_str in frozen_set if f"`{path_str}`" not in frozen_section_str)
    assert not missing_list, f"frozen files missing from the catalog's 'Frozen files' section: {missing_list}"
    passed(f"Frozen helpers: {len(checked_list)} registered experiments keep their helper hash; "
           f"{len(frozen_set)} frozen files, each listed in the component catalog")


# FUNCTION: APPEND_RESULTS_LOG REFUSES IN THE AGENTS PHASE (M6-04)
def test_append_results_log_phase_guard():
    """
    Phase 'agents', missing phase file, or unknown phase value exits 1 with the refusal message and leaves the log
    unchanged; phase 'development' appends rows as before.

    Returns:
        None
    """
    # TEMPORARY QUEUE, REPORT, LOG, AND PHASE FILES
    import contextlib
    import io
    import subprocess
    import pandas as pd
    import append_results_log
    temp_root_path = Path(tempfile.mkdtemp(prefix="so_append_log_"))
    path_dict = run_queue.get_queue_path_dict(str(temp_root_path / "queue"))
    run_id_str = "exp13_e1m1_robustness_20261209120000000000"
    run_folder_path = Path(path_dict["runs"]) / run_id_str
    run_folder_path.mkdir(parents=True)
    (run_folder_path / "report.json").write_text(json.dumps({
        "experiment_name_str": "exp13_e1m1_robustness", "protocol_version_str": "1.0",
        "label_str": "not email-worthy",
        "return_dict": {"strategy_total_return": 2.7385, "buy_hold_total_return": 1.9904},
        "failed_list": ["consistency"], "look_ahead_dict": {"status_str": "pass"},
    }), encoding="utf-8")
    Path(path_dict["run_index"]).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"run_id": run_id_str, "status": "done", "note": "test",
                   "finished_ts": "2026-12-09T12:00:00"}]).to_csv(path_dict["run_index"], index=False)
    initial_log_str = "# Results log\n\n| a |\n|---|\n"
    log_path = temp_root_path / "RESULTS_LOG.md"
    log_path.write_text(initial_log_str, encoding="utf-8")
    # AGENTS, MISSING, AND UNKNOWN PHASES ARE REFUSED WITHOUT WRITING
    agents_phase_path = temp_root_path / "agents.txt"
    agents_phase_path.write_text("agents\n", encoding="utf-8")
    unknown_phase_path = temp_root_path / "unknown.txt"
    unknown_phase_path.write_text("mystery\n", encoding="utf-8")
    missing_phase_path = temp_root_path / "missing.txt"
    for phase_path in [agents_phase_path, unknown_phase_path, missing_phase_path]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code_int = append_results_log.run_append_results_log_int(
                path_dict_in=path_dict, results_log_path_in=log_path, phase_path_in=phase_path)
        assert code_int == 1, f"expected exit 1 for {phase_path.name}, got {code_int}"
        assert append_results_log.AGENTS_PHASE_REFUSAL_STR in buf.getvalue(), buf.getvalue()
        assert log_path.read_text(encoding="utf-8") == initial_log_str, "log must not change on refusal"
    # CLI SUBPROCESS AGAINST REPOSITORY'S records/agent_phase.txt (agents) ALSO EXITS 1
    proc = subprocess.run([sys.executable, os.path.join(WORKSPACE_PATH_STR, "scripts", "append_results_log.py")],
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 1, proc.returncode
    assert append_results_log.AGENTS_PHASE_REFUSAL_STR in proc.stdout, proc.stdout
    # DEVELOPMENT PHASE KEEPS UNCHANGED BEHAVIOUR
    dev_phase_path = temp_root_path / "development.txt"
    dev_phase_path.write_text("development\n", encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code_int = append_results_log.run_append_results_log_int(
            path_dict_in=path_dict, results_log_path_in=log_path, phase_path_in=dev_phase_path)
    assert code_int == 0, f"expected exit 0 for development phase, got {code_int}"
    updated_log_str = log_path.read_text(encoding="utf-8")
    assert run_id_str in updated_log_str and "+273.85% vs +199.04%" in updated_log_str, updated_log_str
    passed("append_results_log refuses in agents/missing/unknown phase (exit 1, log unchanged) and appends in development")


# FUNCTION: POST-RUN ERROR FILES AS FAILED; RESUME WITH MANIFEST FILES WITHOUT RERUN (M12-03)
def test_queue_post_run_error_and_manifest_resume():
    """
    A raising post-run step leaves no claim in running/ and writes a failed record with a scrubbed post-run reason.
    A claim in running/ whose run folder already has manifest.json is filed without calling the run function.

    Returns:
        None
    """
    # TEMPORARY QUEUE FOR BOTH CASES
    zone_str = tempfile.mkdtemp(prefix="so_postrun_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    sent_list = []

    def send_func(path_dict_in, run_id_str_in, subject_str_in, body_str_in):
        sent_list.append(subject_str_in)
        return {"sent_bool": True, "detail": "fake"}

    # CASE 1: POST-RUN STEP RAISES -> FILED AS FAILED, NO CLAIM LEFT IN running/
    first_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "postrun", git_func_in=CLEAN_GIT_FUNC)
    original_email_func = run_queue.get_finished_run_email_tuple
    def broken_email_func(*args_in, **kwarg_dict_in):
        raise RuntimeError("email format crash 98765")
    run_queue.get_finished_run_email_tuple = broken_email_func
    try:
        result_list = run_fake_queue_list(path_dict, get_fake_run_func(path_dict, False), send_func)
    finally:
        run_queue.get_finished_run_email_tuple = original_email_func
    assert len(result_list) == 1 and result_list[0]["status"] == "failed", result_list
    assert result_list[0]["reason"] == "post-run error: RuntimeError", result_list[0]
    assert not os.listdir(path_dict["running"]), os.listdir(path_dict["running"])
    failed_file_str = os.path.join(path_dict["failed"], f"{first_dict['job_id']}.json")
    assert os.path.isfile(failed_file_str)
    filed_failed_dict = run_queue.read_json(failed_file_str)
    assert filed_failed_dict["status"] == "failed" and filed_failed_dict["reason"] == "post-run error: RuntimeError"
    # CASE 2: CLAIM IN running/ WHOSE RUN FOLDER ALREADY HAS manifest.json -> FILED WITHOUT CALLING run_func
    second_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "manifest_resume", git_func_in=CLEAN_GIT_FUNC)
    claimed_dict = run_queue.claim_job_dict(path_dict, second_dict, lambda: FAKE_JUDGE_STR)
    run_folder_str = os.path.join(path_dict["runs"], claimed_dict["run_id"])
    os.makedirs(run_folder_str, exist_ok=True)
    run_queue.write_json_atomic(os.path.join(run_folder_str, "manifest.json"), {
        "run_id": claimed_dict["run_id"], "verdict": {"label": "fail", "look_ahead": "pass"}})
    called_list = []
    def should_not_run_func(job_dict_in, run_id_str_in, log_path_str_in):
        called_list.append(run_id_str_in)
        return {"return_code": 0, "log_line_list": [], "timed_out_bool": False}
    run_fake_queue_list(path_dict, should_not_run_func, send_func)
    assert called_list == [], f"run_func should not be called when manifest.json exists: {called_list}"
    assert not os.listdir(path_dict["running"]), os.listdir(path_dict["running"])
    assert os.path.isfile(os.path.join(path_dict["done"], f"{second_dict['job_id']}.json"))
    passed("queue post-run error files as failed with claim removed; resume with manifest.json files without rerunning")


# FUNCTION: write_json_atomic ROUND-TRIPS AND LEAVES NO .tmp FILE (M12-08)
def test_write_json_atomic():
    """
    Content written with write_json_atomic round-trips cleanly and leaves no .tmp file in the folder.

    Returns:
        None
    """
    # WRITE AND OVERWRITE IN A TEMPORARY FOLDER
    temp_dir_str = tempfile.mkdtemp(prefix="so_atomic_json_")
    target_path_str = os.path.join(temp_dir_str, "payload.json")
    first_dict = {"a": 1, "nested": ["x", "y"]}
    second_dict = {"a": 2, "status": "ok"}
    run_queue.write_json_atomic(target_path_str, first_dict)
    assert run_queue.read_json(target_path_str) == first_dict
    run_queue.write_json_atomic(target_path_str, second_dict)
    assert run_queue.read_json(target_path_str) == second_dict
    leftover_list = [name_str for name_str in os.listdir(temp_dir_str) if name_str.endswith(".tmp")]
    assert leftover_list == [], f"leftover .tmp files: {leftover_list}"
    passed("write_json_atomic flushes/fsyncs, round-trips content, and leaves no .tmp file")


# FUNCTION: ATOMIC CSV CACHE WRITES AND CORRUPT-FILE REGENERATION IN MODE I (M5-08)
def test_atomic_csv_cache_write():
    """
    write_csv_file_to_path writes through <path>.tmp and os.replace, leaves no .tmp file, keeps valid files in mode I,
    and regenerates an unparseable file in mode I.

    Returns:
        None
    """
    # TEMPORARY FOLDER WITH VALID AND CORRUPT CSV FILES
    import pandas as pd
    from so.core.local_file_management import write_csv_file_to_path
    temp_dir_str = tempfile.mkdtemp(prefix="so_csv_atomic_")
    csv_path_str = os.path.join(temp_dir_str, "cache.csv")
    first_pdf = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    second_pdf = pd.DataFrame({"a": [9], "b": [8]})
    write_csv_file_to_path(first_pdf, csv_path_str, access_mode_in="I", alert_in=False)
    assert not os.path.exists(f"{csv_path_str}.tmp")
    assert list(pd.read_csv(csv_path_str)["a"]) == [1, 2]
    # MODE I KEEPS A VALID EXISTING FILE
    write_csv_file_to_path(second_pdf, csv_path_str, access_mode_in="I", alert_in=False)
    assert list(pd.read_csv(csv_path_str)["a"]) == [1, 2]
    # MODE I REGENERATES AN UNPARSEABLE FILE (EMPTY OR INVALID UTF-8)
    Path(csv_path_str).write_bytes(b"")
    write_csv_file_to_path(second_pdf, csv_path_str, access_mode_in="I", alert_in=False)
    assert not os.path.exists(f"{csv_path_str}.tmp")
    assert list(pd.read_csv(csv_path_str)["a"]) == [9]
    Path(csv_path_str).write_bytes(b"\xff\xfe\x00\x00")
    write_csv_file_to_path(first_pdf, csv_path_str, access_mode_in="I", alert_in=False)
    assert list(pd.read_csv(csv_path_str)["a"]) == [1, 2]
    passed("write_csv_file_to_path writes atomically via .tmp and regenerates unparseable files in mode I")


# FUNCTION: ACCOUNT CHECK OF scripts/check_experiment_ready.py (OS EFFECTIVE USER AND so_runner)
def test_check_experiment_ready_account():
    """
    check_experiment_ready.get_account_str() reads the effective OS user on POSIX (ignoring a cleared or spoofed
    USER/USERNAME), accepts so_runner, nico and so_agent for the folder check, refuses so_planner with exit 2 and a
    message naming the allowed accounts, and falls back to USER when pwd.getpwuid raises.

    Returns:
        None
    """
    # PATCHED OS EFFECTIVE USER AND ENVIRONMENT (WORKS ON BOTH POSIX AND WINDOWS)
    import contextlib
    import io
    import types
    from unittest.mock import patch
    import check_experiment_ready
    base_env_dict = {key_str: val_str for key_str, val_str in os.environ.items() if key_str not in ("USER", "USERNAME")}
    # ACCEPTED ACCOUNTS WITH USER/USERNAME REMOVED FROM THE ENVIRONMENT
    for account_str in ("so_runner", "nico", "so_agent"):
        fake_pwd = types.SimpleNamespace(getpwuid=lambda uid_int, name_str=account_str: types.SimpleNamespace(pw_name=name_str))
        called_list = []
        with patch.dict(os.environ, base_env_dict, clear=True), \
             patch.object(os, "geteuid", return_value=1001, create=True), \
             patch.dict(sys.modules, {"pwd": fake_pwd}), \
             patch.object(check_experiment_ready, "run_folder_check_report",
                          side_effect=lambda *args: (called_list.append(args), check_experiment_ready.ReadyReport())[1]):
            assert check_experiment_ready.get_account_str() == account_str
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    check_experiment_ready.main(["experiments/exp99_dummy"])
                assert False, f"expected SystemExit for {account_str}"
            except SystemExit as exit_err:
                assert exit_err.code == 0, f"{account_str}: expected exit 0, got {exit_err.code}: {buf.getvalue()}"
            assert len(called_list) == 1, f"{account_str}: folder check was not called"
    # REFUSED ACCOUNT: OS USER so_planner WITH USER=nico IN ENVIRONMENT
    planner_pwd = types.SimpleNamespace(getpwuid=lambda uid_int: types.SimpleNamespace(pw_name="so_planner"))
    spoofed_env_dict = dict(base_env_dict, USER="nico")
    called_list = []
    with patch.dict(os.environ, spoofed_env_dict, clear=True), \
         patch.object(os, "geteuid", return_value=1002, create=True), \
         patch.dict(sys.modules, {"pwd": planner_pwd}), \
         patch.object(check_experiment_ready, "run_folder_check_report",
                      side_effect=lambda *args: (called_list.append(args), check_experiment_ready.ReadyReport())[1]):
        assert check_experiment_ready.get_account_str() == "so_planner"
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                check_experiment_ready.main(["experiments/exp99_dummy"])
            assert False, "expected SystemExit for so_planner"
        except SystemExit as exit_err:
            assert exit_err.code == 2, f"expected exit 2, got {exit_err.code}"
        out_str = buf.getvalue()
        assert called_list == [], "refused account must not run folder check"
        assert "so_planner" in out_str, out_str
        for allowed_str in ("so_agent", "nico", "so_runner"):
            assert allowed_str in out_str, f"missing {allowed_str} in {out_str}"
    # FALLBACK TO USER WHEN pwd.getpwuid RAISES
    def raise_getpwuid(uid_int):
        raise KeyError(uid_int)
    broken_pwd = types.SimpleNamespace(getpwuid=raise_getpwuid)
    with patch.dict(os.environ, spoofed_env_dict, clear=True), \
         patch.object(os, "geteuid", return_value=9999, create=True), \
         patch.dict(sys.modules, {"pwd": broken_pwd}):
        assert check_experiment_ready.get_account_str() == "nico"
    passed("check_experiment_ready account check: OS effective user accepted for so_runner/nico/so_agent without USER, "
           "refuses so_planner even with USER=nico (exit 2), falls back to USER when pwd.getpwuid raises")


# FUNCTION: TEST THE CLOSURE-BY-REACH CHECK (AUDIT R-2)
def test_closure_by_reach():
    """
    Protected code reaches only protected or frozen files; dropping any reached glob reports it; test strings are not
    edges; frozen helpers come from registered_versions.csv.

    Returns:
        None
    """
    # REAL LIST: NO UNPROTECTED, UNFROZEN FILE REACHED; REACHED FROZEN HELPERS REPORTED
    from check_protected_paths import (get_closure_dict, get_frozen_helper_file_set, get_unprotected_closure_list)
    unprotected_list = get_unprotected_closure_list()
    assert unprotected_list == [], unprotected_list
    closure_dict = get_closure_dict()
    assert "so/features/barrier_labels.py" in closure_dict["frozen_list"], closure_dict["frozen_list"]
    assert "so/features/view_history.py" in closure_dict["frozen_list"], closure_dict["frozen_list"]
    # REMOVING EACH REACHED ENTRY FROM THE REAL GLOB LIST REPORTS THE EXPECTED FILE
    real_glob_list = read_protected_dict()["glob_list"]
    case_list = [
        ("so/features/context_features.py", "so/features/context_features.py"),
        ("scripts/execute_notebook.py", "scripts/execute_notebook.py"),
        ("scripts/check_experiment_ready.py", "scripts/check_experiment_ready.py"),
        ("tests/fractional_exposure_reference.py", "tests/fractional_exposure_reference.py"),
        ("experiments/_template/**", "experiments/_template/design.py"),
    ]
    for drop_glob_str, expect_path_str in case_list:
        reduced_list = [glob_str for glob_str in real_glob_list if glob_str != drop_glob_str]
        missing_list = get_unprotected_closure_list(reduced_list)
        assert expect_path_str in missing_list, f"dropping {drop_glob_str}: {missing_list}"
    # EMPTY FROZEN SET REPORTS REACHED FROZEN HELPERS
    unfrozen_list = get_unprotected_closure_list(frozen_set_in=set())
    assert "so/features/barrier_labels.py" in unfrozen_list, unfrozen_list
    # A PATH IN A TEST'S STRING IS NOT AN EDGE
    assert "tests/test_experiments.py" not in closure_dict["unprotected_list"], closure_dict["unprotected_list"]
    assert "tests/test_experiments.py" not in closure_dict["via_dict"], sorted(closure_dict["via_dict"])
    # THE FROZEN HELPER SET COVERS ALL THREE REGISTERED HELPER FILES
    frozen_set = get_frozen_helper_file_set()
    for path_str in ["so/features/rule_design.py", "so/features/view_history.py", "so/features/barrier_labels.py"]:
        assert path_str in frozen_set, sorted(frozen_set)
    passed("closure by reach (real list clean, notebook/join/string/bare/template edges caught, frozen set honoured, test strings ignored)")


# FUNCTION: TEST THE PR-J2 DECLARED CHANGE IN check_equivalence.py
def test_declared_change_pr_j2():
    """
    pr-j2-2026-12-09 explains lower_tier_dict, view_stamp_dict.manifest_sha256 and fractional random-timing draw
    fields; changing constant_exposure_total_return, failed_list or baseline_dict.pass_bool stays not equivalent.

    Returns:
        None
    """
    # MINIMAL BASELINE AND NEW RUN FOLDERS
    import copy
    import pandas as pd
    import check_equivalence
    root_str = tempfile.mkdtemp(prefix="equivalence_prj2_", dir=os.environ["SO_DATA_PATH"])
    base_report_dict = {
        "run_id_str": "exp_a_1", "experiment_name_str": "exp_a", "protocol_version_str": "1.0",
        "date1": "2010-01-04", "date2": "2020-12-31", "label_str": "fail", "verdict_pass_bool": False,
        "failed_list": ["return", "baselines"],
        "return_dict": {"strategy_total_return": 0.5, "pass_bool": False},
        "baseline_dict": {
            "pass_bool": False, "constant_exposure_total_return": 0.4, "constant_pass_bool": True,
            "random_timing_return_list": [0.1, 0.2, 0.3, 0.4], "random_timing_beaten_count": 3,
            "random_timing_beaten_share": 0.75, "random_pass_bool": False, "random_timing_switch_count": 10,
        },
        "multiple_testing_dict": {"design_count": 274, "random_timing_p": 0.2, "random_pass_bool": False,
                                  "random_timing_tail_dict": {"at_or_above_count": 1, "draw_count": 4, "p": 0.4,
                                                              "stopped_early_bool": False, "extension_bool": False,
                                                              "pass_bool": False}},
        "view_stamp_dict": {"window_id": "w1", "window_start": "2025-01-02", "built_ts": "2026-12-01T00:00:00"},
        "grade_dict": {"grade_str": "Not better than buy-and-hold"},
    }

    def make_run_str(name_str_in, report_in):
        folder_str = os.path.join(root_str, name_str_in)
        os.makedirs(os.path.join(folder_str, "candidates", "c0"), exist_ok=True)
        pd.DataFrame({"date": ["2010-01-04"], "target": [1.0]}).to_pickle(
            os.path.join(folder_str, "candidates", "c0", "decisions.pkl"))
        pd.Series([0.1]).to_pickle(os.path.join(folder_str, "candidates", "c0", "scores.pkl"))
        Path(folder_str, "report.json").write_text(json.dumps(report_in), encoding="utf-8")
        return folder_str

    base_str = make_run_str("base", base_report_dict)
    # (i) ONLY DECLARED PR-J2 CHANGES: EQUIVALENT WITH pr-j2-2026-12-09, NOT EQUIVALENT WITHOUT IT
    new_dict = copy.deepcopy(base_report_dict)
    new_dict["lower_tier_dict"] = {"verdict_str": "not reached", "reached_bool": False}
    new_dict["view_stamp_dict"]["manifest_sha256"] = "3651fe20" + "0" * 56
    new_dict["baseline_dict"]["random_timing_return_list"] = [0.11, 0.22, 0.33, 0.4]
    new_dict["baseline_dict"]["random_timing_beaten_count"] = 2
    new_str = make_run_str("new_ok", new_dict)
    assert not check_equivalence.get_equivalence_dict(base_str, new_str)["equivalent_bool"]
    ok_out_dict = check_equivalence.get_equivalence_dict(base_str, new_str, "pr-j2-2026-12-09")
    assert ok_out_dict["equivalent_bool"], ok_out_dict
    assert len(ok_out_dict["declared_difference_list"]) == 6
    # (ii) CHANGED constant_exposure_total_return: NOT EQUIVALENT
    bad_const_dict = copy.deepcopy(new_dict)
    bad_const_dict["baseline_dict"]["constant_exposure_total_return"] = 0.41
    assert not check_equivalence.get_equivalence_dict(base_str, make_run_str("bad_const", bad_const_dict), "pr-j2-2026-12-09")["equivalent_bool"]
    # (iii) CHANGED failed_list: NOT EQUIVALENT
    bad_fail_dict = copy.deepcopy(new_dict)
    bad_fail_dict["failed_list"] = ["return"]
    assert not check_equivalence.get_equivalence_dict(base_str, make_run_str("bad_fail", bad_fail_dict), "pr-j2-2026-12-09")["equivalent_bool"]
    # (iv) CHANGED baseline_dict.pass_bool: NOT EQUIVALENT
    bad_pass_dict = copy.deepcopy(new_dict)
    bad_pass_dict["baseline_dict"]["pass_bool"] = True
    assert not check_equivalence.get_equivalence_dict(base_str, make_run_str("bad_pass", bad_pass_dict), "pr-j2-2026-12-09")["equivalent_bool"]
    passed("declared change pr-j2-2026-12-09: accepts declared keys/draws; refuses constant exposure, failed_list and baseline pass_bool")


# TEST: vm/so_status.py CHECKS, CONFIRMATION, MAIL, HOST STATUS VALIDATION AND TEXT CHECKS
def test_so_status():
    """
    Args:
        None

    Returns:
        None
    """
    # LOAD vm/so_status.py BY PATH
    import datetime
    import importlib.util
    spec = importlib.util.spec_from_file_location("so_vm_so_status", os.path.join(WORKSPACE_PATH_STR, "vm", "so_status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    now_utc = datetime.datetime(2026, 12, 10, 12, 0, 0, tzinfo=datetime.timezone.utc)

    # HELPER: BUILD AN ALL-OK SYNTHETIC FACT DICT
    def make_ok_facts_dict():
        return {
            "runner_dict": {"enabled_str": "enabled", "active_str": "active"},
            "runner_restarts_int": 2,
            "prev_runner_restarts_int": 1,
            "stop_bool": False,
            "stop_mtime_utc": None,
            "state_mtime_utc": "2026-12-10T11:55:00Z",
            "running_count_int": 0,
            "pending_count_int": 0,
            "oldest_pending_mtime_utc": None,
            "services_dict": {u: "active" for u in mod.REQUIRED_SERVICE_LIST},
            "mail_queue_arrival_list": [now_utc.timestamp() - 600],
            "outbox_mtime_list": ["2026-11-01T00:00:00Z"],
            "backup_timer_enabled_str": "enabled",
            "backup_last_utc": "2026-12-09T01:00:00Z",  # 35h old
            "backup_last_exit_int": 0,
            "restore_newest_utc": "2026-11-01T00:00:00Z",
            "host_status_fact_dict": {
                "status_str": "ok",
                "data_dict": {
                    "received_utc": "2026-12-10T11:50:00Z",
                    "restart_pending_bool": False,
                    "pause_dict": {
                        "PauseUpdatesExpiryTime": "2026-12-20T12:00:00.1234567Z",
                        "PauseFeatureUpdatesEndTime": "2026-12-25T12:00:00Z",
                        "PauseQualityUpdatesEndTime": "2026-12-18T12:00:00+00:00",  # 8 days
                    },
                    "error_count_int": 0,
                },
                "error_str": "",
            },
            "clock_sync_str": "yes",
            "mem_total_kb_int": 16000000,
            "mem_avail_kb_int": 4000000,
            "disk_used_pct_dict": {"/": 40.0, "/srv": 55.0},
        }

    def checks_by_key_dict(fact_dict_in, dt_in=now_utc):
        return {c["key_str"]: c for c in mod.get_check_list(fact_dict_in, dt_in)}

    # 1. ALL 15 KEYS OK ON CLEAN FACTS
    all_keys_list = [
        "runner", "runner_restarts", "heartbeat", "waiting", "services", "mail_queue", "outbox",
        "backup", "restore_test", "host_status", "update_pause", "token", "clock", "memory", "disk",
    ]
    ok_map = checks_by_key_dict(make_ok_facts_dict())
    assert list(ok_map.keys()) == all_keys_list, list(ok_map.keys())
    for k in all_keys_list:
        assert ok_map[k]["level_str"] == "ok", (k, ok_map[k])

    # 2. EVERY KEY ALERTS ON BAD FACTS
    # runner
    f = make_ok_facts_dict()
    f["runner_dict"] = {"enabled_str": "enabled", "active_str": "failed"}
    assert checks_by_key_dict(f)["runner"]["level_str"] == "alert"
    # runner_restarts (delta >= 3 alerts; lower value ok)
    f = make_ok_facts_dict()
    f["runner_restarts_int"] = 5
    f["prev_runner_restarts_int"] = 2
    assert checks_by_key_dict(f)["runner_restarts"]["level_str"] == "alert"
    f["runner_restarts_int"] = 0
    f["prev_runner_restarts_int"] = 5
    assert checks_by_key_dict(f)["runner_restarts"]["level_str"] == "ok"
    # heartbeat (old alerts; old with STOP & nothing running ok; old with STOP & 1 running alerts)
    f = make_ok_facts_dict()
    f["state_mtime_utc"] = "2026-12-10T11:00:00Z"
    assert checks_by_key_dict(f)["heartbeat"]["level_str"] == "alert"
    f["stop_bool"] = True
    f["running_count_int"] = 0
    assert checks_by_key_dict(f)["heartbeat"]["level_str"] == "ok"
    f["running_count_int"] = 1
    assert checks_by_key_dict(f)["heartbeat"]["level_str"] == "alert"
    # waiting
    f = make_ok_facts_dict()
    f["stop_bool"] = True
    f["stop_mtime_utc"] = "2026-12-10T09:00:00Z"
    f["pending_count_int"] = 1
    f["oldest_pending_mtime_utc"] = "2026-12-10T09:00:00Z"
    assert checks_by_key_dict(f)["waiting"]["level_str"] == "alert"
    # services
    f = make_ok_facts_dict()
    f["services_dict"]["postfix"] = "inactive"
    assert checks_by_key_dict(f)["services"]["level_str"] == "alert"
    # mail_queue
    f = make_ok_facts_dict()
    f["mail_queue_arrival_list"] = [now_utc.timestamp() - 4000]
    assert checks_by_key_dict(f)["mail_queue"]["level_str"] == "alert"
    # outbox
    f = make_ok_facts_dict()
    f["outbox_mtime_list"] = ["2026-12-09T12:00:00Z"]
    assert checks_by_key_dict(f)["outbox"]["level_str"] == "alert"
    # backup: 35h ok (already checked), 37h alerts, exit 1 alerts
    f = make_ok_facts_dict()
    f["backup_last_utc"] = "2026-12-08T23:00:00Z"  # 37h old
    assert checks_by_key_dict(f)["backup"]["level_str"] == "alert"
    f = make_ok_facts_dict()
    f["backup_last_exit_int"] = 1
    assert checks_by_key_dict(f)["backup"]["level_str"] == "alert"
    # restore_test
    f = make_ok_facts_dict()
    f["restore_newest_utc"] = "2026-08-01T00:00:00Z"
    assert checks_by_key_dict(f)["restore_test"]["level_str"] == "alert"
    # host_status
    f = make_ok_facts_dict()
    f["host_status_fact_dict"]["data_dict"]["received_utc"] = "2026-12-10T10:30:00Z"
    assert checks_by_key_dict(f)["host_status"]["level_str"] == "alert"
    # update_pause: 8d ok (checked), 6d alerts, earliest end decides, 7 fractional digits parses
    assert mod.get_parsed_pause_dt("2026-12-20T12:00:00.1234567Z") is not None
    f = make_ok_facts_dict()
    f["host_status_fact_dict"]["data_dict"]["pause_dict"]["PauseQualityUpdatesEndTime"] = "2026-12-16T12:00:00.1234567Z"  # 6d
    assert checks_by_key_dict(f)["update_pause"]["level_str"] == "alert"
    # token
    near_expiry_utc = datetime.datetime(2027, 2, 10, 12, 0, 0, tzinfo=datetime.timezone.utc)
    assert checks_by_key_dict(make_ok_facts_dict(), near_expiry_utc)["token"]["level_str"] == "alert"
    # clock
    f = make_ok_facts_dict()
    f["clock_sync_str"] = "no"
    assert checks_by_key_dict(f)["clock"]["level_str"] == "alert"
    # memory
    f = make_ok_facts_dict()
    f["mem_avail_kb_int"] = 500000  # 3.1%
    assert checks_by_key_dict(f)["memory"]["level_str"] == "alert"
    # disk
    f = make_ok_facts_dict()
    f["disk_used_pct_dict"]["/srv"] = 92.5
    assert checks_by_key_dict(f)["disk"]["level_str"] == "alert"

    # 3. COLLECTOR ERROR GIVES unknown
    err_facts_dict = {
        "runner_error_str": "timeout",
        "runner_restarts_error_str": "timeout",
        "state_error_str": "PermissionError",
        "pending_error_str": "PermissionError",
        "services_error_str": "timeout",
        "mail_queue_error_str": "timeout",
        "outbox_error_str": "PermissionError",
        "backup_error_str": "timeout",
        "restore_error_str": "PermissionError",
        "host_status_fact_dict": {"status_str": "error", "data_dict": None, "error_str": "bad JSON"},
        "clock_error_str": "timeout",
        "memory_error_str": "OSError",
        "disk_error_str": "OSError",
    }
    unk_map = checks_by_key_dict(err_facts_dict)
    for k in all_keys_list:
        if k == "token":
            continue
        assert unk_map[k]["level_str"] == "unknown", (k, unk_map[k])

    # 4. CONFIRMING: FIRST SIGHT NO, 15 MIN LATER YES, 3 HOURS LATER NO
    confirm_checks_list = [mod.make_check_dict("clock", "alert", "NTPSynchronized=no", True)]
    t0 = now_utc
    r1 = mod.get_confirmed_state_dict(confirm_checks_list, {}, t0)
    assert "clock" not in r1["confirmed_dict"] and "clock" in r1["unconfirmed_dict"]
    state1_dict = {"run_utc": mod.get_utc_iso_str(t0), "confirmed_dict": r1["confirmed_dict"], "unconfirmed_dict": r1["unconfirmed_dict"]}
    t15 = t0 + datetime.timedelta(minutes=15)
    r2 = mod.get_confirmed_state_dict(confirm_checks_list, state1_dict, t15)
    assert "clock" in r2["confirmed_dict"] and "clock" not in r2["unconfirmed_dict"]
    t3h = t0 + datetime.timedelta(hours=3)
    r3 = mod.get_confirmed_state_dict(confirm_checks_list, state1_dict, t3h)
    assert "clock" not in r3["confirmed_dict"] and "clock" in r3["unconfirmed_dict"]
    # CONFIRMED KEY STAYS CONFIRMED 3 HOURS LATER (NO MAIL); DROPPED WHEN OK (ALL CLEAR)
    confirmed_state_dict = {
        "run_utc": mod.get_utc_iso_str(t15),
        "confirmed_dict": r2["confirmed_dict"],
        "unconfirmed_dict": {},
        "last_mailed_keys_list": ["clock"],
        "last_mailed_utc": mod.get_utc_iso_str(t15),
        "mail_owed_bool": False,
    }
    t15_plus_3h = t15 + datetime.timedelta(hours=3)
    r_still = mod.get_confirmed_state_dict(confirm_checks_list, confirmed_state_dict, t15_plus_3h)
    assert "clock" in r_still["confirmed_dict"] and "clock" not in r_still["unconfirmed_dict"]
    assert not mod.get_mail_decision_dict(confirmed_state_dict, r_still["confirmed_dict"], t15_plus_3h)["send_bool"]
    ok_clock_list = [mod.make_check_dict("clock", "ok", "NTPSynchronized=yes", True)]
    r_cleared = mod.get_confirmed_state_dict(ok_clock_list, confirmed_state_dict, t15_plus_3h)
    assert "clock" not in r_cleared["confirmed_dict"] and "clock" not in r_cleared["unconfirmed_dict"]
    m_clock_clear = mod.get_mail_decision_dict(confirmed_state_dict, r_cleared["confirmed_dict"], t15_plus_3h)
    assert m_clock_clear["send_bool"] and "all clear" in m_clock_clear["subject_str"]

    # 5. MAIL DECISIONS
    m_empty = mod.get_mail_decision_dict({}, {}, t0)
    assert not m_empty["send_bool"]
    m_new = mod.get_mail_decision_dict({}, {"disk": "over 90%"}, t0)
    assert m_new["send_bool"] and "ALERT (1)" in m_new["subject_str"]
    sent_state_dict = {"last_mailed_keys_list": ["disk"], "last_mailed_utc": mod.get_utc_iso_str(t0), "mail_owed_bool": False}
    m_1h = mod.get_mail_decision_dict(sent_state_dict, {"disk": "over 90%"}, t0 + datetime.timedelta(hours=1))
    assert not m_1h["send_bool"]
    m_25h = mod.get_mail_decision_dict(sent_state_dict, {"disk": "over 90%"}, t0 + datetime.timedelta(hours=25))
    assert m_25h["send_bool"] and m_25h["kind_str"] == "reminder"
    m_clear = mod.get_mail_decision_dict(sent_state_dict, {}, t0 + datetime.timedelta(hours=2))
    assert m_clear["send_bool"] and "all clear" in m_clear["subject_str"]
    owed_state_dict = {"last_mailed_keys_list": ["disk"], "last_mailed_utc": mod.get_utc_iso_str(t0), "mail_owed_bool": True}
    m_owed = mod.get_mail_decision_dict(owed_state_dict, {"disk": "over 90%"}, t0 + datetime.timedelta(minutes=15))
    assert m_owed["send_bool"]

    # 6. HOST STATUS FILE VALIDATION: SYMLINK, TOO BIG, NOT JSON, WRONG TYPES -> unknown
    with tempfile.TemporaryDirectory() as tmp_str:
        # too big
        big_path_str = os.path.join(tmp_str, "big.json")
        Path(big_path_str).write_bytes(b" " * (mod.HOST_STATUS_MAX_BYTES_INT + 10))
        assert mod.get_host_status_fact_dict(big_path_str)["status_str"] == "error"
        # not JSON
        bad_json_str = os.path.join(tmp_str, "bad.json")
        Path(bad_json_str).write_text("{not json", encoding="ascii")
        assert mod.get_host_status_fact_dict(bad_json_str)["status_str"] == "error"
        # wrong types
        wrong_type_str = os.path.join(tmp_str, "wrong.json")
        Path(wrong_type_str).write_text(json.dumps({"schema": "so-host-status/1", "host": 123}), encoding="ascii")
        assert mod.get_host_status_fact_dict(wrong_type_str)["status_str"] == "error"
        # symlink (POSIX only)
        if os.name == "posix":
            target_str = os.path.join(tmp_str, "real.json")
            link_str = os.path.join(tmp_str, "link.json")
            Path(target_str).write_text("{}", encoding="ascii")
            os.symlink(target_str, link_str)
            assert mod.get_host_status_fact_dict(link_str)["status_str"] == "error"

    # 7. TEXT CHECKS
    watch_svc_str = Path(WORKSPACE_PATH_STR, "vm", "systemd", "so-watch.service").read_text(encoding="utf-8")
    assert "NoNewPrivileges" not in watch_svc_str
    setup_sh_str = Path(WORKSPACE_PATH_STR, "vm", "setup_vm.sh").read_text(encoding="utf-8")
    assert 'if [ "$CI_MODE" -eq 0 ]; then\n    systemctl enable --now so-watch.timer' in setup_sh_str
    so_status_str = Path(WORKSPACE_PATH_STR, "vm", "so_status.py").read_text(encoding="utf-8")
    for forbidden_str in ("report.json", "run_index", "trial_log", "shell=True"):
        assert forbidden_str not in so_status_str, forbidden_str

    passed("vm/so_status.py: all 15 checks, confirmation, mail, host_status validation and text checks")


# FUNCTION: TEST THAT N ONLY GROWS IN THE QUEUE (M6-02)
def test_design_count_only_grows():
    """
    Tests get_recorded_design_count_max_int, get_count_problem_str, the queue pre-job check, watch_queue emailing once
    per reason, post-job rejection on a lower report N (without leaking the count to visible/status/), and recovered
    jobs staying in running/ while there is a problem.

    Returns:
        None
    """
    import csv
    import so.core.multiple_testing as mt_module
    zone_str = tempfile.mkdtemp(prefix="so_count_", dir=os.environ["SO_DATA_PATH"])
    path_dict = run_queue.get_queue_path_dict(zone_str)
    run_queue.make_runner_folder_list(path_dict)
    # 1. RECORDED MAXIMUM: MISSING, NO COLUMN, EMPTY CELLS, 277, 277.0, BAD CELL
    assert run_queue.get_recorded_design_count_max_int(path_dict) is None
    # FRESH ZONE WITH NO RUN INDEX AND NO TRIAL LOG: THE REAL FUNCTION GIVES ""
    assert run_queue.get_count_problem_str(path_dict) == ""
    with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
        csv.writer(index_file).writerow(["run_id", "status"])
        csv.writer(index_file).writerow(["r1", "done"])
    assert run_queue.get_recorded_design_count_max_int(path_dict) is None
    with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
        writer = csv.writer(index_file)
        writer.writerow(["run_id", "design_count"])
        writer.writerow(["r1", ""])
    assert run_queue.get_recorded_design_count_max_int(path_dict) is None
    with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
        writer = csv.writer(index_file)
        writer.writerow(["run_id", "design_count"])
        writer.writerow(["r1", ""])
        writer.writerow(["r2", "277"])
        writer.writerow(["r3", "277.0"])
    assert run_queue.get_recorded_design_count_max_int(path_dict) == 277
    with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
        writer = csv.writer(index_file)
        writer.writerow(["run_id", "design_count"])
        writer.writerow(["r1", "277.5"])
    try:
        run_queue.get_recorded_design_count_max_int(path_dict)
        raise AssertionError("bad design_count did not raise ValueError")
    except ValueError:
        pass
    # 2. PROBLEM TEXT: EQUAL/HIGHER OK; LOWER N, LOWER REPORT N, MISSING INDEX WITH DESIGNS, BAD CELL
    orig_count_func = mt_module.get_tried_design_count_dict
    fake_n_list = [277]
    fake_cur_list = [17]
    mt_module.get_tried_design_count_dict = lambda *args_in, **kwargs_in: {"total_count": fake_n_list[0], "current_count": fake_cur_list[0]}
    try:
        with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
            writer = csv.writer(index_file)
            writer.writerow(["run_id", "design_count"])
            writer.writerow(["r1", "277"])
        assert run_queue.get_count_problem_str(path_dict) == ""
        fake_n_list[0] = 280
        assert run_queue.get_count_problem_str(path_dict) == ""
        assert run_queue.get_count_problem_str(path_dict, 280) == ""
        fake_n_list[0] = 270
        problem_str = run_queue.get_count_problem_str(path_dict)
        assert problem_str.startswith("the count of designs tried fell") and "277" in problem_str and "270" in problem_str
        fake_n_list[0] = 280
        report_problem_str = run_queue.get_count_problem_str(path_dict, 275)
        assert report_problem_str.startswith("the count of designs tried fell") and "277" in report_problem_str and "275" in report_problem_str
        # MISSING INDEX WITH DESIGNS IN TRIAL LOG
        os.remove(path_dict["run_index"])
        fake_cur_list[0] = 20
        missing_problem_str = run_queue.get_count_problem_str(path_dict)
        assert missing_problem_str.startswith("the run index is missing") and "20" in missing_problem_str
        # BAD CELL FAILS CLOSED
        with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
            writer = csv.writer(index_file)
            writer.writerow(["run_id", "design_count"])
            writer.writerow(["r1", "bad"])
        bad_problem_str = run_queue.get_count_problem_str(path_dict)
        assert bad_problem_str.startswith("the count of designs tried cannot be checked (ValueError)")
        # 3. QUEUE: WITH A PROBLEM NO JOB STARTS AND IT STAYS IN pending/; watch_queue EMAILS ONCE OVER 3 LOOPS
        with open(path_dict["run_index"], "w", encoding="utf-8", newline="") as index_file:
            writer = csv.writer(index_file)
            writer.writerow(run_queue.RUN_INDEX_COLUMN_LIST)
            row_dict = {col_str: "" for col_str in run_queue.RUN_INDEX_COLUMN_LIST}
            row_dict.update({"run_id": "r_prev", "design_count": "277", "status": "done"})
            writer.writerow([row_dict[col_str] for col_str in run_queue.RUN_INDEX_COLUMN_LIST])
        fake_n_list[0] = 270
        pending_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "waits on count", git_func_in=CLEAN_GIT_FUNC)
        called_list, guard_mail_list = [], []
        def run_func(job_dict_in, run_id_str_in, log_path_str_in):
            called_list.append(job_dict_in["note"])
            return get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
        send_func = lambda *args_in: {"sent_bool": True, "detail": ""}
        guard_send_func = lambda *args_in: guard_mail_list.append(args_in[2]) or {"sent_bool": True, "detail": ""}
        assert run_fake_queue_list(path_dict, run_func, send_func) == [] and called_list == []
        assert os.path.isfile(os.path.join(path_dict["pending"], f"{pending_dict['job_id']}.json"))
        assert run_queue.watch_queue(path_dict, 0, 3, run_func, send_func, judge_func_in=lambda: FAKE_JUDGE_STR,
                                     git_func_in=fake_accepting_git_func, prepare_func_in=lambda job_in: FAKE_RUN_COMMIT_STR,
                                     guard_send_func_in=guard_send_func) == 0
        assert len(guard_mail_list) == 1 and "the count of designs tried fell" in guard_mail_list[0]
        # 4. RECOVERED JOB STAYS IN running/ WHILE THERE IS A PROBLEM
        rec_job_dict = {**pending_dict, "job_id": "20261210000000000001_abcdef_exp_rec", "run_id": "exp_rec_1",
                        "judge_commit": FAKE_JUDGE_STR}
        rec_path_str = os.path.join(path_dict["running"], f"{rec_job_dict['job_id']}.json")
        run_queue.write_job_file(rec_path_str, rec_job_dict)
        assert run_fake_queue_list(path_dict, run_func, send_func) == []
        assert os.path.isfile(rec_path_str)
        os.remove(rec_path_str)
        # 5. ONCE FIXED IT RUNS
        fake_n_list[0] = 277
        def ok_run_func(job_dict_in, run_id_str_in, log_path_str_in):
            result_dict = get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
            report_path_str = os.path.join(path_dict["runs"], run_id_str_in, "report.json")
            run_queue.write_json_atomic(report_path_str, {"multiple_testing_dict": {"design_count": 280}})
            return result_dict
        result_list = run_fake_queue_list(path_dict, ok_run_func, send_func)
        assert [r["status"] for r in result_list] == ["done"]
        # 6. POST-JOB REJECTION WHEN REPORT N IS LOWER THAN RECORDED MAX (280): FILED IN failed/, NO LEAK IN visible/status
        fake_n_list[0] = 280
        low_job_dict = run_queue.add_job_dict(path_dict, DESIGN_STR, "low report N", git_func_in=CLEAN_GIT_FUNC)
        def low_report_run_func(job_dict_in, run_id_str_in, log_path_str_in):
            result_dict = get_fake_run_func(path_dict, False)(job_dict_in, run_id_str_in, log_path_str_in)
            report_path_str = os.path.join(path_dict["runs"], run_id_str_in, "report.json")
            run_queue.write_json_atomic(report_path_str, {"multiple_testing_dict": {"design_count": 275}})
            return result_dict
        low_result_list = run_fake_queue_list(path_dict, low_report_run_func, send_func)
        assert len(low_result_list) == 1 and low_result_list[0]["status"] == "failed"
        assert low_result_list[0]["count_problem"] and "275" in low_result_list[0]["count_problem"]
        assert os.path.isfile(os.path.join(path_dict["failed"], f"{low_job_dict['job_id']}.json"))
        status_dict = run_queue.read_json(os.path.join(path_dict["status"], f"{low_job_dict['job_id']}.json"))
        status_fields_str = " ".join(str(status_dict.get(key_str) or "") for key_str in ("reason", "error_text", "error_type"))
        assert "count" not in status_fields_str.lower() and "280" not in status_fields_str and "275" not in status_fields_str
    finally:
        mt_module.get_tried_design_count_dict = orig_count_func
    passed("design count only grows (recorded max, problem text, pre-job block, watch emails once, recovered job waits, post-job reject without visible leak)")


# FUNCTION: TEST THE PLAN LINE, CANDIDATE CHECK AND so_queue PLAN VERIFICATION (M11-01)
def test_plan_line():
    """
    Tests that check_experiment_ready.get_plan_line_dict and vm/so_queue.get_plan_line_tuple agree on all cases,
    get_plan_candidate_dict on tables and lists, vm/so_queue.get_plan_bytes, get_readiness_command_list, and that the
    template PROTOCOL.md has exactly one Plan: line.

    Returns:
        None
    """
    import csv
    import hashlib
    import importlib.util
    ready_spec = importlib.util.spec_from_file_location("so_ready_plan_test",
                                                        os.path.join(WORKSPACE_PATH_STR, "scripts", "check_experiment_ready.py"))
    ready_mod = importlib.util.module_from_spec(ready_spec)
    ready_spec.loader.exec_module(ready_mod)
    queue_spec = importlib.util.spec_from_file_location("so_queue_plan_test",
                                                        os.path.join(WORKSPACE_PATH_STR, "vm", "so_queue.py"))
    so_queue = importlib.util.module_from_spec(queue_spec)
    queue_spec.loader.exec_module(so_queue)
    # 1. BOTH PARSERS AGREE ON ALL CASES
    sha_ok_str = "a" * 64
    case_list = [
        (f"Plan: P-20261215-01_X1.md sha256 {sha_ok_str}\n", "plan", "P-20261215-01_X1.md", sha_ok_str),
        ("Plan: none\n", "none", "", ""),
        ("No plan line here\n", "missing", "", ""),
        (f"Plan: none\nPlan: P-20261215-01_X1.md sha256 {sha_ok_str}\n", "invalid", "", ""),
        ("Plan: P-20261215-01_X1.md sha256 abcdef\n", "invalid", "", ""),
        (f"Plan: P-20261215-01_X1.md sha256 {'A' * 64}\n", "invalid", "", ""),
        (f"Plan: dir/P-20261215-01_X1.md sha256 {sha_ok_str}\n", "invalid", "", ""),
        (f"Plan: P-20261215-01_X1.md sha256 {sha_ok_str} extra\n", "invalid", "", ""),
    ]
    for text_str, exp_kind_str, exp_file_str, exp_sha_str in case_list:
        q_tuple = so_queue.get_plan_line_tuple(text_str)
        assert q_tuple == (exp_kind_str, exp_file_str, exp_sha_str), (text_str, q_tuple)
        r_dict = ready_mod.get_plan_line_dict(text_str)
        if exp_kind_str == "missing":
            assert r_dict is None, (text_str, r_dict)
        else:
            assert (r_dict["kind"], r_dict["file"], r_dict["sha256"]) == (exp_kind_str, exp_file_str, exp_sha_str), (text_str, r_dict)
    # 2. get_plan_candidate_dict: TABLE, BACKTICKS, # COLUMN, MISSING/EXTRA/REPEATED, AMENDED, LIST, WHOLE-WORD, NO SEC 4
    table_plan_str = "## 4. Candidates\n| # | Candidate | Rule |\n|---|---|---|\n| 1 | `A` | x |\n| 2 | `B` | y |\n## 5. End\n"
    assert ready_mod.get_plan_candidate_dict(table_plan_str, ["A", "B"])["mark"] == ready_mod.PASS_STR
    assert ready_mod.get_plan_candidate_dict(table_plan_str, ["v1.1|A", "v1.1|B"])["mark"] == ready_mod.PASS_STR
    assert ready_mod.get_plan_candidate_dict(table_plan_str, ["A"])["mark"] == ready_mod.FAIL_STR
    assert ready_mod.get_plan_candidate_dict(table_plan_str, ["A", "B", "C"])["mark"] == ready_mod.FAIL_STR
    assert ready_mod.get_plan_candidate_dict(table_plan_str, ["A", "A", "B"])["mark"] == ready_mod.FAIL_STR
    dup_plan_str = "## 4. Candidates\n| Name |\n|---|\n| A |\n| A |\n"
    assert ready_mod.get_plan_candidate_dict(dup_plan_str, ["A"])["mark"] == ready_mod.FAIL_STR
    short_row_plan_str = "## 4. Candidates\n| # | Candidate |\n|---|---|\n| 1 | A |\n| 2 |\n"
    assert ready_mod.get_plan_candidate_dict(short_row_plan_str, ["A"])["mark"] == ready_mod.FAIL_STR
    list_plan_str = "## 4. Candidates\n- alpha_one: first\n- beta_two: second\n## 5. End\n"
    assert ready_mod.get_plan_candidate_dict(list_plan_str, ["alpha_one", "beta_two"])["mark"] == ready_mod.HAND_STR
    assert ready_mod.get_plan_candidate_dict(list_plan_str, ["alpha"])["mark"] == ready_mod.FAIL_STR
    assert ready_mod.get_plan_candidate_dict("## 3. Data\ntext\n", ["A"])["mark"] == ready_mod.FAIL_STR
    # 3. get_plan_bytes: ACCEPTED WITH ROW, REFUSED FOR WRONG HASH, MISSING ROW, SYMLINK (POSIX), OVER LIMIT
    approved_dir_str = tempfile.mkdtemp(prefix="so_approved_", dir=os.environ["SO_DATA_PATH"])
    plan_name_str = "P-20261215-01_X1.md"
    plan_bytes = b"# Plan\n## 4. Candidates\n- A\n"
    plan_sha_str = hashlib.sha256(plan_bytes).hexdigest()
    Path(approved_dir_str, plan_name_str).write_bytes(plan_bytes)
    with open(os.path.join(approved_dir_str, "APPROVALS.csv"), "w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["approved_utc", "plan", "file", "sha256", "planner_sha256", "edited", "workspace_commit"])
        writer.writerow(["2026-12-10T00:00:00Z", "P-20261215-01", plan_name_str, plan_sha_str, plan_sha_str, "no", "a" * 40])
    assert so_queue.get_plan_bytes(plan_name_str, plan_sha_str, approved_dir_str) == plan_bytes
    for bad_args in [(plan_name_str, "b" * 64), ("P-20261215-02_X1.md", plan_sha_str)]:
        try:
            so_queue.get_plan_bytes(bad_args[0], bad_args[1], approved_dir_str)
            raise AssertionError(f"get_plan_bytes accepted {bad_args}")
        except so_queue.QueueStop:
            pass
    # MISSING ROW FOR A REAL FILE
    other_name_str = "P-20261215-02_X1.md"
    Path(approved_dir_str, other_name_str).write_bytes(plan_bytes)
    try:
        so_queue.get_plan_bytes(other_name_str, plan_sha_str, approved_dir_str)
        raise AssertionError("get_plan_bytes accepted file without APPROVALS.csv row")
    except so_queue.QueueStop:
        pass
    # FILE OVER LIMIT
    big_name_str = "P-20261215-03_X1.md"
    big_bytes = b"x" * (so_queue.PLAN_MAX_BYTES + 1)
    Path(approved_dir_str, big_name_str).write_bytes(big_bytes)
    try:
        so_queue.get_plan_bytes(big_name_str, hashlib.sha256(big_bytes).hexdigest(), approved_dir_str)
        raise AssertionError("get_plan_bytes accepted file over limit")
    except so_queue.QueueStop:
        pass
    # SYMLINK (POSIX ONLY)
    if os.name == "posix":
        link_name_str = "P-20261215-04_X1.md"
        os.symlink(os.path.join(approved_dir_str, plan_name_str), os.path.join(approved_dir_str, link_name_str))
        try:
            so_queue.get_plan_bytes(link_name_str, plan_sha_str, approved_dir_str)
            raise AssertionError("get_plan_bytes accepted symlink")
        except so_queue.QueueStop:
            pass
    # 4. get_readiness_command_list: DEFAULT UNCHANGED, --plan-stdin LAST WHEN ASKED
    cmd_default_list = so_queue.get_readiness_command_list("/opt/so/py", "experiments/exp01_a", "/srv/so/data")
    assert "--plan-stdin" not in cmd_default_list
    cmd_plan_list = so_queue.get_readiness_command_list("/opt/so/py", "experiments/exp01_a", "/srv/so/data", True)
    assert cmd_plan_list[:-1] == cmd_default_list and cmd_plan_list[-1] == "--plan-stdin"
    # 5. TEMPLATE PROTOCOL.md HAS EXACTLY ONE LINE STARTING "Plan:"
    template_text_str = Path(WORKSPACE_PATH_STR, "experiments", "_template", "PROTOCOL.md").read_text(encoding="utf-8")
    template_plan_list = [line_str for line_str in template_text_str.splitlines() if line_str.strip().lower().startswith("plan:")]
    assert len(template_plan_list) == 1, template_plan_list
    passed("plan line (parsers agree, candidate check on tables and lists, so_queue get_plan_bytes and command, template Plan: line)")


# RUN THE SUITE
if __name__ == "__main__":
    test_queue_runs_files_and_emails()
    test_queue_rejects_bad_pending_files()
    test_queue_claim_resume_and_give_up()
    test_queue_heartbeat_and_child_environment()
    test_queue_judge_from_main_run_commit()
    test_queue_stale_job_refused()
    test_queue_index_failure_files_once()
    test_queue_waits_for_deployed_judge()
    test_queue_windows_robustness()
    test_random_timing_tail_script()
    test_deflated_sharpe_tail_script()
    test_queue_run_index_upgrade()
    test_run_email_content()
    test_queue_kill_switch()
    test_queue_windows_update_guard()
    test_queue_host_status_guard()
    test_host_status_matches_receiver()
    test_freeze_v_reference()
    test_every_python_file_compiles()
    test_queue_timeout_kills_tree()
    test_queue_worktree_and_results_rows()
    test_email_outbox_and_smtp()
    test_protected_paths()
    test_closure_by_reach()
    test_notebooks_without_outputs()
    test_environment_lock()
    test_ledger_outside_repository()
    test_watch_log()
    test_check_equivalence()
    test_check_equivalence_tolerance()
    test_declared_change_pr_j2()
    test_designed_by_line()
    test_vm_tools()
    test_planner_brief()
    test_plan_approval()
    test_so_status()
    test_frozen_helpers()
    test_append_results_log_phase_guard()
    test_queue_post_run_error_and_manifest_resume()
    test_write_json_atomic()
    test_atomic_csv_cache_write()
    test_check_experiment_ready_account()
    test_design_count_only_grows()
    test_plan_line()
    print("\nAll tool tests passed ✅")
