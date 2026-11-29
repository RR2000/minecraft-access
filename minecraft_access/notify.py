"""Mails (Brevo SMTP, STARTTLS) and the optional Home Assistant webhook. Both run in the background and never fail
the request that triggered them. Nothing personal goes to the log: only the kind of message and the outcome."""
import email.utils
import json
import logging
import re
import smtplib
import threading
import urllib.request
from email.message import EmailMessage

log = logging.getLogger("minecraft_access")

# the tests replace this with a list collector
outbox = None


def _send(cfg, to, subject, body):
    m = EmailMessage()
    m["From"] = email.utils.formataddr((cfg["MAIL_FROM_NAME"], cfg["MAIL_FROM"]))
    m["To"] = to
    m["Subject"] = subject
    m["Message-ID"] = email.utils.make_msgid(domain=cfg["MAIL_FROM"].split("@")[-1])
    m.set_content(body)
    try:
        with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=20) as s:
            s.starttls()
            s.login(cfg["SMTP_USERNAME"], cfg["SMTP_PASSWORD"])
            s.send_message(m)
        log.info("mail sent")
    except Exception as e:  # noqa: BLE001 - mail must never break a page
        log.warning("mail not sent: %s", type(e).__name__)


def enabled(cfg):
    """True if mails really leave (SMTP configured, or the tests' outbox): the pages promise mails only then."""
    return outbox is not None or bool(cfg["SMTP_HOST"] and cfg["SMTP_PASSWORD"])


def mail(cfg, to, subject, body):
    if not to:
        return
    if outbox is not None:
        outbox.append({"to": to, "subject": subject, "body": body})
        return
    if not (cfg["SMTP_HOST"] and cfg["SMTP_PASSWORD"]):
        log.info("mail off (no SMTP_HOST or SMTP_PASSWORD)")
        return
    threading.Thread(target=_send, args=(cfg, to, subject, body), daemon=True).start()


def home_assistant(cfg, payload):
    hid = cfg["HA_WEBHOOK_ID"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,}", hid or ""):
        return False
    if outbox is not None:
        outbox.append({"to": "home-assistant", "subject": payload.get("title", ""), "body": json.dumps(payload)})
        return True

    def post():
        try:
            req = urllib.request.Request(cfg["HA_WEBHOOK_BASE"] + hid, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=5).close()
        except Exception as e:  # noqa: BLE001
            log.warning("Home Assistant webhook failed: %s", type(e).__name__)
    threading.Thread(target=post, daemon=True).start()
    return True
