"""Automated unit tests for SkyPilot Windows desktop copilot."""

from __future__ import annotations

import os
import tempfile
import unittest

from skypilot.memory import TaskMemory
from skypilot.safety import detect_sensitive_action, frame_to_screen, normalize_command_line
from skypilot.windows_control import SPEED_PROFILES, WIN_APP_ALIASES, enum_visible_windows


class TestSafetyAndNormalization(unittest.TestCase):
    def test_detects_sensitive_targets(self):
        self.assertIsNotNone(detect_sensitive_action('click @"Place Order"'))
        self.assertIsNotNone(detect_sensitive_action('click @"Pay now"'))
        self.assertIsNotNone(detect_sensitive_action('click @"Delete permanently"'))
        self.assertIsNotNone(detect_sensitive_action('click @"Send email"'))
        self.assertIsNotNone(detect_sensitive_action('click @"Sign in"'))
        self.assertIsNotNone(detect_sensitive_action("press alt+f4"))
        self.assertIsNotNone(detect_sensitive_action('click @"Don\'t save"'))

    def test_allows_safe_actions(self):
        self.assertIsNone(detect_sensitive_action('open "Chrome"'))
        self.assertIsNone(detect_sensitive_action('click @"Search bar"'))
        self.assertIsNone(detect_sensitive_action("scroll down 6"))
        self.assertIsNone(detect_sensitive_action('type "winter jacket"'))
        self.assertIsNone(detect_sensitive_action("drag 350 400 600 500"))

    def test_normalizes_missing_at_prefix(self):
        self.assertEqual(normalize_command_line('click "Rectangle shape"'), 'click @"Rectangle shape"')
        self.assertEqual(normalize_command_line('double "Chrome icon"'), 'double @"Chrome icon"')
        self.assertEqual(normalize_command_line('drag "Clip 1" "Timeline"'), 'drag @"Clip 1" @"Timeline"')
        self.assertEqual(normalize_command_line('click @"Already prefixed"'), 'click @"Already prefixed"')

    def test_normalizes_scroll_shorthand(self):
        self.assertEqual(normalize_command_line("scroll down 8", 1280, 720), "scroll 640 360 0 -8")
        self.assertEqual(normalize_command_line("scroll up 5", 1280, 720), "scroll 640 360 0 5")
        self.assertEqual(normalize_command_line("scroll down", 1280, 720), "scroll 640 360 0 -6")

    def test_frame_to_screen_scaling(self):
        self.assertEqual(frame_to_screen(640, 360, 1280, 720, 1920, 1080), (960, 540))
        self.assertEqual(frame_to_screen(0, 0, 1280, 720, 1920, 1080), (0, 0))
        self.assertEqual(frame_to_screen(1280, 720, 1280, 720, 1920, 1080), (1920, 1080))


class TestTaskMemory(unittest.TestCase):
    def test_multitask_switch_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tasks.json")
            mem = TaskMemory(path)

            # 1. Start video edit in CapCut
            t1 = mem.start("CapCut", "Make winter promo video", "Added 3 clips to timeline")
            self.assertEqual(t1["status"], "active")

            # 2. Switch to Chrome/YouTube while CapCut continues in background
            t2 = mem.start("Chrome", "Search lofi music on YouTube", "Opened YouTube search")
            self.assertEqual(t2["status"], "active")
            self.assertEqual(mem.find_by_app("CapCut")["status"], "background")

            # 3. Reload from disk (simulates restart) and switch back to CapCut
            mem2 = TaskMemory(path)
            resumed = mem2.switch_to("CapCut")
            self.assertIsNotNone(resumed)
            self.assertEqual(resumed["status"], "active")
            self.assertEqual(resumed["step"], "Added 3 clips to timeline")
            self.assertEqual(mem2.find_by_app("Chrome")["status"], "background")

            # 4. Mark Chrome done
            mem2.mark_done("Chrome")
            self.assertEqual(len(mem2.active_list()), 1)
            self.assertEqual(mem2.active_list()[0]["app"], "CapCut")


class TestWindowsControl(unittest.TestCase):
    def test_app_aliases_and_speed_profiles(self):
        self.assertEqual(WIN_APP_ALIASES["chrome"], "chrome")
        self.assertEqual(WIN_APP_ALIASES["capcut"], "capcut")
        self.assertEqual(WIN_APP_ALIASES["powerpoint"], "powerpnt")
        self.assertIn("fast", SPEED_PROFILES)
        self.assertIn("normal", SPEED_PROFILES)
        self.assertIn("slow", SPEED_PROFILES)

    def test_enum_visible_windows_returns_list(self):
        wins = enum_visible_windows({"SkyPilot"})
        self.assertIsInstance(wins, list)


class TestPopupAndMCPIntegration(unittest.TestCase):
    def test_popup_styles_cover_summary_and_script(self):
        from skypilot.popup import KIND_STYLES

        for kind in ("summary", "script", "code", "notes"):
            self.assertIn(kind, KIND_STYLES)
            self.assertIn("badge", KIND_STYLES[kind])
            self.assertIn("color", KIND_STYLES[kind])

    def test_app_exposes_show_output_tool(self):
        from skypilot.app import SKYPILOT_TOOLS

        names = {t.name for t in SKYPILOT_TOOLS}
        for expected in (
            "show_output",
            "switch_window",
            "windows_feature",
            "task",
            "confirm",
            "organize_folder",
            "set_wake_word",
            "request_user_handoff",
            "set_overlay_style",
            "draw_scene",
        ):
            self.assertIn(expected, names)

    def test_windows_os_mastery_knowledge(self):
        from skypilot.win_knowledge import WINDOWS_OS_MASTERY_GUIDE, WINDOWS_SETTINGS_URIS, run_windows_feature

        for key in ("wifi", "bluetooth", "display", "dark mode", "sound", "storage", "update", "battery", "apps"):
            self.assertIn(key, WINDOWS_SETTINGS_URIS)
        self.assertIn("ctrl+l", WINDOWS_OS_MASTERY_GUIDE)
        bad = run_windows_feature("nonexistent_feature_xyz")
        self.assertFalse(bad["ok"])

    def test_multistep_task_checklist_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = TaskMemory(os.path.join(tmp, "tasks.json"))
            mem.start("Chrome", "Play lofi on YouTube", steps=["Open Chrome", "Go to YouTube", "Search lofi", "Play first video"])
            mem.update("Chrome", completed_step="Open Chrome", step="Going to YouTube")
            digest = mem.pending_digest()
            self.assertEqual(len(digest), 1)
            self.assertNotIn("Open Chrome", digest[0]["remaining_steps"])
            self.assertIn("Play first video", digest[0]["remaining_steps"])

    def test_settings_ui_key_validation(self):
        from skypilot import settings_ui
        from skypilot.settings_ui import has_valid_key, test_provider_connection

        self.assertFalse(has_valid_key({"active_provider": "gemini", "gemini_api_key": ""}))
        self.assertTrue(has_valid_key({"active_provider": "gemini", "gemini_api_key": "test-key"}))
        self.assertFalse(has_valid_key({"active_provider": "openai", "openai_api_key": ""}))
        self.assertTrue(has_valid_key({"active_provider": "openai", "openai_api_key": "sk-test"}))
        self.assertFalse(has_valid_key({"active_provider": "openrouter", "openrouter_api_key": "", "openrouter_model": "openai/gpt-4o"}))
        self.assertTrue(has_valid_key({"active_provider": "openrouter", "openrouter_api_key": "sk-or-1", "openrouter_model": "openai/gpt-4o"}))
        self.assertFalse(has_valid_key({"active_provider": "custom", "custom_base_url": "", "custom_model": ""}))
        self.assertTrue(has_valid_key({"active_provider": "custom", "custom_base_url": "http://localhost:11434/v1", "custom_model": "llava"}))

        ok, msg = test_provider_connection("custom", base_url="", model="")
        self.assertFalse(ok)
        self.assertIn("Base URL", msg)

        # Verify speed & cursor mode persistence + permissions flags
        with tempfile.TemporaryDirectory() as tmp:
            orig_path = settings_ui.SETTINGS_PATH
            orig_dir = settings_ui.DATA_DIR
            try:
                settings_ui.DATA_DIR = tmp
                settings_ui.SETTINGS_PATH = os.path.join(tmp, "skypilot-settings.json")
                settings_ui.save_settings({
                    **settings_ui.DEFAULT_SETTINGS,
                    "gemini_api_key": "demo",
                    "permissions_granted": True,
                })
                settings_ui.update_setting_field("mouse_speed", "fast")
                settings_ui.update_setting_field("cursor_mode", "shared")
                loaded = settings_ui.load_settings()
                self.assertEqual(loaded["mouse_speed"], "fast")
                self.assertEqual(loaded["cursor_mode"], "shared")
                self.assertTrue(loaded["permissions_granted"])
            finally:
                settings_ui.DATA_DIR = orig_dir
                settings_ui.SETTINGS_PATH = orig_path

    def test_updater_protects_user_secrets_and_reads_commit(self):
        from skypilot.updater import PROTECTED_TOP_NAMES, get_local_commit

        for secret in ("model-config.ps1", ".env", "tasks.json", ".venv", "pylibs", "skypilot-settings.json"):
            self.assertIn(secret, PROTECTED_TOP_NAMES)
        sha = get_local_commit()
        self.assertTrue(len(sha) >= 7)

    def test_custom_voice_stt_cascade_and_rms(self):
        from skypilot.voice_stt import pcm_rms, select_stt_backend_label, write_wav_file

        self.assertEqual(pcm_rms(b"\x00\x00" * 100), 0.0)
        self.assertGreater(pcm_rms(b"\x00\x20" * 100), 1000.0)
        self.assertEqual(select_stt_backend_label({"gemini_api_key": "k"}), "Gemini STT")
        self.assertEqual(select_stt_backend_label({"gemini_api_key": "", "openai_api_key": "k"}), "OpenAI Whisper")
        # Even with zero cloud STT keys, falls back to free offline Windows Speech!
        orig_g, orig_o = os.environ.pop("GEMINI_API_KEY", None), os.environ.pop("OPENAI_API_KEY", None)
        try:
            self.assertEqual(select_stt_backend_label({"gemini_api_key": "", "openai_api_key": ""}), "Windows Offline Speech")
        finally:
            if orig_g is not None:
                os.environ["GEMINI_API_KEY"] = orig_g
            if orig_o is not None:
                os.environ["OPENAI_API_KEY"] = orig_o

        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "t.wav")
            write_wav_file(wav, b"\x00\x00" * 800, 16000)
            self.assertGreater(os.path.getsize(wav), 1600)

    def test_hard_guardrails_block_bank_and_captcha(self):
        from skypilot.safety import detect_hard_blocked_action

        self.assertIsNotNone(detect_hard_blocked_action('type "my bank password"'))
        self.assertIsNotNone(detect_hard_blocked_action("execute bank transfer"))
        self.assertIsNotNone(detect_hard_blocked_action("bypass captcha"))
        self.assertIsNone(detect_hard_blocked_action('open "Chrome"'))

    def test_overlay_color_resolution(self):
        from skypilot.overlay import resolve_color

        self.assertEqual(resolve_color("red", "#fff"), "#ef4444")
        self.assertEqual(resolve_color("CYAN", "#fff"), "#38bdf8")
        self.assertEqual(resolve_color("#123456", "#fff"), "#123456")

    def test_folder_organizer_and_undo(self):
        from skypilot.organizer import organize_folder, undo_last_organize

        with tempfile.TemporaryDirectory() as tmp:
            undo_log = os.path.join(tmp, "undo.json")
            target = os.path.join(tmp, "Downloads")
            os.makedirs(target)
            for fname in ("photo.png", "clip.mp4", "report.pdf", "setup.exe", "script.py"):
                with open(os.path.join(target, fname), "w", encoding="utf-8") as f:
                    f.write("demo")

            res = organize_folder(target, undo_log_path=undo_log)
            self.assertTrue(res["ok"])
            self.assertEqual(res["moved_count"], 5)
            self.assertTrue(os.path.exists(os.path.join(target, "Images", "photo.png")))
            self.assertTrue(os.path.exists(os.path.join(target, "Videos", "clip.mp4")))
            self.assertTrue(os.path.exists(os.path.join(target, "Documents", "report.pdf")))
            self.assertTrue(os.path.exists(os.path.join(target, "Installers", "setup.exe")))
            self.assertTrue(os.path.exists(os.path.join(target, "Code", "script.py")))

            undone = undo_last_organize(undo_log)
            self.assertTrue(undone["ok"])
            self.assertEqual(undone["restored_count"], 5)
            self.assertTrue(os.path.exists(os.path.join(target, "photo.png")))

    def test_mcp_server_registers_all_skydive_tools(self):
        from skypilot.mcp_server import mcp

        tool_names = set(mcp._tool_manager._tools.keys())
        expected = {
            "skypilot_launch_realtime_hud",
            "skypilot_capture_screen",
            "skypilot_navigate_os",
            "skypilot_windows",
            "skypilot_windows_feature",
            "skypilot_tasks",
            "skypilot_organize_folder",
            "skypilot_show_popup",
        }
        self.assertTrue(expected.issubset(tool_names), f"Missing MCP tools: {expected - tool_names}")


if __name__ == "__main__":
    unittest.main()
