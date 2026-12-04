"""desktop/goalboard_mirror.py: the commands it builds (no network, no window)."""
import argparse
import importlib.util
import socket
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("goalboard_mirror", ROOT / "desktop" / "goalboard_mirror.py")
mirror = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirror)

ARGS = argparse.Namespace(host="kiosk@goalboard", identity="/nonexistent/key", remote_port=8080,
                          query="", browser="/usr/bin/true")


def test_tunnel_is_loopback_to_loopback_and_never_prompts():
    cmd = mirror.ssh_command(ARGS, 18608)
    assert cmd[0] == "ssh" and cmd[-1] == "kiosk@goalboard" and "-N" in cmd
    assert cmd[cmd.index("-L") + 1] == "127.0.0.1:18608:127.0.0.1:8080"
    for opt in ("BatchMode=yes", "IdentitiesOnly=yes", "ExitOnForwardFailure=yes"):
        assert opt in cmd
    assert "-i" not in cmd                      # a missing key file is left to ssh's defaults


def test_window_is_an_app_window_with_its_own_profile(tmp_path):
    cmd = mirror.browser_command(ARGS, 18608, tmp_path)
    assert cmd[1] == "--app=http://127.0.0.1:18608/?desk=1"
    assert f"--user-data-dir={tmp_path}" in cmd
    extra = argparse.Namespace(**{**vars(ARGS), "query": "?theme=dim"})
    assert mirror.browser_command(extra, 1, tmp_path)[1].endswith("/?desk=1&theme=dim")


def test_free_port_skips_a_taken_one():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        taken = s.getsockname()[1]
        got = mirror.free_port(taken)
    assert got != taken and 0 < got < 65536


def test_desk_mode_is_in_step_between_app_and_mockup():
    for tree in ("eink/webui", "design/touch"):
        assert "html.desk body { cursor: default; }" in (ROOT / tree / "css/app.css").read_text()
        assert 'classList.add("desk")' in (ROOT / tree / "js/app.js").read_text()
