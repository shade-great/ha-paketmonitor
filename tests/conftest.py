import sys, pathlib, imaplib
sys.path[:0] = [str(pathlib.Path(__file__).parent), str(pathlib.Path(__file__).parents[1])]
import pytest
from fake_imap import FakeImap

@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations): yield

@pytest.fixture
def imap(monkeypatch, socket_enabled):
    s = FakeImap()
    class Plain(imaplib.IMAP4):
        def __init__(self, host, port, ssl_context=None, timeout=None):
            if host == "imap.kaputt.example": raise OSError("nicht erreichbar")
            super().__init__("127.0.0.1", s.port, timeout)
    monkeypatch.setattr("custom_components.paketmonitor.mailbox.imaplib.IMAP4_SSL", Plain)
    yield s
    s.close()
