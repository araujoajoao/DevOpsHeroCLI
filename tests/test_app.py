"""Unit and integration tests for DevOpsHeroCLI Textual App (TUI)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from devopsherocli.app import DevOpsHeroApp
from devopsherocli.models import UserProgress


class TestDevOpsHeroAppTUI(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_file = Path(self.tmp_dir.name) / "progress.json"

    async def asyncTearDown(self):
        self.tmp_dir.cleanup()

    async def test_app_mount_and_initial_state(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            self.assertIsNotNone(app.current_mission)
            self.assertEqual(app.current_mission.id, "linux-01")
            self.assertFalse(app.show_tip)
            self.assertFalse(app.show_solution)

    async def test_app_execute_command_via_input(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            # Submit command 'ls'
            await pilot.press("l", "s", "enter")
            await pilot.pause()
            self.assertTrue(len(app.progress.command_history) >= 1)
            self.assertEqual(app.progress.command_history[-1], "ls")

    async def test_app_action_tip_and_solution(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            # Press F3 (tip)
            await pilot.press("f3")
            await pilot.pause()
            self.assertTrue(app.show_tip)
            self.assertEqual(app.tips_used, 1)

            # Press F4 (solution)
            await pilot.press("f4")
            await pilot.pause()
            self.assertTrue(app.show_solution)
            self.assertTrue(app.solution_used)
            self.assertEqual(app.progress.streak, 0)

    async def test_app_action_reset_lab(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            app.tips_used = 3
            app.solution_used = True
            await pilot.press("f5")
            await pilot.pause()
            self.assertEqual(app.tips_used, 0)
            self.assertFalse(app.solution_used)

    async def test_app_completes_mission_and_advances(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            init_xp = app.progress.xp
            # Mission linux-01 solution is 'pwd'
            await pilot.press("p", "w", "d", "enter")
            await pilot.pause()
            self.assertGreater(app.progress.xp, init_xp)
            self.assertIn("linux-01", app.progress.completed_missions)

    async def test_app_markup_escape_safety(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            # Test that brackets or unclosed tags do not crash the RichLog
            for dangerous_cmd in ["echo [/]", "cat [foo", "echo [bold red]"]:
                for char in dangerous_cmd:
                    await pilot.press(char)
                await pilot.press("enter")
                await pilot.pause()
            self.assertTrue(app.is_running)

    async def test_app_powershell_easter_egg_mode(self):
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {"DEVOPSHERO_SHELL": "powershell"}):
            app = DevOpsHeroApp()
            app.progress = UserProgress(storage_path=self.storage_file)
            app.show_start_picker = False
            async with app.run_test() as pilot:
                await pilot.pause()
                tab_label = app.query_one("#lbl-term-tab-title")
                status_badge = app.query_one("#lbl-term-status-badge")
                self.assertIn("pwsh", str(tab_label.render()))
                self.assertIn("PowerShell", str(status_badge.render()))
                self.assertTrue(app.is_running)

    async def test_app_mouse_clicks_and_navigation(self):
        from textual.widgets import Label
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.progress.xp = 1000  # git needs 600 XP; locked tracks are refused
        app.show_start_picker = False
        async with app.run_test(size=(120, 35)) as pilot:
            await pilot.pause()

            # Click track in sidebar
            await pilot.click("#nav-track-git")
            await pilot.pause()
            self.assertEqual(app.progress.current_track_id, "git")

            # Click tip action pill in sidebar
            await pilot.click("#btn-sidebar-tip")
            await pilot.pause()
            self.assertTrue(app.show_tip)

            # Click solution action pill in sidebar
            await pilot.click("#btn-sidebar-solution")
            await pilot.pause()
            self.assertTrue(app.solution_used)

            # Click console home in sidebar
            await pilot.click("#nav-console-home")
            await pilot.pause()
            self.assertEqual(app.current_view, "console_home")

            # Click terminal lab in sidebar
            await pilot.click("#nav-terminal-lab")
            await pilot.pause()
            self.assertEqual(app.current_view, "terminal_lab")

            # Click first mission in tree
            tree = app.query_one("#box-missions-list")
            lbl = tree.query(Label).first()
            await pilot.click(lbl)
            await pilot.pause()
            self.assertTrue(app.is_running)

            # Click prompt focuses terminal input
            await pilot.click("#term-prompt")
            await pilot.pause()
            self.assertTrue(app.query_one("#term-input").has_focus)




class TestStartPicker(unittest.IsolatedAsyncioTestCase):
    """The "Por onde começar" picker opens on launch and starts the chosen track."""

    async def asyncSetUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.storage_file = Path(self.tmp_dir.name) / "progress.json"

    async def asyncTearDown(self):
        self.tmp_dir.cleanup()

    async def test_picker_opens_on_launch_and_enter_starts_current_track(self):
        from devopsherocli.app import TracksModal

        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        async with app.run_test() as pilot:
            await pilot.pause()
            self.assertIsInstance(app.screen, TracksModal)
            await pilot.press("enter")
            await pilot.pause()
            self.assertNotIsInstance(app.screen, TracksModal)
            self.assertEqual(app.progress.current_track_id, "linux")
            self.assertEqual(app.current_mission.id, "linux-01")

    async def test_picker_escape_closes_and_ctrl_t_reopens(self):
        from devopsherocli.app import TracksModal

        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            self.assertNotIsInstance(app.screen, TracksModal)
            await pilot.press("ctrl+t")
            await pilot.pause()
            self.assertIsInstance(app.screen, TracksModal)

    async def test_switching_track_clears_previous_briefing(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.progress.xp = 100000  # unlock every track
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            app._on_track_picked(("git", "git_01"))
            app._on_track_picked(("docker", "docker-01"))
            await pilot.pause()
            log_text = " ".join(" ".join(str(line.text) for line in app.query_one("#term-output-log").lines).split())
            self.assertIn("Docker & Contêineres", log_text)
            self.assertNotIn("Git Controle", log_text)

    async def test_number_key_picks_unlocked_track_and_ignores_locked(self):
        from devopsherocli.app import TracksModal

        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("3")  # git: locked at 0 XP
            await pilot.pause()
            self.assertIsInstance(app.screen, TracksModal)
            self.assertEqual(app.progress.current_track_id, "linux")
            await pilot.press("1")
            await pilot.pause()
            self.assertNotIsInstance(app.screen, TracksModal)
            self.assertEqual(app.current_mission.id, "linux-01")

    async def test_sidebar_cannot_open_locked_track(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            self.assertFalse(app.start_track("datadog"))
            app.select_track_by_id("datadog")
            await pilot.pause()
            self.assertEqual(app.progress.current_track_id, "linux")

    async def test_every_track_switch_resets_the_lab(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.progress.xp = 100000
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            app.state.linux.cwd = "/tmp"
            app.select_track_by_id("docker")  # sidebar / header pill path
            await pilot.pause()
            self.assertEqual(app.state.linux.cwd, "/home/devops")

    async def test_track_switch_cancels_pending_auto_advance(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.progress.xp = 100000
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p", "w", "d", "enter")  # completes linux-01, arms the 2.2s timer
            await pilot.pause()
            self.assertIsNotNone(app._advance_timer)
            app._on_track_picked(("docker", "docker-01"))
            await pilot.pause(3.0)
            self.assertEqual(app.current_mission.id, "docker-01")

    # GitHub runners ship pwsh and set POWERSHELL_DISTRIBUTION_CHANNEL; the layout check
    # must not depend on the host shell (the PowerShell notice has its own test).
    @mock.patch("devopsherocli.app.is_powershell", return_value=False)
    async def test_briefing_follows_numbered_layout_and_prompt_is_line_5(self, _ps):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            lines = [str(line.text).strip() for line in app.query_one("#term-output-log").lines]
            text = " ".join(" ".join(lines).split())
            # nothing above line 1, nothing after the blank line 4 (long lines may wrap)
            self.assertTrue(text.startswith("1 // DevOpsHero Lab"))
            self.assertEqual(lines[-1], "4")
            self.assertLess(text.index("2 // Objetivo:"), text.index("3 // Cenário:"))
            self.assertIn("5", str(app.query_one("#term-prompt").render()).split()[0])


    async def test_completing_a_mission_advances_to_the_next_in_order(self):
        app = DevOpsHeroApp()
        app.progress = UserProgress(storage_path=self.storage_file)
        app.show_start_picker = False
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("p", "w", "d", "enter")
            await pilot.pause(3.0)
            self.assertEqual(app.current_mission.id, "linux-02")


if __name__ == "__main__":
    unittest.main()
