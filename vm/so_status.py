#!/usr/bin/python3 -I
import argparse
import datetime
import email.message
import errno
try:
    import grp
except ImportError:
    grp = None
import json
import os
import re
import shutil
import smtplib
import stat
import subprocess
import sys
from pathlib import Path

"""
vm/so_status.py (2026-12-10, R-5): status command and 15-minute watcher for so-vm.

Two modes:
  python3 -I vm/so_status.py                    # nico, from the clone: one screen, read-only
  /usr/local/lib/so/so-status --watch           # root, every 15 minutes (so-watch.timer)
  /usr/local/lib/so/so-status --watch --dry-run # root: prints checks; writes and mails nothing

Shape: collect (small functions with 20 s timeout and isolated error handling) -> judge
(get_check_list, pure) -> report. Only names, counts, times and exit codes are read; no
result, grade, job content, log or email text is ever opened or printed. state.json is never
opened (only its modification time is read). Nothing here restarts, stops, deletes or changes
a service or job.

Known limit: a watcher on so-vm cannot report that so-vm itself is off.
"""

# PATHS ON so-vm
DATA_STR = "/srv/so/data"
WATCH_DIR_STR = "/var/lib/so_watch"
WATCH_STATUS_NAME_STR = "status.json"
WATCH_ALERTS_NAME_STR = "alerts.txt"
BACKUP_DIR_STR = "/var/lib/so_backup"
RUNNER_ENV_STR = "/etc/so/runner.env"
RUNNER_WORKSPACE_STR = "/srv/so/runner_workspace"
PLANS_APPROVED_STR = "/srv/so/plans/approved"
BRIEF_README_STR = "/home/so_planner/planner/brief/README.md"
DEPLOYED_REF_STR = "refs/deployed"
PROC_MEMINFO_STR = "/proc/meminfo"

# ABSOLUTE COMMAND PATHS (NEVER RUN THROUGH A SHELL)
SYSTEMCTL_BIN_STR = "/usr/bin/systemctl"
POSTQUEUE_BIN_STR = "/usr/sbin/postqueue"
TIMEDATECTL_BIN_STR = "/usr/bin/timedatectl"
GIT_BIN_STR = "/usr/bin/git"

# CHECK THRESHOLDS (EACH WITH ITS REASON)
COMMAND_TIMEOUT_SEC_INT = 20          # bound every external command so one hang never stalls the watcher
RUNNER_RESTARTS_DELTA_INT = 3         # 3+ restarts between 15-min runs indicates a crash loop
HEARTBEAT_MAX_AGE_MIN_INT = 30        # runner writes state.json every few minutes when active
HEARTBEAT_MAX_FUTURE_MIN_INT = 5      # tolerance for minor clock skew
WAITING_MIN_AGE_HOURS_INT = 2         # STOP + pending job waiting over 2h likely forgotten
MAIL_QUEUE_MAX_AGE_HOURS_INT = 1      # local relay should deliver within minutes; >1h means stuck
OUTBOX_MAX_AGE_DAYS_INT = 7           # runner writes .txt to outbox only when mail sending failed
BACKUP_MAX_AGE_HOURS_INT = 36         # nightly backup at 03:40; >36h means a missed night
RESTORE_TEST_MAX_AGE_DAYS_INT = 100   # quarterly restore test cadence (~90 days + margin)
HOST_STATUS_MAX_AGE_MIN_INT = 60      # host pushes every 5 min; >60 min means feed is down
UPDATE_PAUSE_MIN_DAYS_INT = 7         # warn 7 days before Windows Update pause expires
AGENT_TOKEN_EXPIRY_DATE_STR = "2027-02-16"  # GitHub fine-grained/classic token expiry from audit
TOKEN_WARN_DAYS_INT = 14              # warn 14 days before agent token expires
MEMORY_MIN_AVAILABLE_PCT_FLOAT = 5.0  # <5% MemAvailable risks OOM kills
DISK_MAX_USED_PCT_FLOAT = 90.0        # >90% disk usage risks failed writes
CONFIRM_MAX_AGE_MIN_INT = 60          # confirm alerts across two runs <=60 min apart (sleep tolerance)
WATCHER_STALE_MIN_INT = 60            # status command alerts if watcher has not run in >60 min
MAIL_REMINDER_HOURS_INT = 24          # repeat email reminder at most once per 24 hours
MAIL_TIMEOUT_SEC_INT = 30             # SMTP timeout for local relay
HOST_STATUS_MAX_BYTES_INT = 8192      # cap read size of host_status.json

# SERVICES THAT MUST BE ACTIVE ON so-vm
REQUIRED_SERVICE_LIST = [
    "postfix",
    "chrony",
    "nftables",
    "so-proxy@planner",
    "so-proxy@git",
    "so-proxy@agent",
]

# HOST STATUS SCHEMA (MATCHES vm/host_status_receive.py)
HOST_STATUS_SCHEMA_STR = "so-host-status/1"
RESTART_KEY_LIST = [
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
]
PAUSE_VALUE_LIST = ["PauseUpdatesExpiryTime", "PauseFeatureUpdatesEndTime", "PauseQualityUpdatesEndTime"]
HOST_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}")
UTC_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
PAUSE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,7})?(Z|[+-]\d{2}:\d{2})")
BACKUP_LINE_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+exit\s+(\d+)\b")
RESTORE_LINE_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+exit\s+0\s+records\b")
BRIEF_COMMIT_PATTERN = re.compile(r"workspace commit ([0-9a-f]{7,40})\b")
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")
MAX_ERROR_COUNT_INT = 10
MAX_ERROR_CHARS_INT = 200


# FUNCTION: SANITIZE ONE-LINE TEXT BY REPLACING NON-PRINTABLE CHARACTERS
def get_clean_text_str(text_str_in):
    """
    Args:
        text_str_in (str): Raw text

    Returns:
        str: Single-line printable ASCII/Unicode text with control chars replaced by '?'
    """
    # REPLACE ANY NON-PRINTABLE CHARACTER WITH '?'
    return "".join(ch_str if ch_str.isprintable() else "?" for ch_str in str(text_str_in))


# FUNCTION: FORMAT AN AWARE UTC DATETIME AS YYYY-MM-DDTHH:MM:SSZ
def get_utc_iso_str(dt_in):
    """
    Args:
        dt_in (datetime.datetime): Aware datetime

    Returns:
        str: ISO-8601 UTC string ending in Z
    """
    # CONVERT TO UTC AND FORMAT
    return dt_in.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# FUNCTION: PARSE A YYYY-MM-DDTHH:MM:SSZ STRING TO AWARE UTC DATETIME
def get_parsed_utc_dt(iso_str_in):
    """
    Args:
        iso_str_in (str): UTC timestamp string

    Returns:
        datetime.datetime | None: Aware UTC datetime, or None if invalid
    """
    # PARSE STRICT UTC FORMAT
    if not isinstance(iso_str_in, str) or not UTC_PATTERN.fullmatch(iso_str_in):
        return None
    try:
        return datetime.datetime.strptime(iso_str_in, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


# FUNCTION: PARSE A WINDOWS UPDATE PAUSE TIMESTAMP (UP TO 7 FRACTIONAL DIGITS) TO AWARE UTC
def get_parsed_pause_dt(pause_str_in):
    """
    Args:
        pause_str_in (str): Registry pause timestamp with timezone

    Returns:
        datetime.datetime | None: Aware UTC datetime, or None if invalid
    """
    # VALIDATE FORMAT AND TRUNCATE FRACTIONAL SECONDS TO 6 DIGITS FOR PYTHON COMPATIBILITY
    if not isinstance(pause_str_in, str) or not PAUSE_PATTERN.fullmatch(pause_str_in):
        return None
    norm_str = re.sub(r"\.(\d{1,6})\d*", r".\1", pause_str_in)
    if norm_str.endswith("Z"):
        norm_str = norm_str[:-1] + "+00:00"
    try:
        dt_val = datetime.datetime.fromisoformat(norm_str)
    except ValueError:
        return None
    if dt_val.tzinfo is None:
        return None
    return dt_val.astimezone(datetime.timezone.utc)


# FUNCTION: RUN AN ABSOLUTE-PATH COMMAND WITH LC_ALL=C AND TIMEOUT
def run_command_dict(command_list_in, cwd_str_in=None, timeout_sec_in=COMMAND_TIMEOUT_SEC_INT):
    """
    Args:
        command_list_in (list[str]): Command starting with an absolute path
        cwd_str_in (str | None): Working directory
        timeout_sec_in (int): Timeout in seconds

    Returns:
        dict: {"ok_bool": bool, "rc_int": int | None, "stdout_str": str, "error_str": str}
    """
    # PREPARE A MINIMAL LC_ALL=C ENVIRONMENT
    env_dict = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
    try:
        proc = subprocess.run(
            command_list_in,
            cwd=cwd_str_in,
            env=env_dict,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_sec_in,
        )
        return {"ok_bool": True, "rc_int": proc.returncode, "stdout_str": proc.stdout, "error_str": ""}
    except (OSError, subprocess.SubprocessError) as err:
        return {"ok_bool": False, "rc_int": None, "stdout_str": "", "error_str": type(err).__name__}


# FUNCTION: SAFELY READ AND VALIDATE host_status.json (NO SYMLINK, REGULAR FILE, <= 8192 BYTES)
def get_host_status_fact_dict(path_str_in):
    """
    Args:
        path_str_in (str): Path to host_status.json

    Returns:
        dict: {"status_str": "ok"|"missing"|"error", "data_dict": dict | None, "error_str": str}
    """
    # OPEN WITHOUT FOLLOWING SYMLINKS OR BLOCKING ON FIFOS
    flags_int = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags_int |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags_int |= os.O_NONBLOCK
    try:
        fd_int = os.open(path_str_in, flags_int)
    except FileNotFoundError:
        return {"status_str": "missing", "data_dict": None, "error_str": "missing"}
    except OSError as err:
        if err.errno == errno.ELOOP:
            return {"status_str": "error", "data_dict": None, "error_str": "symlink refused"}
        return {"status_str": "error", "data_dict": None, "error_str": f"open failed ({type(err).__name__})"}
    try:
        st_obj = os.fstat(fd_int)
        if not stat.S_ISREG(st_obj.st_mode):
            return {"status_str": "error", "data_dict": None, "error_str": "not a regular file"}
        if st_obj.st_size > HOST_STATUS_MAX_BYTES_INT:
            return {"status_str": "error", "data_dict": None, "error_str": "file too large"}
        with os.fdopen(fd_int, "rb") as file_obj:
            fd_int = -1
            raw_bytes = file_obj.read(HOST_STATUS_MAX_BYTES_INT + 1)
    except OSError as err:
        return {"status_str": "error", "data_dict": None, "error_str": f"read failed ({type(err).__name__})"}
    finally:
        if fd_int >= 0:
            os.close(fd_int)
    # VALIDATE SIZE, ASCII, JSON AND EXPECTED FIELD TYPES
    if len(raw_bytes) > HOST_STATUS_MAX_BYTES_INT:
        return {"status_str": "error", "data_dict": None, "error_str": "file too large"}
    try:
        obj = json.loads(raw_bytes.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        return {"status_str": "error", "data_dict": None, "error_str": "invalid JSON"}
    if not isinstance(obj, dict):
        return {"status_str": "error", "data_dict": None, "error_str": "not a JSON object"}
    if obj.get("schema") != HOST_STATUS_SCHEMA_STR:
        return {"status_str": "error", "data_dict": None, "error_str": "bad schema"}
    host_val = obj.get("host")
    if not isinstance(host_val, str) or not HOST_PATTERN.fullmatch(host_val):
        return {"status_str": "error", "data_dict": None, "error_str": "bad host"}
    received_val = obj.get("received_utc")
    if not isinstance(received_val, str) or get_parsed_utc_dt(received_val) is None:
        return {"status_str": "error", "data_dict": None, "error_str": "bad received_utc"}
    written_val = obj.get("written_utc")
    if not isinstance(written_val, str) or get_parsed_utc_dt(written_val) is None:
        return {"status_str": "error", "data_dict": None, "error_str": "bad written_utc"}
    restart_val = obj.get("restart_pending")
    if (not isinstance(restart_val, dict) or set(restart_val) != set(RESTART_KEY_LIST)
            or not all(isinstance(v, bool) for v in restart_val.values())):
        return {"status_str": "error", "data_dict": None, "error_str": "bad restart_pending"}
    pause_val = obj.get("pause")
    if not isinstance(pause_val, dict) or set(pause_val) != set(PAUSE_VALUE_LIST):
        return {"status_str": "error", "data_dict": None, "error_str": "bad pause"}
    for p_val in pause_val.values():
        if p_val is not None and (not isinstance(p_val, str) or get_parsed_pause_dt(p_val) is None):
            return {"status_str": "error", "data_dict": None, "error_str": "bad pause value"}
    errors_val = obj.get("errors")
    if not isinstance(errors_val, list) or len(errors_val) > MAX_ERROR_COUNT_INT:
        return {"status_str": "error", "data_dict": None, "error_str": "bad errors"}
    for e_val in errors_val:
        if not isinstance(e_val, str) or not e_val or len(e_val) > MAX_ERROR_CHARS_INT or not e_val.isprintable():
            return {"status_str": "error", "data_dict": None, "error_str": "bad error entry"}
    return {
        "status_str": "ok",
        "data_dict": {
            "received_utc": received_val,
            "restart_pending_bool": any(restart_val.values()),
            "pause_dict": dict(pause_val),
            "error_count_int": len(errors_val),
        },
        "error_str": "",
    }


# FUNCTION: COLLECT RUNNER SERVICE STATE AND RESTART COUNT
def collect_runner_dict():
    """
    Args:
        None

    Returns:
        dict: Runner enabled, active and NRestarts facts
    """
    # QUERY SYSTEMD FOR ENABLED, ACTIVE AND NRESTARTS
    en_res = run_command_dict([SYSTEMCTL_BIN_STR, "is-enabled", "so-queue-runner.service"])
    act_res = run_command_dict([SYSTEMCTL_BIN_STR, "is-active", "so-queue-runner.service"])
    rst_res = run_command_dict([SYSTEMCTL_BIN_STR, "show", "-p", "NRestarts", "--value", "so-queue-runner.service"])
    out_dict = {}
    if en_res["ok_bool"] and act_res["ok_bool"]:
        en_str = en_res["stdout_str"].strip().splitlines()[0] if en_res["stdout_str"].strip() else ""
        act_str = act_res["stdout_str"].strip().splitlines()[0] if act_res["stdout_str"].strip() else ""
        if en_str and act_str:
            out_dict["runner_dict"] = {"enabled_str": en_str, "active_str": act_str}
        else:
            out_dict["runner_error_str"] = "empty systemctl output"
    else:
        out_dict["runner_error_str"] = en_res["error_str"] or act_res["error_str"] or "systemctl failed"
    if rst_res["ok_bool"] and rst_res["rc_int"] == 0:
        try:
            out_dict["runner_restarts_int"] = int(rst_res["stdout_str"].strip())
        except ValueError:
            out_dict["runner_restarts_error_str"] = "bad NRestarts value"
    else:
        out_dict["runner_restarts_error_str"] = rst_res["error_str"] or "systemctl show failed"
    return out_dict


# FUNCTION: COLLECT HEARTBEAT, STOP, QUEUE AND OUTBOX METADATA (NEVER OPENS state.json)
def collect_queue_and_heartbeat_dict(data_str_in):
    """
    Args:
        data_str_in (str): Data root path

    Returns:
        dict: Metadata facts for heartbeat, waiting and outbox checks
    """
    # LSTAT STOP AND state.json WITHOUT OPENING THEM
    out_dict = {}
    stop_path_str = os.path.join(data_str_in, "control", "STOP")
    try:
        stop_st = os.lstat(stop_path_str)
        out_dict["stop_bool"] = True
        out_dict["stop_mtime_utc"] = get_utc_iso_str(
            datetime.datetime.fromtimestamp(stop_st.st_mtime, tz=datetime.timezone.utc))
    except FileNotFoundError:
        out_dict["stop_bool"] = False
        out_dict["stop_mtime_utc"] = None
    except OSError as err:
        out_dict["stop_error_str"] = type(err).__name__

    state_path_str = os.path.join(data_str_in, "store04_experiments", "visible", "state.json")
    try:
        state_st = os.lstat(state_path_str)
        out_dict["state_mtime_utc"] = get_utc_iso_str(
            datetime.datetime.fromtimestamp(state_st.st_mtime, tz=datetime.timezone.utc))
    except FileNotFoundError:
        out_dict["state_mtime_utc"] = None
    except OSError as err:
        out_dict["state_error_str"] = type(err).__name__

    # SCANDIR queue/running
    running_dir_str = os.path.join(data_str_in, "store04_experiments", "queue", "running")
    try:
        with os.scandir(running_dir_str) as it_obj:
            out_dict["running_count_int"] = sum(1 for e in it_obj if not e.name.startswith("."))
    except FileNotFoundError:
        out_dict["running_count_int"] = 0
    except OSError as err:
        out_dict["running_error_str"] = type(err).__name__

    # SCANDIR queue/pending FOR COUNT AND OLDEST MTIME
    pending_dir_str = os.path.join(data_str_in, "store04_experiments", "queue", "pending")
    try:
        pending_mtimes_list = []
        with os.scandir(pending_dir_str) as it_obj:
            for entry in it_obj:
                if entry.name.startswith("."):
                    continue
                pending_mtimes_list.append(entry.stat(follow_symlinks=False).st_mtime)
        out_dict["pending_count_int"] = len(pending_mtimes_list)
        if pending_mtimes_list:
            out_dict["oldest_pending_mtime_utc"] = get_utc_iso_str(
                datetime.datetime.fromtimestamp(min(pending_mtimes_list), tz=datetime.timezone.utc))
        else:
            out_dict["oldest_pending_mtime_utc"] = None
    except FileNotFoundError:
        out_dict["pending_count_int"] = 0
        out_dict["oldest_pending_mtime_utc"] = None
    except OSError as err:
        out_dict["pending_error_str"] = type(err).__name__

    # SCANDIR queue/outbox FOR .txt FILE MTIMES
    outbox_dir_str = os.path.join(data_str_in, "store04_experiments", "queue", "outbox")
    try:
        outbox_mtimes_list = []
        with os.scandir(outbox_dir_str) as it_obj:
            for entry in it_obj:
                if entry.name.endswith(".txt") and entry.is_file(follow_symlinks=False):
                    outbox_mtimes_list.append(get_utc_iso_str(
                        datetime.datetime.fromtimestamp(
                            entry.stat(follow_symlinks=False).st_mtime, tz=datetime.timezone.utc)))
        out_dict["outbox_mtime_list"] = outbox_mtimes_list
    except FileNotFoundError:
        out_dict["outbox_mtime_list"] = []
    except OSError as err:
        out_dict["outbox_error_str"] = type(err).__name__
    return out_dict


# FUNCTION: COLLECT REQUIRED SERVICES STATUS
def collect_services_dict():
    """
    Args:
        None

    Returns:
        dict: Service states or error
    """
    # CHECK EACH REQUIRED UNIT
    service_state_dict = {}
    for unit_str in REQUIRED_SERVICE_LIST:
        res = run_command_dict([SYSTEMCTL_BIN_STR, "is-active", unit_str])
        if not res["ok_bool"]:
            return {"services_error_str": res["error_str"] or "systemctl failed"}
        val_str = res["stdout_str"].strip().splitlines()[0] if res["stdout_str"].strip() else "unknown"
        service_state_dict[unit_str] = val_str
    return {"services_dict": service_state_dict}


# FUNCTION: COLLECT POSTFIX MAIL QUEUE ARRIVAL TIMES (COUNT ONLY, NO HEADERS)
def collect_mail_queue_dict():
    """
    Args:
        None

    Returns:
        dict: List of arrival_time epoch seconds or error
    """
    # RUN postqueue -j AND EXTRACT ONLY arrival_time
    res = run_command_dict([POSTQUEUE_BIN_STR, "-j"])
    if not res["ok_bool"] or res["rc_int"] != 0:
        return {"mail_queue_error_str": res["error_str"] or f"postqueue exit {res['rc_int']}"}
    arrival_list = []
    for line_str in res["stdout_str"].splitlines():
        if not line_str.strip():
            continue
        try:
            item_dict = json.loads(line_str)
            ts_val = item_dict.get("arrival_time")
            if isinstance(ts_val, (int, float)):
                arrival_list.append(float(ts_val))
        except ValueError:
            return {"mail_queue_error_str": "bad postqueue JSON"}
    return {"mail_queue_arrival_list": arrival_list}


# FUNCTION: COLLECT BACKUP TIMER, LAST RESULT AND RESTORE TEST LOG FACTS
def collect_backup_dict(backup_dir_str_in):
    """
    Args:
        backup_dir_str_in (str): Path to /var/lib/so_backup

    Returns:
        dict: Backup and restore test facts
    """
    # CHECK so-backup.timer ENABLED STATE
    out_dict = {}
    en_res = run_command_dict([SYSTEMCTL_BIN_STR, "is-enabled", "so-backup.timer"])
    if en_res["ok_bool"] and en_res["stdout_str"].strip():
        out_dict["backup_timer_enabled_str"] = en_res["stdout_str"].strip().splitlines()[0]
    else:
        out_dict["backup_error_str"] = en_res["error_str"] or "systemctl failed"

    # READ last_result.txt (<UTC> exit <n> ...)
    last_path_str = os.path.join(backup_dir_str_in, "last_result.txt")
    try:
        with open(last_path_str, "r", encoding="utf-8", errors="replace") as file_obj:
            first_line_str = file_obj.readline().strip()
        match_obj = BACKUP_LINE_PATTERN.match(first_line_str)
        if match_obj:
            out_dict["backup_last_utc"] = match_obj.group(1)
            out_dict["backup_last_exit_int"] = int(match_obj.group(2))
        else:
            out_dict["backup_last_malformed_bool"] = True
    except FileNotFoundError:
        out_dict["backup_last_missing_bool"] = True
    except OSError as err:
        out_dict["backup_error_str"] = type(err).__name__

    # READ restore_tests.log FOR NEWEST 'exit 0 records' LINE
    restore_path_str = os.path.join(backup_dir_str_in, "restore_tests.log")
    try:
        newest_dt = None
        with open(restore_path_str, "r", encoding="utf-8", errors="replace") as file_obj:
            for line_str in file_obj:
                match_obj = RESTORE_LINE_PATTERN.match(line_str.strip())
                if match_obj:
                    dt_val = get_parsed_utc_dt(match_obj.group(1))
                    if dt_val is not None and (newest_dt is None or dt_val > newest_dt):
                        newest_dt = dt_val
        out_dict["restore_newest_utc"] = get_utc_iso_str(newest_dt) if newest_dt is not None else None
    except FileNotFoundError:
        out_dict["restore_newest_utc"] = None
    except OSError as err:
        out_dict["restore_error_str"] = type(err).__name__
    return out_dict


# FUNCTION: COLLECT CLOCK SYNC, MEMORY AND DISK FACTS
def collect_system_dict():
    """
    Args:
        None

    Returns:
        dict: Clock, memory and disk facts
    """
    # CLOCK SYNC VIA timedatectl
    out_dict = {}
    clk_res = run_command_dict([TIMEDATECTL_BIN_STR, "show", "-p", "NTPSynchronized", "--value"])
    if clk_res["ok_bool"] and clk_res["rc_int"] == 0:
        out_dict["clock_sync_str"] = clk_res["stdout_str"].strip()
    else:
        out_dict["clock_error_str"] = clk_res["error_str"] or "timedatectl failed"

    # MEMORY FROM /proc/meminfo
    try:
        mem_total_int = None
        mem_avail_int = None
        with open(PROC_MEMINFO_STR, "r", encoding="ascii", errors="replace") as file_obj:
            for line_str in file_obj:
                if line_str.startswith("MemTotal:"):
                    mem_total_int = int(line_str.split()[1])
                elif line_str.startswith("MemAvailable:"):
                    mem_avail_int = int(line_str.split()[1])
        if mem_total_int and mem_avail_int is not None:
            out_dict["mem_total_kb_int"] = mem_total_int
            out_dict["mem_avail_kb_int"] = mem_avail_int
        else:
            out_dict["memory_error_str"] = "missing MemTotal/MemAvailable"
    except (OSError, ValueError) as err:
        out_dict["memory_error_str"] = type(err).__name__

    # DISK USAGE FOR / AND /srv
    disk_dict = {}
    for mount_str in ("/", "/srv"):
        try:
            usage = shutil.disk_usage(mount_str)
            if usage.total > 0:
                disk_dict[mount_str] = (usage.used / usage.total) * 100.0
            else:
                return dict(out_dict, disk_error_str=f"zero total on {mount_str}")
        except OSError as err:
            return dict(out_dict, disk_error_str=f"{mount_str}: {type(err).__name__}")
    out_dict["disk_used_pct_dict"] = disk_dict
    return out_dict


# FUNCTION: COLLECT ALL SYSTEM FACTS FOR WATCH MODE
def collect_all_facts_dict(data_str_in, backup_dir_str_in, prev_runner_restarts_in):
    """
    Args:
        data_str_in (str): Data root path
        backup_dir_str_in (str): Backup state directory
        prev_runner_restarts_in (int | None): NRestarts from previous watch run

    Returns:
        dict: Combined fact dictionary for get_check_list
    """
    # RUN EACH COLLECTOR INDEPENDENTLY
    fact_dict = {"prev_runner_restarts_int": prev_runner_restarts_in}
    fact_dict.update(collect_runner_dict())
    fact_dict.update(collect_queue_and_heartbeat_dict(data_str_in))
    fact_dict.update(collect_services_dict())
    fact_dict.update(collect_mail_queue_dict())
    fact_dict.update(collect_backup_dict(backup_dir_str_in))
    host_path_str = os.path.join(data_str_in, "control", "host_status", "host_status.json")
    fact_dict["host_status_fact_dict"] = get_host_status_fact_dict(host_path_str)
    fact_dict.update(collect_system_dict())
    return fact_dict


# FUNCTION: MAKE ONE CHECK DICT
def make_check_dict(key_str_in, level_str_in, detail_str_in, confirm_bool_in):
    """
    Args:
        key_str_in (str): Fixed check key
        level_str_in (str): ok, alert, unknown, or info
        detail_str_in (str): One-line detail
        confirm_bool_in (bool): Whether watch mode requires confirming across two runs

    Returns:
        dict: Check record
    """
    # SANITIZE DETAIL TEXT
    return {
        "key_str": key_str_in,
        "level_str": level_str_in,
        "detail_str": get_clean_text_str(detail_str_in),
        "confirm_bool": bool(confirm_bool_in),
    }


# FUNCTION: JUDGE ALL FACTS INTO A LIST OF CHECK DICTS (PURE)
def get_check_list(fact_dict_in, now_utc_in):
    """
    Args:
        fact_dict_in (dict): Collected facts
        now_utc_in (datetime.datetime): Aware UTC current time

    Returns:
        list[dict]: Ordered list of check dicts
    """
    # ENSURE AWARE UTC
    now_utc = now_utc_in.astimezone(datetime.timezone.utc)
    check_list = []

    # 1. runner (confirm=yes)
    if "runner_error_str" in fact_dict_in or "runner_dict" not in fact_dict_in:
        check_list.append(make_check_dict("runner", "unknown", fact_dict_in.get("runner_error_str", "missing"), True))
    else:
        en_str = fact_dict_in["runner_dict"]["enabled_str"]
        act_str = fact_dict_in["runner_dict"]["active_str"]
        if en_str == "enabled" and act_str != "active":
            check_list.append(make_check_dict("runner", "alert", f"so-queue-runner enabled but {act_str}", True))
        else:
            check_list.append(make_check_dict("runner", "ok", f"so-queue-runner {en_str}, {act_str}", True))

    # 2. runner_restarts (confirm=no)
    if "runner_restarts_error_str" in fact_dict_in or fact_dict_in.get("runner_restarts_int") is None:
        check_list.append(make_check_dict(
            "runner_restarts", "unknown", fact_dict_in.get("runner_restarts_error_str", "missing"), False))
    else:
        cur_int = fact_dict_in["runner_restarts_int"]
        prev_int = fact_dict_in.get("prev_runner_restarts_int")
        if prev_int is not None and (cur_int - prev_int) >= RUNNER_RESTARTS_DELTA_INT:
            check_list.append(make_check_dict(
                "runner_restarts", "alert", f"NRestarts increased by {cur_int - prev_int} ({prev_int} -> {cur_int})", False))
        else:
            check_list.append(make_check_dict("runner_restarts", "ok", f"NRestarts={cur_int}", False))

    # 3. heartbeat (confirm=yes)
    if ("stop_error_str" in fact_dict_in or "state_error_str" in fact_dict_in
            or "running_error_str" in fact_dict_in):
        err_str = (fact_dict_in.get("state_error_str") or fact_dict_in.get("stop_error_str")
                   or fact_dict_in.get("running_error_str") or "error")
        check_list.append(make_check_dict("heartbeat", "unknown", err_str, True))
    else:
        stop_bool = bool(fact_dict_in.get("stop_bool", False))
        running_int = int(fact_dict_in.get("running_count_int", 0))
        state_dt = get_parsed_utc_dt(fact_dict_in.get("state_mtime_utc"))
        if stop_bool and running_int == 0:
            check_list.append(make_check_dict("heartbeat", "ok", "STOP set and nothing running", True))
        elif state_dt is None:
            check_list.append(make_check_dict("heartbeat", "alert", "visible/state.json missing", True))
        else:
            age_min_float = (now_utc - state_dt).total_seconds() / 60.0
            if age_min_float > HEARTBEAT_MAX_AGE_MIN_INT:
                check_list.append(make_check_dict(
                    "heartbeat", "alert", f"state.json is {int(age_min_float)} min old (limit {HEARTBEAT_MAX_AGE_MIN_INT})", True))
            elif age_min_float < -HEARTBEAT_MAX_FUTURE_MIN_INT:
                check_list.append(make_check_dict(
                    "heartbeat", "alert", f"state.json is {int(-age_min_float)} min in the future", True))
            else:
                check_list.append(make_check_dict("heartbeat", "ok", f"state.json {int(max(0.0, age_min_float))} min old", True))

    # 4. waiting (confirm=no)
    if "stop_error_str" in fact_dict_in or "pending_error_str" in fact_dict_in:
        err_str = fact_dict_in.get("pending_error_str") or fact_dict_in.get("stop_error_str") or "error"
        check_list.append(make_check_dict("waiting", "unknown", err_str, False))
    else:
        stop_bool = bool(fact_dict_in.get("stop_bool", False))
        pending_int = int(fact_dict_in.get("pending_count_int", 0))
        stop_dt = get_parsed_utc_dt(fact_dict_in.get("stop_mtime_utc"))
        oldest_dt = get_parsed_utc_dt(fact_dict_in.get("oldest_pending_mtime_utc"))
        if (stop_bool and pending_int > 0 and stop_dt is not None and oldest_dt is not None
                and (now_utc - stop_dt).total_seconds() > WAITING_MIN_AGE_HOURS_INT * 3600
                and (now_utc - oldest_dt).total_seconds() > WAITING_MIN_AGE_HOURS_INT * 3600):
            check_list.append(make_check_dict(
                "waiting", "alert", f"STOP set and {pending_int} pending job(s) waiting >{WAITING_MIN_AGE_HOURS_INT}h", False))
        else:
            check_list.append(make_check_dict("waiting", "ok", f"pending={pending_int}", False))

    # 5. services (confirm=yes)
    if "services_error_str" in fact_dict_in or "services_dict" not in fact_dict_in:
        check_list.append(make_check_dict("services", "unknown", fact_dict_in.get("services_error_str", "missing"), True))
    else:
        bad_list = [f"{k}={v}" for k, v in fact_dict_in["services_dict"].items() if v != "active"]
        if bad_list:
            check_list.append(make_check_dict("services", "alert", "not active: " + ", ".join(bad_list), True))
        else:
            check_list.append(make_check_dict("services", "ok", f"all {len(fact_dict_in['services_dict'])} active", True))

    # 6. mail_queue (confirm=no)
    if "mail_queue_error_str" in fact_dict_in or "mail_queue_arrival_list" not in fact_dict_in:
        check_list.append(make_check_dict(
            "mail_queue", "unknown", fact_dict_in.get("mail_queue_error_str", "missing"), False))
    else:
        cutoff_float = now_utc.timestamp() - MAIL_QUEUE_MAX_AGE_HOURS_INT * 3600
        old_count_int = sum(1 for ts_float in fact_dict_in["mail_queue_arrival_list"] if ts_float < cutoff_float)
        if old_count_int > 0:
            check_list.append(make_check_dict(
                "mail_queue", "alert", f"{old_count_int} message(s) queued >{MAIL_QUEUE_MAX_AGE_HOURS_INT}h", False))
        else:
            check_list.append(make_check_dict("mail_queue", "ok", "no stuck mail", False))

    # 7. outbox (confirm=no)
    if "outbox_error_str" in fact_dict_in or "outbox_mtime_list" not in fact_dict_in:
        check_list.append(make_check_dict("outbox", "unknown", fact_dict_in.get("outbox_error_str", "missing"), False))
    else:
        recent_int = 0
        for iso_str in fact_dict_in["outbox_mtime_list"]:
            dt_val = get_parsed_utc_dt(iso_str)
            if dt_val is not None and (now_utc - dt_val).total_seconds() < OUTBOX_MAX_AGE_DAYS_INT * 86400:
                recent_int += 1
        if recent_int > 0:
            check_list.append(make_check_dict(
                "outbox", "alert", f"{recent_int} .txt file(s) in queue/outbox (<{OUTBOX_MAX_AGE_DAYS_INT}d)", False))
        else:
            check_list.append(make_check_dict("outbox", "ok", "no recent outbox files", False))

    # 8. backup (confirm=yes)
    if "backup_error_str" in fact_dict_in:
        check_list.append(make_check_dict("backup", "unknown", fact_dict_in["backup_error_str"], True))
    else:
        reason_list = []
        if fact_dict_in.get("backup_timer_enabled_str") != "enabled":
            reason_list.append(f"so-backup.timer is {fact_dict_in.get('backup_timer_enabled_str', 'unknown')}")
        if fact_dict_in.get("backup_last_missing_bool"):
            reason_list.append("last_result.txt missing")
        elif fact_dict_in.get("backup_last_malformed_bool"):
            reason_list.append("last_result.txt malformed")
        else:
            last_dt = get_parsed_utc_dt(fact_dict_in.get("backup_last_utc"))
            exit_int = fact_dict_in.get("backup_last_exit_int")
            if last_dt is None or exit_int is None:
                reason_list.append("last_result.txt missing")
            else:
                if exit_int != 0:
                    reason_list.append(f"last exit {exit_int}")
                age_hours_float = (now_utc - last_dt).total_seconds() / 3600.0
                if age_hours_float > BACKUP_MAX_AGE_HOURS_INT:
                    reason_list.append(f"last backup {int(age_hours_float)}h old (limit {BACKUP_MAX_AGE_HOURS_INT}h)")
        if reason_list:
            check_list.append(make_check_dict("backup", "alert", "; ".join(reason_list), True))
        else:
            check_list.append(make_check_dict("backup", "ok", "timer enabled, last exit 0", True))

    # 9. restore_test (confirm=no)
    if "restore_error_str" in fact_dict_in:
        check_list.append(make_check_dict("restore_test", "unknown", fact_dict_in["restore_error_str"], False))
    else:
        restore_dt = get_parsed_utc_dt(fact_dict_in.get("restore_newest_utc"))
        if restore_dt is None:
            check_list.append(make_check_dict("restore_test", "alert", "no 'exit 0 records' line in restore_tests.log", False))
        else:
            age_days_float = (now_utc - restore_dt).total_seconds() / 86400.0
            if age_days_float > RESTORE_TEST_MAX_AGE_DAYS_INT:
                check_list.append(make_check_dict(
                    "restore_test", "alert", f"newest restore test {int(age_days_float)}d old (limit {RESTORE_TEST_MAX_AGE_DAYS_INT}d)", False))
            else:
                check_list.append(make_check_dict("restore_test", "ok", f"newest {int(max(0.0, age_days_float))}d old", False))

    # 10. host_status (confirm=yes) & 11. update_pause (confirm=no)
    hs_fact_dict = fact_dict_in.get("host_status_fact_dict")
    if not isinstance(hs_fact_dict, dict) or hs_fact_dict.get("status_str") == "error":
        err_str = hs_fact_dict.get("error_str", "missing") if isinstance(hs_fact_dict, dict) else "missing"
        check_list.append(make_check_dict("host_status", "unknown", err_str, True))
        check_list.append(make_check_dict("update_pause", "unknown", f"host_status: {err_str}", False))
    elif hs_fact_dict.get("status_str") == "missing":
        check_list.append(make_check_dict("host_status", "alert", "host_status.json missing", True))
        check_list.append(make_check_dict("update_pause", "unknown", "host_status.json missing", False))
    else:
        hs_data = hs_fact_dict["data_dict"]
        rec_dt = get_parsed_utc_dt(hs_data["received_utc"])
        if rec_dt is None:
            check_list.append(make_check_dict("host_status", "unknown", "bad received_utc", True))
        else:
            age_min_float = (now_utc - rec_dt).total_seconds() / 60.0
            if age_min_float > HOST_STATUS_MAX_AGE_MIN_INT:
                check_list.append(make_check_dict(
                    "host_status", "alert", f"received_utc {int(age_min_float)} min old (limit {HOST_STATUS_MAX_AGE_MIN_INT})", True))
            else:
                check_list.append(make_check_dict("host_status", "ok", f"received {int(max(0.0, age_min_float))} min ago", True))
        # JUDGE update_pause FROM THE THREE PAUSE ENDS, RESTART PENDING, AND ERRORS
        up_reasons_list = []
        if hs_data.get("restart_pending_bool"):
            up_reasons_list.append("host restart pending")
        if int(hs_data.get("error_count_int", 0)) > 0:
            up_reasons_list.append(f"host read errors ({hs_data['error_count_int']})")
        pause_dict = hs_data.get("pause_dict", {})
        pause_dts_list = []
        missing_pause_bool = False
        for key_str in PAUSE_VALUE_LIST:
            val = pause_dict.get(key_str)
            dt_val = get_parsed_pause_dt(val) if val is not None else None
            if dt_val is None:
                missing_pause_bool = True
            else:
                pause_dts_list.append(dt_val)
        if missing_pause_bool:
            up_reasons_list.append("a pause end is missing")
        if pause_dts_list:
            earliest_dt = min(pause_dts_list)
            rem_days_float = (earliest_dt - now_utc).total_seconds() / 86400.0
            if rem_days_float < UPDATE_PAUSE_MIN_DAYS_INT:
                up_reasons_list.append(f"earliest pause ends in {rem_days_float:.1f}d (limit {UPDATE_PAUSE_MIN_DAYS_INT}d)")
        if up_reasons_list:
            check_list.append(make_check_dict("update_pause", "alert", "; ".join(up_reasons_list), False))
        else:
            rem_days_float = (min(pause_dts_list) - now_utc).total_seconds() / 86400.0
            check_list.append(make_check_dict("update_pause", "ok", f"earliest pause ends in {rem_days_float:.1f}d", False))

    # 12. token (confirm=no)
    expiry_date = datetime.date.fromisoformat(AGENT_TOKEN_EXPIRY_DATE_STR)
    days_left_int = (expiry_date - now_utc.date()).days
    if days_left_int <= TOKEN_WARN_DAYS_INT:
        check_list.append(make_check_dict(
            "token", "alert", f"agent token expires {AGENT_TOKEN_EXPIRY_DATE_STR} ({days_left_int}d left)", False))
    else:
        check_list.append(make_check_dict(
            "token", "ok", f"agent token expires {AGENT_TOKEN_EXPIRY_DATE_STR} ({days_left_int}d left)", False))

    # 13. clock (confirm=yes)
    if "clock_error_str" in fact_dict_in or "clock_sync_str" not in fact_dict_in:
        check_list.append(make_check_dict("clock", "unknown", fact_dict_in.get("clock_error_str", "missing"), True))
    elif fact_dict_in["clock_sync_str"] != "yes":
        check_list.append(make_check_dict("clock", "alert", f"NTPSynchronized={fact_dict_in['clock_sync_str']}", True))
    else:
        check_list.append(make_check_dict("clock", "ok", "NTPSynchronized=yes", True))

    # 14. memory (confirm=yes)
    if ("memory_error_str" in fact_dict_in or fact_dict_in.get("mem_total_kb_int") is None
            or fact_dict_in.get("mem_avail_kb_int") is None or fact_dict_in["mem_total_kb_int"] <= 0):
        check_list.append(make_check_dict("memory", "unknown", fact_dict_in.get("memory_error_str", "missing"), True))
    else:
        avail_pct_float = (fact_dict_in["mem_avail_kb_int"] / fact_dict_in["mem_total_kb_int"]) * 100.0
        if avail_pct_float < MEMORY_MIN_AVAILABLE_PCT_FLOAT:
            check_list.append(make_check_dict(
                "memory", "alert", f"MemAvailable {avail_pct_float:.1f}% (limit {MEMORY_MIN_AVAILABLE_PCT_FLOAT:.0f}%)", True))
        else:
            check_list.append(make_check_dict("memory", "ok", f"MemAvailable {avail_pct_float:.1f}%", True))

    # 15. disk (confirm=no)
    if "disk_error_str" in fact_dict_in or "disk_used_pct_dict" not in fact_dict_in:
        check_list.append(make_check_dict("disk", "unknown", fact_dict_in.get("disk_error_str", "missing"), False))
    else:
        disk_dict = fact_dict_in["disk_used_pct_dict"]
        over_list = [f"{m}={pct:.1f}%" for m, pct in disk_dict.items() if pct > DISK_MAX_USED_PCT_FLOAT]
        if over_list:
            check_list.append(make_check_dict("disk", "alert", "over 90%: " + ", ".join(over_list), False))
        else:
            summary_str = ", ".join(f"{m}={pct:.1f}%" for m, pct in disk_dict.items())
            check_list.append(make_check_dict("disk", "ok", summary_str, False))

    return check_list


# FUNCTION: APPLY CONFIRMATION RULE TO WATCH CHECKS (PURE)
def get_confirmed_state_dict(check_list_in, old_state_dict_in, now_utc_in):
    """
    Args:
        check_list_in (list[dict]): Current checks from get_check_list
        old_state_dict_in (dict): Previous status.json state (or {})
        now_utc_in (datetime.datetime): Aware UTC current time

    Returns:
        dict: {"confirmed_dict": {key: detail}, "unconfirmed_dict": {key: iso_utc}}
    """
    # DETERMINE WHICH KEYS WERE SEEN WITHIN CONFIRM_MAX_AGE_MIN_INT
    now_utc = now_utc_in.astimezone(datetime.timezone.utc)
    now_iso_str = get_utc_iso_str(now_utc)
    old_unconf_dict = old_state_dict_in.get("unconfirmed_dict") if isinstance(old_state_dict_in, dict) else {}
    if not isinstance(old_unconf_dict, dict):
        old_unconf_dict = {}
    old_conf_dict = old_state_dict_in.get("confirmed_dict") if isinstance(old_state_dict_in, dict) else {}
    if not isinstance(old_conf_dict, dict):
        old_conf_dict = {}
    old_run_dt = get_parsed_utc_dt(old_state_dict_in.get("run_utc")) if isinstance(old_state_dict_in, dict) else None

    confirmed_dict = {}
    unconfirmed_dict = {}
    for chk_dict in check_list_in:
        key_str = chk_dict["key_str"]
        level_str = chk_dict["level_str"]
        if level_str not in ("alert", "unknown"):
            continue
        needs_confirm_bool = bool(chk_dict.get("confirm_bool")) or (level_str == "unknown")
        detail_str = f"[{level_str}] {chk_dict['detail_str']}" if level_str == "unknown" else chk_dict["detail_str"]
        if not needs_confirm_bool:
            confirmed_dict[key_str] = detail_str
            continue
        prev_dt = get_parsed_utc_dt(old_unconf_dict.get(key_str))
        if prev_dt is None and key_str in old_conf_dict:
            prev_dt = old_run_dt
        if prev_dt is not None and 0 <= (now_utc - prev_dt).total_seconds() <= CONFIRM_MAX_AGE_MIN_INT * 60:
            confirmed_dict[key_str] = detail_str
        else:
            unconfirmed_dict[key_str] = now_iso_str
    return {"confirmed_dict": confirmed_dict, "unconfirmed_dict": unconfirmed_dict}


# FUNCTION: DECIDE WHETHER TO SEND MAIL (PURE)
def get_mail_decision_dict(old_state_dict_in, confirmed_dict_in, now_utc_in):
    """
    Args:
        old_state_dict_in (dict): Previous watch state (or {})
        confirmed_dict_in (dict): Current confirmed alerts {key_str: detail_str}
        now_utc_in (datetime.datetime): Aware UTC current time

    Returns:
        dict: {"send_bool": bool, "kind_str": str, "subject_str": str, "body_str": str}
    """
    # EXTRACT PREVIOUS MAIL STATE
    now_utc = now_utc_in.astimezone(datetime.timezone.utc)
    old_keys_list = old_state_dict_in.get("last_mailed_keys_list") if isinstance(old_state_dict_in, dict) else []
    if not isinstance(old_keys_list, list):
        old_keys_list = []
    old_key_set = set(old_keys_list)
    new_key_set = set(confirmed_dict_in.keys())
    last_mailed_dt = get_parsed_utc_dt(old_state_dict_in.get("last_mailed_utc")) if isinstance(old_state_dict_in, dict) else None
    mail_owed_bool = bool(old_state_dict_in.get("mail_owed_bool", False)) if isinstance(old_state_dict_in, dict) else False

    cleared_list = sorted(old_key_set - new_key_set)
    changed_bool = (new_key_set != old_key_set)

    # BUILD SUBJECT AND BODY WHEN A SEND IS NEEDED
    if changed_bool or mail_owed_bool:
        if confirmed_dict_in:
            subject_str = f"Stock Overflow: so-vm ALERT ({len(confirmed_dict_in)})"
            line_list = [f"so-vm watcher at {get_utc_iso_str(now_utc)}", "", "Current confirmed alerts:"]
            for key_str in sorted(confirmed_dict_in):
                line_list.append(f"  ALERT {key_str}: {confirmed_dict_in[key_str]}")
            if cleared_list:
                line_list.append("")
                line_list.append("Cleared: " + ", ".join(cleared_list))
            return {"send_bool": True, "kind_str": "alert", "subject_str": subject_str, "body_str": "\n".join(line_list) + "\n"}
        if old_key_set or mail_owed_bool:
            subject_str = "Stock Overflow: so-vm all clear"
            line_list = [f"so-vm watcher at {get_utc_iso_str(now_utc)}", "", "All confirmed alerts have cleared."]
            if cleared_list:
                line_list.append("Cleared: " + ", ".join(cleared_list))
            return {"send_bool": True, "kind_str": "clear", "subject_str": subject_str, "body_str": "\n".join(line_list) + "\n"}
        return {"send_bool": False, "kind_str": "none", "subject_str": "", "body_str": ""}

    # UNCHANGED AND NON-EMPTY: REMIND ONCE EVERY 24 HOURS
    if confirmed_dict_in:
        if last_mailed_dt is None or (now_utc - last_mailed_dt).total_seconds() >= MAIL_REMINDER_HOURS_INT * 3600:
            subject_str = f"Stock Overflow: so-vm ALERT ({len(confirmed_dict_in)})"
            line_list = [f"so-vm watcher reminder at {get_utc_iso_str(now_utc)}", "", "Current confirmed alerts:"]
            for key_str in sorted(confirmed_dict_in):
                line_list.append(f"  ALERT {key_str}: {confirmed_dict_in[key_str]}")
            return {"send_bool": True, "kind_str": "reminder", "subject_str": subject_str, "body_str": "\n".join(line_list) + "\n"}
    return {"send_bool": False, "kind_str": "none", "subject_str": "", "body_str": ""}


# FUNCTION: READ SIMPLE KEY=VALUE PAIRS FROM /etc/so/runner.env
def get_env_file_dict(path_str_in):
    """
    Args:
        path_str_in (str): Path to runner.env

    Returns:
        dict: Parsed key/value strings
    """
    # IGNORE COMMENTS AND BLANK LINES
    out_dict = {}
    with open(path_str_in, "r", encoding="utf-8") as file_obj:
        for line_str in file_obj:
            stripped_str = line_str.strip()
            if not stripped_str or stripped_str.startswith("#") or "=" not in stripped_str:
                continue
            key_str, val_str = stripped_str.split("=", 1)
            out_dict[key_str.strip()] = val_str.strip()
    return out_dict


# FUNCTION: WRITE ONE FILE ATOMICALLY WITH MODE 0640 AND GROUP nico (IF PRESENT)
def write_watch_file(dir_str_in, name_str_in, content_str_in):
    """
    Args:
        dir_str_in (str): Target directory (/var/lib/so_watch)
        name_str_in (str): File name
        content_str_in (str): UTF-8 text to write

    Returns:
        None
    """
    # WRITE TO TEMP FILE, FSYNC, SET PERMISSIONS AND RENAME
    tmp_path_str = os.path.join(dir_str_in, f".{name_str_in}.{os.getpid()}.tmp")
    target_path_str = os.path.join(dir_str_in, name_str_in)
    fd_int = os.open(tmp_path_str, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640)
    try:
        with os.fdopen(fd_int, "w", encoding="utf-8", newline="\n") as file_obj:
            file_obj.write(content_str_in)
            file_obj.flush()
            os.fsync(file_obj.fileno())
        if grp is not None:
            try:
                nico_gid_int = grp.getgrnam("nico").gr_gid
                os.chown(tmp_path_str, 0, nico_gid_int)
            except (KeyError, PermissionError, AttributeError):
                pass
        os.chmod(tmp_path_str, 0o640)
        os.replace(tmp_path_str, target_path_str)
    except BaseException:
        try:
            os.unlink(tmp_path_str)
        except OSError:
            pass
        raise


# FUNCTION: SEND ONE PLAIN-TEXT EMAIL VIA LOCAL RELAY
def send_mail_bool(env_path_str_in, subject_str_in, body_str_in):
    """
    Args:
        env_path_str_in (str): Path to /etc/so/runner.env
        subject_str_in (str): Email subject
        body_str_in (str): Plain-text body

    Returns:
        bool: True on success, False on failure
    """
    # READ RELAY SETTINGS AND SEND WITHOUT LOGIN
    try:
        env_dict = get_env_file_dict(env_path_str_in)
        to_str = env_dict.get("SO_EMAIL_TO", "").strip()
        host_str = env_dict.get("SO_SMTP_HOST", "").strip()
        port_int = int(env_dict.get("SO_SMTP_PORT", "25").strip())
        if not to_str or not host_str:
            return False
        msg = email.message.EmailMessage()
        msg["From"] = to_str
        msg["To"] = to_str
        msg["Subject"] = subject_str_in
        msg.set_content(body_str_in)
        with smtplib.SMTP(host_str, port_int, timeout=MAIL_TIMEOUT_SEC_INT) as smtp_obj:
            smtp_obj.send_message(msg)
        return True
    except (OSError, ValueError, smtplib.SMTPException):
        return False


# FUNCTION: LOAD PREVIOUS status.json (MISSING OR UNREADABLE -> {})
def get_watch_state_dict(watch_dir_str_in):
    """
    Args:
        watch_dir_str_in (str): Path to /var/lib/so_watch

    Returns:
        dict: Parsed status.json dict, or {}
    """
    # START FRESH ON ANY ERROR
    path_str = os.path.join(watch_dir_str_in, WATCH_STATUS_NAME_STR)
    try:
        with open(path_str, "r", encoding="utf-8") as file_obj:
            obj = json.load(file_obj)
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


# FUNCTION: RUN WATCH MODE
def run_watch_int(data_str_in, watch_dir_str_in, backup_dir_str_in, env_path_str_in, dry_run_bool_in):
    """
    Args:
        data_str_in (str): Data root path
        watch_dir_str_in (str): /var/lib/so_watch
        backup_dir_str_in (str): /var/lib/so_backup
        env_path_str_in (str): /etc/so/runner.env
        dry_run_bool_in (bool): Print checks only; write and mail nothing

    Returns:
        int: 0 on completion, 1 if not root
    """
    # WATCH MODE REQUIRES ROOT
    if os.geteuid() != 0:
        print("STOP: --watch must run as root", file=sys.stderr)
        return 1
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    old_state_dict = get_watch_state_dict(watch_dir_str_in)
    prev_restarts_val = old_state_dict.get("runner_restarts_int")
    prev_restarts_int = prev_restarts_val if isinstance(prev_restarts_val, int) else None

    fact_dict = collect_all_facts_dict(data_str_in, backup_dir_str_in, prev_restarts_int)
    check_list = get_check_list(fact_dict, now_utc)
    conf_state_dict = get_confirmed_state_dict(check_list, old_state_dict, now_utc)
    confirmed_dict = conf_state_dict["confirmed_dict"]
    unconfirmed_dict = conf_state_dict["unconfirmed_dict"]
    mail_dict = get_mail_decision_dict(old_state_dict, confirmed_dict, now_utc)

    if dry_run_bool_in:
        for chk_dict in check_list:
            tag_str = chk_dict["level_str"].upper()
            if chk_dict["key_str"] in unconfirmed_dict:
                tag_str += " (unconfirmed)"
            print(f"{tag_str:20s} {chk_dict['key_str']}: {chk_dict['detail_str']}")
        print(f"mail decision: send={mail_dict['send_bool']} kind={mail_dict['kind_str']}")
        return 0

    # WRITE status.json AND alerts.txt BEFORE SENDING MAIL
    new_state_dict = {
        "run_utc": get_utc_iso_str(now_utc),
        "check_list": check_list,
        "confirmed_dict": confirmed_dict,
        "unconfirmed_dict": unconfirmed_dict,
        "runner_restarts_int": fact_dict.get("runner_restarts_int"),
        "last_mailed_keys_list": old_state_dict.get("last_mailed_keys_list", []),
        "last_mailed_utc": old_state_dict.get("last_mailed_utc"),
        "mail_owed_bool": bool(old_state_dict.get("mail_owed_bool", False)) or mail_dict["send_bool"],
    }
    alerts_text_str = "".join(f"ALERT {k}: {confirmed_dict[k]}\n" for k in sorted(confirmed_dict))
    write_watch_file(watch_dir_str_in, WATCH_STATUS_NAME_STR, json.dumps(new_state_dict, indent=1, sort_keys=True) + "\n")
    write_watch_file(watch_dir_str_in, WATCH_ALERTS_NAME_STR, alerts_text_str)

    # SEND MAIL IF NEEDED AND RECORD THE RESULT
    if mail_dict["send_bool"]:
        sent_bool = send_mail_bool(env_path_str_in, mail_dict["subject_str"], mail_dict["body_str"])
        if sent_bool:
            new_state_dict["last_mailed_keys_list"] = sorted(confirmed_dict.keys())
            new_state_dict["last_mailed_utc"] = get_utc_iso_str(now_utc)
            new_state_dict["mail_owed_bool"] = False
        else:
            new_state_dict["mail_owed_bool"] = True
        write_watch_file(watch_dir_str_in, WATCH_STATUS_NAME_STR, json.dumps(new_state_dict, indent=1, sort_keys=True) + "\n")
    return 0


# FUNCTION: READ ONE GIT REV-PARSE COMMIT HASH (OR "")
def get_git_commit_str(command_list_in, cwd_str_in):
    """
    Args:
        command_list_in (list[str]): git command starting with GIT_BIN_STR
        cwd_str_in (str): Working directory

    Returns:
        str: 40-char commit hash or ""
    """
    # RUN WITHOUT FETCHING
    res = run_command_dict(command_list_in, cwd_str_in=cwd_str_in)
    if res["ok_bool"] and res["rc_int"] == 0:
        line_str = res["stdout_str"].strip().splitlines()[0] if res["stdout_str"].strip() else ""
        if COMMIT_PATTERN.match(line_str):
            return line_str
    return ""


# FUNCTION: RUN STATUS MODE (READ-ONLY, ONE SCREEN FOR nico)
def run_status_int(data_str_in, watch_dir_str_in, workspace_str_in, plans_dir_str_in, brief_readme_str_in):
    """
    Args:
        data_str_in (str): Data root path
        watch_dir_str_in (str): /var/lib/so_watch
        workspace_str_in (str): nico's clone
        plans_dir_str_in (str): /srv/so/plans/approved
        brief_readme_str_in (str): Installed brief README.md

    Returns:
        int: 0 when no alert, 1 when there is an alert
    """
    # 1. WATCHER FRESHNESS
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    has_alert_bool = False
    state_dict = get_watch_state_dict(watch_dir_str_in)
    run_dt = get_parsed_utc_dt(state_dict.get("run_utc")) if state_dict else None
    if run_dt is None:
        print("watcher: ALERT the watcher has not run (status.json missing or unreadable)")
        has_alert_bool = True
    else:
        age_min_int = int(max(0.0, (now_utc - run_dt).total_seconds() / 60.0))
        if age_min_int > WATCHER_STALE_MIN_INT:
            print(f"watcher: {state_dict['run_utc']} ({age_min_int} min ago) ALERT the watcher has not run")
            has_alert_bool = True
        else:
            print(f"watcher: {state_dict['run_utc']} ({age_min_int} min ago)")

    # 2. WATCHER CHECKS: ALERTS FIRST, THEN UNKNOWN, THEN ONE OK LINE
    check_list = state_dict.get("check_list") if isinstance(state_dict.get("check_list"), list) else []
    unconf_dict = state_dict.get("unconfirmed_dict") if isinstance(state_dict.get("unconfirmed_dict"), dict) else {}
    alert_list = [c for c in check_list if isinstance(c, dict) and c.get("level_str") == "alert"]
    unknown_list = [c for c in check_list if isinstance(c, dict) and c.get("level_str") == "unknown"]
    ok_key_list = [c.get("key_str", "") for c in check_list if isinstance(c, dict) and c.get("level_str") == "ok"]
    for chk_dict in alert_list:
        has_alert_bool = True
        suffix_str = " (unconfirmed)" if chk_dict.get("key_str") in unconf_dict else ""
        print(f"  ALERT {chk_dict.get('key_str')}{suffix_str}: {get_clean_text_str(chk_dict.get('detail_str', ''))}")
    for chk_dict in unknown_list:
        has_alert_bool = True
        print(f"  UNKNOWN {chk_dict.get('key_str')}: {get_clean_text_str(chk_dict.get('detail_str', ''))}")
    if ok_key_list:
        print("  ok: " + ", ".join(ok_key_list))

    # 3. STOP AND QUEUE / APPROVED PLAN COUNTS
    stop_path_str = os.path.join(data_str_in, "control", "STOP")
    try:
        os.lstat(stop_path_str)
        stop_str = "set"
    except FileNotFoundError:
        stop_str = "not set"
    except OSError:
        stop_str = "unknown"
    counts_list = []
    for label_str, folder_str, only_md_bool in [
        ("pending", os.path.join(data_str_in, "store04_experiments", "queue", "pending"), False),
        ("running", os.path.join(data_str_in, "store04_experiments", "queue", "running"), False),
        ("approved plans", plans_dir_str_in, True),
    ]:
        try:
            with os.scandir(folder_str) as it_obj:
                if only_md_bool:
                    cnt_int = sum(1 for e in it_obj if e.name.endswith(".md") and e.is_file(follow_symlinks=False))
                else:
                    cnt_int = sum(1 for e in it_obj if not e.name.startswith("."))
            counts_list.append(f"{label_str}={cnt_int}")
        except OSError:
            counts_list.append(f"{label_str}=unknown")
    print(f"STOP: {stop_str}; " + ", ".join(counts_list))

    # 4. COMMITS: CLONE HEAD, origin/main (LAST FETCH), refs/deployed
    head_str = get_git_commit_str([GIT_BIN_STR, "rev-parse", "HEAD"], workspace_str_in)
    origin_str = get_git_commit_str([GIT_BIN_STR, "rev-parse", "--verify", "origin/main^{commit}"], workspace_str_in)
    deployed_str = get_git_commit_str(
        [GIT_BIN_STR, "-c", f"safe.directory={RUNNER_WORKSPACE_STR}", "-C", RUNNER_WORKSPACE_STR,
         "rev-parse", "--verify", "--quiet", f"{DEPLOYED_REF_STR}^{{commit}}"], "/")
    same_str = "same" if (head_str and head_str == origin_str == deployed_str) else "DIFFERENT"
    print(f"commits: HEAD={head_str[:12] or 'unknown'} origin/main={origin_str[:12] or 'unknown'} "
          f"refs/deployed={deployed_str[:12] or 'unknown'} ({same_str})")

    # 5. BRIEF README WORKSPACE COMMIT
    brief_commit_str = "unknown"
    try:
        with open(brief_readme_str_in, "r", encoding="utf-8", errors="replace") as file_obj:
            for line_str in file_obj:
                match_obj = BRIEF_COMMIT_PATTERN.search(line_str)
                if match_obj:
                    brief_commit_str = match_obj.group(1)[:12]
                    break
    except OSError:
        brief_commit_str = "unreadable"
    print(f"brief: workspace commit {brief_commit_str}")
    return 1 if has_alert_bool else 0


# FUNCTION: CLI ENTRY POINT
def main(argv_list_in):
    """
    Args:
        argv_list_in (list[str]): Command-line arguments

    Returns:
        int: Exit code
    """
    # PARSE ARGUMENTS AND DISPATCH
    parser = argparse.ArgumentParser(description="Status command and watcher for so-vm.")
    parser.add_argument("--watch", action="store_true", help="Run as the 15-minute root watcher")
    parser.add_argument("--dry-run", action="store_true", help="With --watch: print checks, write and mail nothing")
    parser.add_argument("--data", default=DATA_STR, help=f"Data root (default {DATA_STR})")
    parser.add_argument("--watch-dir", default=WATCH_DIR_STR, help=f"Watch state dir (default {WATCH_DIR_STR})")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]), help="Clone path for status mode")
    args = parser.parse_args(argv_list_in)
    if args.watch:
        return run_watch_int(args.data, args.watch_dir, BACKUP_DIR_STR, RUNNER_ENV_STR, args.dry_run)
    return run_status_int(args.data, args.watch_dir, args.workspace, PLANS_APPROVED_STR, BRIEF_README_STR)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
