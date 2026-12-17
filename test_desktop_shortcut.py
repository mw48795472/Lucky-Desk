"""Desktop shortcut migration tests on isolated folders."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import desktop_shortcut as shortcuts


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.desktop = Path(temp.name) / "OneDrive" / "바탕 화면"
        self.desktop.mkdir(parents=True)
        self.local = Path(temp.name) / "내 폴더" / "Luck Bunny"

    def test_icon_sizes(self):
        data = shortcuts.ICON.read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = set()
        for i in range(count):
            w, h, length, start = struct.unpack_from("<BB6xII", data, 6 + i * 16)
            self.assertEqual(w, h)
            self.assertGreater(length, 0)
            self.assertLessEqual(start + length, len(data))
            sizes.add(w or 256)
        self.assertTrue({16, 24, 32, 48, 64, 128, 256} <= sizes)

    def test_ambiguous_or_unrelated(self):
        other = self.desktop / "Desk.url"
        other.touch()
        with self.assertRaises(ValueError):
            shortcuts.select_link(self.desktop)
        first = self.desktop / "Luck Desk - 바로 가기.lnk"
        first.touch()
        self.assertEqual(shortcuts.select_link(self.desktop), first)
        (self.desktop / "LuckyDesk.url").touch()
        with self.assertRaises(ValueError):
            shortcuts.select_link(self.desktop)
        self.assertEqual(shortcuts.select_link(self.desktop, str(first)), first)

    def test_web_target_and_backup(self):
        link = self.desktop / "Lucky Desk · 당첨 분석.url"
        url = "URL=https://lucky-desk.vercel.app/?x=10&ref=%2Fa#insights"
        content = f"[InternetShortcut]\r\n{url}\r\nIconFile=old.ico\r\nIconIndex=12\r\n[Other]\r\nIconFile=keep\r\n"
        link.write_bytes(content.encode("utf-8-sig"))
        updated, backup = shortcuts.update(shortcuts.select_link(self.desktop), self.local)
        self.assertEqual(backup.read_bytes(), content.encode("utf-8-sig"))
        self.assertEqual(updated.name, "Luck Bunny.url")
        self.assertFalse(link.exists())
        icon, = self.local.glob("*.ico")
        self.assertEqual(icon.read_bytes(), shortcuts.ICON.read_bytes())
        new = updated.read_bytes()
        self.assertEqual(new.decode("utf-16"), content.replace("old.ico", str(icon)).replace("Index=12", "Index=0"))
        shortcuts.update(updated, self.local)
        self.assertEqual(updated.read_bytes(), new)

    def test_conflict_and_invalid_url_preserve_original(self):
        link = self.desktop / "Lucky Desk.url"
        link.write_bytes(b"no URL")
        with self.assertRaises(ValueError):
            shortcuts.update(link, self.local)
        self.assertEqual(list(self.desktop.iterdir()), [link])
        other = self.desktop / "Luck Bunny.lnk"
        other.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            shortcuts.update(link, self.local)
        self.assertEqual(other.read_bytes(), b"keep")
        self.assertEqual(link.read_bytes(), b"no URL")

    def test_lnk_failure_preserves_original(self):
        link = self.desktop / "Luck-Desk.lnk"
        link.write_bytes(b"original")
        with patch.object(shortcuts, "set_lnk_icon", side_effect=OSError("save failed")):
            with self.assertRaises(OSError):
                shortcuts.update(link, self.local)
        self.assertEqual(list(self.desktop.iterdir()), [link])
        self.assertEqual(link.read_bytes(), b"original")

    @unittest.skipUnless(sys.platform == "win32", "Windows Shell required")
    def test_windows_shell_link(self):
        link = self.desktop / "Lucky Desk.lnk"
        script = r"""
$ErrorActionPreference = 'Stop'
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($env:TEST_LINK)
$shortcut.TargetPath = $env:ComSpec
$shortcut.Arguments = '/c "START.cmd"'
$shortcut.WorkingDirectory = $env:TEMP
$shortcut.Save()
"""
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                       env={**os.environ, "TEST_LINK": str(link)}, check=True)
        original = link.read_bytes()
        updated, backup = shortcuts.update(link, self.local)
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(updated.name, "Luck Bunny.lnk")
        self.assertNotEqual(updated.read_bytes(), original)
        self.assertFalse(link.exists())
