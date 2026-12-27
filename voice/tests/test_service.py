"""The voice service against a fake Murmur and fake Redis.

Contract files in tests/contracts/ are written by the backend
(backend/voice/tests/test_publisher.py); these tests read them, so a
record shape change fails here as well as there.
"""

import concurrent.futures
import gc
import json
import logging
import os
import tempfile
import threading
import unittest
from pathlib import Path

from tests.fakes import (
    Broken,
    FakeMurmur,
    FakePool,
    FakePubSub,
    FakePubSubRedis,
    FakeRedis,
)
from voice_auth import authenticator, config, layout as L
from voice_auth.certs import CertWatcher
from voice_auth.health import Health, Watchdog
from voice_auth.main import (
    CALLBACK_ADAPTER,
    LISTEN_POLL_SECONDS,
    LISTEN_RETRY_SECONDS,
    SERVER_THREADS,
    TimedProxy,
    _listen_for_changes,
    configure_properties,
    listener_client,
)
from voice_auth.records import (
    CERT_KEY,
    CHAR_KEY,
    COMMANDS_KEY,
    IDENTITY_KEY,
    LEASES_KEY,
    CHANGED_CHANNEL,
    RecordStore,
    Unavailable,
)
from voice_auth.reconcile import Reconciler

CONTRACTS = Path(__file__).parent / "contracts"


def contract(name):
    return json.loads((CONTRACTS / name).read_text())


class FakeInternal:
    def __init__(self, records=None, fail=False):
        self.records = records or {}
        self.fail = fail
        self.redeemed = []

    def lookup(self, **query):
        if self.fail:
            raise Unavailable("down")
        return self.records.get(json.dumps(query, sort_keys=True))

    def redeem(self, password, cert_hash):
        if self.fail:
            raise Unavailable("down")
        self.redeemed.append((password, cert_hash))
        return self.records.get(f"token:{password}")


def publish(redis, record, certs=()):
    redis.put_json(CHAR_KEY.format(record["character_id"]), record)
    redis.set(IDENTITY_KEY.format(record["identity_id"]), str(record["character_id"]))
    for cert in certs:
        redis.set(CERT_KEY.format(cert), str(record["identity_id"]))


class ContractTest(unittest.TestCase):
    def test_channel_names_match_django(self):
        names = contract("channels.json")
        self.assertEqual(names["root"], L.ROOT)
        self.assertEqual(names["lobby"], L.LOBBY)
        self.assertEqual(names["open"], list(L.OPEN_CHANNELS))
        self.assertEqual(names["command"], L.COMMAND)
        self.assertEqual(names["branch_subchannels"], list(L.BRANCH_SUBCHANNELS))
        self.assertEqual(names["branch_names"], [L.branch_name(n) for n in (1, 2, 3)])
        self.assertEqual(names["open_branch"], L.OPEN_BRANCH)
        self.assertEqual(
            names["groups"],
            {
                "fleet": L.GROUP_FLEET,
                "commanders": L.GROUP_COMMANDERS,
                "capitals": L.GROUP_CAPITALS,
                "community": L.GROUP_COMMUNITY,
                "voiceadmin": L.GROUP_VOICEADMIN,
            },
        )
        keys = names["redis_keys"]
        self.assertEqual(keys["char"], CHAR_KEY)
        self.assertEqual(keys["identity"], IDENTITY_KEY)
        self.assertEqual(keys["cert"], CERT_KEY)
        self.assertEqual(keys["leases"], LEASES_KEY)
        self.assertEqual(keys["commands"], COMMANDS_KEY)


class AuthenticatorTest(unittest.TestCase):
    def setUp(self):
        self.redis = FakeRedis()
        self.record = contract("record_pilot.json")
        publish(self.redis, self.record, certs=["bound-cert"])
        self.internal = FakeInternal({"token:good": self.record})
        self.store = RecordStore(self.redis, self.internal)

    def auth(self, name="Pilot", pw="", cert=""):
        return authenticator.authenticate(name, pw, cert, self.store)

    def test_superuser_is_always_refused(self):
        self.assertEqual(self.auth("SuperUser", "good", "bound-cert").result, -1)

    def test_bound_certificate_gets_in_and_ignores_the_token(self):
        decision = self.auth(pw="spent-token", cert="bound-cert")
        self.assertEqual(decision.result, self.record["identity_id"])
        self.assertEqual(decision.name, self.record["display_name"])
        self.assertEqual(self.internal.redeemed, [])

    def test_token_redeems_and_passes_the_certificate(self):
        decision = self.auth(pw="good", cert="new-cert")
        self.assertTrue(decision.accepted)
        self.assertEqual(self.internal.redeemed, [("good", "new-cert")])

    def test_empty_hash_is_never_matched(self):
        self.redis.set(CERT_KEY.format(""), str(self.record["identity_id"]))
        self.assertEqual(self.auth(cert="").result, -1)

    def test_no_access_or_ban_refuses(self):
        for change in ({"admitted": False}, {"banned": True}):
            with self.subTest(change=change):
                publish(self.redis, {**self.record, **change}, certs=["bound-cert"])
                self.assertEqual(self.auth(cert="bound-cert").result, -1)

    def test_record_missing_and_django_down_says_try_later(self):
        store = RecordStore(Broken(), FakeInternal(fail=True))
        decision = authenticator.authenticate("Pilot", "tok", "some-cert", store)
        self.assertEqual(decision.result, -3)

    def test_unknown_token_refused(self):
        self.assertEqual(self.auth(pw="bad").result, -1)

    def test_refusals_without_a_record_say_why(self):
        # Murmur can't pass a reason to the client; the log tells a saved
        # server entry (unknown certificate) from a reused Connect link.
        cases = {
            "unknown_certificate": dict(cert="unbound-cert"),
            "link_used": dict(pw="spent-token", cert="unbound-cert"),
            "no_certificate": dict(),
        }
        for reason, attempt in cases.items():
            with self.subTest(reason=reason):
                decision = self.auth(**attempt)
                self.assertEqual(decision.result, authenticator.REFUSE)
                self.assertEqual(decision.reason, reason)

    def test_refused_certificate_lets_a_fresh_token_move_it(self):
        # The certificate's character is no longer the account's main; the
        # new main's token may take it over (Django checks the account).
        publish(
            self.redis,
            {**self.record, "admitted": False, "reason": "not_main"},
            certs=["bound-cert"],
        )
        new_main = {**self.record, "identity_id": 7, "character_id": 7}
        self.internal.records["token:fresh"] = new_main
        decision = self.auth(pw="fresh", cert="bound-cert")
        self.assertEqual(decision.result, 7)
        self.assertEqual(self.internal.redeemed, [("fresh", "bound-cert")])

    def test_refused_certificate_stays_refused_without_a_valid_token(self):
        publish(
            self.redis,
            {**self.record, "admitted": False, "reason": "not_main"},
            certs=["bound-cert"],
        )
        decision = self.auth(pw="bad", cert="bound-cert")
        self.assertEqual(decision.result, -1)
        self.assertEqual(decision.reason, "not_main")

    def test_server_groups_come_from_the_record(self):
        commander = contract("record_commander.json")
        publish(self.redis, commander, certs=["fc-cert"])
        decision = self.auth(cert="fc-cert")
        self.assertEqual(decision.groups, ["community"])


class LayoutTest(unittest.TestCase):
    def test_layout_is_idempotent_and_never_grants_ban_or_write(self):
        murmur = FakeMurmur()
        ids = L.Layout(murmur).ensure()
        count = len(murmur.chans)
        again = L.Layout(murmur).ensure()
        self.assertEqual(len(murmur.chans), count)
        self.assertEqual(ids, again)
        self.assertEqual(count, 1 + 1 + 2 + 3 * (1 + 4))
        self.assertEqual(murmur.chans[0][0], L.ROOT)
        for rules, _, _ in murmur.acls.values():
            for rule in rules:
                self.assertFalse(rule.allow & (L.BAN | L.WRITE), rule)
        root_rules = murmur.acls[0][0]
        self.assertTrue(root_rules[0].deny & L.TEXT_MESSAGE)
        self.assertFalse(murmur.acls[0][2])  # root doesn't inherit defaults

    def test_retired_channels_go_and_their_pilots_move_to_mainline(self):
        murmur = FakeMurmur()
        ids = L.Layout(murmur).ensure()
        retired = [
            murmur.add_channel(f"Auxiliary {letter}", command)
            for command in ids.branches.values()
            for letter in "ABC"
        ]
        elsewhere = murmur.add_channel("Auxiliary A", ids.lobby)
        scouts = ids.subchannels[2][L.SCOUTS]
        murmur.connect(11, 2, retired[3])  # Fleet 2's Auxiliary A
        murmur.connect(12, 3, scouts)
        self.assertEqual(L.Layout(murmur).ensure(), ids)
        for cid in retired:
            self.assertNotIn(cid, murmur.chans)
        self.assertIn(elsewhere, murmur.chans)  # only below a Command
        users = murmur.users()
        self.assertEqual(users[11].channel, ids.subchannels[2][L.MAINLINE])
        self.assertEqual(users[12].channel, scouts)

    def test_every_branch_has_scouts_the_fleet_may_speak_in(self):
        murmur = FakeMurmur()
        ids = L.Layout(murmur).ensure()
        for branch, command in ids.branches.items():
            scouts = ids.subchannels[branch]["Scouts"]
            self.assertEqual(murmur.chans[scouts], ("Scouts", command))
            allowed = effective(murmur, scouts, (L.GROUP_FLEET,))
            self.assertTrue(allowed & L.ENTER and allowed & L.SPEAK)

    def test_report_whisper_is_branch_channel_only(self):
        report = [
            r
            for r in L.COMMAND_RULES
            if r.group == L.GROUP_FLEET and r.allow & L.WHISPER
        ]
        self.assertEqual(len(report), 1)
        self.assertFalse(report[0].subs)

    def test_only_the_open_branch_lets_community_in(self):
        murmur = FakeMurmur()
        ids = L.Layout(murmur).ensure()

        def community_allowed(channel_id):
            return {
                rule.allow
                for rule in murmur.acls[channel_id][0]
                if rule.group == L.GROUP_COMMUNITY
            }

        open_command = ids.branches[L.OPEN_BRANCH]
        self.assertEqual(community_allowed(open_command), {L.TRAVERSE})
        for name, cid in ids.subchannels[L.OPEN_BRANCH].items():
            want = L.ENTER if name == L.QUIET else L.ENTER | L.SPEAK
            self.assertEqual(community_allowed(cid), {want})
        for branch in (2, 3):
            self.assertEqual(community_allowed(ids.branches[branch]), set())
            for cid in ids.subchannels[branch].values():
                self.assertEqual(community_allowed(cid), set())


def effective(murmur, channel_id, groups):
    """Murmur's effective permissions for a user in ``groups`` (ChanACL).

    Rules apply from the root down: a parent's rules count when they apply
    to subchannels, the channel's own when they apply here; later rules win.
    A channel that doesn't inherit starts over. No Traverse on the way
    down means no permissions at all.
    """
    chain = []
    cid = channel_id
    while cid != -1:
        chain.append(cid)
        cid = murmur.chans[cid][1]
    chain.reverse()
    groups = {L.GROUP_ALL, *groups}
    granted = 0
    for cid in chain:
        rules, _, inherit = murmur.acls.get(cid, ((), (), True))
        if not inherit:
            granted = 0
        here = cid == channel_id
        for rule in rules:
            if rule.group in groups and (rule.here if here else rule.subs):
                granted = (granted | rule.allow) & ~rule.deny
        if not granted & L.TRAVERSE:
            return 0
    return granted


class QuietChannelTest(unittest.TestCase):
    """Issue #3389: a listen-only channel that hears only Command."""

    def setUp(self):
        self.murmur = FakeMurmur()
        self.ids = L.Layout(self.murmur).ensure()

    def perms(self, branch, name, *groups):
        if name == L.COMMAND:
            cid = self.ids.branches[branch]
        else:
            cid = self.ids.subchannels[branch][name]
        return effective(self.murmur, cid, groups)

    def test_every_branch_has_a_quiet_channel_below_command(self):
        for branch, command in self.ids.branches.items():
            quiet = self.ids.subchannels[branch][L.QUIET]
            self.assertEqual(self.murmur.chans[quiet], (L.QUIET, command))
            self.assertEqual(self.ids.branch_of(quiet), branch)
            self.assertEqual(self.ids.name_of(branch, quiet), L.QUIET)

    def test_the_fleet_may_enter_but_nobody_speaks(self):
        fleet = (L.GROUP_FLEET,)
        commander = (L.GROUP_FLEET, L.GROUP_COMMANDERS, L.GROUP_CAPITALS)
        for branch in self.ids.branches:
            self.assertTrue(self.perms(branch, L.QUIET, *fleet) & L.ENTER)
            self.assertFalse(self.perms(branch, L.QUIET, *fleet) & L.SPEAK)
            self.assertFalse(self.perms(branch, L.QUIET, *commander) & L.SPEAK)
            # The other subchannels are unchanged.
            self.assertTrue(self.perms(branch, L.MAINLINE, *fleet) & L.SPEAK)
            self.assertTrue(self.perms(branch, L.MAINLINE, *commander) & L.SPEAK)

    def test_broadcast_reaches_quiet_like_every_other_subchannel(self):
        # Broadcast is Whisper/Shout to the current channel and subchannels:
        # Murmur sends it to each channel the sender may whisper into.
        commander = (L.GROUP_FLEET, L.GROUP_COMMANDERS)
        for branch in self.ids.branches:
            for name in L.BRANCH_CHILDREN:
                self.assertTrue(
                    self.perms(branch, name, *commander) & L.WHISPER, name
                )
            # A pilot in Quiet can still report up to Command, nowhere else.
            self.assertTrue(self.perms(branch, L.COMMAND, L.GROUP_FLEET) & L.WHISPER)
            self.assertFalse(self.perms(branch, L.QUIET, L.GROUP_FLEET) & L.WHISPER)

    def test_community_listens_on_the_open_branch_only(self):
        community = (L.GROUP_COMMUNITY,)
        open_quiet = self.perms(L.OPEN_BRANCH, L.QUIET, *community)
        self.assertTrue(open_quiet & L.ENTER)
        self.assertFalse(open_quiet & L.SPEAK)
        self.assertTrue(self.perms(L.OPEN_BRANCH, L.MAINLINE, *community) & L.SPEAK)
        for branch in (2, 3):
            self.assertFalse(self.perms(branch, L.QUIET, *community) & L.ENTER)
        self.assertFalse(
            self.perms(L.OPEN_BRANCH, L.COMMAND, *community) & L.ENTER
        )

    def test_quiet_is_never_a_placement_or_wing_target(self):
        self.assertNotIn(L.QUIET, L.BRANCH_SUBCHANNELS)
        names = contract("channels.json")
        self.assertNotIn(L.QUIET, names["branch_subchannels"])

    def test_a_lease_reset_keeps_quiet_listen_only(self):
        layout = L.Layout(self.murmur)
        for branch in self.ids.branches:
            layout.reset_branch(
                self.ids.branches[branch], self.ids.subchannels[branch], branch=branch
            )
            self.assertFalse(self.perms(branch, L.QUIET, L.GROUP_FLEET) & L.SPEAK)
            self.assertTrue(self.perms(branch, L.QUIET, L.GROUP_FLEET) & L.ENTER)


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.murmur = FakeMurmur()
        self.layout = L.Layout(self.murmur)
        self.ids = self.layout.ensure()
        self.redis = FakeRedis()
        self.store = RecordStore(self.redis, FakeInternal())
        self.reconciler = Reconciler(
            self.murmur, self.store, self.redis, self.ids, self.layout
        )
        self.leases = contract("leases.json")
        self.redis.put_json(LEASES_KEY, self.leases)
        self.fc = contract("record_commander.json")
        self.pilot = {
            **contract("record_pilot.json"),
            "identity_id": 2,
            "character_id": 2,
        }
        publish(self.redis, self.fc)
        publish(self.redis, self.pilot)

    def test_first_connect_places_by_role(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        users = self.murmur.users()
        self.assertEqual(users[10].channel, self.ids.branches[1])
        self.assertEqual(users[11].channel, self.ids.subchannels[1][L.LOGISTICS])
        self.assertEqual(
            self.murmur.groups[(self.ids.branches[1], 10)],
            {"fleet", "commanders", "capitals"},
        )
        self.assertEqual(self.murmur.groups[(self.ids.branches[1], 11)], {"fleet"})
        self.assertTrue(users[10].priority)
        self.assertFalse(users[11].priority)
        self.assertTrue(
            any("Moved you to Logistics" in m for _, m in self.murmur.messages)
        )

    def test_own_moves_are_never_overridden_and_reconnect_restores(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        mainline = self.ids.subchannels[1][L.MAINLINE]
        self.murmur.move(11, mainline)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[11].channel, mainline)
        # Reconnect during the same lease: back to Mainline, not Logistics.
        self.murmur.user_map.pop(11)
        self.reconciler.tick()
        self.murmur.connect(12, 2, self.ids.lobby)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[12].channel, mainline)

    def test_quiet_is_never_placed_into_but_kept_and_restored(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        self.assertNotEqual(
            self.murmur.users()[11].channel, self.ids.subchannels[1][L.QUIET]
        )
        quiet = self.ids.subchannels[1][L.QUIET]
        self.murmur.move(11, quiet)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[11].channel, quiet)
        # Listen-only stays listen-only: only Command guests are unsuppressed.
        self.murmur.user_map[11].suppressed = True
        self.reconciler.tick()
        self.assertTrue(self.murmur.users()[11].suppressed)
        self.murmur.user_map.pop(11)
        self.reconciler.tick()
        self.murmur.connect(12, 2, self.ids.lobby)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[12].channel, quiet)
        # The lease ends: Quiet is part of the branch and is emptied too.
        self.redis.put_json(LEASES_KEY, {})
        self.reconciler.tick()
        self.assertIn(12, [s for s, _ in self.murmur.kicked])

    def test_never_pulled_out_of_an_open_channel(self):
        open_1 = self.ids.open["Open 1"]
        self.murmur.connect(11, 2, open_1)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[11].channel, open_1)

    def test_lost_access_kicks_or_moves_to_lobby(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        publish(self.redis, {**self.pilot, "admitted": False, "branches": {}})
        self.reconciler.tick()
        self.assertIn(11, [s for s, _ in self.murmur.kicked])

    def test_community_stays_in_the_open_branch_without_a_fleet(self):
        member = {
            **self.pilot,
            "identity_id": 3,
            "character_id": 3,
            "branches": {},
            "preferred_branch": None,
            "server_groups": ["community"],
        }
        publish(self.redis, member)
        self.redis.put_json(LEASES_KEY, {})
        mainline = self.ids.subchannels[L.OPEN_BRANCH][L.MAINLINE]
        self.murmur.connect(30, 3, mainline)
        self.murmur.connect(31, 3, self.ids.subchannels[2][L.MAINLINE])
        self.murmur.connect(32, 3, self.ids.branches[L.OPEN_BRANCH])
        self.reconciler.tick()
        users = self.murmur.users()
        self.assertEqual(users[30].channel, mainline)
        self.assertEqual(users[31].channel, self.ids.lobby)
        # Only an FC's drag gets a member into Command: they stay.
        self.assertEqual(users[32].channel, self.ids.branches[L.OPEN_BRANCH])
        self.assertFalse(users[32].suppressed)
        self.assertEqual(self.murmur.kicked, [])

    def test_a_pilot_an_fc_drags_into_command_stays(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        command = self.ids.branches[1]
        self.murmur.move(11, command)  # the FC drags the pilot up
        self.murmur.messages.clear()
        self.reconciler.tick()
        self.reconciler.tick()
        users = self.murmur.users()
        self.assertEqual(users[11].channel, command)
        self.assertFalse(users[11].priority)
        self.assertFalse(users[11].suppressed)  # they may speak
        self.assertEqual(self.murmur.messages, [])
        # Murmur re-suppresses them on an ACL check: the next tick undoes it.
        self.murmur.user_map[11].suppressed = True
        self.reconciler.tick()
        self.assertFalse(self.murmur.users()[11].suppressed)
        # Reconnecting doesn't put a pilot back into Command on their own.
        self.murmur.user_map.pop(11)
        self.reconciler.tick()
        self.murmur.connect(12, 2, self.ids.lobby)
        self.reconciler.tick()
        self.assertEqual(
            self.murmur.users()[12].channel, self.ids.subchannels[1][L.MAINLINE]
        )

    def test_priority_speaker_granted_by_hand_is_kept(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        self.assertFalse(self.murmur.users()[11].priority)
        self.murmur.user_map[11].priority = True  # an FC grants it in Mumble
        self.reconciler.tick()
        self.reconciler.tick()
        self.assertTrue(self.murmur.users()[11].priority)

    def test_commander_keeps_priority_speaker_outside_command(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.reconciler.tick()
        self.assertTrue(self.murmur.users()[10].priority)
        self.murmur.move(10, self.ids.subchannels[1][L.MAINLINE])
        self.reconciler.tick()
        self.murmur.move(10, self.ids.lobby)
        self.reconciler.tick()
        self.assertTrue(self.murmur.users()[10].priority)

    def test_losing_commander_moves_out_of_command(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.reconciler.tick()
        branch = dict(self.fc["branches"]["1"], commander=False, groups=["fleet"])
        publish(self.redis, {**self.fc, "branches": {"1": branch}})
        self.reconciler.tick()
        self.assertEqual(
            self.murmur.users()[10].channel, self.ids.subchannels[1][L.MAINLINE]
        )
        # Priority speaker is never stripped.
        self.assertTrue(self.murmur.users()[10].priority)

    def test_a_failed_move_out_of_command_is_retried(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.reconciler.tick()
        branch = dict(self.fc["branches"]["1"], commander=False, groups=["fleet"])
        publish(self.redis, {**self.fc, "branches": {"1": branch}})
        move = self.murmur.move

        def time_out(session, channel_id):
            self.murmur.move = move
            raise TimeoutError("ice timed out")

        self.murmur.move = time_out
        self.reconciler.tick()  # the move fails; the tick logs and goes on
        self.assertEqual(self.murmur.users()[10].channel, self.ids.branches[1])
        self.reconciler.tick()
        self.assertEqual(
            self.murmur.users()[10].channel, self.ids.subchannels[1][L.MAINLINE]
        )
        # Priority speaker is never stripped.
        self.assertTrue(self.murmur.users()[10].priority)

    def test_a_demoted_commander_who_left_command_may_be_dragged_back(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.reconciler.tick()
        mainline = self.ids.subchannels[1][L.MAINLINE]
        self.murmur.move(10, mainline)  # they leave Command themselves
        branch = dict(self.fc["branches"]["1"], commander=False, groups=["fleet"])
        publish(self.redis, {**self.fc, "branches": {"1": branch}})
        self.reconciler.tick()
        command = self.ids.branches[1]
        self.murmur.move(10, command)  # an FC drags them back up
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[10].channel, command)

    def test_after_a_restart_a_pilot_in_command_without_command_is_moved(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.reconciler.tick()
        command = self.ids.branches[1]
        self.murmur.move(11, command)
        self.reconciler.tick()
        self.assertEqual(self.murmur.users()[11].channel, command)
        # A restarted service can't tell a demoted commander from a guest.
        restarted = Reconciler(
            self.murmur, self.store, self.redis, self.ids, self.layout
        )
        restarted.tick()
        self.assertEqual(
            self.murmur.users()[11].channel, self.ids.subchannels[1][L.MAINLINE]
        )

    def test_lease_end_kicks_the_branch_and_resets_it(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.murmur.connect(20, self.fc["identity_id"], self.ids.lobby)
        self.reconciler.tick()
        self.redis.put_json(LEASES_KEY, {})
        self.reconciler.tick()
        self.assertEqual(sorted(s for s, _ in self.murmur.kicked), [11, 20])
        self.assertFalse(
            [
                k
                for k in self.murmur.groups
                if k[0] == self.ids.branches[1] and self.murmur.groups[k]
            ]
        )

    def test_kick_commands_from_the_website(self):
        self.murmur.connect(11, 2, self.ids.lobby)
        self.redis.rpush(
            COMMANDS_KEY,
            json.dumps({"action": "kick", "identity_id": 2, "message": "bye"}),
        )
        self.reconciler.tick()
        self.assertEqual(self.murmur.kicked, [(11, "bye")])

    def _kick_from_fleet(self, branch, lease_id):
        self.redis.rpush(
            COMMANDS_KEY,
            json.dumps(
                {
                    "action": "kick",
                    "identity_id": 2,
                    "message": "bye",
                    "branch": branch,
                    "lease_id": lease_id,
                }
            ),
        )
        self.reconciler.tick()

    def test_a_fleet_kick_only_reaches_its_own_branch(self):
        lease_id = self.store.leases()["1"]["lease_id"]
        self.murmur.connect(11, 2, self.ids.subchannels[1][L.LOGISTICS])
        self._kick_from_fleet(2, lease_id)
        self._kick_from_fleet(1, lease_id + 1)
        self.assertEqual(self.murmur.kicked, [])
        self._kick_from_fleet(1, lease_id)
        self.assertEqual(self.murmur.kicked, [(11, "bye")])

    def test_a_fleet_kick_leaves_a_pilot_in_the_open_channels(self):
        lease_id = self.store.leases()["1"]["lease_id"]
        self.murmur.connect(11, 2, self.ids.root)
        self.redis.hset(f"voice:placed:{lease_id}", "2", "1")
        self.reconciler.sessions = {11}
        self._kick_from_fleet(1, lease_id)
        self.assertEqual(self.murmur.kicked, [])

    def test_one_failing_pilot_does_not_stop_the_others(self):
        self.murmur.connect(10, self.fc["identity_id"], self.ids.lobby)
        self.murmur.connect(11, 2, self.ids.lobby)
        original = self.reconciler._reconcile_user
        seen = []

        def flaky(user, leases):
            seen.append(user.session)
            if user.session == 10:
                raise RuntimeError("session ended mid-tick")
            original(user, leases)

        self.reconciler._reconcile_user = flaky
        self.reconciler.tick()
        self.assertEqual(sorted(seen), [10, 11])
        self.assertEqual(
            self.murmur.users()[11].channel, self.ids.subchannels[1][L.LOGISTICS]
        )

    def test_a_missing_record_does_not_drop_a_connected_pilot(self):
        self.murmur.connect(30, 999, self.ids.lobby)
        self.reconciler.tick()
        self.assertEqual(self.murmur.kicked, [])


class CertTest(unittest.TestCase):
    def test_loads_on_start_and_on_change(self):
        murmur = FakeMurmur()
        with tempfile.TemporaryDirectory() as folder:
            cert, key = os.path.join(folder, "c.pem"), os.path.join(folder, "k.pem")
            Path(cert).write_text("CERT1")
            Path(key).write_text("KEY1")
            watcher = CertWatcher(murmur, cert, key)
            self.assertTrue(watcher.check(force=True))
            self.assertFalse(watcher.check())
            Path(cert).write_text("CERT2")
            os.utime(cert, ns=(1, 10**18))
            self.assertTrue(watcher.check())
            self.assertEqual(murmur.certificate, ("CERT2", "KEY1"))


class FakeProperties:
    def __init__(self):
        self.values = {}

    def setProperty(self, key, value):  # noqa: N802
        self.values[key] = value


class IcePropertiesTest(unittest.TestCase):
    def setUp(self):
        os.environ["VOICE_CALLBACK_HOST"] = "voice-auth"
        os.environ["VOICE_CALLBACK_PORT"] = "6503"
        self.addCleanup(os.environ.pop, "VOICE_CALLBACK_HOST", None)
        self.addCleanup(os.environ.pop, "VOICE_CALLBACK_PORT", None)

    def test_callback_adapter_listens_everywhere_and_publishes_the_service_name(self):
        # voice-auth is on two Docker networks and Murmur on one: binding to
        # the service name would listen on an address Murmur cannot reach.
        props = FakeProperties()
        configure_properties(props, config.from_env())
        self.assertEqual(
            props.values[f"{CALLBACK_ADAPTER}.Endpoints"], "tcp -h 0.0.0.0 -p 6503"
        )
        self.assertEqual(
            props.values[f"{CALLBACK_ADAPTER}.PublishedEndpoints"],
            "tcp -h voice-auth -p 6503",
        )

    def test_every_murmur_call_has_an_invocation_timeout(self):
        # Without it a Murmur that stops answering hangs the main loop
        # forever (2026-11-24).
        props = FakeProperties()
        configure_properties(props, config.from_env())
        self.assertEqual(props.values["Ice.Default.InvocationTimeout"], "10000")

    def test_invocation_timeout_is_configurable(self):
        os.environ["VOICE_ICE_TIMEOUT_MS"] = "2500"
        self.addCleanup(os.environ.pop, "VOICE_ICE_TIMEOUT_MS", None)
        props = FakeProperties()
        configure_properties(props, config.from_env())
        self.assertEqual(props.values["Ice.Default.InvocationTimeout"], "2500")

    def test_server_thread_pool_runs_more_than_one_login(self):
        props = FakeProperties()
        configure_properties(props, config.from_env())
        self.assertEqual(
            props.values["Ice.ThreadPool.Server.Size"], str(SERVER_THREADS)
        )
        self.assertEqual(
            props.values["Ice.ThreadPool.Server.SizeMax"], str(SERVER_THREADS)
        )
        self.assertGreater(SERVER_THREADS, 1)


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StallTest(unittest.TestCase):
    def healthy(self, clock):
        health = Health(stall_seconds=60, clock=clock)
        health.ice_connected = health.authenticator = health.redis_ok = True
        return health

    def test_a_ticking_loop_is_healthy(self):
        clock = FakeClock()
        health = self.healthy(clock)
        clock.now += 59
        self.assertTrue(health.healthy)
        health.tick()
        clock.now += 59
        self.assertTrue(health.healthy)
        self.assertFalse(health.payload()["stalled"])

    def test_a_stalled_loop_is_unhealthy_even_when_connected(self):
        clock = FakeClock()
        health = self.healthy(clock)
        clock.now += 61
        self.assertTrue(health.stalled)
        self.assertFalse(health.healthy)
        payload = health.payload()
        self.assertTrue(payload["stalled"])
        self.assertEqual(payload["loop_age"], 61.0)

    def test_stall_threshold_is_three_ticks_and_at_least_a_minute(self):
        self.assertEqual(config.stall_seconds_for(5), 60)
        self.assertEqual(config.stall_seconds_for(30), 90)
        self.assertEqual(config.from_env().stall_seconds, 60)

    def test_watchdog_exits_only_after_the_threshold(self):
        clock = FakeClock()
        health = self.healthy(clock)
        exits, dumps = [], []
        dog = Watchdog(health, exit_process=exits.append, dump=lambda: dumps.append(1))
        clock.now += 60
        self.assertFalse(dog.check())
        self.assertEqual(exits, [])
        clock.now += 1
        with self.assertLogs("voice_auth.health", "CRITICAL"):
            self.assertTrue(dog.check())
        self.assertEqual(exits, [1])
        self.assertEqual(dumps, [1])

    def test_watchdog_leaves_a_reconnecting_loop_alone(self):
        # Murmur down: the loop keeps failing and retrying, which is progress.
        clock = FakeClock()
        health = Health(stall_seconds=60, clock=clock)
        exits = []
        dog = Watchdog(health, exit_process=exits.append, dump=lambda: None)
        for _ in range(10):
            clock.now += 15
            health.tick()
            self.assertFalse(dog.check())
        self.assertEqual(exits, [])
        self.assertFalse(health.healthy)  # still 503: not connected


class AuthDeadlineTest(unittest.TestCase):
    def setUp(self):
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self.addCleanup(self.executor.shutdown, wait=False)

    def test_a_slow_check_answers_try_later_by_the_deadline(self):
        release = threading.Event()
        self.addCleanup(release.set)

        class SlowStore:
            def by_certificate(self, cert_hash):
                release.wait(5)

        with self.assertLogs("voice_auth.authenticator", "WARNING"):
            decision = authenticator.authenticate_within(
                "pilot", "", "abc", SlowStore(), self.executor, 0.05
            )
        self.assertEqual(decision.result, authenticator.UNAVAILABLE)

    def test_an_unexpected_error_answers_try_later(self):
        # An exception would make Murmur drop the authenticator entirely.
        class BrokenStore:
            def by_certificate(self, cert_hash):
                raise ValueError("bad record")

        with self.assertLogs("voice_auth.authenticator", "ERROR"):
            decision = authenticator.authenticate_within(
                "pilot", "", "abc", BrokenStore(), self.executor, 1
            )
        self.assertEqual(decision.result, authenticator.UNAVAILABLE)

    def test_a_quick_decision_passes_through(self):
        decision = authenticator.authenticate_within(
            "SuperUser", "", "", None, self.executor, 1
        )
        self.assertEqual(decision.result, authenticator.REFUSE)


class TimedProxyTest(unittest.TestCase):
    class Target:
        value = 3

        def getUsers(self):  # noqa: N802
            return {"a": 1}

        def fail(self):
            raise RuntimeError("timeout")

    def test_logs_each_call_at_debug(self):
        proxy = TimedProxy(self.Target())
        with self.assertLogs("voice_auth.ice", "DEBUG") as logs:
            self.assertEqual(proxy.getUsers(), {"a": 1})
            with self.assertRaises(RuntimeError):
                proxy.fail()
        self.assertEqual(len(logs.records), 4)
        self.assertIn("getUsers: start", logs.output[0])
        self.assertIn("fail: RuntimeError", logs.output[3])
        self.assertEqual(proxy.value, 3)

    def test_silent_by_default(self):
        logging.getLogger("voice_auth.ice").setLevel(logging.INFO)
        self.addCleanup(logging.getLogger("voice_auth.ice").setLevel, logging.NOTSET)
        proxy = TimedProxy(self.Target())
        self.assertEqual(proxy.getUsers.__name__, "getUsers")  # not wrapped
        self.assertEqual(proxy.getUsers(), {"a": 1})


if __name__ == "__main__":
    unittest.main()


class ChangeListenerTest(unittest.TestCase):
    """_listen_for_changes, the thread that wakes the reconciler early.

    In production it orphaned a PubSub every ~10 s; the garbage collector
    then ran PubSub.__del__ inside ConnectionPool.get_connection() on the
    main thread, which re-took the pool's non-reentrant lock and deadlocked.
    """

    def listen(self, script):
        """Run the listener over FakePubSubs from script(pool, index, stop)
        until one of them sets stop. Returns (redis, wake, sleeps)."""
        stop, wake, sleeps = threading.Event(), threading.Event(), []
        redis = FakePubSubRedis(lambda pool, i: script(pool, i, stop))
        thread = threading.Thread(
            target=_listen_for_changes,
            args=(redis, wake, stop, sleeps.append),
            daemon=True,
        )
        thread.start()
        thread.join(5)
        self.assertFalse(thread.is_alive(), "listener did not stop")
        return redis, wake, sleeps

    def test_closes_each_pubsub_when_polling_raises(self):
        def script(pool, i, stop):
            if i < 3:
                return FakePubSub(pool, messages=[TimeoutError("read timed out")])
            return FakePubSub(pool, on_idle=stop.set)

        with self.assertLogs("voice_auth", "DEBUG") as logs:
            redis, _, sleeps = self.listen(script)
        self.assertEqual(len(redis.made), 4)
        self.assertTrue(all(p.closed for p in redis.made))
        self.assertEqual(redis.pool.in_use, 0)
        self.assertEqual(sleeps, [LISTEN_RETRY_SECONDS] * 3)
        warnings = [r for r in logs.records if r.levelno == logging.WARNING]
        self.assertEqual(len(warnings), 1, "only the first failure in a row warns")
        self.assertIn("reconnected", logs.output[-1])

    def test_closes_the_pubsub_when_subscribe_raises(self):
        def script(pool, i, stop):
            if i == 0:
                return FakePubSub(pool, fail_subscribe=ConnectionError("redis down"))
            return FakePubSub(pool, on_idle=stop.set)

        with self.assertLogs("voice_auth", "WARNING"):
            redis, _, _ = self.listen(script)
        self.assertTrue(all(p.closed for p in redis.made))
        self.assertEqual(redis.pool.in_use, 0)

    def test_a_message_wakes_the_loop(self):
        def script(pool, i, stop):
            message = {"type": "message", "channel": CHANGED_CHANNEL, "data": b"leases"}
            return FakePubSub(pool, messages=[message], on_idle=stop.set)

        redis, wake, _ = self.listen(script)
        self.assertTrue(wake.is_set())
        self.assertEqual(redis.made[0].channels, [CHANGED_CHANNEL])

    def test_resubscribing_after_an_outage_wakes_the_loop(self):
        # Changes published while Redis was down were missed; the reconciler
        # catches up as soon as the listener is subscribed again.
        def script(pool, i, stop):
            if i == 0:
                return FakePubSub(pool, fail_subscribe=ConnectionError("redis down"))
            return FakePubSub(pool, on_idle=stop.set)

        with self.assertLogs("voice_auth", "WARNING"):
            _, wake, _ = self.listen(script)
        self.assertTrue(wake.is_set())

    def test_idle_time_keeps_one_subscription(self):
        # An idle poll returns None; it must not raise and resubscribe.
        def script(pool, i, stop):
            return FakePubSub(pool, messages=[None] * 100, on_idle=stop.set)

        redis, wake, sleeps = self.listen(script)
        self.assertEqual(len(redis.made), 1)
        self.assertEqual(redis.made[0].polls, 101)
        self.assertFalse(wake.is_set())
        self.assertEqual(sleeps, [])

    def test_gc_inside_get_connection_does_not_deadlock(self):
        """The production deadlock: a collection that runs while this thread
        holds the pool lock finalizes every PubSub the listener left behind."""

        def script(pool, i, stop):
            if i < 5:
                return FakePubSub(pool, messages=[TimeoutError("read timed out")])
            return FakePubSub(pool, on_idle=stop.set)

        gc.disable()
        try:
            with self.assertLogs("voice_auth", "DEBUG"):
                redis, _, _ = self.listen(script)
            redis.pool.wait = 0.2
            del script
            with redis.pool._lock:  # as inside get_connection()
                redis.made.clear()
                gc.collect()
        finally:
            gc.enable()
        self.assertEqual(redis.pool.deadlocks, 0)

    def test_the_deadlock_check_catches_an_orphaned_pubsub(self):
        # The control for the test above: an unclosed, subscribed PubSub in
        # a reference cycle (as an exception traceback leaves it) is what
        # deadlocked production.
        pool = FakePool(wait=0.2)
        gc.disable()
        try:
            orphan = FakePubSub(pool)
            orphan.subscribe(CHANGED_CHANNEL)
            orphan.cycle = orphan
            del orphan
            with pool._lock:
                gc.collect()
        finally:
            gc.enable()
        self.assertEqual(pool.deadlocks, 1)

    def test_listener_client_never_times_out_while_idle(self):
        calls = []

        class Redis:
            @staticmethod
            def from_url(url, **kwargs):
                calls.append((url, kwargs))

        class RedisLib:
            pass

        RedisLib.Redis = Redis
        listener_client(RedisLib, "redis://r:6379/3")
        url, kwargs = calls[0]
        self.assertEqual(url, "redis://r:6379/3")
        self.assertGreater(kwargs["socket_timeout"], LISTEN_POLL_SECONDS)
        self.assertTrue(kwargs["health_check_interval"])
