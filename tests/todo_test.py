#!/usr/bin/env python3
"""Tests for config_files/skills/todo/scripts/todo. Needs dstask and git.

Each test runs against a fresh dstask repository with a local bare remote, so `dstask sync` works
without network access.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TODO = Path(__file__).resolve().parent.parent / "config_files/skills/todo/scripts/todo"
CONFIG_REPOS = [
    {"repo": "rwth-i6/rasr", "host": "github", "project": "rasr", "scope": "all", "ignore_before": None},
    {"repo": "acme/asr-core", "host": "bitbucket", "project": "asr-core", "scope": "all", "ignore_before": None},
    {"repo": "acme/recipes", "host": "bitbucket", "project": "recipes", "scope": "all",
     "ignore_before": "2026-11-24"},
    {"repo": "acme/app", "host": "bitbucket", "project": "app", "scope": "all", "ignore_before": None},
    {"repo": "rwth-i6/i6_core", "host": "github", "project": "i6-core", "scope": "involved", "ignore_before": None},
]


class TodoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.remote = root / "remote.git"
        self.repo = root / "tasks"
        git = ["git", "-c", "init.defaultBranch=master"]
        subprocess.run([*git, "init", "-q", "--bare", str(self.remote)], check=True)
        subprocess.run([*git, "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", "origin", str(self.remote)], check=True)
        self.fixture = root / "prs.json"
        self.set_prs([], queried=[])
        self.home = root / "home"
        self.home.mkdir()
        self.env = dict(os.environ, DSTASK_GIT_REPO=str(self.repo), TODO_MACHINE="local", HOME=str(self.home),
                        TODO_PR_FIXTURE=str(self.fixture), XDG_CACHE_HOME=str(root / "cache"),
                        TODO_CLONE_URL=f"file://{root}/remotes/{{repo}}.git",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@t")
        self.config = self.repo / "todo/config.json"
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({"repos": CONFIG_REPOS}))
        self.dstask("add", "init")
        subprocess.run(["git", "-C", str(self.repo), "push", "-q", "-u", "origin", "master"], check=True,
                       capture_output=True)

    def tearDown(self):
        self.tmp.cleanup()

    def set_prs(self, prs, queried=tuple(r["repo"] for r in CONFIG_REPOS),
                branch_prs=()):
        self.fixture.write_text(json.dumps({"queried": list(queried), "prs": prs, "branch_prs": list(branch_prs)}))

    def dstask(self, *args):
        return subprocess.run(["dstask", *args], env=self.env, check=True, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def add(self, summary, *attrs, note=None):
        args = ["add", summary, *attrs]
        if note:
            args += ["/", note]
        self.dstask(*args)
        return self.task(summary)

    def tasks(self):
        return json.loads(self.dstask("show-open").stdout)

    def task(self, summary):
        (task,) = [t for t in self.tasks() if t["summary"] == summary]
        return task

    def todo(self, *args, check=True):
        result = subprocess.run([str(TODO), *args], env=self.env, check=False, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL)
        if check and result.returncode != 0:
            self.fail(f"todo {args} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}")
        return result

    def next_summaries(self, n=20):
        out = self.todo("next", "-n", str(n), "--json").stdout
        return [t["summary"] for t in json.loads(out)]


class NextTest(TodoTest):
    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task

    def test_tier_order_beats_priority(self):
        self.add("thesis", "+thesis", "P0")
        self.add("impl", "+impl", "P0")
        self.add("rereview", "+rereview", "P3")
        self.add("review", "+review", "P3")
        self.add("feedback", "+feedback", "P3")
        self.add("check", "+exp-check", "P3")
        self.assertEqual(self.next_summaries(),
                         ["check", "feedback", "review", "rereview", "impl", "thesis"])

    def test_new_work_kinds_share_a_tier_ordered_by_priority(self):
        self.add("writing", "+writing", "P2")
        self.add("setup", "+exp-setup", "P1")
        self.add("research", "+research", "P0")
        self.add("impl", "+impl", "P3")
        self.assertEqual(self.next_summaries(), ["research", "setup", "writing", "impl"])

    def test_not_actionable_tasks_are_never_next(self):
        self.add("waiting", "+impl", "+waiting", "P0")
        self.add("running", "+exp-running", "P0")
        self.add("mypr", "+mypr", "P0")
        self.add("personal", "+impl", "+personal", "P0")
        self.add("actionable", "+impl", "P3")
        self.assertEqual(self.next_summaries(), ["actionable"])

    def test_current_machine_first_at_equal_priority(self):
        self.add("elsewhere", "+exp-setup", "+uni")
        self.add("here", "+exp-setup", "+local")
        self.add("anywhere", "+exp-setup")
        self.assertEqual(self.next_summaries()[-1], "elsewhere")

    def test_priority_beats_machine(self):
        self.add("here", "+impl", "+local", "P2")
        self.add("elsewhere", "+impl", "+uni", "P1")
        self.assertEqual(self.next_summaries(), ["elsewhere", "here"])

    def test_untagged_task_is_treated_as_new_work(self):
        self.add("untagged", "P1")
        self.add("impl", "+impl", "P2")
        self.add("thesis", "+thesis", "P0")
        self.assertEqual(self.next_summaries(), ["untagged", "impl", "thesis"])

    def test_n_limits_the_result(self):
        for i in range(3):
            self.add(f"t{i}", "+impl")
        self.assertEqual(len(self.next_summaries(n=2)), 2)

    def test_empty_list(self):
        self.assertEqual(self.next_summaries(), [])

    def test_sees_tasks_pushed_from_another_machine(self):
        other = Path(self.tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(other)], check=True)
        env = dict(self.env, DSTASK_GIT_REPO=str(other))
        subprocess.run(["dstask", "add", "remote task", "+exp-check"], env=env, check=True, capture_output=True)
        subprocess.run(["dstask", "sync"], env=env, check=True, capture_output=True)
        self.assertEqual(self.next_summaries(), ["remote task"])

    def test_unknown_machine_is_an_error(self):
        self.env["TODO_MACHINE"] = "laptop"
        result = self.todo("next", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("laptop", result.stderr)


class ListTest(TodoTest):
    def test_lists_every_open_task_including_not_actionable_ones(self):
        self.add("running exp", "+exp-running")
        self.add("my pr", "+mypr")
        self.add("hobby", "+personal")
        out = self.todo("list").stdout
        for summary in ["running exp", "my pr", "hobby", "init"]:
            self.assertIn(summary, out)


class ConfigTest(TodoTest):
    def test_missing_config_is_an_error_naming_the_file(self):
        self.config.unlink()
        result = self.todo("list", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("todo/config.json", result.stderr)

    def test_invalid_entry_is_an_error(self):
        self.config.write_text(json.dumps({"repos": [dict(CONFIG_REPOS[0], host="gitlab")]}))
        result = self.todo("list", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gitlab", result.stderr)

    def test_two_repositories_with_the_same_name_are_an_error(self):
        # checkouts are named after the repository, without its owner
        clash = dict(CONFIG_REPOS[0], repo="someone/rasr", project="other")
        self.config.write_text(json.dumps({"repos": [CONFIG_REPOS[0], clash]}))
        result = self.todo("list", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rasr", result.stderr)


class NoteTest(TodoTest):
    def test_appends_and_keeps_existing_note(self):
        task = self.add("t", note="first line")
        self.todo("note", task["uuid"][:8], 'second: "quoted" \\ line\nand more')
        self.assertEqual(self.task("t")["notes"], 'first line\nsecond: "quoted" \\ line\nand more')

    def test_note_on_task_without_note(self):
        task = self.add("t")
        self.todo("note", str(task["id"]), "only line")
        self.assertEqual(self.task("t")["notes"], "only line")

    def test_keeps_other_fields(self):
        task = self.add("t", "+impl", "project:rasr", "P1")
        self.todo("note", str(task["id"]), "x")
        after = self.task("t")
        for field in ["tags", "project", "priority", "status", "summary"]:
            self.assertEqual(after[field], task[field])

    def test_unknown_task_is_an_error(self):
        result = self.todo("note", "deadbeef", "x", check=False)
        self.assertNotEqual(result.returncode, 0)

    def test_ambiguous_uuid_prefix_is_an_error(self):
        seen = set()
        for i in range(200):
            first = self.add(f"t{i}")["uuid"][0]
            if first in seen and not first.isdigit():
                break
            seen.add(first)
        else:
            self.fail("no two tasks share a non-digit uuid prefix")
        result = self.todo("note", first, "x", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ambiguous", result.stderr)

    def test_all_digit_uuid_prefix_is_not_read_as_an_id(self):
        uuid = "12345678-0000-4000-8000-000000000000"
        (self.repo / "pending" / f"{uuid}.yml").write_text(
            'summary: digits\nnotes: ""\ntags: []\nproject: ""\npriority: P2\n'
            "created: 2026-01-01T00:00:00Z\nresolved: 0001-01-01T00:00:00Z\ndue: 0001-01-01T00:00:00Z\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "digits"], check=True, env=self.env)
        self.todo("note", "12345678", "x")
        self.assertEqual(self.task("digits")["notes"], "x")


class SisTest(TodoTest):
    def remote_task(self, uuid):
        other = Path(self.tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(other)], check=True)
        env = dict(self.env, DSTASK_GIT_REPO=str(other))
        out = subprocess.run(["dstask", "show-open"], env=env, check=True, capture_output=True, text=True).stdout
        (task,) = [t for t in json.loads(out) if t["uuid"] == uuid]
        return task

    def test_finished_run_becomes_exp_check_and_is_pushed(self):
        task = self.add("exp", "+exp-setup", "+local")
        marker = Path(self.tmp.name) / "ran"
        self.todo("sis", task["uuid"][:8], "--", "sh", "-c", f"touch {marker}")
        self.assertTrue(marker.exists())
        pushed = self.remote_task(task["uuid"])
        self.assertIn("exp-check", pushed["tags"])
        self.assertNotIn("exp-running", pushed["tags"])
        self.assertNotIn("exp-setup", pushed["tags"])
        self.assertIn("exit code 0", pushed["notes"])

    def test_failed_run_also_becomes_exp_check_with_its_exit_code(self):
        task = self.add("exp", "+exp-setup")
        result = self.todo("sis", str(task["id"]), "--", "sh", "-c", "exit 3", check=False)
        self.assertEqual(result.returncode, 3)
        after = self.task("exp")
        self.assertIn("exp-check", after["tags"])
        self.assertIn("exit code 3", after["notes"])

    def test_task_is_exp_running_while_the_command_runs(self):
        task = self.add("exp", "+exp-setup")
        snapshot = Path(self.tmp.name) / "snapshot.json"
        self.todo("sis", str(task["id"]), "--", "sh", "-c", f"dstask show-open > {snapshot}")
        (during,) = [t for t in json.loads(snapshot.read_text()) if t["uuid"] == task["uuid"]]
        self.assertIn("exp-running", during["tags"])
        self.assertIn(os.getcwd(), during["notes"])

    def test_unknown_task_does_not_run_the_command(self):
        marker = Path(self.tmp.name) / "ran"
        result = self.todo("sis", "deadbeef", "--", "touch", str(marker), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(marker.exists())


def pr(number, repo="rwth-i6/rasr", mine=False, created="2026-12-01T10:00:00Z", last_commit="2026-12-01T10:00:00Z",
       my_last_activity=None, others_last_feedback=None, title=None, review_requested_at=None, branch=None,
       source_repo=None):
    host = "github.com" if repo.startswith("rwth-i6/") else "bitbucket.org"
    return {"repo": repo, "number": number, "url": f"https://{host}/{repo}/pull/{number}",
            "title": title or f"PR {number}", "created": created, "mine": mine, "last_commit": last_commit,
            "my_last_activity": my_last_activity, "others_last_feedback": others_last_feedback,
            "review_requested_at": review_requested_at, "branch": branch or f"branch-{number}",
            "source_repo": source_repo or repo}

REVIEWED = {"last_commit": "2026-12-01T10:00:00Z", "my_last_activity": "2026-12-02T10:00:00Z"}


class PrSyncTest(TodoTest):
    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task

    def pr_task(self, number):
        tasks = [t for t in self.tasks() if f"/pull/{number}" in t["notes"]]
        self.assertLessEqual(len(tasks), 1, tasks)
        return tasks[0] if tasks else None

    def sync_prs(self):
        self.todo("list")

    def test_unreviewed_pr_of_someone_else_needs_review(self):
        self.set_prs([pr(7, title="Fix the decoder")])
        self.assertEqual(len(self.next_summaries()), 1)
        task = self.pr_task(7)
        self.assertIn("review", task["tags"])
        self.assertEqual(task["project"], "rasr")
        self.assertIn("Fix the decoder", task["summary"])

    def test_reviewed_pr_without_new_commits_waits_for_the_author(self):
        self.set_prs([pr(7, **REVIEWED)])
        self.assertEqual(self.next_summaries(), [])
        self.assertIsNotNone(self.pr_task(7))

    def test_waiting_set_by_hand_on_a_pr_task_is_kept(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.dstask(str(self.pr_task(7)["id"]), "modify", "+waiting")
        self.set_prs([pr(7, last_commit="2026-12-03T10:00:00Z", my_last_activity="2026-12-02T10:00:00Z")])
        self.sync_prs()
        self.assertIn("waiting", self.pr_task(7)["tags"])
        self.assertEqual(self.next_summaries(), [])

    def test_waiting_set_by_hand_survives_my_review(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.dstask(str(self.pr_task(7)["id"]), "modify", "+waiting")
        self.set_prs([pr(7, **REVIEWED)])
        self.sync_prs()
        self.set_prs([pr(7)])  # e.g. my review comment was deleted
        self.sync_prs()
        self.assertIn("waiting", self.pr_task(7)["tags"])

    def test_rerequested_review_needs_rereview_without_new_commits(self):
        self.set_prs([pr(7, review_requested_at="2026-12-03T10:00:00Z", **REVIEWED)])
        self.sync_prs()
        self.assertIn("rereview", self.pr_task(7)["tags"])

    def test_request_older_than_my_comment_is_not_a_rerequest(self):
        self.set_prs([pr(7, review_requested_at="2026-11-30T10:00:00Z", **REVIEWED)])
        self.sync_prs()
        self.assertIn("reviewed", self.pr_task(7)["tags"])

    def test_requested_but_never_reviewed_is_a_first_review(self):
        self.set_prs([pr(7, review_requested_at="2026-12-03T10:00:00Z")])
        self.sync_prs()
        self.assertIn("review", self.pr_task(7)["tags"])

    def test_new_commit_after_my_review_needs_rereview(self):
        self.set_prs([pr(7, last_commit="2026-12-03T10:00:00Z", my_last_activity="2026-12-02T10:00:00Z")])
        self.sync_prs()
        self.assertIn("rereview", self.pr_task(7)["tags"])

    def test_review_turns_into_rereview_on_the_same_task(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        first = self.pr_task(7)
        self.set_prs([pr(7, last_commit="2026-12-03T10:00:00Z", my_last_activity="2026-12-02T10:00:00Z")])
        self.sync_prs()
        second = self.pr_task(7)
        self.assertEqual(second["uuid"], first["uuid"])
        self.assertIn("rereview", second["tags"])
        self.assertNotIn("review", second["tags"])

    def test_sync_keeps_priority_and_other_tags_set_by_hand(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.dstask(str(self.pr_task(7)["id"]), "modify", "P0", "+local")
        self.set_prs([pr(7, last_commit="2026-12-03T10:00:00Z", my_last_activity="2026-12-02T10:00:00Z")])
        self.sync_prs()
        task = self.pr_task(7)
        self.assertEqual(task["priority"], "P0")
        self.assertIn("local", task["tags"])

    def test_my_pr_with_newer_feedback_needs_addressing(self):
        self.set_prs([pr(7, mine=True, last_commit="2026-12-01T10:00:00Z", my_last_activity="2026-12-01T11:00:00Z",
                         others_last_feedback="2026-12-02T10:00:00Z")])
        self.sync_prs()
        self.assertIn("feedback", self.pr_task(7)["tags"])

    def test_my_pr_with_feedback_answered_by_a_commit_waits(self):
        self.set_prs([pr(7, mine=True, last_commit="2026-12-03T10:00:00Z", others_last_feedback="2026-12-02T10:00:00Z")])
        self.assertEqual(self.next_summaries(), [])
        self.assertIn("mypr", self.pr_task(7)["tags"])

    def test_my_pr_with_feedback_answered_by_a_comment_waits(self):
        self.set_prs([pr(7, mine=True, last_commit="2026-12-01T10:00:00Z", my_last_activity="2026-12-03T10:00:00Z",
                         others_last_feedback="2026-12-02T10:00:00Z")])
        self.sync_prs()
        self.assertIn("mypr", self.pr_task(7)["tags"])

    def test_closed_pr_resolves_its_task(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.assertIsNotNone(self.pr_task(7))
        self.set_prs([])
        self.sync_prs()
        self.assertIsNone(self.pr_task(7))

    def test_task_of_a_repo_that_was_not_queried_is_kept(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.assertIsNotNone(self.pr_task(7))
        self.set_prs([], queried=["acme/app"])
        self.sync_prs()
        self.assertIsNotNone(self.pr_task(7))

    def test_skipped_pr_stays_skipped(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        self.todo("skip", str(self.pr_task(7)["id"]))
        self.assertEqual(self.next_summaries(), [])
        self.set_prs([pr(7, last_commit="2026-12-03T10:00:00Z", my_last_activity="2026-12-02T10:00:00Z")])
        self.assertEqual(self.next_summaries(), [])
        self.assertIsNone(self.pr_task(7))

    def test_prs_created_before_the_configured_date_are_ignored(self):
        self.set_prs([pr(1, repo="acme/recipes", created="2026-11-01T10:00:00Z"),
                      pr(2, repo="acme/recipes", created="2026-12-01T10:00:00Z"),
                      pr(3, repo="acme/app", created="2025-01-01T10:00:00Z")])
        self.sync_prs()
        self.assertIsNone(self.pr_task(1))
        self.assertIsNotNone(self.pr_task(2))
        self.assertIsNotNone(self.pr_task(3))

    def test_existing_task_for_an_ignored_pr_is_kept_open(self):
        url = pr(1, repo="acme/recipes")["url"]
        self.add("my notes on PR 1", "+impl", note=f"PR: {url}")
        self.set_prs([pr(1, repo="acme/recipes", created="2026-11-01T10:00:00Z")])
        self.sync_prs()
        self.assertIsNotNone(self.pr_task(1))

    def test_task_added_by_hand_with_the_pr_url_is_adopted(self):
        self.add("my own words", "+mypr", note="PR: " + pr(7)["url"] + "\nmore context")
        self.set_prs([pr(7, mine=True, others_last_feedback="2026-12-02T10:00:00Z")])
        self.sync_prs()
        task = self.pr_task(7)
        self.assertEqual(task["summary"], "my own words")
        self.assertIn("feedback", task["tags"])

    def test_duplicates_from_two_machines_are_merged(self):
        other = Path(self.tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(other)], check=True)
        self.set_prs([pr(7)])
        self.sync_prs()
        # What the other machine's PR sync creates when it ran before this one was pushed.
        env = dict(self.env, DSTASK_GIT_REPO=str(other))
        subprocess.run(["dstask", "add", "rasr#7: PR 7", "+review", "/", "PR: " + pr(7)["url"]], env=env,
                       check=True, capture_output=True)
        subprocess.run(["dstask", "sync"], env=env, check=True, capture_output=True)
        self.sync_prs()
        self.assertIsNotNone(self.pr_task(7))  # pr_task asserts there is at most one


FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
api = json.load(open(os.environ["FAKE_API"]))["github"]
args = sys.argv[1:]
if args[:2] == ["auth", "status"]:
    sys.exit(0)
if args[:2] == ["api", "user"]:
    print(api["user"])
    sys.exit(0)
if args[:2] == ["api", "graphql"]:
    print(json.dumps({"data": {"repository": {"pullRequests": {
        "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": api["prs"]}}}}))
    sys.exit(0)
sys.exit(f"fake gh: unexpected {args}")
"""

FAKE_BB = """#!/usr/bin/env python3
import json, os, re, sys
api = json.load(open(os.environ["FAKE_API"]))["bitbucket"]
args = [a for a in sys.argv[1:] if a != "--abs"]
path = args[0]
if path == "/2.0/user":
    print(json.dumps({"uuid": api["user"]}))
    sys.exit(0)
repo = api["repos"][os.environ["BITBUCKET_SLUG"]]
if path.startswith("/pullrequests?"):
    print(json.dumps({"values": repo["prs"]}))
elif m := re.match(r"/pullrequests/(\\d+)/commits", path):
    print(json.dumps({"values": repo["commits"][m.group(1)]}))
elif m := re.match(r"/pullrequests/(\\d+)/comments", path):
    print(json.dumps({"values": repo["comments"].get(m.group(1), [])}))
else:
    sys.exit(f"fake bb.sh: unexpected {path}")
"""

BB_COMMITS = {"7": [{"date": "2026-12-01T10:00:00+00:00", "parents": [{}]}]}


class FetchTest(TodoTest):
    """The PR sync against stand-ins for the gh CLI and the bitbucket skill's bb.sh."""

    ME_GH, ME_BB = "me", "{me}"

    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task
        root = Path(self.tmp.name)
        bin_dir = root / "bin"
        bin_dir.mkdir()
        for name, text in (("gh", FAKE_GH), ("bb.sh", FAKE_BB)):
            (bin_dir / name).write_text(text)
            (bin_dir / name).chmod(0o755)
        self.api_file = root / "api.json"
        self.env.pop("TODO_PR_FIXTURE")
        self.env.update(PATH=f"{bin_dir}:{os.environ['PATH']}", FAKE_API=str(self.api_file),
                        TODO_BB_SCRIPT=str(bin_dir / "bb.sh"))
        self.config.write_text(json.dumps({"repos": [
            {"repo": "rwth-i6/rasr", "host": "github", "project": "rasr", "scope": "all", "ignore_before": None},
            {"repo": "acme/app", "host": "bitbucket", "project": "app", "scope": "all", "ignore_before": None},
        ]}))
        self.set_api()

    def set_api(self, gh_prs=(), bb_prs=(), bb_commits=None, bb_comments=None):
        self.api_file.write_text(json.dumps({
            "github": {"user": self.ME_GH, "prs": list(gh_prs)},
            "bitbucket": {"user": self.ME_BB, "repos": {"acme/app": {
                "prs": list(bb_prs), "commits": bb_commits or {}, "comments": bb_comments or {}}}},
        }))

    def tags(self, number):
        self.todo("list")
        (task,) = [t for t in self.tasks() if t["notes"].startswith("PR: ") and f"/{number}" in t["notes"]]
        return task["tags"]

    # --- GitHub ---

    def gh_pr(self, reviews=(), author="me", commit="2026-12-01T10:00:00Z"):
        return {"number": 7, "url": "https://github.com/rwth-i6/rasr/pull/7", "title": "t",
                "createdAt": "2026-12-01T09:00:00Z", "headRefName": "b", "author": {"login": author},
                "headRepository": {"nameWithOwner": "rwth-i6/rasr"},
                "commits": {"nodes": [{"commit": {"committedDate": commit, "parents": {"totalCount": 1}}}]},
                "reviews": {"nodes": list(reviews)}, "comments": {"nodes": []},
                "timelineItems": {"nodes": []}}

    def gh_review(self, state, body="", inline=0, who="alice", at="2026-12-02T10:00:00Z"):
        return {"author": {"login": who, "__typename": "User"}, "state": state, "submittedAt": at,
                "body": body, "comments": {"totalCount": inline}}

    def test_github_approval_with_a_nit_is_feedback(self):
        self.set_api(gh_prs=[self.gh_pr([self.gh_review("APPROVED", body="LGTM, but rename x")])])
        self.assertIn("feedback", self.tags(7))

    def test_github_approval_with_inline_comments_is_feedback(self):
        self.set_api(gh_prs=[self.gh_pr([self.gh_review("APPROVED", inline=2)])])
        self.assertIn("feedback", self.tags(7))

    def test_github_plain_approval_is_not_feedback(self):
        self.set_api(gh_prs=[self.gh_pr([self.gh_review("APPROVED")])])
        self.assertIn("mypr", self.tags(7))

    def test_github_comment_before_my_last_commit_is_addressed(self):
        self.set_api(gh_prs=[self.gh_pr([self.gh_review("COMMENTED", body="x")], commit="2026-12-03T10:00:00Z")])
        self.assertIn("mypr", self.tags(7))

    # --- Bitbucket ---

    def bb_pr(self, participants=(), author=ME_BB, updated="2026-12-02T10:00:00+00:00"):
        return {"id": 7, "title": "t", "created_on": "2026-12-01T09:00:00+00:00", "updated_on": updated,
                "author": {"uuid": author}, "links": {"html": {"href": "https://bitbucket.org/acme/app/pull-requests/7"}},
                "source": {"branch": {"name": "b"}, "repository": {"full_name": "acme/app"}},
                "participants": list(participants)}

    def bb_participant(self, approved, at="2026-12-02T10:00:00+00:00", who="{alice}"):
        return {"user": {"uuid": who}, "approved": approved, "participated_on": at}

    def bb_comment(self, at, who="{alice}", deleted=False, pending=False):
        return {"user": {"uuid": who}, "created_on": at, "deleted": deleted, "pending": pending}

    def test_bitbucket_approver_who_commented_after_my_commit_gave_feedback(self):
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)])], bb_commits=BB_COMMITS,
                     bb_comments={"7": [self.bb_comment("2026-12-01T12:00:00+00:00")]})
        self.assertIn("feedback", self.tags(7))

    def test_bitbucket_approver_without_comments_gave_no_feedback(self):
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)])], bb_commits=BB_COMMITS)
        self.assertIn("mypr", self.tags(7))

    def test_bitbucket_my_reply_answers_the_comment(self):
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)])], bb_commits=BB_COMMITS,
                     bb_comments={"7": [self.bb_comment("2026-12-01T12:00:00+00:00"),
                                        self.bb_comment("2026-12-01T13:00:00+00:00", who=self.ME_BB)]})
        self.assertIn("mypr", self.tags(7))

    def test_bitbucket_deleted_and_draft_comments_are_not_feedback(self):
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)])], bb_commits=BB_COMMITS,
                     bb_comments={"7": [self.bb_comment("2026-12-01T12:00:00+00:00", deleted=True),
                                        self.bb_comment("2026-12-01T12:00:00+00:00", pending=True)]})
        self.assertIn("mypr", self.tags(7))

    def test_bitbucket_new_comment_is_seen_once_the_pr_changes(self):
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)])], bb_commits=BB_COMMITS)
        self.assertIn("mypr", self.tags(7))
        self.set_api(bb_prs=[self.bb_pr([self.bb_participant(True)], updated="2026-12-03T10:00:00+00:00")],
                     bb_commits=BB_COMMITS, bb_comments={"7": [self.bb_comment("2026-12-03T09:00:00+00:00")]})
        self.assertIn("feedback", self.tags(7))


class LinkTest(TodoTest):
    URL = "https://github.com/rwth-i6/rasr/pull/7"

    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task

    def test_backlog_task_becomes_the_review_task_of_a_teammates_pr(self):
        task = self.add("rename state managers", "+impl", "P3", note="idea from the meeting")
        self.set_prs([pr(7)])
        self.todo("link", str(task["id"]), self.URL)
        self.assertEqual(self.next_summaries(), ["rename state managers"])
        linked = self.task("rename state managers")
        self.assertIn("review", linked["tags"])
        self.assertEqual(linked["priority"], "P3")
        self.assertIn("idea from the meeting", linked["notes"])

    def test_link_replaces_a_task_the_sync_created_for_the_pr(self):
        self.set_prs([pr(7)])
        self.sync_prs()
        task = self.add("rename state managers", "+impl")
        self.todo("link", str(task["id"]), self.URL)
        self.assertEqual([t["summary"] for t in self.tasks()], ["rename state managers"])

    def test_linked_task_resolves_when_the_pr_closes(self):
        task = self.add("my impl", "+impl")
        self.set_prs([pr(7, mine=True)])
        self.todo("link", str(task["id"]), self.URL)
        self.assertIn("mypr", self.task("my impl")["tags"])
        self.set_prs([])
        self.sync_prs()
        self.assertEqual(self.tasks(), [])

    def test_link_to_an_unknown_repository_is_an_error(self):
        task = self.add("t", "+impl")
        result = self.todo("link", str(task["id"]), "https://github.com/someone/else/pull/1", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("someone/else", result.stderr)
        self.assertNotIn("PR:", self.task("t")["notes"])

    def sync_prs(self):
        self.todo("list")


class WaitTest(TodoTest):
    URL = "https://github.com/rwth-i6/rasr/pull/7"

    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task
        self.set_prs([pr(7)])
        task = self.add("after 7", "+impl")
        self.todo("wait", str(task["id"]), self.URL)

    def test_waits_while_the_pr_is_open(self):
        self.assertNotIn("after 7", self.next_summaries())
        self.assertIn("waiting", self.task("after 7")["tags"])

    def test_comes_back_when_the_pr_closes(self):
        self.set_prs([])
        self.assertIn("after 7", self.next_summaries())
        self.assertIn(self.URL, self.task("after 7")["notes"])

    def test_keeps_waiting_if_the_repository_was_not_queried(self):
        self.set_prs([], queried=["acme/app"])
        self.assertNotIn("after 7", self.next_summaries())

    def test_does_not_come_back_twice(self):
        self.set_prs([])
        self.next_summaries()
        self.dstask(str(self.task("after 7")["id"]), "modify", "+waiting")  # waiting again, for something else
        self.assertNotIn("after 7", self.next_summaries())


class CheckoutBase(TodoTest):
    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task
        self.remotes = Path(self.tmp.name) / "remotes"
        self.make_remote("rwth-i6/rasr", {"alice/fix": "fix.txt"})
        self.make_remote("someone/rasr", {"forked": "fork.txt"})

    def make_remote(self, repo, branches):
        bare = self.remotes / f"{repo}.git"
        work = Path(self.tmp.name) / "work" / repo
        git = lambda *a: subprocess.run(["git", "-C", str(work), *a], check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(bare)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "master", str(work)], check=True)
        (work / "README").write_text("main\n")
        git("add", "-A")
        git("commit", "-qm", "init")
        for branch, file in branches.items():
            git("switch", "-qc", branch, "master")
            (work / file).write_text(branch)
            git("add", "-A")
            git("commit", "-qm", branch)
        git("push", "-q", str(bare), "--all")
        return work

    def checkout(self, task, *args):
        return Path(self.todo("checkout", str(task["id"]), *args).stdout.strip().splitlines()[-1])

    def branch_of(self, path):
        return subprocess.run(["git", "-C", str(path), "branch", "--show-current"], check=True, capture_output=True,
                              text=True).stdout.strip()

    def make_remote_commit(self, repo, branch, file):
        work = Path(self.tmp.name) / "work" / repo
        git = lambda *a: subprocess.run(["git", "-C", str(work), *a], check=True, capture_output=True, env=self.env)
        git("switch", "-q", branch)
        (work / file).write_text(file)
        git("add", "-A")
        git("commit", "-qm", file)
        git("push", "-q", str(self.remotes / f"{repo}.git"), branch)
        return work

    def pr_task(self, number):
        (task,) = [t for t in self.tasks() if f"/pull/{number}" in t["notes"]]
        return task


class CheckoutTest(CheckoutBase):
    def test_review_checkout_of_a_teammates_pr(self):
        self.set_prs([pr(7, branch="alice/fix")])
        self.todo("list")
        path = self.checkout(self.pr_task(7))
        self.assertEqual(path, self.home / "review/rasr/alice_fix")
        self.assertTrue((path / "fix.txt").exists())
        self.assertIn(str(path), self.pr_task(7)["notes"])

    def test_my_pr_is_checked_out_under_dev(self):
        self.set_prs([pr(7, mine=True, branch="alice/fix")])
        self.todo("list")
        path = self.checkout(self.pr_task(7))
        self.assertEqual(path, self.home / "dev/rasr/alice_fix")
        self.assertEqual(self.branch_of(path), "alice/fix")

    def test_pr_from_a_fork(self):
        self.set_prs([pr(7, branch="forked", source_repo="someone/rasr")])
        self.todo("list")
        path = self.checkout(self.pr_task(7))
        self.assertTrue((path / "fork.txt").exists())

    def test_second_checkout_reuses_the_clone_and_gets_new_commits(self):
        self.set_prs([pr(7, branch="alice/fix")])
        self.todo("list")
        path = self.checkout(self.pr_task(7))
        (path / "build.marker").write_text("x")
        work = self.make_remote_commit("rwth-i6/rasr", "alice/fix", "second.txt")
        self.assertEqual(self.checkout(self.pr_task(7)), path)
        self.assertTrue((path / "build.marker").exists())
        self.assertTrue((path / "second.txt").exists(), work)

    def test_new_branch_for_an_implementation_task(self):
        task = self.add("rename", "+impl", "project:rasr")
        path = self.checkout(task, "--branch", "me/rename")
        self.assertEqual(path, self.home / "dev/rasr/me_rename")
        self.assertEqual(self.branch_of(path), "me/rename")
        self.assertTrue((path / "README").exists())

    def test_implementation_task_needs_a_branch(self):
        task = self.add("rename", "+impl", "project:rasr")
        result = self.todo("checkout", str(task["id"]), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--branch", result.stderr)

    def test_task_without_a_repository_is_an_error(self):
        task = self.add("poster", "+writing", "project:writing")
        result = self.todo("checkout", str(task["id"]), "--branch", "x", check=False)
        self.assertNotEqual(result.returncode, 0)


class CleanTest(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.set_prs([pr(7, branch="alice/fix")])
        self.todo("list")
        self.path = self.checkout(self.pr_task(7))

    def clean(self, *args, state="MERGED"):
        self.set_prs([], branch_prs=[{"repo": "rwth-i6/rasr", "branch": "alice/fix", "state": state}])
        return self.todo("clean", *args)

    def test_merged_and_clean_checkout_is_removed_only_with_yes(self):
        out = self.clean().stdout
        self.assertIn(str(self.path), out)
        self.assertTrue(self.path.exists())
        self.clean("--yes")
        self.assertFalse(self.path.exists())

    def test_ignored_build_output_does_not_block_removal(self):
        (self.path / ".gitignore").write_text("build/\n")
        subprocess.run(["git", "-C", str(self.path), "add", ".gitignore"], check=True)
        subprocess.run(["git", "-C", str(self.path), "commit", "-qm", "ignore"], check=True, env=self.env)
        subprocess.run(["git", "-C", str(self.path), "push", "-q"], check=True, capture_output=True)
        (self.path / "build").mkdir()
        (self.path / "build/x.o").write_text("x")
        self.clean("--yes")
        self.assertFalse(self.path.exists())

    def test_uncommitted_change_keeps_the_checkout(self):
        (self.path / "fix.txt").write_text("changed")
        self.clean("--yes")
        self.assertTrue(self.path.exists())

    def test_untracked_file_keeps_the_checkout(self):
        (self.path / "notes.md").write_text("x")
        self.clean("--yes")
        self.assertTrue(self.path.exists())

    def test_unpushed_commit_keeps_the_checkout(self):
        (self.path / "more.txt").write_text("x")
        subprocess.run(["git", "-C", str(self.path), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.path), "commit", "-qm", "local"], check=True, env=self.env)
        self.clean("--yes")
        self.assertTrue(self.path.exists())

    def test_stash_keeps_the_checkout(self):
        (self.path / "fix.txt").write_text("changed")
        subprocess.run(["git", "-C", str(self.path), "stash", "-q"], check=True, env=self.env)
        self.clean("--yes")
        self.assertTrue(self.path.exists())

    def test_open_pr_keeps_the_checkout(self):
        self.clean("--yes", state="OPEN")
        self.assertTrue(self.path.exists())

    def test_default_branch_checkout_is_kept_even_if_a_pr_from_a_branch_of_that_name_merged(self):
        task = self.add("look around", "+impl", "project:rasr")
        path = self.checkout(task, "--branch", "master")
        self.set_prs([], branch_prs=[{"repo": "rwth-i6/rasr", "branch": "master", "state": "MERGED"}])
        self.todo("clean", "--yes")
        self.assertTrue(path.exists())

    def test_branch_without_pr_keeps_the_checkout(self):
        self.set_prs([], branch_prs=[])
        self.todo("clean", "--yes")
        self.assertTrue(self.path.exists())


class InboxTest(TodoTest):
    def setUp(self):
        super().setUp()
        self.dstask("1", "done")  # the init task
        (self.repo / "projects/fusion").mkdir(parents=True)
        (self.repo / "projects/fusion/README.md").write_text("Delayed fusion\n")
        self.message = Path(self.tmp.name) / "msg.md"
        self.message.write_text("Run setup A on eval sets X and Y.\n")

    def inbox(self, machine):
        return subprocess.run([str(TODO), "inbox"], env=dict(self.env, TODO_MACHINE=machine), check=True,
                              capture_output=True, text=True).stdout

    def test_message_reaches_the_inbox_of_the_target_machine_only(self):
        self.todo("send", "fusion", "apptek", "--kind", "exp-setup", str(self.message))
        self.assertIn("Run setup A", self.inbox("apptek"))
        self.assertNotIn("Run setup A", self.inbox("uni"))

    def test_message_is_a_task_ranked_by_its_kind_on_the_target_machine(self):
        self.add("some impl", "+impl", "P0")
        self.todo("send", "fusion", "apptek", "--kind", "exp-check", str(self.message))
        self.env["TODO_MACHINE"] = "apptek"
        summaries = self.next_summaries()
        self.assertEqual(len(summaries), 2)
        self.assertIn("fusion", summaries[0])

    def test_message_is_pushed(self):
        self.todo("send", "fusion", "apptek", "--kind", "exp-setup", str(self.message))
        other = Path(self.tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(other)], check=True)
        texts = [p.read_text() for p in (other / "projects/fusion/messages").iterdir()]
        self.assertEqual(texts, [self.message.read_text()])

    def test_two_messages_in_the_same_second_are_both_kept(self):
        self.todo("send", "fusion", "apptek", "--kind", "exp-setup", str(self.message))
        self.todo("send", "fusion", "apptek", "--kind", "exp-setup", str(self.message))
        self.assertEqual(len(list((self.repo / "projects/fusion/messages").iterdir())), 2)

    def test_project_without_readme_is_an_error_and_sends_nothing(self):
        result = self.todo("send", "unknown", "apptek", "--kind", "exp-setup", str(self.message), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("README.md", result.stderr)
        self.assertEqual(self.tasks(), [])


if __name__ == "__main__":
    unittest.main()
