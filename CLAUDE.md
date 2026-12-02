# CLAUDE.md: the coder in Claude Code (so_agent on so-vm)

Claude Code reads this file at the start of every session in this clone. The rules are in `AGENTS.md` (shared with the
Cursor fallback) and the map of the workspace is `docs/agents/MAP.md`; both are loaded here:

@AGENTS.md

@docs/agents/MAP.md

## Claude Code on so-vm (roadmap R5, decided 2026-12-02)

- You run every command and edit without asking: the VM's accounts, egress rules and proxies are the limits, and the
  machine's managed settings (`/etc/claude-code/`) remove the web tools. A refused tool, path or host is a boundary
  (`AGENTS.md`, "Never").
- Start each task with: `test -e /srv/so/data/control/STOP && echo STOP` (stop if it prints), `git status` (nothing
  you did not make for this task; a change to a protected file in this clone is reported, not kept), then the approved
  plan in `/srv/so/plans/approved/`.
- Repeat the STOP check before each step that starts something: a test run, a commit, a push, a pull request.
- Auto memory is off on this machine; what you learn goes into the pull request's "Lessons" section
  (`docs/agents/FILE_FORMATS.md`), which Nicolas reviews and merges. Do not keep notes elsewhere (no `CLAUDE.local.md`,
  no files in `~/.claude`).
- Helpers: `module-builder` (Opus 5.5) only when the approved plan says `Coder model: opus (shared module)`. Do not use
  helpers to reach the web.
