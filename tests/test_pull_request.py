import uuid

from stagix.orchestrator.pull_request import branch_name, clean_summary, commit_message, pr_body, title_from_request

TASK = uuid.UUID("5114ab94-46fd-4c0f-952d-97dac611a921")


def test_branch_is_named_after_the_task():
    assert branch_name(TASK) == "stagix/task-5114ab94"


def test_title_is_the_first_line_of_the_request():
    assert title_from_request("\n# Fix the parser\n\nDetails here") == "Fix the parser"
    assert title_from_request("") == "Agent task"
    assert len(title_from_request("x" * 300)) == 100


def test_signature_lines_are_removed_from_the_summary():
    summary = (
        "Fixed it.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\n"
        "Co-Authored-By: Claude <noreply@anthropic.com>"
    )

    assert clean_summary(summary) == "Fixed it."
    assert clean_summary(None) == "The agent finished without a summary."


def test_pr_body_links_the_issue_and_names_the_task():
    body = pr_body("Fixed it.", task_id=TASK, requested_by="abhi", model="claude-opus-5-5", issue_number=7)

    assert body == (
        "Fixed it.\n\n---\n\nCloses #7\n\n"
        "Task `5114ab94-46fd-4c0f-952d-97dac611a921` · requested by `abhi` · model `claude-opus-5-5`"
    )
    assert "Closes" not in pr_body("x", task_id=TASK, requested_by="a", model="m", issue_number=None)


def test_commit_message():
    message = commit_message("Fix the parser", task_id=TASK, requested_by="abhi")

    assert message.splitlines()[0] == "Fix the parser"
    assert str(TASK) in message
