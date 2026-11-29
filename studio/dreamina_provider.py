"""Dreamina CLI (Seedance) Video Hook Provider for Storyboard AI Studio Pro.

Bundles and runs the official `dreamina-canvas` CLI inside the project
(`studio/bin/dreamina-canvas.exe`) with isolated per-project profile storage
(`studio/dreamina_accounts/`), multi-account rotation, and Web UI helpers.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional
import webbrowser


_STUDIO_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _STUDIO_DIR.parent
PROJECT_CLI_PATH = _STUDIO_DIR / "bin" / ("dreamina-canvas.exe" if os.name == "nt" else "dreamina-canvas")
PROFILES_ROOT_DIR = _PROJECT_ROOT / "profiles"
DREAMINA_ACCOUNTS_DIR = PROFILES_ROOT_DIR / "dreamina_accounts"
ACTIVE_PROFILE_FILE = DREAMINA_ACCOUNTS_DIR / "active_profile.json"

_PENDING_AUTH_LOCK = threading.Lock()
_PENDING_AUTH_WAITERS: Dict[str, Dict[str, Any]] = {}
_LOGIN_CHROME_PIDS: Dict[str, int] = {}


def _cli_env() -> Dict[str, str]:
    """Build subprocess environment isolating Dreamina profiles inside the project."""
    DREAMINA_ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["APPDATA"] = str(DREAMINA_ACCOUNTS_DIR)
    env["XDG_CONFIG_HOME"] = str(DREAMINA_ACCOUNTS_DIR)
    return env


def find_dreamina_cli() -> Optional[str]:
    """Locate dreamina-canvas executable (project-bundled binary first)."""
    if PROJECT_CLI_PATH.is_file():
        return str(PROJECT_CLI_PATH)
    env_bin = os.environ.get("DREAMINA_CANVAS_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    on_path = shutil.which("dreamina-canvas") or shutil.which("dreamina-canvas.exe")
    if on_path:
        return on_path
    user_bin = Path.home() / "bin" / ("dreamina-canvas.exe" if os.name == "nt" else "dreamina-canvas")
    if user_bin.is_file():
        return str(user_bin)
    return None


def _get_active_profile() -> str:
    try:
        if ACTIVE_PROFILE_FILE.is_file():
            data = json.loads(ACTIVE_PROFILE_FILE.read_text(encoding="utf-8"))
            prof = str(data.get("active_profile") or "").strip()
            if prof:
                return prof
    except Exception:
        pass
    return "default"


def _set_active_profile(profile: str) -> str:
    DREAMINA_ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    prof = re.sub(r"[^a-zA-Z0-9_-]", "", str(profile or "default").strip()) or "default"
    ACTIVE_PROFILE_FILE.write_text(json.dumps({"active_profile": prof}, ensure_ascii=False, indent=2), encoding="utf-8")
    return prof


def list_dreamina_profiles() -> List[str]:
    """Discover configured Dreamina CLI profile names inside project storage."""
    profiles: List[str] = ["default"]
    roots = [
        DREAMINA_ACCOUNTS_DIR / "dreamina-canvas" / "contexts" / "v2",
    ]
    pattern = re.compile(r"^dreamina_canvas_\d+_[a-z]+_\d+_(.+)$")
    for root in roots:
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir()):
            if not entry.is_dir():
                continue
            m = pattern.match(entry.name)
            if m:
                prof = m.group(1).strip()
                if prof and prof not in profiles:
                    profiles.append(prof)
    active = _get_active_profile()
    if active and active not in profiles:
        profiles.append(active)
    with _PENDING_AUTH_LOCK:
        for prof in _PENDING_AUTH_WAITERS.keys():
            if prof and prof not in profiles:
                profiles.append(prof)
    return profiles


def _run_cli(args: list[str], timeout: int = 30, profile: Optional[str] = None) -> Dict[str, Any]:
    cli = find_dreamina_cli()
    if not cli:
        return {"ok": False, "error": "DREAMINA_CLI_NOT_INSTALLED"}
    prof_args = ["--profile", str(profile)] if profile and str(profile) != "default" else []
    cmd = [cli, "--format", "json", "--non-interactive", *prof_args, *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=_cli_env(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        raw = (proc.stdout or "").strip() or (proc.stderr or "").strip()
        for line in reversed(raw.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                return json.loads(line)
        return {"ok": proc.returncode == 0, "raw": raw}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "DREAMINA_CLI_TIMEOUT"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_dreamina_status(profile: Optional[str] = None) -> Dict[str, Any]:
    """Return installation, login, and available credit status for a profile."""
    cli = find_dreamina_cli()
    prof_name = str(profile or _get_active_profile() or "default")
    if not cli:
        return {"installed": False, "profile": prof_name, "logged_in": False, "credits": 0}
    st = _run_cli(["auth", "status"], timeout=12, profile=prof_name)
    logged_in = bool(st.get("ok") and (st.get("data") or {}).get("loggedIn"))
    if not logged_in:
        return {"installed": True, "cli": cli, "profile": prof_name, "logged_in": False, "credits": 0}
    acc = _run_cli(["auth", "account"], timeout=15, profile=prof_name)
    data = acc.get("data") or {}
    try:
        credits = int(float(data.get("availableCredits") or 0))
    except Exception:
        credits = 0
    return {
        "installed": True,
        "cli": cli,
        "profile": prof_name,
        "logged_in": True,
        "display_name": str(data.get("displayName") or ""),
        "credits": credits,
    }


def get_all_dreamina_accounts() -> List[Dict[str, Any]]:
    """Return status for all discovered Dreamina CLI profiles."""
    if not find_dreamina_cli():
        return []
    return [get_dreamina_status(profile=p) for p in list_dreamina_profiles()]


def get_dreamina_ui_status() -> Dict[str, Any]:
    """Return formatted Dreamina CLI status payload for Settings UI."""
    cli = find_dreamina_cli()
    if not cli:
        return {
            "installed": False,
            "logged_in": False,
            "logged_in_count": 0,
            "total_credits": 0,
            "active_profile": "default",
            "badge": "Chưa cài CLI",
            "status_text": "Chưa tìm thấy dreamina-canvas trong studio/bin",
            "accounts": [],
        }

    accounts_raw = get_all_dreamina_accounts()
    active = _get_active_profile()
    logged_in_accs = [a for a in accounts_raw if a.get("logged_in")]
    total_credits = sum(int(a.get("credits") or 0) for a in logged_in_accs)

    ui_accounts = []
    for a in accounts_raw:
        prof = str(a.get("profile") or "default")
        disp = str(a.get("display_name") or "").strip()
        cr = int(a.get("credits") or 0)
        is_in = bool(a.get("logged_in"))
        label = f"{disp or prof} ({cr} cr)" if is_in else f"{prof} (Chưa đăng nhập)"
        ui_accounts.append({
            "id": prof,
            "profile": prof,
            "display_name": disp,
            "label": label,
            "logged_in": is_in,
            "credits": cr,
        })

    n_in = len(logged_in_accs)
    if n_in > 0:
        badge = f"{n_in} TK • {total_credits}cr"
        status_text = f"Sẵn sàng ({n_in} TK, tổng {total_credits} credits)"
    else:
        badge = "Chưa đăng nhập"
        status_text = "Chưa đăng nhập tài khoản Dreamina"

    with _PENDING_AUTH_LOCK:
        pending = _PENDING_AUTH_WAITERS.get(active)
        pending_info = dict(pending) if pending else None

    return {
        "installed": True,
        "cli": cli,
        "logged_in": n_in > 0,
        "logged_in_count": n_in,
        "total_credits": total_credits,
        "active_profile": active,
        "badge": badge,
        "status_text": status_text,
        "accounts": ui_accounts,
        "pending_auth": pending_info,
    }


def _close_login_chrome(profile: str) -> None:
    """Close the temporary Chrome window opened for Dreamina OAuth login."""
    with _PENDING_AUTH_LOCK:
        pid = _LOGIN_CHROME_PIDS.pop(profile, 0)
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            )
        else:
            os.kill(pid, 15)
    except Exception:
        pass


def _spawn_auth_wait(profile: str, device_code: str, verification_url: str, user_code: str) -> None:
    def _worker() -> None:
        try:
            res = _run_cli(
                ["auth", "wait", "--device-code", device_code, "--timeout", "10m"],
                timeout=620,
                profile=profile,
            )
            if res.get("ok"):
                time.sleep(1.5)
                _close_login_chrome(profile)
        finally:
            with _PENDING_AUTH_LOCK:
                _PENDING_AUTH_WAITERS.pop(profile, None)

    with _PENDING_AUTH_LOCK:
        _PENDING_AUTH_WAITERS[profile] = {
            "profile": profile,
            "verification_url": verification_url,
            "user_code": user_code,
            "started_at": time.time(),
        }
    t = threading.Thread(target=_worker, daemon=True, name=f"dreamina-auth-{profile}")
    t.start()


def _find_chrome_exe() -> Optional[str]:
    """Locate Google Chrome executable on Windows/macOS/Linux."""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"D:\Program Files\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
    ]
    for p in candidates:
        if p and Path(p).is_file():
            return p
    return shutil.which("chrome") or shutil.which("google-chrome")


def _open_chrome_for_auth(verify_url: str, profile: str) -> bool:
    """Open an isolated visible Chrome window for Dreamina OAuth login."""
    chrome = _find_chrome_exe()
    if chrome:
        chrome_dir = PROFILES_ROOT_DIR / f"dreamina_chrome_{profile}"
        chrome_dir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.Popen(
                [
                    chrome,
                    f"--user-data-dir={chrome_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-session-crashed-bubble",
                    "--window-size=1100,800",
                    "--window-position=80,80",
                    verify_url,
                ],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                close_fds=True,
            )
            with _PENDING_AUTH_LOCK:
                _LOGIN_CHROME_PIDS[profile] = int(proc.pid)
            return True
        except Exception:
            pass
    try:
        return bool(webbrowser.open(verify_url, new=2))
    except Exception:
        return False


def start_dreamina_login(profile: Optional[str] = None, force: bool = True) -> Dict[str, Any]:
    """Start OAuth device login for a Dreamina profile and spawn auth wait."""
    cli = find_dreamina_cli()
    if not cli:
        return {"success": False, "error": "Không tìm thấy dreamina-canvas.exe trong studio/bin"}

    prof = _set_active_profile(profile or _get_active_profile() or "default")
    args = ["auth", "login", "--no-browser"]
    if force:
        args.append("--force")

    res = _run_cli(args, timeout=25, profile=prof)
    data = res.get("data") or {}
    if data.get("status") == "already_logged_in":
        return {"success": True, "profile": prof, "already_logged_in": True, "message": f"Profile {prof} đã đăng nhập."}

    challenge = data.get("challenge") or {}
    device_code = str(challenge.get("deviceCode") or "").strip()
    user_code = str(challenge.get("userCode") or "").strip()
    verify_url = str(challenge.get("verificationUriComplete") or challenge.get("verificationUri") or "").strip()
    if not res.get("ok") or not device_code or not verify_url:
        return {"success": False, "profile": prof, "error": str(res.get("error") or res.get("raw") or "Không khởi tạo được OAuth Dreamina")}

    _open_chrome_for_auth(verify_url, prof)
    _spawn_auth_wait(prof, device_code, verify_url, user_code)
    return {
        "success": True,
        "profile": prof,
        "user_code": user_code,
        "verification_url": verify_url,
        "message": f"Đã mở cửa sổ Chrome đăng nhập Dreamina ({prof}). Mã: {user_code}",
    }


def add_dreamina_account_ui() -> Dict[str, Any]:
    """Create next sequential Dreamina profile (acc2, acc3...) and start login."""
    existing = set(list_dreamina_profiles())
    idx = 2
    while f"acc{idx}" in existing:
        idx += 1
    new_prof = f"acc{idx}"
    return start_dreamina_login(profile=new_prof, force=True)


def select_dreamina_account_ui(profile: str) -> Dict[str, Any]:
    """Persist selected active Dreamina profile."""
    prof = _set_active_profile(profile or "default")
    return {"success": True, "profile": prof, "message": f"Đã chọn profile Dreamina: {prof}"}


def delete_dreamina_account_ui(profile: str) -> Dict[str, Any]:
    """Logout and remove a Dreamina profile from project storage."""
    prof = re.sub(r"[^a-zA-Z0-9_-]", "", str(profile or "").strip()) or "default"
    _run_cli(["auth", "logout", "--yes"], timeout=15, profile=prof)
    with _PENDING_AUTH_LOCK:
        _PENDING_AUTH_WAITERS.pop(prof, None)

    if prof != "default":
        for sub in ("contexts/v2", "operations/v2"):
            root = DREAMINA_ACCOUNTS_DIR / "dreamina-canvas" / sub
            if root.is_dir():
                for entry in root.iterdir():
                    if entry.is_dir() and entry.name.endswith(f"_{prof}"):
                        shutil.rmtree(entry, ignore_errors=True)

    remaining = list_dreamina_profiles()
    if _get_active_profile() == prof:
        _set_active_profile(remaining[0] if remaining else "default")
    return {"success": True, "profile": prof, "message": f"Đã xóa / đăng xuất profile Dreamina: {prof}"}


def ensure_canvas(title: str = "Storyboard AI Studio Hooks", profile: Optional[str] = None) -> Optional[str]:
    """Ensure an active Dreamina canvas is selected for the profile and return its projectId."""
    cur = _run_cli(["canvas", "current"], timeout=15, profile=profile)
    cur_canvas = (cur.get("data") or {}).get("currentCanvas")
    if isinstance(cur_canvas, dict) and cur_canvas.get("projectId"):
        return str(cur_canvas["projectId"])

    ls = _run_cli(["canvas", "ls"], timeout=15, profile=profile)
    items = (ls.get("data") or {}).get("items") or (ls.get("data") or {}).get("canvases") or []
    for item in items:
        if isinstance(item, dict) and item.get("projectId"):
            pid = str(item["projectId"])
            _run_cli(["canvas", "use", pid], timeout=15, profile=profile)
            return pid

    created = _run_cli(["canvas", "create", title, "--use"], timeout=20, profile=profile)
    cdata = created.get("data") or {}
    pid = (
        (cdata.get("project") or {}).get("projectId")
        or (cdata.get("canvas") or {}).get("projectId")
        or cdata.get("projectId")
    )
    if pid:
        return str(pid)
    return None


def _extract_resource_id(payload: Any) -> Optional[str]:
    """Recursively find generated video resourceId in CLI JSON response."""
    if isinstance(payload, dict):
        for key in ("resourceId", "resource_id"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for v in payload.values():
            found = _extract_resource_id(v)
            if found:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = _extract_resource_id(item)
            if found:
                return found
    return None


def _generate_with_profile(
    prompt: str,
    output_mp4: Path,
    *,
    profile: str,
    ratio: str,
    duration: int,
    image_path: Optional[Path],
    model: str,
    credit_ceiling: int,
) -> Dict[str, Any]:
    pid = ensure_canvas(profile=profile)
    if not pid:
        return {"ok": False, "error": "DREAMINA_CANVAS_FAILED", "profile": profile}

    dur_clamped = max(5, min(10, int(duration or 6)))
    clean_prompt = str(prompt or "Cinematic dramatic opening shot, dynamic camera movement").strip()[:3500]
    mode = "t2v"
    ref_args: list[str] = []

    if image_path and Path(image_path).is_file() and Path(image_path).stat().st_size > 1000:
        up = _run_cli(["resource", "upload", "--file", str(image_path), "--project-id", pid], timeout=60, profile=profile)
        up_res_id = _extract_resource_id(up.get("data"))
        if up_res_id:
            mode = "first_last_frame"
            ref_args = ["--ref", f"res:{up_res_id}"]

    cmd_args = [
        "node", "create", "video",
        "--project-id", pid,
        "--model", model,
        "--mode", mode,
        "--prompt", clean_prompt,
        "--ratio", ratio if ratio in ("16:9", "9:16", "1:1") else "16:9",
        "--resolution", "720p",
        "--duration", str(dur_clamped),
        *ref_args,
        "--credit-ceiling", str(int(credit_ceiling)),
        "--run", "--wait", "--yes",
        "--timeout", "8m",
    ]
    gen = _run_cli(cmd_args, timeout=510, profile=profile)
    if not gen.get("ok"):
        return {"ok": False, "error": str(gen.get("error") or gen), "profile": profile}

    out_res_id = _extract_resource_id(gen.get("data"))
    if not out_res_id:
        return {"ok": False, "error": "DREAMINA_NO_OUTPUT_RESOURCE_ID", "profile": profile}

    output_mp4 = Path(output_mp4)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    dl = _run_cli(["resource", "download", out_res_id, "--project-id", pid, "-o", str(output_mp4)], timeout=90, profile=profile)
    if dl.get("ok") and output_mp4.is_file() and output_mp4.stat().st_size > 10000:
        return {"ok": True, "path": str(output_mp4), "model": model, "resource_id": out_res_id, "profile": profile}
    return {"ok": False, "error": f"DREAMINA_DOWNLOAD_FAILED: {dl}", "profile": profile}


def ensure_video_dimensions(video_path: Path, target_width: int, target_height: int) -> Path:
    """Scale and crop video to exact target_width x target_height if dimensions differ."""
    if target_width <= 0 or target_height <= 0 or not video_path.is_file():
        return video_path
    try:
        ffprobe_bin = shutil.which("ffprobe") or "ffprobe"
        ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
        pr = subprocess.run(
            [ffprobe_bin, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(video_path)],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        cur = (pr.stdout or "").strip()
        if cur == f"{target_width}x{target_height}":
            return video_path
        tmp_out = video_path.with_suffix(".scaled.mp4")
        vf = f"scale={target_width}:{target_height}:force_original_aspect_ratio=increase,crop={target_width}:{target_height},setsar=1,format=yuv420p"
        sc = subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(video_path), "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an", str(tmp_out)],
            capture_output=True, text=True, timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if sc.returncode == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 10000:
            tmp_out.replace(video_path)
    except Exception:
        pass
    return video_path


def generate_hook_video(
    prompt: str,
    output_mp4: Path,
    *,
    ratio: str = "16:9",
    duration: int = 6,
    image_path: Optional[Path] = None,
    model: str = "seedance_pro_fast",
    credit_ceiling: int = 120,
    min_credits: int = 72,
    target_width: int = 0,
    target_height: int = 0,
) -> Dict[str, Any]:
    """Generate a motion hook clip via Dreamina CLI, rotating across logged-in profiles with credits."""
    if not find_dreamina_cli():
        return {"ok": False, "error": "DREAMINA_CLI_NOT_INSTALLED"}

    accounts = get_all_dreamina_accounts()
    logged_in_accounts = [a for a in accounts if a.get("logged_in")]
    if not logged_in_accounts:
        return {"ok": False, "error": "DREAMINA_NOT_LOGGED_IN"}

    eligible = [a for a in logged_in_accounts if int(a.get("credits") or 0) >= int(min_credits)]
    if not eligible:
        return {"ok": False, "error": "DREAMINA_INSUFFICIENT_CREDITS"}

    active = _get_active_profile()
    eligible.sort(
        key=lambda a: (
            1 if str(a.get("profile")) == active else 0,
            int(a.get("credits") or 0),
        ),
        reverse=True,
    )
    last_err: Dict[str, Any] = {"ok": False, "error": "DREAMINA_ALL_PROFILES_FAILED"}
    for acc in eligible:
        res = _generate_with_profile(
            prompt,
            output_mp4,
            profile=str(acc.get("profile") or "default"),
            ratio=ratio,
            duration=duration,
            image_path=image_path,
            model=model,
            credit_ceiling=credit_ceiling,
        )
        if res.get("ok"):
            if target_width > 0 and target_height > 0:
                ensure_video_dimensions(Path(output_mp4), int(target_width), int(target_height))
            return res
        last_err = res
    return last_err
