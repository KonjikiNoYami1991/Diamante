"""The watch loop: WaitSet notifications drive a catch-up search of the watched folder.

* Start: a crashed run's ``in_progress`` message is recovered (not reprocessed); on the
  very first run the newest message ID becomes the baseline, so only mail arriving from
  now on is processed (unless ``backlog`` asks for older messages).
* Catch-up: search the folder by descending ID down to the checkpoint, then process the
  new messages in ascending order, one checkpoint write before and after each.
* Loop: create a WaitSet for the account/folder, then long-poll it; a signal, a
  reconnect or ``SAFETY_POLL_S`` without signals triggers a catch-up. Server or network
  errors recreate the WaitSet after an exponential backoff (max ``MAX_BACKOFF_S``).
* Stop: ``stop()`` (any thread) ends the loop at the next wake-up; the WaitSet is
  destroyed on the way out.
"""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from diamante.core.errors import DiamanteError, RequestTimeout
from diamante.core.i18n import tr
from diamante.core.redact import redact
from diamante.core.soap import SoapClient
from diamante.modules.mailbox import api as mailbox
from diamante.modules.mailbox import mime
from diamante.modules.watcher import api
from diamante.modules.watcher.checkpoint import CheckpointStore
from diamante.modules.watcher.rules import Incoming, Rule, RuleContext

log = logging.getLogger("diamante.watcher")

PAGE = 100
MAX_PER_ROUND = 1000
SAFETY_POLL_S = 300.0
MIN_BACKOFF_S = 2.0
MAX_BACKOFF_S = 300.0

EventFn = Callable[[str], None]


@dataclass
class RoundResult:
    processed: int = 0
    rule_errors: int = 0
    message_errors: int = 0
    capped: bool = False


def _int_id(value: str) -> int | None:
    return int(value) if value.isdigit() else None


class Watcher:
    def __init__(
        self,
        session: SoapClient,
        folder: mailbox.Folder,
        rules: list[Rule],
        context: RuleContext,
        store: CheckpointStore,
        *,
        on_event: EventFn | None = None,
        backlog: int = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.session = session
        self.folder = folder
        self.rules = rules
        self.context = context
        self.store = store
        self.on_event = on_event or (lambda _line: None)
        self.backlog = max(0, backlog)
        self._clock = clock
        self._stop = threading.Event()
        self.waitset: api.WaitSet | None = None

    # -- helpers ------------------------------------------------------------------
    def event(self, line: str) -> None:
        log.info("%s", redact(line))
        self.on_event(str(redact(line)))

    def stop(self) -> None:
        self._stop.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def _query(self) -> str:
        return mailbox.folder_query(self.folder.path)

    def _newest(self, count: int) -> list[mailbox.MessageSummary]:
        page, _ = mailbox.search(self.session, self._query(), limit=max(1, count), sort="idDesc")
        return page

    # -- start-up -------------------------------------------------------------------
    def prepare(self) -> None:
        stuck = self.store.recover()
        if stuck is not None:
            self.event(
                tr(
                    "message {stuck} was interrupted by a previous run: not processed again",
                    stuck=stuck,
                )
            )
        if self.store.state.high_water is not None:
            return
        newest = self._newest(self.backlog + 1)
        ids = sorted(i for m in newest if (i := _int_id(m.id)) is not None)
        if self.backlog and ids:
            # Process the last ``backlog`` messages: the baseline sits just below them.
            baseline = ids[-self.backlog - 1] if len(ids) > self.backlog else ids[0] - 1
        else:
            baseline = ids[-1] if ids else 0
        self.store.set_baseline(baseline)
        self.event(
            tr("first run: messages with ID > {baseline} will be processed", baseline=baseline)
        )

    # -- catch-up ---------------------------------------------------------------------
    def pending(self) -> tuple[list[mailbox.MessageSummary], bool]:
        """New messages (ascending ID) above the checkpoint; ``capped`` if more remain."""
        high = self.store.state.high_water or 0
        found: list[tuple[int, mailbox.MessageSummary]] = []
        offset = 0
        while True:
            page, more = mailbox.search(
                self.session, self._query(), limit=PAGE, offset=offset, sort="idDesc"
            )
            reached = False
            for m in page:
                n = _int_id(m.id)
                if n is None:
                    continue
                if n <= high:
                    reached = True
                    break
                found.append((n, m))
            if reached or not more or not page or len(found) >= MAX_PER_ROUND:
                break
            offset += len(page)
        found.sort(key=lambda x: x[0])
        capped = len(found) > MAX_PER_ROUND
        return [m for _, m in found[:MAX_PER_ROUND]], capped

    def process(self, summary: mailbox.MessageSummary) -> tuple[int, bool]:
        """Run every rule on one message; returns (rule errors, message failed)."""
        n = _int_id(summary.id)
        assert n is not None
        self.store.begin(n)
        errors = 0
        failed = False
        try:
            raw = mailbox.get_raw(self.session, summary.id)
            msg = Incoming(summary, raw, mime.parse(raw))
        except (DiamanteError, ValueError) as exc:
            self.event(tr("{id}: cannot read the message: {exc}", id=summary.id, exc=exc))
            failed = True
        else:
            for rule in self.rules:
                try:
                    result = rule.handle(self.context, msg)
                    self.event(f"{summary.id} [{rule.id}] {result}")
                except Exception as exc:  # isolation: one rule never stops the others
                    errors += 1
                    self.event(f"{summary.id} [{rule.id}] error: {type(exc).__name__}: {exc}")
        self.store.done(n)
        return errors, failed

    def catch_up(self) -> RoundResult:
        result = RoundResult()
        messages, result.capped = self.pending()
        for m in messages:
            if self.stopping:
                break
            errors, failed = self.process(m)
            result.processed += 1
            result.rule_errors += errors
            result.message_errors += int(failed)
        if result.capped:
            self.event(
                tr(
                    "more than {max_per_round} new messages: continuing in the next round",
                    max_per_round=MAX_PER_ROUND,
                )
            )
        return result

    # -- loop -------------------------------------------------------------------------
    def run_once(self) -> RoundResult:
        """Start-up + one catch-up, no WaitSet (for scheduled runs)."""
        self.prepare()
        result = self.catch_up()
        while result.capped and not self.stopping:
            more = self.catch_up()
            result.processed += more.processed
            result.rule_errors += more.rule_errors
            result.message_errors += more.message_errors
            result.capped = more.capped
        return result

    def run(self, *, max_rounds: int | None = None) -> None:
        """Watch until :meth:`stop` (``max_rounds`` bounds the loop, for tests)."""
        self.prepare()
        backoff = 0.0
        last_catch_up = -SAFETY_POLL_S
        rounds = 0
        try:
            while not self.stopping and (max_rounds is None or rounds < max_rounds):
                rounds += 1
                try:
                    if self.waitset is None:
                        self.waitset = api.create_waitset(
                            self.session, self.context.account, self.folder.id
                        )
                        self.event(f"watching {self.context.account} {self.folder.path}")
                        self.catch_up()
                        last_catch_up = self._clock()
                    try:
                        res = api.wait(self.session, self.waitset)
                    except RequestTimeout:
                        res = None  # long-poll expired on the client side: nothing new
                    if res is not None:
                        if res.canceled or res.errors:
                            self.event(
                                tr(
                                    "wait set closed by the server: {res}",
                                    res=res.errors or "canceled",
                                )
                            )
                            self.waitset = None
                            continue
                        self.waitset.seq = res.seq
                    due = self._clock() - last_catch_up >= SAFETY_POLL_S
                    if (res is not None and res.signaled) or due:
                        self.catch_up()
                        last_catch_up = self._clock()
                    backoff = 0.0
                except (DiamanteError, ValueError) as exc:
                    self.waitset = None
                    backoff = min(MAX_BACKOFF_S, max(MIN_BACKOFF_S, backoff * 2))
                    self.event(
                        tr("error: {exc}; retrying in {backoff:.0f} s", exc=exc, backoff=backoff)
                    )
                    self._stop.wait(backoff)
        finally:
            if self.waitset is not None:
                with contextlib.suppress(DiamanteError):
                    api.destroy_waitset(self.session, self.waitset)
                self.waitset = None
            self.event("stopped")
