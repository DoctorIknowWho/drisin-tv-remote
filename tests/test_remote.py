import json
import threading
import urllib.error
import urllib.request

import pytest

import remote


@pytest.fixture
def ctx(tmp_path):
    """A running server with an empty device list. Yields (base_url, handler_class)."""
    servers = []

    def start(**kwargs):
        store = remote.DeviceStore(tmp_path / "devices.json")
        srv = remote.make_server(0, store, show_popup=False, bind="127.0.0.1", **kwargs)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}", srv.RequestHandlerClass

    yield start
    for s in servers:
        s.shutdown()


def call(base, path, body=None, key=None, headers=None, ctype="application/json"):
    h = {"Content-Type": ctype}
    if key:
        h["X-Device-Key"] = key
    h.update(headers or {})
    req = urllib.request.Request(base + path, data=json.dumps(body or {}).encode(), headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {}


def pair(base, handler, name="Test phone"):
    assert call(base, "/pair/start")[0] == 200
    code = handler.pairing.code
    status, data = call(base, "/pair/finish", {"code": code, "name": name})
    assert status == 200
    return data["key"]


# ---- page and basic auth

def test_serves_page(ctx):
    base, _ = ctx()
    with urllib.request.urlopen(base + "/") as r:
        assert r.status == 200
        assert b"Pair this phone" in r.read()


def test_api_requires_pairing(ctx, events):
    base, _ = ctx()
    assert call(base, "/api", {"type": "key", "key": "up"})[0] == 401
    assert events == []


def test_pair_then_control(ctx, events):
    base, h = ctx()
    key = pair(base, h)
    assert call(base, "/api", {"type": "key", "key": "up"}, key=key)[0] == 200
    assert ("press", "<up>") in events


def test_store_never_holds_raw_key(ctx, tmp_path):
    base, h = ctx()
    key = pair(base, h)
    saved = (tmp_path / "devices.json").read_text()
    assert key not in saved
    assert "Test phone" in saved


def test_pairings_survive_restart(ctx, events):
    base, h = ctx()
    key = pair(base, h)
    base2, _ = ctx()  # new server, same devices.json
    assert call(base2, "/api", {"type": "hello"}, key=key)[0] == 200


# ---- pairing rules

def test_wrong_code_rejected_and_code_dies_after_max_tries(ctx):
    base, h = ctx()
    call(base, "/pair/start")
    real = h.pairing.code
    wrong = f"{(int(real) + 1) % 10**6:06d}"
    for _ in range(remote.Pairing.MAX_TRIES):
        assert call(base, "/pair/finish", {"code": wrong})[0] == 403
    # Even the right code no longer works: it was thrown away.
    assert call(base, "/pair/finish", {"code": real})[0] == 403


def test_code_is_single_use(ctx):
    base, h = ctx()
    call(base, "/pair/start")
    code = h.pairing.code
    assert call(base, "/pair/finish", {"code": code})[0] == 200
    assert call(base, "/pair/finish", {"code": code})[0] == 403


def test_new_codes_have_a_cooldown(ctx):
    base, h = ctx()
    call(base, "/pair/start")
    h.pairing.finish(h.pairing.code)  # use it up
    assert call(base, "/pair/start")[0] == 429


def test_locked_mode_blocks_new_pairing(ctx):
    base, _ = ctx(allow_pairing=False)
    assert call(base, "/pair/start")[0] == 403
    assert call(base, "/pair/finish", {"code": "123456"})[0] == 403


def test_unpair_and_revoke(ctx, events):
    base, h = ctx()
    k1, k2 = pair(base, h, "One"), None
    h.pairing.last_start = -1e9  # skip cooldown for the second pairing
    k2 = pair(base, h, "Two")
    assert call(base, "/api", {"type": "unpair"}, key=k1)[0] == 200
    assert call(base, "/api", {"type": "hello"}, key=k1)[0] == 401
    assert h.store.remove("Two") == 1
    assert call(base, "/api", {"type": "hello"}, key=k2)[0] == 401


# ---- abuse protection

def test_wrong_keys_get_rate_limited(ctx):
    base, h = ctx()
    for _ in range(h.limiter.max_failures):
        assert call(base, "/api", {"type": "hello"}, key="guess")[0] == 401
    assert call(base, "/api", {"type": "hello"}, key="guess")[0] == 429


def test_missing_key_is_not_counted_as_a_guess(ctx):
    base, h = ctx()
    for _ in range(h.limiter.max_failures + 2):
        assert call(base, "/api", {"type": "hello"})[0] == 401


def test_rejects_foreign_host_header(ctx):
    base, _ = ctx()
    assert call(base, "/pair/start", headers={"Host": "evil.example.com"})[0] == 421


@pytest.mark.parametrize("host,ok", [
    ("192.168.1.5:8765", True), ("[::1]:8765", True), ("localhost:8765", True),
    ("my-laptop:8765", True), ("my-laptop.local:8765", True),
    ("attacker.com", False), ("192.168.1.5.nip.io", False), ("", False),
])
def test_host_allowed(host, ok):
    assert remote.host_allowed(host) is ok


def test_requires_json_content_type(ctx):
    base, _ = ctx()
    assert call(base, "/pair/start", ctype="text/plain")[0] == 415


# ---- what paired devices can do

@pytest.fixture
def paired(ctx):
    """An admin phone, so every command type is allowed."""
    base, h = ctx()
    key = pair(base, h)
    h.store.make_admin("Test phone")
    return base, key


def test_character_key(paired, events):
    base, key = paired
    assert call(base, "/api", {"type": "key", "key": "f"}, key=key)[0] == 200
    assert ("press", "f") in events


def test_volume_uses_media_keys(paired, events):
    base, key = paired
    call(base, "/api", {"type": "key", "key": "vol_up"}, key=key)
    assert ("press", "<media_volume_up>") in events


@pytest.mark.parametrize("k", ["cmd", "ctrl", "alt", "f4", "\n", "nope"])
def test_modifier_and_unknown_keys_rejected(paired, events, k):
    base, key = paired
    assert call(base, "/api", {"type": "key", "key": k}, key=key)[0] == 400
    assert events == []


def test_mods_field_is_ignored(paired, events):
    base, key = paired
    call(base, "/api", {"type": "key", "key": "r", "mods": ["cmd"]}, key=key)
    assert events == [("press", "r"), ("release", "r")]


def test_next_episode_sends_shift_n(paired, events):
    base, key = paired
    assert call(base, "/api", {"type": "key", "key": "next_episode"}, key=key)[0] == 200
    assert events == [("press", "<shift>"), ("press", "n"), ("release", "n"), ("release", "<shift>")]


def test_page_keys(paired, events):
    base, key = paired
    call(base, "/api", {"type": "key", "key": "page_up"}, key=key)
    call(base, "/api", {"type": "key", "key": "page_down"}, key=key)
    assert ("press", "<page_up>") in events and ("press", "<page_down>") in events


def test_shift_alone_is_still_rejected(paired, events):
    base, key = paired
    assert call(base, "/api", {"type": "key", "key": "shift"}, key=key)[0] == 400
    assert events == []


def test_focus_runs_before_keys_and_text_only(ctx, events, monkeypatch):
    calls = []
    monkeypatch.setattr(remote, "focus_stremio", lambda: calls.append(len(events)))
    base, h = ctx(focus=True)
    key = pair(base, h)
    h.store.make_admin("Test phone")
    call(base, "/api", {"type": "key", "key": "space"}, key=key)
    call(base, "/api", {"type": "text", "text": "dune"}, key=key)
    call(base, "/api", {"type": "click", "button": "left"}, key=key)
    call(base, "/api", {"type": "hello"}, key=key)
    assert calls == [0, 2]  # before the key press and before the typing, nothing else


def test_focus_is_off_unless_asked(paired, events, monkeypatch):
    calls = []
    monkeypatch.setattr(remote, "focus_stremio", lambda: calls.append(1))
    base, key = paired
    call(base, "/api", {"type": "key", "key": "space"}, key=key)
    assert calls == []


def test_mouse_move_is_clamped(paired, events):
    base, key = paired
    call(base, "/api", {"type": "move", "dx": 99999, "dy": -99999}, key=key)
    assert events == [("move", 500, -500)]


def test_click_scroll_text(paired, events):
    base, key = paired
    call(base, "/api", {"type": "click", "button": "right"}, key=key)
    call(base, "/api", {"type": "scroll", "dy": -3}, key=key)
    call(base, "/api", {"type": "text", "text": "dune"}, key=key)
    assert events == [("click", "right", 1), ("scroll", -3), ("type", "dune")]


def test_text_strips_control_characters(paired, events):
    base, key = paired
    call(base, "/api", {"type": "text", "text": "rm -rf\n\r\x1b\t!"}, key=key)
    assert events == [("type", "rm -rf!")]


# ---- roles

@pytest.fixture
def two_phones(ctx):
    """An admin phone and a standard-user phone. Yields (base, handler, admin_key, user_key)."""
    def start(**kwargs):
        base, h = ctx(**kwargs)
        admin = pair(base, h, "Mine")
        h.pairing.last_start = -1e9  # skip the cooldown
        user = pair(base, h, "Roommate")
        h.store.make_admin("Mine")
        return base, h, admin, user
    return start


def test_new_phones_pair_as_users(ctx):
    base, h = ctx()
    key = pair(base, h)
    status, data = call(base, "/api", {"type": "hello"}, key=key)
    assert status == 200 and data["role"] == "user" and data["caps"] == ["remote"]


def test_old_devices_file_loads_as_users(tmp_path):
    (tmp_path / "devices.json").write_text(
        '[{"id": "abc123", "name": "Old", "paired": "2026-01-01 00:00", "key_sha256": "x"}]')
    assert remote.DeviceStore(tmp_path / "devices.json").devices[0]["role"] == "user"


def test_user_gets_remote_buttons_only(two_phones, events):
    base, _, _, user = two_phones()
    for k in ("up", "enter", "space", "vol_up", "f", "backspace", "esc", "next_episode", "page_up", "page_down", *"0123456ca"):
        assert call(base, "/api", {"type": "key", "key": k}, key=user)[0] == 200
    for cmd in ({"type": "move", "dx": 1, "dy": 1}, {"type": "click", "button": "left"},
                {"type": "scroll", "dy": 1}, {"type": "text", "text": "hi"},
                {"type": "key", "key": "r"}, {"type": "key", "key": "7"}):
        assert call(base, "/api", cmd, key=user)[0] == 403, cmd
    assert not any(e[0] in ("move", "click", "scroll", "type") for e in events)
    assert ("press", "r") not in events


def test_user_caps_can_be_widened(two_phones, events):
    base, _, _, user = two_phones(user_caps={"remote", "touchpad"})
    assert call(base, "/api", {"type": "move", "dx": 1, "dy": 1}, key=user)[0] == 200
    assert call(base, "/api", {"type": "text", "text": "hi"}, key=user)[0] == 403


def test_admin_gets_everything(two_phones, events):
    base, _, admin, _ = two_phones()
    status, data = call(base, "/api", {"type": "hello"}, key=admin)
    assert data["role"] == "admin" and data["caps"] == ["remote", "touchpad", "typing"]
    assert call(base, "/api", {"type": "text", "text": "dune"}, key=admin)[0] == 200


def test_only_one_admin(two_phones):
    _, h, _, _ = two_phones()
    h.store.make_admin("Roommate")
    assert [d["name"] for d in h.store.devices if d["role"] == "admin"] == ["Roommate"]


def test_make_admin_needs_a_unique_match(two_phones):
    _, h, _, _ = two_phones()
    with pytest.raises(LookupError):
        h.store.make_admin("nobody")


@pytest.mark.parametrize("path,body", [
    ("/admin/devices", {}), ("/admin/revoke", {"id": "x"}), ("/admin/pairing", {"allow": False}),
])
def test_admin_endpoints_refuse_users_and_strangers(two_phones, path, body):
    base, h, _, user = two_phones()
    assert call(base, path, body, key=user)[0] == 403
    assert call(base, path, body)[0] == 401
    assert len(h.store.devices) == 2 and h.allow_pairing


def test_admin_lists_devices_without_key_hashes(two_phones):
    base, _, admin, _ = two_phones()
    status, data = call(base, "/admin/devices", key=admin)
    assert status == 200
    assert {d["name"]: d["role"] for d in data["devices"]} == {"Mine": "admin", "Roommate": "user"}
    assert "key_sha256" not in json.dumps(data)


def test_admin_revokes_a_phone_but_not_itself(two_phones):
    base, h, admin, user = two_phones()
    ids = {d["name"]: d["id"] for d in h.store.devices}
    assert call(base, "/admin/revoke", {"id": ids["Mine"]}, key=admin)[0] == 400
    assert call(base, "/admin/revoke", {"id": ids["Roommate"]}, key=admin) == (200, {"removed": 1})
    assert call(base, "/api", {"type": "hello"}, key=user)[0] == 401


def test_admin_locks_and_unlocks_pairing(two_phones):
    base, _, admin, _ = two_phones()
    assert call(base, "/admin/pairing", {"allow": False}, key=admin)[1] == {"pairing_allowed": False}
    assert call(base, "/pair/start")[0] == 403
    call(base, "/admin/pairing", {"allow": True}, key=admin)
    assert call(base, "/pair/start")[0] in (200, 429)  # 429 = cooldown from the test's own pairing


# ---- --no-auth

def test_no_auth_mode(ctx, events):
    base, _ = ctx(require_auth=False)
    assert call(base, "/api", {"type": "key", "key": "up"})[0] == 200
    assert call(base, "/pair/start")[0] == 400


# ---- changes made from another terminal while the remote is running

def test_make_admin_from_cli_reaches_running_server(two_phones, tmp_path):
    base, h, admin, user = two_phones()
    other = remote.DeviceStore(tmp_path / "devices.json")  # like a second `python remote.py --make-admin`
    other.make_admin("Roommate")
    assert call(base, "/api", {"type": "hello"}, key=user)[1]["role"] == "admin"
    assert call(base, "/admin/devices", key=admin)[0] == 403


def test_running_server_does_not_undo_cli_changes(two_phones, tmp_path):
    base, h, _, user = two_phones()
    remote.DeviceStore(tmp_path / "devices.json").remove("Roommate")  # `--revoke Roommate`
    h.pairing.last_start = -1e9
    pair(base, h, "Third")  # the server saves the file again
    names = [d["name"] for d in remote.DeviceStore(tmp_path / "devices.json").devices]
    assert names == ["Mine", "Third"]
    assert call(base, "/api", {"type": "hello"}, key=user)[0] == 401


# ---- real-world phone behaviour

def test_same_name_phones_get_numbered(ctx):
    base, h = ctx()
    pair(base, h, "iPhone"); h.pairing.last_start = -1e9
    pair(base, h, "iPhone"); h.pairing.last_start = -1e9
    pair(base, h, "iPhone")
    assert [d["name"] for d in h.store.devices] == ["iPhone", "iPhone 2", "iPhone 3"]


def test_phone_hanging_up_mid_request_is_quiet(ctx, capfd):
    import socket, time
    base, _ = ctx()
    port = int(base.rsplit(":", 1)[1])
    for _ in range(3):
        s = socket.create_connection(("127.0.0.1", port))
        # Promise a body, send none, then reset the connection (like a phone going to sleep).
        s.sendall(b"POST /api HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                  b"Content-Length: 50\r\n\r\n")
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
        s.close()
    time.sleep(0.5)
    assert "Traceback" not in capfd.readouterr().err
    assert call(base, "/api", {"type": "hello"})[0] == 401  # still serving
