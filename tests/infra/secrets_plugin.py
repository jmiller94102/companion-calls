"""Pytest plugin for test_secrets_sentinel: no .env is loaded and every call off this Mac fails.

SECRETS_FAIL=drop fails with a plain error; SECRETS_FAIL=echo puts every key in the error, as
a provider or client library might."""
import os
import socket

import dotenv

dotenv.load_dotenv = lambda *args, **kwargs: False  # the process holds only the fake keys
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
LOCAL = {"localhost", "127.0.0.1", "::1"}
_connect, _lookup = socket.socket.connect, socket.getaddrinfo


def _refuse(host):
    text = f"forced network failure for {host}"
    if os.environ.get("SECRETS_FAIL") == "echo":
        text += " " + " ".join(v for k, v in os.environ.items() if k.endswith("_API_KEY"))
    raise OSError(text)


def connect(sock, address):
    if isinstance(address, tuple) and address[0] not in LOCAL:
        _refuse(address[0])
    return _connect(sock, address)


def getaddrinfo(host, *args, **kwargs):
    if host not in LOCAL and host is not None:
        _refuse(host)
    return _lookup(host, *args, **kwargs)


socket.socket.connect = connect
socket.getaddrinfo = getaddrinfo
