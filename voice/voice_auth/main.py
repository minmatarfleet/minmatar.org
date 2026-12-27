"""Entry point: connect to Murmur over Ice, register the authenticator,
lay out the channels, and reconcile until stopped.

Everything Ice-specific lives here; the logic it drives (authenticator,
layout, reconcile, certs) is plain Python and tested with fakes.
"""

from __future__ import annotations

import concurrent.futures
import faulthandler
import logging
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass

from voice_auth import authenticator, config, health as health_mod
from voice_auth.certs import CertWatcher
from voice_auth.layout import Layout
from voice_auth.reconcile import Reconciler
from voice_auth.records import CHANGED_CHANNEL, InternalClient, RecordStore

logger = logging.getLogger("voice_auth")
ice_logger = logging.getLogger("voice_auth.ice")

# Size of voice-auth's Ice server thread pool, which runs the authenticator
# servant. Ice defaults to 1: one slow login decision would hold up the next.
SERVER_THREADS = 4

SLICE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "MumbleServer.ice")


@dataclass
class UserState:
    session: int
    userid: int
    channel: int
    name: str
    priority: bool
    suppressed: bool = False


def load_slice():
    import Ice  # pylint: disable=import-outside-toplevel,import-error

    # Ubuntu's zeroc-ice-slice puts the includes here; getSliceDir() is None.
    slice_dir = Ice.getSliceDir() or "/usr/share/ice/slice"
    Ice.loadSlice("", ["-I" + slice_dir, SLICE])
    import MumbleServer  # pylint: disable=import-outside-toplevel,import-error

    return Ice, MumbleServer


class TimedProxy:
    """Wraps an Ice proxy and logs each call at DEBUG: name and duration.

    Off unless VOICE_LOG_LEVEL=DEBUG. The "start" line is what shows which
    call hung when Murmur stops answering.
    """

    def __init__(self, target, clock=time.monotonic):
        self._target = target
        self._clock = clock

    def __getattr__(self, name):
        attr = getattr(self._target, name)
        if not callable(attr) or not ice_logger.isEnabledFor(logging.DEBUG):
            return attr

        def call(*args, **kwargs):
            ice_logger.debug("Ice %s: start", name)
            start = self._clock()
            try:
                result = attr(*args, **kwargs)
            except Exception as exc:
                ice_logger.debug(
                    "Ice %s: %s after %.3f s",
                    name,
                    type(exc).__name__,
                    self._clock() - start,
                )
                raise
            ice_logger.debug("Ice %s: %.3f s", name, self._clock() - start)
            return result

        return call


class IceServer:
    """The few Murmur calls the logic needs, over one server proxy."""

    def __init__(self, server, MumbleServer):  # noqa: N803
        self.server = server if isinstance(server, TimedProxy) else TimedProxy(server)
        self.M = MumbleServer

    def users(self):
        return {
            session: UserState(
                session=u.session,
                userid=u.userid,
                channel=u.channel,
                name=u.name,
                priority=u.prioritySpeaker,
                suppressed=u.suppress,
            )
            for session, u in self.server.getUsers().items()
        }

    def channels(self):
        return {cid: (c.name, c.parent) for cid, c in self.server.getChannels().items()}

    def rename_channel(self, channel_id, name):
        state = self.server.getChannelState(channel_id)
        state.name = name
        self.server.setChannelState(state)

    def add_channel(self, name, parent):
        return self.server.addChannel(name, parent)

    def remove_channel(self, channel_id):
        self.server.removeChannel(channel_id)

    def set_acl(self, channel_id, rules, groups, inherit):
        acls = [
            self.M.ACL(
                applyHere=r.here,
                applySubs=r.subs,
                inherited=False,
                userid=-1,
                group=r.group,
                allow=r.allow,
                deny=r.deny,
            )
            for r in rules
        ]
        group_list = [
            self.M.Group(
                name=g,
                inherited=False,
                inherit=True,
                inheritable=True,
                add=[],
                remove=[],
                members=[],
            )
            for g in groups
        ]
        self.server.setACL(channel_id, acls, group_list, inherit)

    # A pilot can disconnect between getUsers() and any call for them:
    # Murmur then raises InvalidSessionException, which is nothing to do.

    def move(self, session, channel_id):
        try:
            state = self.server.getState(session)
            state.channel = channel_id
            self.server.setState(state)
        except self.M.InvalidSessionException:
            pass

    def set_priority(self, session, value):
        try:
            state = self.server.getState(session)
            state.prioritySpeaker = bool(value)
            self.server.setState(state)
        except self.M.InvalidSessionException:
            pass

    def unsuppress(self, session):
        try:
            state = self.server.getState(session)
            state.suppress = False
            self.server.setState(state)
        except self.M.InvalidSessionException:
            pass

    def kick(self, session, reason):
        try:
            self.server.kickUser(session, reason)
        except self.M.InvalidSessionException:
            pass

    def message(self, session, text):
        try:
            self.server.sendMessage(session, text)
        except self.M.InvalidSessionException:
            pass

    def add_group(self, channel_id, session, group):
        try:
            self.server.addUserToGroup(channel_id, session, group)
        except self.M.InvalidSessionException:
            pass

    def remove_group(self, channel_id, session, group):
        try:
            self.server.removeUserFromGroup(channel_id, session, group)
        except self.M.InvalidSessionException:
            pass

    def update_certificate(self, cert, key):
        self.server.updateCertificate(cert, key, "")


CALLBACK_ADAPTER = "Callback.Client"


def configure_properties(props, cfg: config.Config) -> None:
    """Set the Ice properties for the Murmur connection and the callback adapter.

    The callback adapter listens on every interface but publishes
    cfg.callback_host in its proxies. voice-auth sits on two Docker networks
    and voice-murmur on only one; binding to the service name would listen on
    whichever address it resolves to inside this container, which Murmur may
    not be able to reach (setAuthenticator then raises
    InvalidCallbackException). Murmur resolves the published name on the
    network it shares with us.

    Ice.Default.InvocationTimeout applies to every proxy this communicator
    makes, including the ones Murmur hands back (getServer), so no call to
    Murmur can wait forever: it raises, and run() reconnects.
    """
    props.setProperty("Ice.ImplicitContext", "Shared")
    props.setProperty("Ice.Default.InvocationTimeout", str(cfg.ice_timeout_ms))
    props.setProperty("Ice.ThreadPool.Server.Size", str(SERVER_THREADS))
    props.setProperty("Ice.ThreadPool.Server.SizeMax", str(SERVER_THREADS))
    props.setProperty("Ice.Default.EncodingVersion", "1.0")
    props.setProperty("Ice.MessageSizeMax", "65536")
    props.setProperty(
        f"{CALLBACK_ADAPTER}.Endpoints", f"tcp -h 0.0.0.0 -p {cfg.callback_port}"
    )
    props.setProperty(
        f"{CALLBACK_ADAPTER}.PublishedEndpoints",
        f"tcp -h {cfg.callback_host} -p {cfg.callback_port}",
    )


def make_authenticator_servant(
    MumbleServer, store, health, executor, deadline  # noqa: N803
):
    class Authenticator(MumbleServer.ServerAuthenticator):
        def authenticate(  # pylint: disable=too-many-arguments
            self, name, pw, certificates, certhash, certstrong, current=None
        ):
            decision = authenticator.authenticate_within(
                name, pw, certhash, store, executor, deadline
            )
            logger.info(
                "Voice login %s (%s)",
                "accepted" if decision.accepted else "refused",
                decision.reason,
            )
            return decision.as_ice()

        def getInfo(self, id, current=None):  # noqa: N802,A002
            return False, {}

        def nameToId(self, name, current=None):  # noqa: N802
            return -2

        def idToName(self, id, current=None):  # noqa: N802,A002
            return ""

        def idToTexture(self, id, current=None):  # noqa: N802,A002
            return []

    return Authenticator()


# The change listener waits this long per poll. An idle poll returns None
# rather than raising, so a quiet channel keeps the same subscription.
LISTEN_POLL_SECONDS = 30
# How long the listener waits before subscribing again after an error.
LISTEN_RETRY_SECONDS = 5


def listener_client(redis_lib, url):
    """The change listener's own Redis client, with its own connection pool.

    Separate from the main loop's client so the listener never touches the
    pool the main loop and the authenticator use. Its socket timeout is
    longer than a poll, so an idle channel never times out; the health check
    pings the connection between polls, and keepalive notices a dead peer.
    """
    return redis_lib.Redis.from_url(
        url,
        socket_timeout=LISTEN_POLL_SECONDS * 2,
        socket_keepalive=True,
        health_check_interval=LISTEN_POLL_SECONDS,
    )


def _close_quietly(pubsub) -> None:
    try:
        pubsub.close()
    except Exception:  # pylint: disable=broad-exception-caught
        logger.debug("Closing the change listener's pub/sub failed", exc_info=True)


def _listen_for_changes(redis, wake: threading.Event, stop=None, sleep=time.sleep):
    """Set `wake` whenever Django publishes on CHANGED_CHANNEL.

    Every PubSub is closed here, in this thread. An unclosed one is freed
    by the garbage collector, whose finalizer returns its connection to the
    pool from whichever thread happens to run the collection. In redis-py
    before 6.2 the pool lock isn't reentrant, so a collection that runs
    while that thread holds the lock (inside get_connection) deadlocks it.
    """
    failures = 0
    while stop is None or not stop.is_set():
        pubsub = redis.pubsub(ignore_subscribe_messages=True)
        try:
            pubsub.subscribe(CHANGED_CHANNEL)
            if failures:
                # Anything Django published while Redis was out of reach
                # never arrived; reconcile now rather than on the next tick.
                wake.set()
            while stop is None or not stop.is_set():
                message = pubsub.get_message(timeout=LISTEN_POLL_SECONDS)
                if failures:
                    logger.info("Change listener reconnected to Redis")
                    failures = 0
                if message is not None:
                    wake.set()
        except Exception:  # pylint: disable=broad-exception-caught
            failures += 1
            # The first failure in a row is a warning; the retries of a
            # longer outage would flood the log, so they go to DEBUG.
            logger.log(
                logging.WARNING if failures == 1 else logging.DEBUG,
                "Change listener lost Redis; retrying in %s s",
                LISTEN_RETRY_SECONDS,
                exc_info=True,
            )
            sleep(LISTEN_RETRY_SECONDS)
        finally:
            _close_quietly(pubsub)


def run(cfg: config.Config) -> None:  # pragma: no cover - needs Murmur
    import redis as redis_lib  # pylint: disable=import-outside-toplevel,import-error

    Ice, MumbleServer = load_slice()  # noqa: N806
    # The main loop and the authenticator share this client; the timeout
    # keeps any of their calls from hanging. The change listener has its own.
    redis = redis_lib.Redis.from_url(cfg.redis_url, socket_timeout=5)
    store = RecordStore(redis, InternalClient(cfg.internal_url, cfg.internal_secret))
    health = health_mod.Health(stall_seconds=cfg.stall_seconds)
    health_mod.serve(health, cfg.health_port)
    health_mod.Watchdog(health).start()
    # Login decisions run here so the servant can answer by a deadline.
    executor = concurrent.futures.ThreadPoolExecutor(
        max_workers=SERVER_THREADS, thread_name_prefix="auth"
    )
    wake = threading.Event()
    threading.Thread(
        target=_listen_for_changes,
        args=(listener_client(redis_lib, cfg.redis_url), wake),
        name="changes",
        daemon=True,
    ).start()

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    while not stop.is_set():
        props = Ice.createProperties()
        configure_properties(props, cfg)
        init = Ice.InitializationData()
        init.properties = props
        communicator = Ice.initialize(init)
        try:
            communicator.getImplicitContext().put("secret", cfg.ice_secret)
            meta = TimedProxy(
                MumbleServer.MetaPrx.checkedCast(
                    communicator.stringToProxy(
                        f"Meta:tcp -h {cfg.ice_host} -p {cfg.ice_port}"
                    )
                )
            )
            adapter = communicator.createObjectAdapter(CALLBACK_ADAPTER)
            adapter.activate()
            server = TimedProxy(meta.getServer(cfg.server_id))
            logger.info(
                "Ice invocation timeout %s ms",
                getattr(server, "ice_getInvocationTimeout", lambda: "unknown")(),
            )
            servant = make_authenticator_servant(
                MumbleServer, store, health, executor, cfg.auth_deadline_seconds
            )
            proxy = MumbleServer.ServerAuthenticatorPrx.uncheckedCast(
                adapter.addWithUUID(servant)
            )
            server.setAuthenticator(proxy)
            health.ice_connected = True
            health.authenticator = True
            ice = IceServer(server, MumbleServer)
            layout = Layout(ice)
            ids = layout.ensure()
            certs = CertWatcher(ice, cfg.cert_file, cfg.key_file)
            certs.check(force=True)
            reconciler = Reconciler(ice, store, redis, ids, layout)
            logger.info("Voice service connected; authenticator registered")
            while not stop.is_set():
                # Beat before reconciling: a slow tick plus the wait
                # otherwise reads as a stale heartbeat in Django.
                health.beat(redis)
                health.sessions = reconciler.tick()
                certs.check()
                health.tick()
                wake.wait(cfg.tick_seconds)
                wake.clear()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("Lost the voice server; reconnecting in 5 s")
            health.ice_connected = False
            health.authenticator = False
        finally:
            # Destroying the communicator closes the callback connection
            # too, so a login Murmur is still waiting on fails at once and
            # Murmur's main thread is free again before we reconnect.
            communicator.destroy()
        health.beat(redis)
        health.tick()
        stop.wait(5)


def main() -> int:  # pragma: no cover
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    cfg = config.from_env()
    logging.getLogger("voice_auth").setLevel(cfg.log_level)
    # `docker kill -s USR1 <voice-auth>` prints every thread's Python stack
    # to the logs, without ptrace or a debugger in the image.
    faulthandler.register(signal.SIGUSR1, all_threads=True)
    if cfg.sentry_dsn:
        import sentry_sdk  # pylint: disable=import-outside-toplevel,import-error

        sentry_sdk.init(dsn=cfg.sentry_dsn, send_default_pii=False)
    run(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
