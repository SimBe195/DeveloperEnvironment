---
name: todo
description: Simon's work queue across machines (dstask, synced through git), including the open PRs of Simon's repositories. Use to add a task, show the open tasks, pick what to work on next, skip or link a PR, hold a task until a PR closes, check out a task's branch for review or implementation (~/dev, ~/review) or clean up old checkouts, start a Sisyphus manager so its completion is tracked, or exchange messages with the agent on another machine (local, AppTek cluster, autoeval, university cluster) about a shared project. Use when asked "what's next", "what's open", "add a todo", "check the inbox", "tell the apptek agent", "hand this over to the cluster", or invoked as /todo.
argument-hint: "[next | list | add <text> | handoff <task> | <free text>]"
---

# Work queue

The queue is the dstask repository `~/.dstask` (remote `github.com/SimBe195/tasks`), the same on every
machine. `scripts/todo` (next to this file, also the shell alias `todo`) adds triage order, note
appending and the Sisyphus wrapper; plain `dstask` does the rest. `todo` syncs before reading and
after writing. After a plain `dstask` change, run `dstask sync`.

## Setup on a new machine

If `~/.dstask` is missing, `git clone https://github.com/SimBe195/tasks.git ~/.dstask` and
`git -C ~/.dstask config merge.directoryRenames false` (`todo` sets the latter on every sync; it
keeps `dstask sync` from failing when a status folder's only task moved). If
`~/.config/todo/machine` is missing, ask which machine this is and write one of `local`, `apptek`,
`autoeval`, `uni` to it. `todo` fails until both exist.

## Conventions

Every task has a project, one kind tag and a priority; machine and hold tags are optional.

- **Project:** the repository or area. The project names, their repositories and how to choose
  between them are in `~/.dstask/todo/conventions.md`; read it before adding or moving a task.
- **Kind**, in triage order (`todo next` sorts by priority first, then by this order):
  1. `+exp-check`: an experiment finished; analyse the results, maybe set up follow-ups
  2. `+feedback`: one of my PRs got review comments to address
  3. `+review`: someone's PR waits for my first review
  4. `+rereview`: someone addressed my review; review again
  5. `+impl`, `+exp-setup`, `+research`, `+writing`: new work
  6. `+thesis`: thesis work
- **Machine:** `+local`, `+apptek`, `+autoeval`, `+uni`, where the work has to happen. Leave it off
  if any machine will do.
- **Hold tags**, never suggested as next: `+exp-running` (a Sisyphus manager runs), `+mypr` (my PR
  waits for reviewers), `+reviewed` (I reviewed; the author's turn), `+waiting` (blocked; the note
  says on what), `+personal`.
- **Priority:** `P0` urgent, `P1` soon, `P2` normal (default), `P3` someday. Deadlines go in `due:`.
- **Note:** the links (setup directory, results, related PRs as `Related: <url>`) and whatever the
  next person or agent needs. A first line `PR: <url>` makes the task that PR's task: the sync
  manages its tags and resolves it when the PR closes. Only `todo link` writes that line.

## PR tasks

`todo next` and `todo list` first sync the PRs of the repositories in `~/.dstask/todo/config.json`,
on every machine where `gh` is logged in or the bitbucket skill's token is set up. Per repository it
gives the host, the project, the scope (`all`: every open PR, drafts included; `involved`: only PRs
Simon wrote, is asked to review or took part in) and optionally `ignore_before`, a creation date
before which PRs are left out. The task repository is private, which is why the list lives there.
The sync manages only the tags `+review`, `+rereview`, `+reviewed`, `+feedback` and `+mypr`;
priority, other tags (also a `+waiting` set by hand) and the note are left alone.

| PR | Tags |
|---|---|
| someone else's, no comment, review or approval of mine | `+review` |
| someone else's, a non-merge commit or a new review request after my last activity | `+rereview` |
| someone else's, nothing new since my last activity | `+reviewed` |
| mine, a comment by someone else after my last commit and comment (also one that comes with an approval; a bare approval is not feedback) | `+feedback` |
| mine, otherwise | `+mypr` |
| merged or declined | resolved |

Nothing needs to be marked after a review or after addressing feedback: the next sync sees the
review, comment or commit.

- `todo skip <task>`: Simon will not review this PR; the sync never brings it back. Resolving a PR
  task with `dstask done` has the same effect.
- `dstask <id> modify +takenover`: Simon took over someone else's PR; the sync treats it as his
  (`+feedback`/`+mypr`, checkout under `~/dev`).
- `todo link <task> <pr-url>`: the task becomes that PR's task, e.g. a backlog item a teammate
  implemented (it becomes a review task) or my implementation task once its PR is open. Summary,
  priority and note stay; a task the sync had created for the PR is resolved.
- `todo wait <task> <pr-url>`: hold the task until the PR is merged or closed; the sync then removes
  `+waiting` and notes the date.

## Task IDs and UUIDs

A task has two references, and the commands differ in which one they take:

- **`<id>`, the numeric local ID** (first column of `todo list` and `todo next`). Plain `dstask`
  takes only this. dstask reads anything else in that position as a filter: `dstask b5944be9 modify
  -waiting` once removed `+waiting` from every open task, and `dstask b5944be9 done` fails with "no
  ID(s) specified". IDs are assigned by each machine's dstask and differ between machines, so look the
  ID up with `todo list` on this machine right before the call, e.g.
  `todo list | awk '$2 == "b5944be9" {print $1}'`. Never pass a UUID or UUID prefix to `dstask`.
- **The UUID prefix** (the 8 characters after the ID in `todo list` and `todo next`). The same on
  every machine. Use it in everything another machine or a later session reads: notes, handoffs,
  messages, project READMEs.

`<task>` in the `todo` subcommands (`note`, `sis`, `skip`, `link`, `wait`, `checkout`) accepts
either: digit strings of up to 3 characters are IDs, anything else is a UUID prefix. A prefix that
matches several tasks is rejected; the 8 characters shown by `todo list` are safe.

## Commands

| Want | Run |
|---|---|
| Next tasks, with notes | `todo next` (`-n 5` for more) |
| Overview | `todo list` |
| Add | `dstask add <summary> +<kind> project:<project> P<n> [/ <note>]`, then `dstask sync` |
| Append to the note | `todo note <task> "<text>"` (not `dstask note`, which drops the text in dstask 1.0.1) |
| Change tags, project, priority | `dstask <id> modify +tag -tag project:x P1`, then `dstask sync` |
| Run a Sisyphus manager | `todo sis <task> -- <command>` |
| Never show a PR again | `todo skip <task>` |
| I took over someone else's PR | `dstask <id> modify +takenover`, then `dstask sync` |
| The task is this PR now | `todo link <task> <pr-url>` |
| Hold until a PR closes | `todo wait <task> <pr-url>` |
| Hold for anything else | `dstask <id> modify +waiting`, and `todo note` on what |
| Resolve, with the reason | `dstask <id> done "<reason>"`, then `dstask sync` |
| Work on a task's code | `todo checkout <task>` (`--branch <name>` for a task without PR) |
| Delete checkouts of closed PRs | `todo clean`, then `todo clean --yes` after Simon confirms |
| Message another machine | `todo send <project> <machine> --kind <kind> <file>` |
| Read messages for this machine | `todo inbox` |

`<id>` and `<task>` are explained in [Task IDs and UUIDs](#task-ids-and-uuids).

When adding from free text, infer project, kind and priority from the conventions and say what you
chose. Ask only when the project or kind is unclear.

For "what's next", run `todo next` and present the top task with its note; mention the tier it came
from. For an overview, run `todo list` and summarize per tier rather than pasting it.

## Checkouts

Each branch gets its own clone, so C++ builds never mix: `~/dev/<repo>/<branch>` for Simon's own
work, `~/review/<repo>/<branch>` for other people's PRs, with `/` in branch names replaced by `_`.
`todo checkout <task>` clones a PR task's branch (from the fork if there is one), or for a task
without PR creates `--branch <name>` from the default branch, or checks it out if it already exists
on the remote. An existing checkout is fetched and fast-forwarded instead, unless it has local
changes. It notes the path in the task and prints it last. To review, start Claude there with
`/review-branch`.

`todo clean` lists checkouts under `~/dev/<repo>/` and `~/review/<repo>/` whose PR is merged or
closed, and with `--yes` deletes those without uncommitted or untracked files, stashes or commits
that are on no remote. Show Simon the list before running it with `--yes`.

## Handoffs between machines

- **One-off handoff**, e.g. an implementation is ready and an experiment has to run on a cluster:
  set the kind (`+exp-setup`) and machine tag of the task and append a note with what the receiving
  agent needs: repository, branch and commit, setup directory or config to create, what to run,
  what to report back. `todo next` on that machine shows it first among equal priorities.
- **Ongoing work across machines**, e.g. a study run on the university cluster and replicated on
  AppTek data: use a project folder and messages, below.

Either way, write for an agent that has never seen this conversation.

## Projects and messages

A project shared between machines lives in `~/.dstask/projects/<project>/` (lowercase, dashes),
synced with the tasks:

- `README.md`: goal, where each machine's part lives (repository, branch, setup directory, work
  plan), and the current findings. Each machine's agent keeps its own section current after every
  round, so a fresh session can catch up from the README alone. Create it before the first message;
  `todo send` refuses a project without one.
- `messages/`: one file per message, written once and never edited, so machines never conflict.

To send, write the message to a file and run
`todo send <project> <machine> --kind <kind> <file>`, with `--kind exp-setup` for a request to run
experiments, `exp-check` for results to analyse, `impl` or `research` otherwise. It creates a
`+msg` task for the receiving machine, ranked by its kind, and syncs. A message says what to do and
why, the exact settings, and what to report back; a report gives the numbers, the setup paths and
anything that deviated from the request. Say in the reply which message it answers.

On "check the inbox", run `todo inbox`, read the project README and each message, do the work, and
resolve the message task (`dstask <id> done`, then `dstask sync`) once it is handled or turned into
other tasks. Experiments for a message run through `todo sis` on a task of their own or on the
message task. Report back with `todo send` and update the README.

When asked to put an existing project on the queue, create the README from the project's own work
plan and result summaries, add a task per open item (with the machine tag where it has to run), and
send the other machine a message with what it should do next.

## Experiments

Start every Sisyphus manager through the wrapper, outside the container:

```
todo sis 3f2a9c1d -- apptainer exec <image> sis m <args>
```

The wrapper sets `+exp-running` and notes host, directory and command; when the manager exits it
sets `+exp-check`, notes the end time, run time and exit code, and syncs, so the experiment shows up
as next on every machine. A crashed or interrupted manager also ends up in `+exp-check`; the exit
code says which. Inside a `singularity shell`, call it the same way if `git` and `~/bin/dstask` work
there. If the wrapper's final sync fails, the change is committed locally; run `dstask sync` later.

When checking an experiment, put the result summary into the note before resolving the task or
turning it into follow-up tasks.
