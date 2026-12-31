"""Final review of 0.2.91, slice ui (user surfaces): what the earlier rounds left.

- The web interface's Delete… of a damaged start (its session.json cannot be read: the Starts row, the Terminals
  page's row, the clean-up's preview) posted .../delete {"confirm": true}, and the service ran `delete NAME --yes` -
  which refuses a damaged start ("remove that directory with: sandbox-ai delete NAME --damaged --yes"): the button
  ended in that refusal on every host. The service now deletes it as the app does (--damaged), the page's question
  having named it."""
from test_web import home, logged_in  # noqa: F401 - the fixtures
import test_web as tw

w = tw.w
DAMAGED = (1, "", "sandbox-ai delete: broken is damaged (see /home/u/.local/state/sandbox-ai/sessions/broken/"
                  "session.json); remove that directory with: sandbox-ai delete broken --damaged --yes\n")


def runner_of(calls, answers):
    """A runner that records each command and answers it from ANSWERS (lists of answers per first word)."""
    def run(host, args, timeout=120, input=None):
        calls.append((host, list(args)))
        queue = answers.get(tuple(args[:1]), [])
        return queue.pop(0) if queue else (0, "", "")
    return run


def test_the_web_delete_of_a_damaged_start_deletes_it(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [DAMAGED, (0, "", "")]})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/broken/delete", {"confirm": True})
    assert status == 200, said
    assert [args for _, args in calls] == [["delete", "broken", "--yes"], ["delete", "broken", "--damaged", "--yes"]]
    assert {host for host, _ in calls} == {"ct1"}, "on the start's own host"


def test_a_damaged_delete_is_never_tried_without_the_question(logged_in):
    calls = []
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [DAMAGED]})
    status, said = logged_in("POST", "/api/hosts/ct1/starts/broken/delete", {})
    assert status == 400 and said.get("confirm") == "start-delete", said
    assert calls == []


def test_another_refusal_of_a_delete_is_not_retried(logged_in):
    calls = []
    other = (1, "", "sandbox-ai delete: Podman does not answer: whether broken still runs in its pod cannot be told\n")
    logged_in.svc.api.runner = runner_of(calls, {("delete",): [other]})
    status, _said = logged_in("POST", "/api/hosts/ct1/starts/broken/delete", {"confirm": True})
    assert status >= 400
    assert [args for _, args in calls] == [["delete", "broken", "--yes"]]
