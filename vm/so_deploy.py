#!/usr/bin/env python3
"""
vm/so_deploy.py (2026-11-29): deploy main to the judge on so-vm. The Linux port of scripts/deploy_runner.ps1 (design
section 9), doing what runbook 2026-11-24 section B did by hand. Run as nico in nico's clone, with STOP set and no job
running:

    python3 -I ~/workspace/vm/so_deploy.py --expect-commit <merge commit>

<merge commit> is the commit scripts/nico_merge.ps1 printed. In order, stopping at the first problem:
  1. nico, not root; sudo works (asks for the password once); STOP is set (control/STOP), no job is in queue/running/
     and no queue/runner.lock exists. Stricter than Windows on purpose (decided 2026-11-29): a deploy restarts the
     judge, so nothing may be running and nothing may start until you remove STOP yourself;
  2. the mirror is updated from GitHub (so_git's helper: so-git fetch-main), the runner clone fetches from it, and
     origin/main must be the expected commit;
  3. the runner clone has no change to tracked files and core.autocrlf is "true" (the registered folder hashes were
     taken with it; another value would make every registered version look changed);
  4. HEAD moves to the commit; the judge hash (so.runner.judge_identity of each commit's git objects, computed as
     so_runner with the runner's Python) of the last deployed commit and of the new one are printed with the judge
     files changed, added to or removed from the judge set, and other protected files changed between them. When the
     judge hash changes, or on a first deploy, you type the first 8
     characters of the new hash (the deploy is where a judge change must be seen);
  5. refs/deployed = the commit (a reflog entry with the time and the account), checked with HEAD;
  6. the service is restarted when it is enabled (so the new queue script runs), and the watch must log
     "watch started: pid <its pid>". STOP stays set: remove it when jobs may start.
An interruption before step 4 changes nothing; a failure or interruption between step 4's checkout and step 5's
update-ref moves HEAD back so HEAD and refs/deployed stay together; a failure or interruption after update-ref leaves
STOP set and asks to run the same deploy command again (M12-06, 2026-12-09). Standard library only; it opens no data
file (it lists the queue's running/ folder and reads the watch log's last lines).
"""

import argparse
import datetime
import fcntl
import os
import re
import subprocess
import sys
import time

# THE VM'S PATHS AND NAMES (vm/setup_vm.sh)
DATA_STR = "/srv/so/data"
RUNNER_WORKSPACE_STR = "/srv/so/runner_workspace"
RUNNER_PYTHON_STR = "/opt/so/venvs/main/bin/python"
GIT_HELPER_STR = "/usr/local/lib/so/so-git-helper"
SERVICE_STR = "so-queue-runner.service"
RUNNER_ACCOUNT_STR = "so_runner"
GIT_ACCOUNT_STR = "so_git"
NICO_ACCOUNT_STR = "nico"
RECORDED_AUTOCRLF_STR = "true"
DEPLOYED_REF_STR = "refs/deployed"
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")
# RECORD FILES WRITTEN BY vm/setup_vm.sh AND vm/backup/install_backup.sh (2026-12-09, M10-08 FOLLOW-UP)
SETUP_RECORD_STR = "/etc/so/setup_commit.txt"
BACKUP_RECORD_STR = "/etc/so/backup_install_commit.txt"
NO_INSTALL_PATH_SET = {
    "vm/so_deploy.py",
    "vm/so_queue.py",
    "vm/so_brief.py",
    "vm/so_plan.py",
    "vm/check_hashes.py",
    "vm/data_manifest.py",
    "vm/README.md",
}
BACKUP_UNIT_PATH_SET = {
    "vm/systemd/so-backup.service",
    "vm/systemd/so-backup.timer",
}
# THE WATCH MUST LOG ITS START WITHIN THIS TIME
WATCH_START_WAIT_SECONDS = 60
# THE JUDGE HASH OF A COMMIT FROM ITS GIT OBJECTS, AS IN deploy_runner.ps1 (RUN AS so_runner WITH THE RUNNER'S PYTHON,
# FROM STDIN; THE RUNNER CLONE'S OWN so.runner.judge_identity). "-" = NO EARLIER DEPLOY
JUDGE_CODE_STR = r'''
import subprocess
import sys
workspace_str, old_str, new_str = sys.argv[1], sys.argv[2], sys.argv[3]
old_str = "" if old_str == "-" else old_str
sys.path.insert(0, workspace_str)
from so.runner.judge_identity import (PROTECTED_LIST_FILE_STR, get_judge_glob_list, get_judge_glob_match_bool,
                                      get_judge_hash_from_reader_dict, get_judge_rel_path_list)
def get_git_bytes(arg_list_in):
    return subprocess.check_output(["git"] + list(arg_list_in), cwd=workspace_str)
def get_commit_judge_dict(commit_str_in):
    name_list = [name for name in get_git_bytes(["ls-tree", "-r", "--name-only", "-z", commit_str_in]).decode("utf-8").split("\0") if name]
    list_text_str = get_git_bytes(["show", f"{commit_str_in}:{PROTECTED_LIST_FILE_STR}"]).decode("utf-8")
    rel_list = get_judge_rel_path_list(name_list, list_text_str)
    hash_dict = get_judge_hash_from_reader_dict(rel_list, lambda rel_str: get_git_bytes(["show", f"{commit_str_in}:{rel_str}"]))
    return dict(hash_dict, rel_set=set(rel_list), glob_list=get_judge_glob_list(list_text_str))
new_dict = get_commit_judge_dict(new_str)
print(f"NEW_JUDGE_HASH={new_dict['judge_hash']}")
print(f"NEW_JUDGE_FILE_COUNT={new_dict['judge_file_count']}")
if old_str:
    old_dict = get_commit_judge_dict(old_str)
    print(f"OLD_JUDGE_HASH={old_dict['judge_hash']}")
    print(f"OLD_JUDGE_FILE_COUNT={old_dict['judge_file_count']}")
    changed_list = [name for name in get_git_bytes(["diff", "--name-only", "--no-renames", "-z", old_str, new_str]).decode("utf-8").split("\0") if name]
    for path_str in changed_list:
        if path_str in old_dict["rel_set"] or path_str in new_dict["rel_set"]:
            print(f"JUDGE_FILE_CHANGED={path_str}")
        elif get_judge_glob_match_bool(path_str, old_dict["glob_list"]) or get_judge_glob_match_bool(path_str, new_dict["glob_list"]):
            print(f"PROTECTED_CHANGED={path_str}")
    for path_str in sorted(new_dict["rel_set"] - old_dict["rel_set"]):
        print(f"JUDGE_FILE_ADDED={path_str}")
    for path_str in sorted(old_dict["rel_set"] - new_dict["rel_set"]):
        print(f"JUDGE_FILE_REMOVED={path_str}")
    print(f"CHANGED_FILE_COUNT={len(changed_list)}")
'''


# CLASS: A STOP WITH ITS MESSAGE
class DeployStop(Exception):
    """A check failed; the message says what to do."""


# FUNCTION: WHY THE QUEUE IS NOT READY FOR A DEPLOY ("" WHEN IT IS)
def get_queue_problem_str(data_str_in):
    """
    Args:
        data_str_in (str): The data root (SO_DATA_PATH)

    Returns:
        str: "" when STOP is set, queue/running/ holds no job file and no runner.lock exists; else the reason
    """
    # THE FILES THEMSELVES, NOT state.json: WITH STOP SET THE IDLE WATCH NO LONGER REWRITES state.json
    stop_str = os.path.join(data_str_in, "control", "STOP")
    queue_str = os.path.join(data_str_in, "store04_experiments", "queue")
    if not os.path.isfile(stop_str):
        return f"STOP is not set: touch {stop_str}, wait 90 seconds, then run this again"
    running_str = os.path.join(queue_str, "running")
    if not os.path.isdir(running_str):
        return f"{running_str} does not exist (wrong data root?)"
    job_list = sorted(name for name in os.listdir(running_str) if name.endswith(".json"))
    if job_list:
        return f"a job is running ({job_list[0][:-5]}): wait until it is done (STOP is set, so nothing new starts)"
    # CHECK WHETHER A RUNNER HOLDS AN EXCLUSIVE FLOCK ON runner.lock (A MISSING OR UNLOCKED FILE MEANS NO RUNNER)
    lock_path_str = os.path.join(queue_str, "runner.lock")
    try:
        lock_file = open(lock_path_str, "r", encoding="utf-8")
    except FileNotFoundError:
        lock_file = None
    if lock_file is not None:
        try:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return f"{lock_path_str} is locked: a pass is running; wait 90 seconds and run this again"
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        finally:
            lock_file.close()
    return ""


# FUNCTION: THE KEY=VALUE LINES OF THE JUDGE SCRIPT
def get_judge_output_dict(line_list_in):
    """
    Args:
        line_list_in (list[str]): Output lines of JUDGE_CODE_STR

    Returns:
        dict: the KEY=VALUE pairs, plus "judge_file_list", "judge_added_list", "judge_removed_list" and "protected_list"
              (the repeated keys)
    """
    # REPEATED KEYS ARE LISTS
    output_dict = {"judge_file_list": [], "judge_added_list": [], "judge_removed_list": [], "protected_list": []}
    for line_str in line_list_in:
        match = re.match(r"^([A-Z_]+)=(.*)$", line_str.strip())
        if not match:
            continue
        key_str, value_str = match.group(1), match.group(2)
        if key_str == "JUDGE_FILE_CHANGED":
            output_dict["judge_file_list"].append(value_str)
        elif key_str == "JUDGE_FILE_ADDED":
            output_dict["judge_added_list"].append(value_str)
        elif key_str == "JUDGE_FILE_REMOVED":
            output_dict["judge_removed_list"].append(value_str)
        elif key_str == "PROTECTED_CHANGED":
            output_dict["protected_list"].append(value_str)
        else:
            output_dict[key_str] = value_str
    return output_dict


# FUNCTION: PARSE A KEY=VALUE INSTALL RECORD FILE (2026-12-09, M10-08 FOLLOW-UP)
def get_record_dict(text_str_in):
    """
    Parse key=value lines from a setup or backup install record file.

    Args:
        text_str_in (str): File contents.

    Returns:
        dict: Parsed key-value pairs, or {} when 'commit' is missing or not 40 lowercase hex characters.
    """
    # PARSE KEY=VALUE LINES
    record_dict = {}
    for line_str in text_str_in.splitlines():
        stripped_str = line_str.strip()
        if not stripped_str or "=" not in stripped_str:
            continue
        key_str, value_str = stripped_str.split("=", 1)
        record_dict[key_str.strip()] = value_str.strip()
    if not COMMIT_PATTERN.match(record_dict.get("commit", "")):
        return {}
    return record_dict


# FUNCTION: SPLIT CHANGED PATHS INTO SETUP, BACKUP, AND NO-INSTALL BUCKETS (2026-12-09, M10-08 FOLLOW-UP)
def get_setup_need_dict(path_list_in):
    """
    Classify changed paths into those requiring no install, backup installer rerun, or setup_vm.sh rerun.

    Args:
        path_list_in (list[str]): Repository-relative paths from git diff.

    Returns:
        dict: Lists under keys "none_list", "backup_list", and "setup_list".
    """
    # SPLIT EACH PATH INTO ITS BUCKET
    none_list, backup_list, setup_list = [], [], []
    for path_str in path_list_in:
        if path_str in NO_INSTALL_PATH_SET:
            none_list.append(path_str)
        elif path_str.startswith("vm/backup/") or path_str in BACKUP_UNIT_PATH_SET:
            backup_list.append(path_str)
        elif path_str.startswith("vm/") or path_str == "docs/agents/FILE_FORMATS.md":
            setup_list.append(path_str)
    return {"none_list": none_list, "backup_list": backup_list, "setup_list": setup_list}


# FUNCTION: PRINT WHETHER setup_vm.sh OR install_backup.sh NEEDS A RERUN (2026-12-09, M10-08 FOLLOW-UP)
def print_install_state(target_str_in):
    """
    Compare /etc/so/setup_commit.txt and /etc/so/backup_install_commit.txt against the deployed commit.
    Information only: never stops the deploy and never restores HEAD.

    Args:
        target_str_in (str): The deployed target commit SHA.

    Returns:
        None
    """
    # CHECK EACH RECORD FILE AGAINST THE RUNNER CLONE'S GIT HISTORY
    print("install state:")
    check_list = [
        (SETUP_RECORD_STR, "vm/setup_vm.sh", "SETUP_RERUN_NEEDED", "setup_list"),
        (BACKUP_RECORD_STR, "vm/backup/install_backup.sh", "BACKUP_INSTALL_NEEDED", "backup_list"),
    ]
    for record_path_str, command_str, flag_str, list_key_str in check_list:
        try:
            with open(record_path_str, "r", encoding="utf-8") as record_file:
                record_dict = get_record_dict(record_file.read())
        except OSError:
            record_dict = {}
        if not record_dict:
            print(f"  {flag_str}=yes ({record_path_str}: no record: run {command_str})")
            continue
        recorded_commit_str = record_dict["commit"]
        if record_dict.get("dirty") == "yes":
            print(f"  WARNING: {record_path_str} recorded dirty=yes (utc={record_dict.get('utc', 'unknown')})")
        resolved_str = runner_git_line_str(["rev-parse", "--verify", "--quiet", f"{recorded_commit_str}^{{commit}}"])
        if not resolved_str:
            print(f"  {flag_str}=yes ({record_path_str} commit {recorded_commit_str[:8]} not found in runner clone: "
                  f"run {command_str})")
            continue
        diff_result = runner_git_list(["diff", "--name-only", "--no-renames", "-z", resolved_str, target_str_in,
                                       "--", "vm", "docs/agents/FILE_FORMATS.md"], check_bool_in=False)
        if diff_result.returncode != 0:
            print(f"  {flag_str}=yes (could not diff {recorded_commit_str[:8]}..{target_str_in[:8]}: run {command_str})")
            continue
        changed_list = [name for name in diff_result.stdout.split("\0") if name]
        need_list = get_setup_need_dict(changed_list)[list_key_str]
        if need_list:
            print(f"  {flag_str}=yes (since {recorded_commit_str[:8]}):")
            for path_str in need_list:
                print(f"    {path_str}")
        else:
            print(f"  {flag_str}=no (since {recorded_commit_str[:8]}, utc={record_dict.get('utc', 'unknown')})")


# FUNCTION: RUN A COMMAND; ITS EXIT CODE DECIDES
def run_list(command_list_in, input_str_in=None, check_bool_in=True):
    """
    Args:
        command_list_in (list[str]): The command
        input_str_in (str | None): Text for stdin
        check_bool_in (bool): Raise DeployStop on a non-zero exit

    Returns:
        subprocess.CompletedProcess: stdout and stderr as text
    """
    # FROM /, SO ANOTHER ACCOUNT NEVER STARTS IN nico's HOME
    result = subprocess.run(command_list_in, input=input_str_in, cwd="/", stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    if check_bool_in and result.returncode != 0:
        raise DeployStop(f"{' '.join(command_list_in[:8])} ... exit {result.returncode}: "
                         f"{(result.stderr or result.stdout).strip()[:500]}")
    return result


# FUNCTION: GIT IN THE RUNNER CLONE AS so_runner
def runner_git_list(argument_list_in, check_bool_in=True):
    """
    Args:
        argument_list_in (list[str]): git arguments
        check_bool_in (bool): Raise on a non-zero exit

    Returns:
        subprocess.CompletedProcess
    """
    # THE CLONE IS so_runner's OWN
    return run_list(["sudo", "-n", "-u", RUNNER_ACCOUNT_STR, "-H", "git", "-C", RUNNER_WORKSPACE_STR] + argument_list_in,
                    check_bool_in=check_bool_in)


# FUNCTION: ONE LINE OF GIT OUTPUT, OR "" WHEN GIT FAILS
def runner_git_line_str(argument_list_in):
    """
    Args:
        argument_list_in (list[str]): git arguments

    Returns:
        str: The first output line, or ""
    """
    # A FAILURE IS AN EMPTY ANSWER
    result = runner_git_list(argument_list_in, check_bool_in=False)
    line_list = result.stdout.splitlines()
    return line_list[0].strip() if result.returncode == 0 and line_list else ""


# FUNCTION: PUT HEAD BACK (A FAILED OR CANCELLED DEPLOY LEAVES HEAD AND refs/deployed TOGETHER)
def restore_head(commit_str_in):
    """
    Args:
        commit_str_in (str): HEAD before the deploy ("" = nothing to restore)

    Returns:
        None
    """
    # BEST EFFORT, WITH THE COMMAND TO RUN BY HAND
    if not commit_str_in:
        return
    result = runner_git_list(["checkout", "--quiet", "--force", "--detach", commit_str_in], check_bool_in=False)
    if result.returncode == 0:
        print(f"HEAD moved back to {commit_str_in[:8]}; refs/deployed unchanged")
    else:
        print(f"WARNING: could not move HEAD back; run: sudo -u {RUNNER_ACCOUNT_STR} -H git -C {RUNNER_WORKSPACE_STR} "
              f"checkout --force --detach {commit_str_in}")


# FUNCTION: WAIT FOR THE WATCH'S START LINE WITH THE SERVICE'S PID
def wait_watch_started_str(data_str_in, wait_seconds_in=WATCH_START_WAIT_SECONDS):
    """
    Args:
        data_str_in (str): The data root
        wait_seconds_in (float): How long to wait

    Returns:
        str: The service's main pid when its "watch started: pid <n>" line is in the log; else raises DeployStop
    """
    # THE LOG IS IN THE QUEUE (nico READS IT AS A MEMBER OF so_data)
    log_str = os.path.join(data_str_in, "store04_experiments", "queue", "logs", "runner_watch.log")
    deadline_float = time.monotonic() + wait_seconds_in
    pid_str = ""
    while time.monotonic() < deadline_float:
        time.sleep(2)
        pid_str = run_list(["systemctl", "show", "-p", "MainPID", "--value", SERVICE_STR], check_bool_in=False).stdout.strip()
        if pid_str and pid_str != "0" and os.path.isfile(log_str):
            with open(log_str, "r", encoding="utf-8", errors="replace") as log_file:
                tail_list = log_file.readlines()[-20:]
            if any(line_str.strip().endswith(f"watch started: pid {pid_str}") for line_str in tail_list):
                return pid_str
    raise DeployStop(f"the watch did not log 'watch started: pid {pid_str}' within {wait_seconds_in} s; check "
                     f"systemctl status {SERVICE_STR} and the end of {log_str}. "
                     f"STOP is still set; run the same deploy command again")


# FUNCTION: THE DEPLOY
def deploy(expect_str_in, data_str_in, input_func_in=input):
    """
    Args:
        expect_str_in (str): The commit to deploy (7 to 40 hex characters)
        data_str_in (str): The data root
        input_func_in (callable): Reads the typed confirmation

    Returns:
        str: The deployed commit (raises DeployStop on any problem)
    """
    # 1. THE ACCOUNT, sudo, STOP AND AN IDLE QUEUE
    if os.geteuid() == 0:
        raise DeployStop("run this as nico, not with sudo (it calls sudo itself)")
    import pwd
    user_str = pwd.getpwuid(os.geteuid()).pw_name
    if user_str != NICO_ACCOUNT_STR:
        raise DeployStop(f"run this as {NICO_ACCOUNT_STR} (this is {user_str})")
    if not re.match(r"^[0-9a-fA-F]{7,40}$", expect_str_in or ""):
        raise DeployStop("give the commit you expect to deploy: --expect-commit <sha> (the merge commit nico_merge.ps1 printed)")
    if subprocess.run(["sudo", "-v"], cwd="/").returncode != 0:
        raise DeployStop("sudo did not accept the password")
    problem_str = get_queue_problem_str(data_str_in)
    if problem_str:
        raise DeployStop(problem_str)
    print(f"STOP set, no job running, no runner.lock ({data_str_in})")
    # 2. THE MIRROR FROM GITHUB, THE CLONE FROM THE MIRROR; origin/main MUST BE THE EXPECTED COMMIT
    print(run_list(["sudo", "-n", "-u", GIT_ACCOUNT_STR, GIT_HELPER_STR, "fetch-main"]).stdout.strip())
    runner_git_list(["fetch", "--quiet", "origin"])
    target_str = runner_git_line_str(["rev-parse", "--verify", "origin/main^{commit}"])
    expected_str = runner_git_line_str(["rev-parse", "--verify", "--quiet", f"{expect_str_in}^{{commit}}"])
    if not COMMIT_PATTERN.match(target_str):
        raise DeployStop("origin/main does not resolve in the runner clone")
    if not expected_str:
        raise DeployStop(f"the commit {expect_str_in} is not in the runner clone after the fetch (merged? pushed?)")
    if expected_str != target_str:
        raise DeployStop(f"origin/main is {target_str[:8]}, you expected {expected_str[:8]}. Nothing changed "
                         f"(a later merge, or the wrong commit pasted)")
    current_str = runner_git_line_str(["rev-parse", "HEAD"])
    previous_str = runner_git_line_str(["rev-parse", "--verify", "--quiet", f"{DEPLOYED_REF_STR}^{{commit}}"])
    print(f"origin/main       {target_str} (as expected)")
    print(f"HEAD now          {current_str or '(none)'}")
    print(f"refs/deployed now {previous_str or '(none: first deploy)'}")
    # 3. A CLEAN CLONE WITH THE RECORDED LINE-ENDING SETTING
    autocrlf_str = runner_git_line_str(["config", "--get", "core.autocrlf"])
    if autocrlf_str != RECORDED_AUTOCRLF_STR:
        raise DeployStop(f"core.autocrlf of the runner clone is '{autocrlf_str}', recorded as '{RECORDED_AUTOCRLF_STR}'; "
                         f"registered versions were hashed with it. Restore it before any deploy")
    status_str = runner_git_list(["status", "--porcelain", "--untracked-files=no"]).stdout.strip()
    if status_str:
        raise DeployStop(f"the runner clone has changes to tracked files:\n{status_str[:800]}")
    # 4. HEAD TO THE TARGET; THE JUDGE BEFORE AND AFTER (M12-06: EVERY INTERRUPT ENDS IN A KNOWN STATE)
    deployed_bool = False
    try:
        if current_str != target_str:
            runner_git_list(["checkout", "--quiet", "--force", "--detach", target_str], check_bool_in=False)
            if runner_git_line_str(["rev-parse", "HEAD"]) != target_str:
                restore_head(current_str)
                raise DeployStop("the checkout failed")
            print(f"runner clone now at {runner_git_line_str(['log', '-1', '--format=%h %s'])}")
        else:
            print(f"clone already at origin/main ({target_str[:8]})")
        judge_result = run_list(["sudo", "-n", "-u", RUNNER_ACCOUNT_STR, "-H", RUNNER_PYTHON_STR, "-I", "-",
                                 RUNNER_WORKSPACE_STR, previous_str or "-", target_str],
                                input_str_in=JUDGE_CODE_STR, check_bool_in=False)
        judge_dict = get_judge_output_dict(judge_result.stdout.splitlines())
        if judge_result.returncode != 0 or "NEW_JUDGE_HASH" not in judge_dict or (previous_str and "OLD_JUDGE_HASH" not in judge_dict):
            restore_head(current_str)
            raise DeployStop(f"the judge hash could not be computed (exit {judge_result.returncode}): "
                             f"{(judge_result.stderr or judge_result.stdout).strip()[:800]}")
        new_hash_str, old_hash_str = judge_dict["NEW_JUDGE_HASH"], judge_dict.get("OLD_JUDGE_HASH", "")
        print("")
        if previous_str:
            print(f"judge hash before {old_hash_str} ({judge_dict.get('OLD_JUDGE_FILE_COUNT')} files, {previous_str[:8]})")
        print(f"judge hash after  {new_hash_str} ({judge_dict.get('NEW_JUDGE_FILE_COUNT')} files, {target_str[:8]})")
        if previous_str:
            print(f"files changed since the last deploy: {judge_dict.get('CHANGED_FILE_COUNT')}")
            print(f"  judge files changed:     {'' if judge_dict['judge_file_list'] else 'none'}")
            for path_str in judge_dict["judge_file_list"]:
                print(f"    {path_str}")
            print(f"  judge files added (in the judge set now, content may be unchanged): "
                  f"{'' if judge_dict['judge_added_list'] else 'none'}")
            for path_str in judge_dict["judge_added_list"]:
                print(f"    {path_str}")
            print(f"  judge files removed from the judge set: {'' if judge_dict['judge_removed_list'] else 'none'}")
            for path_str in judge_dict["judge_removed_list"]:
                print(f"    {path_str}")
            print(f"  other protected changed: {'' if judge_dict['protected_list'] else 'none'}")
            for path_str in judge_dict["protected_list"]:
                print(f"    {path_str}")
        if not previous_str or old_hash_str != new_hash_str:
            print("")
            print("THE JUDGE CHANGES. Results under the new judge are not directly comparable with earlier ones."
                  if previous_str else "FIRST DEPLOY of a judge in this clone.")
            typed_str = input_func_in("Type the first 8 characters of the new judge hash to deploy it (anything else cancels): ")
            if typed_str.strip() != new_hash_str[:8]:
                restore_head(current_str)
                raise DeployStop("CANCELLED: nothing deployed")
        else:
            print("judge hash unchanged")
        # 5. refs/deployed WITH A REFLOG ENTRY
        runner_git_list(["config", "core.logAllRefUpdates", "always"])
        stamp_str = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        update_result = runner_git_list(["update-ref", "-m", f"deploy {stamp_str} by {user_str} (vm/so_deploy.py) judge "
                                         f"{new_hash_str[:12]}", DEPLOYED_REF_STR, target_str], check_bool_in=False)
        if update_result.returncode != 0:
            restore_head(current_str)
            raise DeployStop(f"could not set refs/deployed: {update_result.stderr.strip()}")
        deployed_bool = True
        deployed_now_str = runner_git_line_str(["rev-parse", "--verify", f"{DEPLOYED_REF_STR}^{{commit}}"])
        head_now_str = runner_git_line_str(["rev-parse", "HEAD"])
        if deployed_now_str != target_str or head_now_str != target_str:
            raise DeployStop(f"after the deploy HEAD is {head_now_str} and refs/deployed is {deployed_now_str}; both should "
                             f"be {target_str}. STOP is still set; run the same deploy command again")
        print(f"HEAD and refs/deployed both at {target_str}")
        # 6. RESTART THE WATCH SO THE NEW QUEUE SCRIPT RUNS (STOP STAYS SET)
        enabled_str = run_list(["systemctl", "is-enabled", SERVICE_STR], check_bool_in=False).stdout.strip()
        if enabled_str == "enabled":
            run_list(["sudo", "-n", "systemctl", "restart", SERVICE_STR])
            pid_str = wait_watch_started_str(data_str_in)
            print(f"{SERVICE_STR} restarted: watch started, pid {pid_str}")
        else:
            print(f"{SERVICE_STR} is '{enabled_str}', not enabled: nothing restarted")
        print_install_state(target_str)
        print(f"STOP is still set. When jobs may start: rm {os.path.join(data_str_in, 'control', 'STOP')}")
        return target_str
    except KeyboardInterrupt:
        print("")
        if not deployed_bool:
            restore_head(current_str)
            raise DeployStop("CANCELLED (interrupted): HEAD moved back, refs/deployed unchanged, nothing deployed. "
                             "STOP is still set")
        raise DeployStop("INTERRUPTED after refs/deployed was set: STOP is still set; run the same deploy command "
                         "again to finish (it restarts the runner)")


# PARSE THE COMMAND
if __name__ == "__main__":
    # ONE COMMIT; THE DATA ROOT FROM SO_DATA_PATH OR THE VM'S DEFAULT
    parser = argparse.ArgumentParser(description="Deploy main to the judge on so-vm (STOP set, no job running).")
    parser.add_argument("--expect-commit", required=True, help="The merge commit nico_merge.ps1 printed")
    parser.add_argument("--data", default=os.environ.get("SO_DATA_PATH", "").strip() or DATA_STR,
                        help=f"The data root (default SO_DATA_PATH, else {DATA_STR})")
    arg_dict = parser.parse_args()
    try:
        deploy(arg_dict.expect_commit, arg_dict.data)
    except DeployStop as stop:
        print(f"STOP: {stop}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCANCELLED (interrupted): nothing changed; STOP is still set. "
              "Check: sudo -u so_runner -H git -C /srv/so/runner_workspace rev-parse HEAD refs/deployed")
        sys.exit(1)
