"""Tests for skipping issues whose author has a recent open PR (#97).

Run from the repository root with: python -m unittest
"""

from datetime import datetime, timedelta, timezone
import io
import unittest
from unittest import mock

import radar
from radar import find_candidates, skip_reason


def fake_issue(number, author, created_at):
    return {
        "number": number,
        "title": f"Issue {number}",
        "url": f"https://github.com/org/repo/issues/{number}",
        "createdAt": created_at.isoformat(),
        "author": {"login": author} if author is not None else None,
        "assignees": {"totalCount": 0},
        "comments": {"totalCount": 0, "nodes": []},
        "timelineItems": {"nodes": []},
        "body": "Unclaimed bug report.",
        "labels": {"nodes": []},
    }


def fake_pr(author, created_at):
    return {
        "author": {"login": author} if author is not None else None,
        "createdAt": created_at.isoformat(),
    }


class AuthorOpenPrTests(unittest.TestCase):
    def test_skip_reason_matches_open_pr_within_one_day_only(self):
        cfg = {"max_comments": 5, "exclude_labels": []}
        base = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        issue = fake_issue(10, "alice", base)

        # Open PR created 6 hours before or 6 hours after the issue -> skipped.
        self.assertEqual(
            skip_reason(issue, cfg, open_prs=[fake_pr("alice", base - timedelta(hours=6))]),
            "author has an open PR",
        )
        self.assertEqual(
            skip_reason(issue, cfg, open_prs=[fake_pr("Alice", base + timedelta(hours=6))]),
            "author has an open PR",
        )
        # Open PR older than 1 day or by another author -> not skipped.
        self.assertIsNone(
            skip_reason(issue, cfg, open_prs=[fake_pr("alice", base - timedelta(days=2))])
        )
        self.assertIsNone(
            skip_reason(issue, cfg, open_prs=[fake_pr("bob", base)])
        )
        # Missing author on issue or PR -> handled safely.
        self.assertIsNone(
            skip_reason(fake_issue(11, None, base), cfg, open_prs=[fake_pr(None, base)])
        )

    def test_find_candidates_skips_author_with_recent_open_pr_and_logs_reason(self):
        now = datetime.now(timezone.utc)
        cfg = {
            "lookback_days": 7,
            "max_comments": 5,
            "exclude_labels": [],
            "repos": ["org/repo"],
        }
        payload = {
            "repository": {
                "issues": {
                    "nodes": [
                        fake_issue(1, "alice", now - timedelta(hours=2)),
                        fake_issue(2, "bob", now - timedelta(hours=2)),
                        fake_issue(3, "carol", now - timedelta(hours=2)),
                    ]
                },
                "pullRequests": {
                    "nodes": [
                        fake_pr("alice", now - timedelta(hours=5)),
                        fake_pr("carol", now - timedelta(days=3)),
                    ]
                },
            }
        }
        stderr = io.StringIO()
        with (
            mock.patch.object(radar, "graphql", return_value=payload) as gql_mock,
            mock.patch.object(
                radar,
                "contribution_rules",
                return_value={"claim": "comment first", "rules": "-"},
            ),
            mock.patch("sys.stderr", stderr),
        ):
            candidates = find_candidates("tok", cfg, set())

        # Single GraphQL query per repo (includes open pullRequests).
        self.assertEqual(gql_mock.call_count, 1)
        self.assertEqual([c["number"] for c in candidates], [2, 3])
        self.assertIn("skip org/repo#1 (author has an open PR)", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
