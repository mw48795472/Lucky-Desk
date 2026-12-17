"""Update one existing Windows desktop shortcut without launching its target."""
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ICON = Path(__file__).resolve().parent / "static" / "luck-bunny.ico"
BRAND = "Luck Bunny"
NAMES = re.compile(r"luck(?:y?[ _-]*desk|[ _-]*bunny)(?:\s*·\s*(?:나의 경품 대시보드|당첨 분석))?"
                   r"(?:\s*-\s*(?:바로\s*가기|shortcut))?", re.IGNORECASE)


def desktop_folder():
    # CSIDL_DESKTOPDIRECTORY follows a redirected Desktop (including OneDrive).
    folder = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, folder) or not folder.value:
        raise OSError("Windows 바탕화면 경로를 확인할 수 없습니다.")
    return Path(folder.value)


def select_link(desktop, selected=""):
    if selected:
        link = Path(selected).absolute()
        if link.is_file() and link.suffix.lower() in (".lnk", ".url") and not link.is_symlink():
            return link
        raise ValueError("기존 .lnk 또는 .url 바로가기 하나를 선택하세요.")
    links = [f for f in desktop.iterdir() if f.suffix.lower() in (".lnk", ".url")
             and NAMES.fullmatch(f.stem) and f.is_file() and not f.is_symlink()]
    if len(links) != 1:
        raise ValueError(f"바탕화면에서 바로가기 {len(links)}개를 찾았습니다. "
                         "수정할 바로가기 하나를 UPDATE_SHORTCUT.cmd 위에 끌어 놓으세요.")
    return links[0]


def set_lnk_icon(link, icon):
    # Keep user paths out of PowerShell source. Edit only IconLocation on the staged copy.
    script = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$original = $shell.CreateShortcut($env:BUNNY_LINK)
if (!$original.TargetPath) { throw 'Missing shortcut target' }
$shortcut = $shell.CreateShortcut($env:BUNNY_LINK)
$shortcut.IconLocation = $env:BUNNY_ICON + ',0'
$shortcut.Save()
$saved = $shell.CreateShortcut($env:BUNNY_LINK)
foreach ($key in 'TargetPath','Arguments','WorkingDirectory','Hotkey','WindowStyle','Description') {
    if ($saved.$key -cne $original.$key) { throw "Shortcut changed: $key" }
}
if (($saved.IconLocation -replace ',\s*0$', '') -ne $env:BUNNY_ICON) { throw 'Icon was not saved' }
"""
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
                   env={**os.environ, "BUNNY_LINK": str(link), "BUNNY_ICON": str(icon)},
                   check=True, timeout=30)


def set_url_icon(link, icon):
    raw = link.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("mbcs")
    # Keep the exact URL (including fragment and query) and any other property sections.
    lines = text.splitlines()
    start = next((i + 1 for i, s in enumerate(lines) if s.strip().lower() == "[internetshortcut]"), None)
    if start is None:
        raise ValueError("인터넷 바로가기 형식을 확인할 수 없습니다.")
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    section = [s for s in lines[start:end] if not re.match(r"(?i)^\s*icon(file|index)\s*=", s)]
    if not any(re.match(r"(?i)^\s*url\s*=\s*\S", s) for s in section):
        raise ValueError("바로가기에 웹 주소가 없습니다.")
    lines[start:end] = [*section, f"IconFile={icon}", "IconIndex=0"]
    link.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-16"))


def update(link, local):
    destination = link.with_name(BRAND + link.suffix)
    for ext in (".lnk", ".url"):
        other = destination.with_suffix(ext)
        if other != link and other.exists():
            raise FileExistsError(f"{other.name} 파일이 이미 있어 덮어쓰지 않았습니다.")
    # The shortcut must still work after the downloaded updater is removed.
    local.mkdir(parents=True, exist_ok=True)
    data = ICON.read_bytes()
    icon = local / f"bunny-{sha256(data).hexdigest()[:12]}.ico"
    if not icon.exists():
        with icon.open("xb") as output:
            output.write(data)
    if icon.read_bytes() != data:
        raise OSError("토끼 아이콘을 저장하지 못했습니다.")
    backup = Path(tempfile.mkdtemp(prefix="backup-", dir=local)) / link.name
    shutil.copy2(link, backup)
    # Stage beside the original so relative targets resolve from the same directory.
    with tempfile.NamedTemporaryFile(dir=link.parent, suffix=link.suffix, delete=False) as f:
        staged = Path(f.name)
    try:
        shutil.copyfile(backup, staged)
        if link.suffix.lower() == ".lnk":
            set_lnk_icon(staged, icon)
        else:
            set_url_icon(staged, icon)
        if link.read_bytes() != backup.read_bytes():
            raise OSError("작업 중에 원본이 변경되어 중단했습니다.")
        if link != destination:
            link.rename(destination)  # Windows refuses an existing destination.
        try:
            staged.replace(destination)
        except OSError:
            if link != destination:
                destination.rename(link)
            raise
    finally:
        staged.unlink(missing_ok=True)
    return destination, backup


def main(args):
    if sys.platform != "win32":
        raise OSError("Windows PC에서 실행하세요.")
    if len(args) > 1:
        raise ValueError("수정할 바로가기 하나만 선택하세요.")
    link = select_link(desktop_folder(), *args)
    destination, backup = update(link, Path(os.environ["LOCALAPPDATA"]) / BRAND)
    ctypes.windll.shell32.SHChangeNotify(0x2000, 5, str(destination), None)  # UPDATEITEM, PATHW
    print(f"바로가기를 변경했습니다. {destination}\n원본 백업은 {backup}에 있습니다.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("바로가기를 변경하지 못했습니다.", exc)
        sys.exit(1)
