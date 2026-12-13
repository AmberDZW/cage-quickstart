import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cloud
import quickstart
from agent import (
    CHECKS,
    LIGHT_HOME,
    Agent,
    Problem,
    configure,
    configure_proxy,
    report,
    validate,
)


def status():
    checks = [{"id": name, "state": "passed", "critical": True} for name in CHECKS]
    return {
        "vm_running": True,
        "ready": True,
        "network_open": True,
        "network_paused": False,
        "safety": {"report": {"checks": checks}},
    }


class SetupTests(unittest.TestCase):
    def test_initial_configuration_and_second_run(self):
        data = {
            "account.status": {"exists": True, "unlocked": True},
            "status": {"vm_running": False, "network_paused": True},
            "initialization.status": {"required": True},
            "proxy.status": {"sources": []},
            "browser.preferences.get": {"browser_home_url": "https://www.bing.com/"},
            "resources.get": {},
            "claude-accounts.get": {"accounts": []},
        }
        writes = []

        def call(name, args=None, wait=0):
            if name in data:
                return data[name]
            writes.append(name)
            if name == "proxy.import":
                data["proxy.status"]["sources"] = [
                    {"nodes": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]}
                ]
            elif name == "proxy.select":
                self.assertEqual(args, {"node_id": "b"})
                data["proxy.status"]["selected"] = "b"
            elif name == "browser.preferences.set":
                self.assertEqual(args["browser_home_url"], LIGHT_HOME)
                data["browser.preferences.get"] = args
            elif name == "environment.start":
                data["status"] = status()
            elif name == "initialization.set":
                data["initialization.status"]["required"] = False
            else:
                self.fail(name)
            return {}

        agent = Mock(call=call)
        with (
            patch("agent.secret", return_value="fake-node"),
            patch("builtins.input", return_value="2"),
        ):
            configure(agent)
            configure(agent)
        self.assertEqual(
            writes,
            [
                "browser.preferences.set",
                "proxy.import",
                "proxy.select",
                "environment.start",
                "initialization.set",
            ],
        )

    def test_dont_touch_existing_pause_or_running_job(self):
        for state in (
            {"network_paused": True, "vm_running": True},
            {"job": {"running": True}},
        ):
            fake = Mock()
            fake.call.side_effect = [
                {"exists": True, "unlocked": True},
                {"unlocked": True},
                state,
                {"required": False},
            ]
            with self.assertRaises(Problem):
                configure(fake)
            self.assertEqual(fake.call.call_count, 4)

    def test_existing_stopped_and_paused_route_is_preserved(self):
        fake = Mock()
        fake.call.side_effect = [
            {"exists": True, "unlocked": True},
            {"unlocked": True},
            {"network_paused": True},
            {"required": False},
            {"selected": "prev"},
        ]
        with self.assertRaisesRegex(Problem, "暂停"):
            configure(fake)
        self.assertEqual(fake.call.call_count, 5)

    def test_cloud_unconfigured_is_paused_before_first_selection(self):
        fake = Mock()
        fake.call.side_effect = [
            {"exists": True, "unlocked": True},
            {"unlocked": True},
            {"network_paused": True},
            {"required": False},
            {"selected": ""},
            {"browser_home_url": LIGHT_HOME},
            {"selected": "", "sources": []},
        ]
        with (
            patch("agent.secret", return_value=""),
            self.assertRaisesRegex(Problem, "未提供代理"),
        ):
            configure(fake)
        self.assertEqual(fake.call.call_count, 7)

    def test_no_auto_selection(self):
        fake = Mock()
        fake.call.return_value = {"sources": [{"nodes": [{"id": "A", "name": "node"}]}]}
        with patch("builtins.input", return_value=""), self.assertRaises(Problem):
            configure_proxy(fake)
        fake.call.assert_called_once_with("proxy.status")

    def test_do_not_replace_selected_route(self):
        fake = Mock()
        fake.call.return_value = {"selected": "A", "route": ["B", "A"]}
        configure_proxy(fake)
        fake.call.assert_called_once_with("proxy.status")

    def test_status_must_be_live_and_complete(self):
        self.assertTrue(validate(status())[0])
        for changes in (
            {"network_paused": True},
            {"network_open": False},
            {"vm_running": False},
            {"account_locked": True},
            {"safety": {}},
        ):
            self.assertFalse(validate({**status(), **changes})[0])
        for field in CHECKS:
            s = status()
            next(c for c in s["safety"]["report"]["checks"] if c["id"] == field)[
                "state"
            ] = "unknown"
            self.assertFalse(validate(s)[0])
        s = status()
        s["safety"]["report"]["checks"].append(
            {"critical": True, "id": "new", "state": "failed"}
        )
        self.assertFalse(validate(s)[0])

    def test_new_install_has_no_account(self):
        fake = Mock()
        fake.call.return_value = {"exists": False, "unlocked": False}
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertFalse(report(fake))
            self.assertIn("configure", out.getvalue())
        fake.call.assert_called_once_with("account.status")

    def test_no_routing_details_in_network_error(self):
        fake = Mock()
        fake.call.side_effect = [
            {"exists": True, "unlocked": True},
            {"network_error": "代理出口失败 SOME-SECRET", "network_open": False},
        ]
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertFalse(report(fake))
            self.assertIn("网络与代理", out.getvalue())
            self.assertNotIn("SOME-SECRET", out.getvalue())

    def test_account_status_independent_of_scheduling(self):
        fake = Mock()
        fake.call.side_effect = [
            {"exists": True, "unlocked": True},
            status(),
            {},
            {"accounts": [{"status": "ready", "enabled": False}]},
        ]
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertTrue(report(fake))
            self.assertIn("账号 1 个", out.getvalue())

    def test_desktop_local_and_wrong_runtime_refused(self):
        for mode, kind in (("local", "lima"), ("remote", "lima"), ("remote", None)):
            fake = Agent("test")
            fake.call = Mock(
                return_value={
                    "mode": mode,
                    "connection_id": "x",
                    "connection": {
                        "state": "connected",
                        "manifest": {"platform": "linux", "runtime": kind},
                    },
                }
            )
            with self.assertRaises(Problem):
                fake.select_desktop(True)
            self.assertEqual(fake.connection, "")

    @patch("subprocess.run")
    def test_connection_pinned_and_secrets_only_on_stdin(self, run):
        def reply(data):
            return subprocess.CompletedProcess(
                [],
                0,
                json.dumps(
                    {"status": "completed", "protocol": 1, "data": data}
                ).encode(),
            )

        run.side_effect = [
            reply(
                {
                    "mode": "remote",
                    "connection_id": "gen-42",
                    "connection": {
                        "state": "connected",
                        "manifest": {"platform": "linux", "runtime": "container"},
                    },
                }
            ),
            reply({}),
        ]
        agent = Agent("cage")
        agent.select_desktop(True)
        agent.call("proxy.import", {"content": "hidden-value"}, wait=120)
        args, kwargs = run.call_args
        self.assertIn("selected", args[0])
        self.assertIn("gen-42", args[0])
        self.assertNotIn("hidden-value", str(args))
        self.assertIn(b"hidden-value", kwargs["input"])

    @patch("subprocess.run")
    def test_error_redaction_and_no_retry(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            1,
            json.dumps(
                {
                    "protocol": 1,
                    "status": "error",
                    "error": {
                        "code": "request_rejected",
                        "message": "sensitive test text",
                    },
                }
            ).encode(),
        )
        with self.assertRaises(Problem) as caught:
            Agent("cage").call("proxy.import", {"content": "sensitive test text"})
        self.assertNotIn("sensitive", str(caught.exception))
        self.assertEqual(run.call_count, 1)

    def test_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            box = Path(directory)
            (box / cloud.PAYLOAD).write_bytes(b"wrong kit")
            with self.assertRaisesRegex(Problem, "校验失败"):
                cloud.verify(box)

    @patch("sys.platform", "linux")
    @patch("os.getuid", return_value=1000, create=True)
    def test_unrelated_profile_refused(self, _uid):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            config.write_text("untouched")
            with self.assertRaises(Problem):
                cloud.location(Path(directory))
            self.assertEqual(config.read_text(), "untouched")

    def test_api_requires_tty(self):
        with (
            patch("quickstart.server") as server,
            patch("sys.stdin.isatty", return_value=False),
        ):
            with self.assertRaises(Problem):
                quickstart.main(["api"])
            server.return_value.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
