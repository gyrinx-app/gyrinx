"""Crew submission messages exist only once a command has a receipt."""

from types import SimpleNamespace

from n26.core.crew_workflow import MESSAGES, Submission


class TestSubmissionMessage:
    def test_a_submission_has_no_message_before_a_receipt_exists(self):
        assert Submission().message == ""

    def test_a_saved_action_uses_its_sentence(self):
        submitted = Submission()
        submitted.receipt = SimpleNamespace(result={"action": "draft"})
        assert submitted.message == MESSAGES["draft"]
