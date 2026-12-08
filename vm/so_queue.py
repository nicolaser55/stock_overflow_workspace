#!/usr/bin/env python3
"""
vm/so_queue.py (2026-11-29): queue one development run on so-vm, only at the deployed commit. The Linux port of
scripts/nico_queue.ps1 (review 2026-11-17, B4; design section 9). Run as nico from nico's clone, after the preregister
pull request is merged (scripts/nico_merge.ps1), pulled here and deployed (vm/so_deploy.py):

    cd ~/workspace && git pull --ff-only
    python3 -I vm/so_queue.py --experiment expNN_name --note "why this run"

Why: run_queue.py add records the commit it is given, and neither add nor the runner compares it with the deployed
judge; a job on an older commit runs the older copy of the design (finding A1). This refuses unless, after a fetch:
  1. the account is nico, --experiment and --note are given, and the clone has no change to tracked files;
  2. HEAD = origin/main = refs/deployed of the runner clone (read directly: with STOP set the idle watch does not
     rewrite state.json, so its "deployed_commit" can be old; it is shown for information);
  3. experiments/<experiment>/design.py exists;
  4. scripts/check_experiment_ready.py passes with --require-trial-log (the runner's pre-registration check, with the
     trial log, before the job exists). Since 2026-12-08 (audit AUD-20261207, M10-03) it runs as so_runner, in the
     runner clone (whose HEAD must be the deployed commit, so it holds the same files), with a clean environment:
     the check imports the design's design.py and config.py, code the coder writes, and that code must never run
     with nico's rights (nico can read the quarantine and the holdout, and has sudo). sudo asks for nico's password;
  5. you type the experiment name: queueing is the moment N is spent (the HAND lines of the check must be done).
Then it runs run_queue.py add experiments/<experiment> --commit <HEAD> --note <note> with the runner's Python (-I) and checks
that the job's commit is HEAD. With STOP set the job waits in pending/ until you remove STOP. Standard library only.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# THE VM'S PATHS (vm/setup_vm.sh)
DATA_STR = "/srv/so/data"
RUNNER_WORKSPACE_STR = "/srv/so/runner_workspace"
PYTHON_STR = "/opt/so/venvs/main/bin/python"
NICO_ACCOUNT_STR = "nico"
RUNNER_ACCOUNT_STR = "so_runner"
RUNNER_HOME_STR = "/home/so_runner"
DEPLOYED_REF_STR = "refs/deployed"
EXPERIMENT_PATTERN = re.compile(r"^exp\d+_[A-Za-z0-9_]+$")
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")


# CLASS: A STOP WITH ITS MESSAGE
class QueueStop(Exception):
    """A check failed; the message says what to do."""


# FUNCTION: WHY THE ARGUMENTS ARE NOT ACCEPTED ("" WHEN THEY ARE)
def get_argument_problem_str(experiment_str_in, note_str_in):
    """
    Args:
        experiment_str_in (str): The experiment folder name
        note_str_in (str): The reason for the run

    Returns:
        str: "" or the reason
    """
    # THE FOLDER NAME AND A ONE-LINE NOTE
    if not EXPERIMENT_PATTERN.match(experiment_str_in or ""):
        return f"name the experiment folder: --experiment expNN_name (got '{experiment_str_in}')"
    if not (note_str_in or "").strip():
        return 'give the reason for the run: --note "why"'
    if "\n" in note_str_in or "\r" in note_str_in:
        return "the note must be one line"
    return ""


# FUNCTION: WHY THE COMMITS DO NOT ALLOW A JOB ("" WHEN THEY DO)
def get_commit_problem_str(head_str_in, origin_main_str_in, deployed_str_in):
    """
    Args:
        head_str_in, origin_main_str_in, deployed_str_in (str): Full commits ("" = unknown)

    Returns:
        str: "" when HEAD = origin/main = the deployed commit; else the reason with the command to fix it
    """
    # THE SAME ORDER AS nico_queue.ps1
    if not COMMIT_PATTERN.match(deployed_str_in or ""):
        return f"nothing is deployed ({DEPLOYED_REF_STR} of {RUNNER_WORKSPACE_STR} does not resolve)"
    if not COMMIT_PATTERN.match(head_str_in or "") or head_str_in != origin_main_str_in:
        return "HEAD is not origin/main. Run: git checkout main && git pull --ff-only"
    if head_str_in != deployed_str_in:
        return (f"HEAD is not the deployed commit. Deploy origin/main first (STOP set, no job running): "
                f"python3 -I vm/so_deploy.py --expect-commit {origin_main_str_in}")
    return ""


# FUNCTION: THE READINESS CHECK'S COMMAND: AS so_runner, IN A CLEAN ENVIRONMENT (AUDIT M10-03)
def get_readiness_command_list(python_str_in, folder_str_in, data_str_in):
    """
    The command runs in the runner clone (cwd RUNNER_WORKSPACE_STR). sudo starts it as so_runner, which the OS keeps
    out of the quarantine, the holdout and sudo; env -i drops nico's environment, so only the variables named here
    reach the design code the check imports. No bytecode is written into the runner clone.

    Args:
        python_str_in (str): The runner's Python
        folder_str_in (str): experiments/<experiment>
        data_str_in (str): The data root

    Returns:
        list[str]: The command
    """
    # sudo, THEN env -i WITH THE FEW VARIABLES THE CHECK NEEDS
    return ["sudo", "-u", RUNNER_ACCOUNT_STR, "--", "/usr/bin/env", "-i", f"HOME={RUNNER_HOME_STR}", "PATH=/usr/bin:/bin",
            "LANG=C.UTF-8", f"SO_DATA_PATH={data_str_in}", "PYTHONDONTWRITEBYTECODE=1",
            python_str_in, "-I", "scripts/check_experiment_ready.py", folder_str_in, "--require-trial-log"]


# FUNCTION: RUN A COMMAND IN THE CLONE
def run_list(command_list_in, cwd_str_in, environment_dict_in=None, check_bool_in=True):
    """
    Args:
        command_list_in (list[str]): The command
        cwd_str_in (str): Where it runs
        environment_dict_in (dict | None): Its environment (None = this one)
        check_bool_in (bool): Raise QueueStop on a non-zero exit

    Returns:
        subprocess.CompletedProcess: stdout and stderr as text
    """
    # THE EXIT CODE DECIDES
    result = subprocess.run(command_list_in, cwd=cwd_str_in, env=environment_dict_in, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    if check_bool_in and result.returncode != 0:
        raise QueueStop(f"{' '.join(command_list_in[:6])} ... exit {result.returncode}: "
                        f"{(result.stderr or result.stdout).strip()[:800]}")
    return result


# FUNCTION: THE FIRST LINE OF A COMMAND, OR ""
def get_line_str(command_list_in, cwd_str_in):
    """
    Args:
        command_list_in (list[str]): The command
        cwd_str_in (str): Where it runs

    Returns:
        str: Its first output line, or "" when it fails
    """
    # A FAILURE IS AN EMPTY ANSWER
    result = run_list(command_list_in, cwd_str_in, check_bool_in=False)
    line_list = result.stdout.splitlines()
    return line_list[0].strip() if result.returncode == 0 and line_list else ""


# FUNCTION: QUEUE ONE JOB
def queue(experiment_str_in, note_str_in, workspace_str_in, data_str_in, python_str_in, input_func_in=input):
    """
    Args:
        experiment_str_in (str): expNN_name
        note_str_in (str): The reason for the run
        workspace_str_in (str): nico's clone
        data_str_in (str): The data root
        python_str_in (str): The runner's Python
        input_func_in (callable): Reads the typed confirmation

    Returns:
        dict: The job record run_queue.py add printed (raises QueueStop on any problem)
    """
    # 1. THE ACCOUNT, THE ARGUMENTS, A CLEAN CLONE
    import pwd
    user_str = pwd.getpwuid(os.geteuid()).pw_name
    if user_str != NICO_ACCOUNT_STR:
        raise QueueStop(f"queue as {NICO_ACCOUNT_STR} (this is {user_str})")
    problem_str = get_argument_problem_str(experiment_str_in, note_str_in)
    if problem_str:
        raise QueueStop(problem_str)
    if not os.access(python_str_in, os.X_OK):
        raise QueueStop(f"no Python at {python_str_in}")
    run_list(["git", "fetch", "--quiet", "origin"], workspace_str_in)
    status_str = run_list(["git", "status", "--porcelain", "--untracked-files=no"], workspace_str_in).stdout.strip()
    if status_str:
        raise QueueStop(f"uncommitted changes in {workspace_str_in} (commit, stash or discard them first):\n{status_str}")
    # 2. HEAD = origin/main = THE DEPLOYED JUDGE
    head_str = get_line_str(["git", "rev-parse", "HEAD"], workspace_str_in)
    origin_main_str = get_line_str(["git", "rev-parse", "--verify", "origin/main^{commit}"], workspace_str_in)
    deployed_str = get_line_str(["git", "-c", f"safe.directory={RUNNER_WORKSPACE_STR}", "-C", RUNNER_WORKSPACE_STR,
                                 "rev-parse", "--verify", "--quiet", f"{DEPLOYED_REF_STR}^{{commit}}"], "/")
    state_str = os.path.join(data_str_in, "store04_experiments", "visible", "state.json")
    try:
        with open(state_str, "r", encoding="utf-8") as state_file:
            state_deployed_str = str(json.load(state_file).get("deployed_commit") or "")
    except (OSError, ValueError, AttributeError):
        state_deployed_str = "(unreadable)"
    print(f"HEAD             {head_str}")
    print(f"origin/main      {origin_main_str}")
    print(f"refs/deployed    {deployed_str or '(none)'}   ({RUNNER_WORKSPACE_STR})")
    print(f"state.json says  {state_deployed_str or '(none)'}   (information: not rewritten while STOP is set)")
    problem_str = get_commit_problem_str(head_str, origin_main_str, deployed_str)
    if problem_str:
        raise QueueStop(problem_str)
    # THE RUNNER CLONE, WHERE THE READINESS CHECK RUNS, MUST BE AT THE DEPLOYED COMMIT TOO
    runner_head_str = get_line_str(["git", "-c", f"safe.directory={RUNNER_WORKSPACE_STR}", "-C", RUNNER_WORKSPACE_STR,
                                    "rev-parse", "--verify", "--quiet", "HEAD^{commit}"], "/")
    if runner_head_str != deployed_str:
        raise QueueStop(f"the runner clone's HEAD ({runner_head_str[:8] or 'unreadable'}) is not the deployed commit. "
                        f"Deploy again (STOP set, no job running): python3 -I vm/so_deploy.py --expect-commit {deployed_str}")
    # 3. THE DESIGN FOLDER
    folder_str = f"experiments/{experiment_str_in}"
    if not os.path.isfile(os.path.join(workspace_str_in, folder_str, "design.py")):
        raise QueueStop(f"{folder_str}/design.py does not exist at {head_str[:8]}")
    # 4. THE READINESS CHECK WITH THE TRIAL LOG, AS so_runner IN THE RUNNER CLONE (AUDIT M10-03)
    environment_dict = dict(os.environ, SO_DATA_PATH=data_str_in)
    print(f"\nreadiness check as {RUNNER_ACCOUNT_STR} in {RUNNER_WORKSPACE_STR} "
          f"(scripts/check_experiment_ready.py --require-trial-log; sudo may ask for your password):", flush=True)
    ready_int = subprocess.run(get_readiness_command_list(python_str_in, folder_str, data_str_in),
                               cwd=RUNNER_WORKSPACE_STR).returncode
    if ready_int != 0:
        raise QueueStop(f"the readiness check failed (exit {ready_int}). Nothing queued")
    # 5. THE DELIBERATE ACT: N IS SPENT WHEN THE JOB RUNS
    stop_bool = os.path.isfile(os.path.join(data_str_in, "control", "STOP"))
    print(f"\nAbout to queue {experiment_str_in} at {head_str}")
    print(f"  note: {note_str_in}")
    if stop_bool:
        print("  STOP is set: the job waits in pending/ until you remove it")
    typed_str = input_func_in("HAND lines checked? Type the experiment name to queue it (anything else cancels): ")
    if typed_str.strip() != experiment_str_in:
        raise QueueStop("CANCELLED: nothing queued")
    # 6. ADD THE JOB AT HEAD, THEN CHECK ITS COMMIT
    add_result = run_list([python_str_in, "-I", "scripts/run_queue.py", "add", folder_str, "--commit", head_str,
                           "--note", note_str_in], workspace_str_in, environment_dict, check_bool_in=False)
    if add_result.returncode != 0:
        raise QueueStop(f"run_queue.py add failed (exit {add_result.returncode}):\n{(add_result.stderr or add_result.stdout).strip()}")
    try:
        job_dict = json.loads(add_result.stdout)
    except ValueError:
        raise QueueStop(f"the job was probably added, but its output is not JSON:\n{add_result.stdout}")
    print(f"\nqueued job {job_dict.get('job_id')}")
    print(f"  design {job_dict.get('design')}")
    print(f"  commit {job_dict.get('commit')}")
    if job_dict.get("commit") != head_str:
        raise QueueStop(f"the job's commit is not HEAD ({head_str}). Remove "
                        f"{os.path.join(data_str_in, 'store04_experiments', 'queue', 'pending', str(job_dict.get('job_id')) + '.json')} "
                        f"before the runner takes it (set STOP first)")
    print("job commit = HEAD = origin/main = deployed commit")
    return job_dict


# PARSE THE COMMAND
if __name__ == "__main__":
    # THE EXPERIMENT AND THE NOTE; THE REST HAS THE VM'S DEFAULTS
    parser = argparse.ArgumentParser(description="Queue one run on so-vm at the deployed commit (nico only).")
    parser.add_argument("--experiment", required=True, help="expNN_name (a folder under experiments/)")
    parser.add_argument("--note", required=True, help="Why this run (one line; it goes into the trial rows)")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]), help="nico's clone (default: this one)")
    parser.add_argument("--data", default=os.environ.get("SO_DATA_PATH", "").strip() or DATA_STR,
                        help=f"The data root (default SO_DATA_PATH, else {DATA_STR})")
    parser.add_argument("--python", default=PYTHON_STR, help=f"The runner's Python (default {PYTHON_STR})")
    arg_dict = parser.parse_args()
    try:
        queue(arg_dict.experiment, arg_dict.note, arg_dict.workspace, arg_dict.data, arg_dict.python)
    except QueueStop as stop:
        print(f"STOP: {stop}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCANCELLED: nothing queued (if add had started, check queue/pending/)")
        sys.exit(1)
