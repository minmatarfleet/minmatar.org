"""A fake Murmur (the IceServer surface) and a fake Redis for tests."""

from __future__ import annotations

import fnmatch
import json
import threading
from dataclasses import dataclass


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.lists = {}
        self.hashes = {}

    def get(self, key):
        value = self.data.get(key)
        return None if value is None else value.encode()

    def set(self, key, value, ex=None):  # pylint: disable=unused-argument
        self.data[key] = value if isinstance(value, str) else str(value)

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)
            self.hashes.pop(key, None)
            self.lists.pop(key, None)

    def lpop(self, key):
        items = self.lists.get(key) or []
        return items.pop(0).encode() if items else None

    def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    def hget(self, key, field):
        value = self.hashes.get(key, {}).get(field)
        return None if value is None else value.encode()

    def hset(self, key, field, value):
        self.hashes.setdefault(key, {})[field] = str(value)

    def keys(self, pattern="*"):
        return [k for k in self.data if fnmatch.fnmatch(k, pattern)]

    def put_json(self, key, value):
        self.set(key, json.dumps(value))


class Broken:
    """A Redis that is down."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise ConnectionError("redis down")

        return fail


@dataclass
class FakeUser:
    session: int
    userid: int
    channel: int
    name: str = ""
    priority: bool = False
    suppressed: bool = False


class FakeMurmur:
    def __init__(self):
        self.next_id = 1
        self.chans = {0: ("Root", -1)}
        self.acls = {}
        self.groups = {}  # (channel, session) -> set
        self.user_map: dict[int, FakeUser] = {}
        self.kicked = []
        self.messages = []
        self.moves = []
        self.certificate = None

    # layout surface
    def channels(self):
        return dict(self.chans)

    def rename_channel(self, channel_id, name):
        self.chans[channel_id] = (name, self.chans[channel_id][1])

    def add_channel(self, name, parent):
        cid = self.next_id
        self.next_id += 1
        self.chans[cid] = (name, parent)
        return cid

    def remove_channel(self, channel_id):
        parent = self.chans.pop(channel_id)[1]
        for user in self.user_map.values():
            if user.channel == channel_id:
                user.channel = parent

    def set_acl(self, channel_id, rules, groups, inherit):
        self.acls[channel_id] = (tuple(rules), tuple(groups), inherit)
        for key in [k for k in self.groups if k[0] == channel_id]:
            del self.groups[key]  # temporary members reset with the ACL

    # reconcile surface
    def users(self):
        return {s: FakeUser(**vars(u)) for s, u in self.user_map.items()}

    def connect(self, session, userid, channel):
        self.user_map[session] = FakeUser(
            session, userid, channel, suppressed=self.is_command(channel)
        )

    def move(self, session, channel_id):
        user = self.user_map[session]
        user.channel = channel_id
        # Murmur suppresses a pilot entering a channel where they can't
        # speak; here only Command, for anyone not a commander of it.
        user.suppressed = self.is_command(channel_id) and not (
            "commanders" in self.groups.get((channel_id, session), set())
        )
        self.moves.append((session, channel_id))

    def is_command(self, channel_id):
        name, parent = self.chans.get(channel_id, ("", -1))
        return parent == 0 and name.startswith("Fleet ")

    def unsuppress(self, session):
        self.user_map[session].suppressed = False

    def set_priority(self, session, value):
        self.user_map[session].priority = value

    def kick(self, session, reason):
        self.kicked.append((session, reason))
        self.user_map.pop(session, None)

    def message(self, session, text):
        self.messages.append((session, text))

    def add_group(self, channel_id, session, group):
        self.groups.setdefault((channel_id, session), set()).add(group)

    def remove_group(self, channel_id, session, group):
        self.groups.get((channel_id, session), set()).discard(group)

    def update_certificate(self, cert, key):
        self.certificate = (cert, key)


class FakePool:
    """The shape of redis-py 4.3.4's ConnectionPool: a plain, non-reentrant
    lock around get_connection() and release().

    release() gives up after `wait` seconds instead of hanging, and records
    that it would have deadlocked.
    """

    def __init__(self, wait=1.0):
        self._lock = threading.Lock()
        self.wait = wait
        self.in_use = 0
        self.deadlocks = 0

    def get_connection(self):
        with self._lock:
            self.in_use += 1
            return object()

    def release(self, connection):  # pylint: disable=unused-argument
        if not self._lock.acquire(timeout=self.wait):
            self.deadlocks += 1
            return
        try:
            self.in_use -= 1
        finally:
            self._lock.release()


class FakePubSub:
    """A redis-py PubSub: holds a pool connection once subscribed and, like
    redis-py, gives it back in close() or, if never closed, in __del__."""

    def __init__(self, pool, messages=(), fail_subscribe=None, on_idle=None):
        self.pool = pool
        self.on_idle = on_idle
        self.connection = None
        self.messages = list(messages)
        self.fail_subscribe = fail_subscribe
        self.channels = []
        self.polls = 0
        self.closed = False

    def subscribe(self, channel):
        self.connection = self.pool.get_connection()
        if self.fail_subscribe:
            raise self.fail_subscribe
        self.channels.append(channel)

    def get_message(self, timeout=0.0):  # pylint: disable=unused-argument
        self.polls += 1
        if not self.messages:
            if self.on_idle:
                self.on_idle()
            return None
        item = self.messages.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def reset(self):
        if self.connection is not None:
            connection, self.connection = self.connection, None
            self.pool.release(connection)

    def close(self):
        self.closed = True
        self.reset()

    def __del__(self):
        self.reset()


class FakePubSubRedis:
    """A Redis whose pubsub() hands out FakePubSubs built by `make`."""

    def __init__(self, make):
        self.pool = FakePool()
        self.make = make
        self.made = []

    def pubsub(self, ignore_subscribe_messages=False):  # pylint: disable=unused-argument
        pubsub = self.make(self.pool, len(self.made))
        self.made.append(pubsub)
        return pubsub
