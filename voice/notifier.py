"""Alerts to a person (journey J5; DECISIONS 2026-12-16 'A-voice: voice/notifier.py the J5 journey needs').

send(alert) sends one saved alert row to the on-call person. In fake and sim it stays on this
Mac: no network, no key, just one log line. Live sending is not built yet: it raises, and the
caller (voice/guardrails.record_flag) catches the error, logs it without keys and leaves the
alert saved and open. A person, never the model, decides what happens next."""
import logging

from db import contract

log = logging.getLogger(__name__)


def send(alert):
    """Sends one alert to the on-call person. Returns None. Raises only outside fake and sim."""
    mode = contract.data_mode()
    if mode in (contract.DataSource.FAKE, contract.DataSource.SIM):
        log.info("alert %s (%s, %s) stays on this Mac in %s mode: nothing sent",
                 alert.get("id"), alert.get("level"), alert.get("kind"), mode)
        return None
    raise RuntimeError(f"no live alert sender is configured ({mode} mode): the alert stays saved")
