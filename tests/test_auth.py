"""Sign-in tokens (Carla's fix): every token must be readable, and the key must survive a restart."""

import hashlib
import hmac

from api import auth, config


def test_every_token_is_readable_even_when_its_signature_contains_a_dot(monkeypatch):
    monkeypatch.setenv("PALPATION_SECRET", "test-secret")
    monkeypatch.setattr(auth, "load_users", lambda: {"saum": {}})
    # find issue times whose signature contains the byte "." (about one token in eight did)
    times = [t for t in range(1_800_000_000, 1_800_000_400)
             if b"." in hmac.new(b"test-secret", f"saum|{t + auth.SESSION_SECONDS}".encode(), hashlib.sha256).digest()]
    assert times, "no awkward signature found in the sample"
    for t in times + [1_800_000_000]:
        assert auth.read_token(auth.issue_token("saum", now=t), now=t) == "saum"
    assert auth.read_token("not-a-token") is None
    assert auth.read_token(auth.issue_token("saum", now=0), now=10**10) is None      # expired


def test_signing_key_is_kept_so_restarts_do_not_sign_everyone_out(tmp_path, monkeypatch):
    monkeypatch.delenv("PALPATION_SECRET", raising=False)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(auth, "_process_secret", None)
    first = auth._secret()
    assert (tmp_path / ".session_secret").is_file()
    monkeypatch.setattr(auth, "_process_secret", None)        # as if the backend restarted
    assert auth._secret() == first
