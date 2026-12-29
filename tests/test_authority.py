import hashlib
import threading

import pytest
from conftest import SoftKey

from yesgate import Refusal
from yesgate.authority import APPROVED_S, MAX_WAITING, WAITING_S
from yesgate.passkeys import LIFETIME_S

EMPTY = hashlib.sha256(b"").hexdigest()


def refused(reason, function, *args, **kwargs):
    with pytest.raises(Refusal) as caught:
        function(*args, **kwargs)
    assert caught.value.reason == reason


def finish(world, ident, claim, **changes):
    values = {"outcome": "exited", "exit_code": 0, "duration_ms": 5, "output_sha256": EMPTY, "output_bytes": 0}
    return world.authority.finish(ident, claim, **{**values, **changes})


def test_full_path_is_approved_claimed_once_and_logged(world):
    ident = world.ask()
    refused("request-waiting", world.authority.claim, ident)
    world.approve(ident)
    claimed = world.authority.claim(ident)
    assert claimed["action"]["command"] == ["/bin/echo", "hello world"]
    refused("request-running", world.authority.claim, ident)
    finish(world, ident, claimed["claim"])
    refused("request-finished", world.authority.claim, ident)
    refused("request-finished", finish, world, ident, claimed["claim"])
    events = world.events()
    assert [e["event"] for e in events] == [
        "authority-started", "passkey-added", "request-received", "request-approved", "action-started",
        "action-finished"]
    assert events[3]["details"]["passkey"] == "Laptop"
    assert events[2]["details"]["digest"] == events[3]["details"]["digest"] == events[4]["details"]["digest"]


def test_only_one_of_many_simultaneous_claims_wins(world):
    ident = world.ask()
    world.approve(ident)
    won, barrier = [], threading.Barrier(12)

    def claim():
        barrier.wait()
        try:
            won.append(world.authority.claim(ident))
        except Refusal:
            pass

    threads = [threading.Thread(target=claim) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(won) == 1


@pytest.mark.parametrize("action", ["other", "", None, 3, ["hello"], {"command": ["/bin/sh"]}])
def test_an_undeclared_action_is_refused(world, action):
    refused("unknown-action", world.authority.request, action)


@pytest.mark.parametrize("reason", ["x" * 301, "line\nbreak", "\u202ereversed", 5, None])
def test_a_misleading_reason_is_refused(world, reason):
    refused("reason-refused", world.authority.request, "hello", reason)


def test_no_request_before_a_passkey_exists(make_world):
    world = make_world(setup=False)
    refused("no-passkey", world.authority.request, "hello")


def test_an_approval_is_tied_to_the_request_that_was_shown(world):
    first, second = world.ask(), world.ask()
    refused("page-out-of-date", world.authority.begin, "approve", {"request": first, "digest": world.digest(second)})
    refused("page-out-of-date", world.authority.begin, "approve", {"request": first})
    world.approve(first)
    assert (world.state(first), world.state(second)) == ("approved", "waiting")


def test_a_ceremony_serves_once_even_when_it_fails(world):
    ident = world.ask()
    begun = world.authority.begin("approve", {"request": ident, "digest": world.digest(ident)})
    refused("passkey-refused", world.authority.complete, begun["ceremony"], {"id": "nonsense"})
    refused("ceremony-expired", world.authority.complete, begun["ceremony"], world.key.get(begun["options"]))
    assert world.state(ident) == "waiting"


def test_an_answer_for_another_challenge_is_refused(world):
    ident = world.ask()
    data = {"request": ident, "digest": world.digest(ident)}
    one, two = world.authority.begin("approve", data), world.authority.begin("approve", data)
    refused("passkey-refused", world.authority.complete, one["ceremony"], world.key.get(two["options"]))


def test_a_ceremony_expires(world):
    ident = world.ask()
    begun = world.authority.begin("approve", {"request": ident, "digest": world.digest(ident)})
    world.clock.now += LIFETIME_S
    refused("ceremony-expired", world.authority.complete, begun["ceremony"], world.key.get(begun["options"]))


@pytest.mark.parametrize("change", [
    {"origin": "http://localhost:9999"}, {"origin": "https://evil.example"}, {"rp_id": "evil.example"},
    {"cross_origin": True},    {"verified": False}])
def test_an_answer_from_elsewhere_or_without_verification_is_refused(world, change):
    ident = world.ask()
    for name, value in change.items():
        setattr(world.key, name, value)
    refused("passkey-refused", world.approve, ident)
    assert world.state(ident) == "waiting"
    assert world.events()[-1]["event"] == "passkey-refused"


def test_an_unknown_passkey_is_refused(world):
    ident = world.ask()
    stranger = SoftKey()
    refused("passkey-refused", world.approve, ident, stranger)
    stranger.id = world.key.id  # The right name with the wrong key.
    refused("passkey-refused", world.approve, ident, stranger)


def test_a_counter_that_goes_back_is_refused(make_world):
    world = make_world(setup=False)
    key = SoftKey(counting=True)
    world.setup(key)
    world.approve(world.ask(), key)
    key.counter -= 1
    refused("passkey-refused", world.approve, world.ask(), key)


def test_requests_and_approvals_expire(world):
    first = world.ask()
    world.clock.now += WAITING_S
    assert world.state(first) == "expired"
    second = world.ask()
    world.approve(second)
    world.clock.now += APPROVED_S
    refused("request-expired", world.authority.claim, second)


def test_a_computer_that_slept_does_not_keep_an_approval(world):
    """While the computer sleeps, only the clock of the day goes on."""
    first, second, running = world.ask(), world.ask(), world.ask()
    world.approve(first)
    world.approve(running)
    claim = world.authority.claim(running)["claim"]
    world.wall.now += APPROVED_S
    refused("request-expired", world.authority.claim, first)
    assert world.state(second) == "waiting"
    world.wall.now += WAITING_S
    assert world.state(second) == "expired"
    finish(world, running, claim)


def test_a_started_action_without_result_is_marked_lost(world):
    ident = world.ask()
    world.approve(ident)
    claim = world.authority.claim(ident)["claim"]
    world.clock.now += 60 + 60
    assert world.state(ident) == "lost"
    refused("request-lost", finish, world, ident, claim)


def test_approving_during_expiry_is_refused(world):
    ident = world.ask()
    world.clock.now += WAITING_S - 10
    begun = world.authority.begin("approve", {"request": ident, "digest": world.digest(ident)})
    world.clock.now += 20
    refused("request-expired", world.authority.complete, begun["ceremony"], world.key.get(begun["options"]))


def test_refusing_needs_no_passkey_and_is_final(world):
    ident = world.ask()
    world.authority.refuse(ident)
    refused("request-refused", world.approve, ident)
    refused("request-refused", world.authority.claim, ident)


def test_the_number_of_waiting_requests_is_limited(world):
    for _ in range(MAX_WAITING):
        world.ask()
    refused("too-many-waiting", world.ask)


def test_stop_blocks_everything_until_a_passkey_lifts_it(world):
    waiting, approved = world.ask(), world.ask()
    world.approve(approved)
    begun = world.authority.begin("approve", {"request": waiting, "digest": world.digest(waiting)})
    world.authority.stop()
    refused("stopped", world.authority.check)
    refused("stopped", world.ask)
    refused("stopped", world.authority.claim, approved)
    refused("stopped", world.authority.complete, begun["ceremony"], world.key.get(begun["options"]))
    world.start()  # A restart does not lift the stop.
    refused("stopped", world.authority.check)
    refused("passkey-refused", world.prove, "resume", SoftKey())
    world.prove("resume")
    assert world.authority.check() == {}
    world.start()
    assert world.authority.check() == {}


def test_cancelled_requests_stay_cancelled_after_the_stop(world):
    ident = world.ask()
    world.approve(ident)
    world.authority.stop()
    world.prove("resume")
    refused("request-cancelled", world.authority.claim, ident)


def test_without_a_log_nothing_is_allowed_but_stopping_works(world, monkeypatch):
    waiting, approved = world.ask(), world.ask()
    world.approve(approved)

    def broken(event, details=None):
        raise OSError

    monkeypatch.setattr(world.journal, "write", broken)
    refused("log-unavailable", world.ask)
    refused("log-unavailable", world.approve, waiting)
    refused("log-unavailable", world.authority.claim, approved)
    assert (world.state(waiting), world.state(approved)) == ("waiting", "approved")
    refused("log-unavailable", world.authority.stop)
    refused("stopped", world.authority.check)
    refused("log-unavailable", world.prove, "resume")
    refused("stopped", world.authority.check)


def test_a_restart_forgets_approvals(world):
    ident = world.ask()
    world.approve(ident)
    world.start()
    refused("unknown-request", world.authority.claim, ident)


@pytest.mark.parametrize("changes", [
    {"outcome": "great"}, {"exit_code": "0"}, {"exit_code": True}, {"duration_ms": None}, {"output_sha256": "x"},
    {"output_bytes": 1.5}])
def test_a_malformed_result_is_refused(world, changes):
    ident = world.ask()
    world.approve(ident)
    claim = world.authority.claim(ident)["claim"]
    refused("result-refused", finish, world, ident, claim, **changes)
    refused("claim-refused", finish, world, ident, claim + "x")
    finish(world, ident, claim)


def test_setup_code_has_few_tries_and_a_time_limit(make_world):
    world = make_world(setup=False)
    authority = world.authority
    code = authority.new_setup_code()
    for _ in range(5):
        refused("setup-code-wrong", authority.begin, "setup", {"code": "nope", "label": "x"})
    refused("setup-code-expired", authority.begin, "setup", {"code": code, "label": "x"})
    code = authority.new_setup_code()
    world.clock.now += 1800
    refused("setup-code-expired", authority.begin, "setup", {"code": code, "label": "x"})


def test_the_right_setup_code_can_be_entered_again(make_world):
    """Closing the passkey window and trying again must not use up the code."""
    world = make_world(setup=False)
    code = world.authority.new_setup_code()
    for _ in range(8):
        begun = world.authority.begin("setup", {"code": code.upper() + " ", "label": "Laptop"})
    world.authority.complete(begun["ceremony"], world.key.create(begun["options"]))
    assert [p["label"] for p in world.authority.overview()["passkeys"]] == ["Laptop"]


def test_setup_is_closed_after_the_first_passkey(make_world):
    world = make_world(setup=False)
    code = world.authority.new_setup_code()
    one = world.authority.begin("setup", {"code": code, "label": "one"})
    two = world.authority.begin("setup", {"code": code, "label": "two"})
    world.authority.complete(one["ceremony"], SoftKey().create(one["options"]))
    refused("already-set-up", world.authority.complete, two["ceremony"], SoftKey().create(two["options"]))
    refused("already-set-up", world.authority.begin, "setup", {"code": code, "label": "x"})
    assert world.authority.new_setup_code() is None


def test_adding_a_passkey_needs_one_that_is_already_there(world):
    second = SoftKey()
    refused("ceremony-expired", world.authority.begin, "register", {"grant": "made-up"})
    refused("passkey-refused", world.prove, "add-passkey", second, label="Phone")
    grant = world.prove("add-passkey", label="Phone")["grant"]
    refused("ceremony-expired", world.authority.complete, grant, {})
    grant = world.prove("add-passkey", label="Phone")["grant"]
    begun = world.authority.begin("register", {"grant": grant})
    refused("ceremony-expired", world.authority.begin, "register", {"grant": grant})
    world.authority.complete(begun["ceremony"], second.create(begun["options"]))
    world.approve(world.ask(), second)
    assert world.events()[-1]["details"]["passkey"] == "Phone"


def test_a_proof_cannot_be_used_as_a_grant(world):
    ident = world.ask()
    begun = world.authority.begin("approve", {"request": ident, "digest": world.digest(ident)})
    refused("ceremony-expired", world.authority.begin, "register", {"grant": begun["ceremony"]})


def test_a_removed_passkey_is_useless_and_the_last_one_stays(world):
    second = SoftKey()
    grant = world.prove("add-passkey", label="Phone")["grant"]
    begun = world.authority.begin("register", {"grant": grant})
    world.authority.complete(begun["ceremony"], second.create(begun["options"]))
    first_id, second_id = (next(p["id"] for p in world.authority.overview()["passkeys"] if p["label"] == name)
                           for name in ("Laptop", "Phone"))
    world.prove("remove-passkey", second, passkey=first_id)
    refused("passkey-refused", world.approve, world.ask())
    refused("last-passkey", world.prove, "remove-passkey", second, passkey=second_id)
    grant = world.prove("add-passkey", second, label="Again")["grant"]
    begun = world.authority.begin("register", {"grant": grant})
    refused("passkey-already-known", world.authority.complete, begun["ceremony"], world.key.create(begun["options"]))


def test_a_passkey_without_user_verification_cannot_be_registered(make_world):
    world = make_world(setup=False)
    refused("passkey-refused", world.setup, SoftKey(verified=False))
    refused("passkey-refused", world.setup, SoftKey(origin="http://localhost:1"))
    assert world.authority.overview()["passkeys"] == []


def test_the_page_shows_the_exact_command(world):
    world.ask()
    shown = world.authority.overview()["requests"][0]
    assert shown["command"] == "/bin/echo 'hello world'"
