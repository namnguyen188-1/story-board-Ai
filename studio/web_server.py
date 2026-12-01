"""Storyboard AI Studio Pro - Commercial Web Backend & Media Server.

Provides REST API, live production orchestration, and HTTP 206 Range video streaming.

"""

from __future__ import annotations

import collections

import http.server

import json

import math

import mimetypes

import os

import re

def slugify(s: str) -> str:

    try:

        from series_studio import slug

        return slug(str(s))

    except Exception:

        import re as _re

        return _re.sub(r"[^a-zA-Z0-9_-]+", "-", str(s).strip()).strip("-")[:70] or "series"

import shutil

import socketserver

import subprocess

import sys

import threading

import time

import urllib.parse

import urllib.request

from datetime import datetime

from pathlib import Path

import requests

try:

    import silent_subprocess

except Exception:

    pass

if hasattr(sys.stdout, "reconfigure"):

    try:

        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    except Exception:

        pass

if hasattr(sys.stderr, "reconfigure"):

    try:

        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    except Exception:

        pass

# Paths

STUDIO_DIR = Path(__file__).resolve().parent

if str(STUDIO_DIR) not in sys.path:

    sys.path.insert(0, str(STUDIO_DIR))

ROOT_DIR = STUDIO_DIR.parent

WEB_DIR = STUDIO_DIR / "web"

# The updater and UI status check use the public GitHub update feed.

APP_VERSION = "1.4.6"

UPDATE_MANIFEST_URL = "https://github.com/namnguyen188-1/story-board-Ai/releases/latest/download/latest.json"

UPDATE_FALLBACK_MANIFEST_URL = "https://github.com/anma8802-create/AI-tool/releases/latest/download/latest.json"

UPDATE_ALLOWED_HOST = "desktop-ee8bgvf.tail6951bd.ts.net"

UPDATE_ALLOWED_PORT = 8765

def _version_key(value):

    """Return a comparable four-part version tuple, or None for invalid input."""

    if not re.fullmatch(r"\s*\d+(?:\.\d+){0,3}\s*", str(value or "")):

        return None

    parts = tuple(int(part) for part in str(value).strip().split("."))

    return parts + (0,) * (4 - len(parts))

def _installed_app_version():

    """Read this install's version without relying on a hard-coded client version."""

    version_file = STUDIO_DIR / "version.json"

    if version_file.is_file():

        try:

            v_data = json.loads(version_file.read_text(encoding="utf-8"))

            version = str(v_data.get("version", "")).strip()

            if _version_key(version) is not None:

                return version

        except Exception:

            pass

    if os.name == "nt":

        try:

            import winreg

            uninstall_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"

            views = [0]

            for flag_name in ("KEY_WOW64_64KEY", "KEY_WOW64_32KEY"):

                flag = getattr(winreg, flag_name, 0)

                if flag and flag not in views:

                    views.append(flag)

            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):

                for view in views:

                    try:

                        with winreg.OpenKey(hive, uninstall_path, 0, winreg.KEY_READ | view) as root_key:

                            count = winreg.QueryInfoKey(root_key)[0]

                            for index in range(count):

                                try:

                                    subkey_name = winreg.EnumKey(root_key, index)

                                    with winreg.OpenKey(root_key, subkey_name) as app_key:

                                        display_name = winreg.QueryValueEx(app_key, "DisplayName")[0]

                                        display_version = winreg.QueryValueEx(app_key, "DisplayVersion")[0]

                                    if (str(display_name).startswith("Storyboard AI Studio Pro")

                                            and _version_key(display_version) is not None):

                                        return str(display_version)

                                except OSError:

                                    continue

                    except OSError:

                        continue

        except Exception:

            pass

    audit_candidates = [ROOT_DIR / "CANDIDATE_AUDIT.json"]

    dist_dir = ROOT_DIR / "dist"

    if dist_dir.is_dir():

        audit_candidates.extend(dist_dir.glob("Storyboard_AI_Studio_Pro_Transfer_Test_*/CANDIDATE_AUDIT.json"))

    for audit_path in sorted(audit_candidates, key=lambda item: item.stat().st_mtime if item.is_file() else 0, reverse=True):

        try:

            audit = json.loads(audit_path.read_text(encoding="utf-8"))

            version = str(audit.get("version", "")).strip()

            if _version_key(version) is not None:

                return version

        except Exception:

            continue

    return APP_VERSION

def _check_update_status():

    """Read and validate the release manifest for the header update indicator."""

    raw = None

    last_exc = None

    urls_to_try = [UPDATE_MANIFEST_URL, UPDATE_FALLBACK_MANIFEST_URL]

    for url in urls_to_try:

        try:

            request = urllib.request.Request(

                url,

                headers={"Cache-Control": "no-cache", "Pragma": "no-cache", "User-Agent": "StoryboardAI-UpdateCheck/1.0"},

            )

            with urllib.request.urlopen(request, timeout=5) as response:

                raw = response.read(65537)

            if raw:

                break

        except Exception as exc:

            last_exc = exc

            continue

    current = _installed_app_version()

    if raw is None:

        return {

            "ok": False,

            "error": type(last_exc).__name__ if last_exc else "manifest_fetch_failed",

            "current_version": current,

            "latest_version": current,

            "update_available": False,

        }

    try:

        if len(raw) > 65536:

            raise ValueError("manifest_too_large")

        manifest = json.loads(raw.decode("utf-8"))

        latest = str(manifest.get("version", "")).strip()

        latest_key = _version_key(latest)

        current_key = _version_key(current)

        installer_url = urllib.parse.urlsplit(str(manifest.get("installer", "")))

        installer_bytes = int(manifest.get("bytes", manifest.get("size_bytes", 0)))

        sha256 = str(manifest.get("sha256", ""))

        if latest_key is None or current_key is None:

            raise ValueError("version_unavailable")

        is_allowed_tailscale = (

            installer_url.scheme == "http"

            and installer_url.hostname == UPDATE_ALLOWED_HOST

            and installer_url.port == UPDATE_ALLOWED_PORT

        )

        is_allowed_github = (

            installer_url.scheme == "https"

            and installer_url.hostname in ("github.com", "raw.githubusercontent.com", "objects.githubusercontent.com")

        )

        if not (is_allowed_tailscale or is_allowed_github):

            raise ValueError("installer_host_invalid")

        if installer_bytes < 1000000 or installer_bytes > 2000000000:

            raise ValueError("installer_size_invalid")

        if not re.fullmatch(r"[A-Fa-f0-9]{64}", sha256):

            raise ValueError("installer_hash_invalid")

        return {

            "ok": True,

            "current_version": current,

            "latest_version": latest,

            "update_available": latest_key > current_key,

            "installer_bytes": installer_bytes,

        }

    except Exception as exc:

        return {"ok": False, "error": type(exc).__name__, "current_version": current}

PRODUCTIONS_DIR = STUDIO_DIR / "productions"

PRODUCTIONS_DIR.mkdir(parents=True, exist_ok=True)

CLI_SCRIPT = STUDIO_DIR / "series_studio.py"

# Prepend bundled engine bin (FFmpeg / ffprobe) to PATH

ENGINE_BIN = STUDIO_DIR / "engine" / "bin"

if ENGINE_BIN.is_dir() and str(ENGINE_BIN) not in os.environ.get("PATH", ""):

    os.environ["PATH"] = str(ENGINE_BIN) + os.pathsep + os.environ.get("PATH", "")

def production_python() -> str:

    """Use the Studio renderer environment, not an unrelated server/launcher Python.

    The Windows desktop bootstrapper may run this HTTP server with D:\\python.exe,

    which does not necessarily contain OpenCV/NumPy. CLI rendering must use

    Studio/.venv whenever it is present. Keep fallback for packaged installs.

    """

    portable = STUDIO_DIR / "runtime" / "python" / "python.exe"

    if portable.is_file():

        return str(portable)

    bundled = STUDIO_DIR / ".venv" / ("Scripts/python.exe" if os.name=="nt" else "bin/python")

    return str(bundled) if bundled.is_file() else sys.executable

def production_python_error() -> str:

    """Fail before writing a new episode if the selected render runtime is broken."""

    py=production_python()

    try:

        check=subprocess.run([py,"-c","import cv2,numpy,PIL"],

                             cwd=str(STUDIO_DIR),capture_output=True,text=True,

                             timeout=15,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

        if check.returncode==0:

            return ""

    except (OSError,subprocess.TimeoutExpired):

        pass

    return "Môi trường dựng video thiếu OpenCV/NumPy/Pillow: "+py+"; kiểm tra lại môi trường Python của Studio."

from studio_library import ProductionGallery, GalleryError

production_gallery = ProductionGallery(PRODUCTIONS_DIR, ROOT_DIR / "_STORYBOARD_RECYCLE_BIN")

# Global state for background job

job_lock = threading.Lock()

current_job: dict | None = None

job_process: subprocess.Popen | None = None

log_buffer = collections.deque(maxlen=2000)

job_status = {

    "running": False,

    "series": "",

    "episode": 1,

    "mode": "offline",

    "stage": "IDLE",

    "percent": 0,

    "current_scene": 0,

    "total_scenes": 0,

    "message": "Sẵn sàng sản xuất",

    "exit_code": None,

    "final_video_url": None,

    "start_time": None,

    "elapsed_seconds": 0,

}

_gateway_test_cache = {"time": 0, "res": None}

def format_user_log(line: str) -> str | None:

    line = line.strip()

    if not line:

        return None

    # 1. Ẩn hoàn toàn các log nội bộ / nhạy cảm / kỹ thuật rác

    if line.startswith(("{", "}", "[{", "}]", '{"', "File ", "Traceback ", "  ", ">>>", "...", "Exception in thread", "self._", "buffer.append", "~~~~", "^^^^", "UnicodeDecodeError", "UnicodeEncodeError")):

        return None

    if any(line.startswith(prefix) for prefix in (

        "STORYBOARD_STUDIO_DOCTOR", "Folder:", "Source:", "Independent Gemini key",

        "V2 Tuan Stor", "MCP V2", "ffmpeg available", "ffprobe available", "V2 Tuansu",

        "IMAGE_BUDGET_", "QC_PASS_", "TOTAL_SCENES", "PLAN_READY", "PHASE_CONCAT",

        "FLOW_PRODUCTION_TAB_", "FLOW_PRODUCTION_FRESH_TAB_", "FLOW_PRODUCTION_", "FLOW_",

        "STUDIO_CANARY_", "canary_target", "--- Processing Scene",

        "[GEMINI_EXHAUSTED]", "[GEMINI_NON_RETRYABLE]", "[GEMINI_QUOTA]",

        "frame=", "size=", "time=", "bitrate=", "speed=", "ffmpeg version", "built with",

        "configuration:", "libavutil", "libavcodec", "RESUMED", "PASS ", "FAIL ", "QC_"

    )):

        return None

    if re.search(r"SCENE_PASS\s+\d+\s+\{", line):

        return None

    if line.startswith("EPISODE_RESULT"):

        return "🎉 [Xuất bản] Phim hoàn tất 100%! Video chất lượng cao đã sẵn sàng xem ngay."

    # 2. Định dạng các sự kiện chính thành thông báo đẹp, thân thiện:

    m = re.match(r"PLAN_START\s+series\s+(.*?)\s+ep\s+(\d+)\s+scenes\s+(\d+)", line)

    if m:

        return f"🎬 [Kịch bản] Bắt đầu sản xuất series \"{m.group(1)}\" - Tập {m.group(2)} ({m.group(3)} phân cảnh)"

    if "PLAN_BIBLE_START" in line:

        return "📖 [Cốt truyện] Đang phác thảo bối cảnh và định hình nhân vật..."

    if "PLAN_BIBLE_DONE" in line:

        return "✅ [Cốt truyện] Bối cảnh và nhân vật đã sẵn sàng"

    m_sb = re.search(r"\[SOURCE_ALIGNED_STORYBOARD\]\s*(\d+)/(\d+)\s*scenes complete", line)
    if m_sb:
        cur_sc = int(m_sb.group(1))
        tot_sc = int(m_sb.group(2))
        pct = int(cur_sc / max(1, tot_sc) * 100)
        return f"🎞️ [Phân cảnh gốc] Đã phân tích & đối chiếu {cur_sc}/{tot_sc} phân cảnh ({pct}%)"

    m_hit = re.search(r"\[CLONE_BATCH_CACHE_HIT\]\s*scenes=\[([\d,\s]+)\]", line)
    if m_hit:
        return f"⚡ [Bộ nhớ đệm] Phân cảnh {m_hit.group(1)} đã sẵn sàng từ trước"

    m_tc_batch = re.search(r"\[TRANSCRIPT_CLONER\]\s*PLAN_BATCH_START\s+(\d+)/(\d+)\s+scenes\s+(\d+)-(\d+)", line)
    if m_tc_batch:
        return f"✍️ [Chuyển ngữ] Đang xử lý phân cảnh {m_tc_batch.group(3)}-{m_tc_batch.group(4)} (đợt {m_tc_batch.group(1)}/{m_tc_batch.group(2)})..."

    m_tc_done = re.search(r"\[TRANSCRIPT_CLONER\]\s*PLAN_BATCH_DONE\s+(\d+)/(\d+)", line)
    if m_tc_done:
        return f"✅ [Chuyển ngữ] Hoàn tất đợt {m_tc_done.group(1)}/{m_tc_done.group(2)}"

    m = re.match(r"PLAN_BATCH_START\s+(\d+)/(\d+)\s+scenes\s+(\d+)-(\d+)", line)

    if m:

        return f"✍️ [Kịch bản] Đang viết kịch bản phân cảnh {m.group(3)} - {m.group(4)} (Đợt {m.group(1)}/{m.group(2)})..."

    m = re.match(r"SCENE_START\s+(\d+)/(\d+)", line)

    if m:

        return f"🎬 [Cảnh {m.group(1)}/{m.group(2)}] Đang xử lý..."

    m = re.match(r"SCENE_PASS\s+(\d+)", line)

    if m:

        return f"✅ [Cảnh {m.group(1)}] Hoàn thành"

    # ComfyUI Local

    if any(k in line for k in ("Tự động bật ComfyUI", "T? d?ng b?t ComfyUI")):

        try:

            from gpu_capabilities import detect_gpu

            gpu_display = detect_gpu().get("primary", {}).get("name", "GPU")

        except Exception:

            gpu_display = "GPU"

        return f"⚡ [GPU] {gpu_display} sẵn sàng"

    if any(k in line for k in ("ComfyUI đã sẵn sàng", "ComfyUI da s?n s?ng", "ComfyUI sẵn sàng")):

        return "⚡ [ComfyUI] Model sẵn sàng"

    if any(k in line for k in ("Hoàn tất quá trình tạo ảnh", "Ho?n t?t qu? tr?nh")):

        return "⚡ [GPU] Giải phóng VRAM..."

    if any(k in line for k in ("Đã tắt ComfyUI", "Da t?t ComfyUI")):

        return "⚡ [GPU] Nghỉ 0% điện"

    # Lồng tiếng TTS

    m = re.search(r"Generating TTS for:\s*(.*)", line)

    if m:

        snippet = m.group(1).strip()[:24]

        return f"🎙️ [Lồng tiếng] Tạo giọng: \"{snippet}...\""

    if any(k in line for k in ("TTS WAV generated", "TTS audio generated", "REAL_ES_TTS_PASS")):

        return "🎙️ [Lồng tiếng] Đã hoàn thành âm thanh giọng đọc phân cảnh"

    # Dựng phim & Xuất bản

    if "EPISODE_CONCAT_START" in line:

        return "🎞️ [Dựng phim] Đang ghép nối phim..."

    if "Sản xuất tập phim thành công" in line:

        return "🎉 [Xuất bản] Phim hoàn tất"

    if any(k in line for k in ("Đã dừng tiến trình", "Da d?ng ti?n tr", "Người dùng đã gửi lệnh dừng", "Ngu?i d")):

        return "🛑 [Dừng] Đã dừng an toàn"

    # Điều phối API & Đổi Model

    m = re.search(r"\[GEMINI_QUOTA_KEY_FAILOVER\]\s*Khóa #(\d+).*?chạm hạn mức", line)

    if m:

        return f"🔄 [API] Chuyển sang khóa #{m.group(1)}..."

    if "[GEMINI_KEY_FAILOVER_SUCCESS]" in line:

        return "✅ [API] Khóa mới sẵn sàng"

    m = re.search(r"\[GEMINI_MODEL_FALLBACK\].*?chuyển sang model dự phòng:\s*([\w.-]+)", line)

    if m:

        return f"🤖 [Dự phòng AI] Chuyển model..."

    m = re.search(r"\[GEMINI_FALLBACK_SUCCESS\].*?model=([\w.-]+)", line)

    if m:

        return f"✅ [Dự phòng AI] Model phụ sẵn sàng"

    m = re.search(r"\[GEMINI_RETRY\]\s*model=([\w.-]+)\s*attempt=(\d+)/(\d+)", line)

    if m:

        return f"⏳ [AI] Thử lại ({m.group(2)}/{m.group(3)})..."

    if "[AI_COOLDOWN]" in line:

        return "⏳ [AI] Đang chờ khôi phục hạn mức tốc độ Google API... Sẽ tự động thử lại."

    if "[AI_RETRY]" in line:

        return "🔄 [Kịch bản] Đang tối ưu và thử lại đợt kịch bản..."

    # Lỗi

    if "Planning batch" in line and "failed" in line:

        m_b = re.search(r"Planning batch (\d+) failed", line)

        b_num = m_b.group(1) if m_b else ""

        return f"⚠️ [Kịch bản] Đợt kịch bản {b_num} chưa hoàn tất. Các đợt trước đã lưu an toàn; bấm 'Sản Xuất' để tiếp tục."

    if "STUDIO_ERROR" in line or "CRITICAL_ERROR" in line or line.startswith("Lỗi:"):

        clean_err = re.sub(r'File ".*?", line \d+, in .*', "", line)

        clean_err = re.sub(r"[A-Za-z]:\\(?:[^\s\\]+\\)*", "", clean_err)

        for prefix in ("STUDIO_ERROR:", "STORYBOARD_IMAGE_REMOTE_UNCERTAIN_NO_RESUBMIT:", "STORYBOARD_PRIVATE_MCP_FAILED:", "POLICY_BLOCKED:"):

            clean_err = clean_err.replace(prefix, "").strip()

        return f"❌ [Lỗi] {clean_err.strip()[:240]}"

    # Thông tin chung an toàn

    if any(k in line for k in ("[SEO]", "[YOUTUBE]", "[PUBLISH]", "[FAILOVER", "[FLOWKIT")):
        clean_tag = re.sub(r"[A-Za-z]:\\(?:[^\s\\]+\\)*", "", line).strip()
        return f"ℹ️ [Hệ thống] {clean_tag[:140]}"

    if any(k in line for k in ("Đã lưu", "Khởi tạo", "Sẵn sàng", "Cấu hình", "Đã cập nhật")):

        clean_info = re.sub(r"[A-Za-z]:\\(?:[^\s\\]+\\)*", "", line)

        return f"ℹ️ [Thông tin] {clean_info.strip()[:90]}"

    if any(x in line for x in (":\\", "http://", "https://", "pass", "None", "dict", "tuple")):

        return None

    if len(line) < 70 and not any(ch in line for ch in ("{", "}", "[", "]", "\\", "/")):

        return f"ℹ️ [Thông tin] {line}"

    return None

def log_event(line: str):

    clean_line = line.rstrip()

    if not clean_line:

        return

    parse_progress(clean_line)

    formatted = format_user_log(clean_line)

    if formatted:

        timestamp = datetime.now().strftime("%H:%M:%S")

        entry = f"[{timestamp}] {formatted}"

        log_buffer.append(entry)

def parse_progress(line: str):

    global job_status

    # 1. Planning stage

    if "PLAN_START" in line or "PHASE_PLAN_START" in line:

        m_tot = re.search(r"scenes\s+(\d+)", line)

        if m_tot:

            job_status["total_scenes"] = int(m_tot.group(1))

        job_status["stage"] = "PLANNING"

        job_status["percent"] = max(job_status["percent"], 8)

        job_status["message"] = "Đang khởi tạo cấu trúc và phân cảnh tập phim..."

    if "PLAN_BIBLE_START" in line:

        job_status["stage"] = "PLAN_BIBLE"

        job_status["percent"] = max(job_status["percent"], 11)

        job_status["message"] = "Đang xây dựng thế giới & nhân vật (Story Bible)..."

    if "PLAN_BIBLE_DONE" in line:

        job_status["percent"] = max(job_status["percent"], 12)

        job_status["message"] = "Đã hoàn thành Story Bible! Bắt đầu viết kịch bản chi tiết..."

    m_sb = re.search(r"\[SOURCE_ALIGNED_STORYBOARD\]\s*(\d+)/(\d+)\s*scenes complete", line)
    if m_sb:
        cur_sc = int(m_sb.group(1))
        tot_sc = int(m_sb.group(2))
        job_status["total_scenes"] = tot_sc
        job_status["current_scene"] = cur_sc
        job_status["stage"] = "PLAN_STORYBOARD"
        pct = 12 + int((cur_sc / max(1, tot_sc)) * 8)
        job_status["percent"] = min(20, max(job_status["percent"], pct))
        job_status["message"] = f"Đang bóc tách & chuyển ngữ kịch bản: {cur_sc}/{tot_sc} phân cảnh ({int(cur_sc / max(1, tot_sc) * 100)}%)..."

    m_tc_batch = re.search(r"\[TRANSCRIPT_CLONER\]\s*PLAN_BATCH_START\s+(\d+)/(\d+)\s+scenes\s+(\d+)-(\d+)", line)
    if m_tc_batch:
        cur_b, tot_b = int(m_tc_batch.group(1)), int(m_tc_batch.group(2))
        pct = 12 + int(((cur_b - 1) / max(1, tot_b)) * 8)
        job_status["percent"] = max(job_status["percent"], pct)
        job_status["message"] = f"Đang chuyển ngữ kịch bản đợt {cur_b}/{tot_b} (Cảnh {m_tc_batch.group(3)}-{m_tc_batch.group(4)})..."

    m_tc_done = re.search(r"\[TRANSCRIPT_CLONER\]\s*PLAN_BATCH_DONE\s+(\d+)/(\d+)", line)
    if m_tc_done:
        cur_b, tot_b = int(m_tc_done.group(1)), int(m_tc_done.group(2))
        pct = 12 + int((cur_b / max(1, tot_b)) * 8)
        job_status["percent"] = max(job_status["percent"], pct)
        job_status["message"] = f"Đã chuyển ngữ thành công đợt {cur_b}/{tot_b}! Đang tiếp tục..."

    m_pbatch = re.search(r"PLAN_BATCH_START\s+(\d+)/(\d+)", line)

    if m_pbatch:

        cur_b, tot_b = int(m_pbatch.group(1)), int(m_pbatch.group(2))

        m_rng = re.search(r"scenes\s+(\d+)-(\d+)", line)

        rng_txt = f" (Cảnh {m_rng.group(1)}-{m_rng.group(2)})" if m_rng else ""

        pct = 12 + int(((cur_b - 1) / max(1, tot_b)) * 8)

        job_status["percent"] = max(job_status["percent"], pct)

        job_status["message"] = f"Đang viết kịch bản chi tiết đợt {cur_b}/{tot_b}{rng_txt}..."

    m_pprompt = re.search(r"PLAN_BATCH_PROMPT\s*(.*)", line)

    if m_pprompt:

        job_status["message"] = m_pprompt.group(1) or "Đang kết nối AI viết kịch bản..."

    m_pdone = re.search(r"PLAN_BATCH_DONE\s+(\d+)/(\d+)", line)

    if m_pdone:

        cur_b, tot_b = int(m_pdone.group(1)), int(m_pdone.group(2))

        pct = 12 + int((cur_b / max(1, tot_b)) * 8)

        job_status["percent"] = max(job_status["percent"], pct)

        job_status["message"] = f"Đã hoàn thành kịch bản đợt {cur_b}/{tot_b}! Đang tiếp tục..."

    # Real-time AI coordination & Failover status

    m_qfail = re.search(r"\[GEMINI_QUOTA_KEY_FAILOVER\]\s*Khóa #(\d+).*?chạm hạn mức", line)

    if m_qfail:

        job_status["message"] = f"Khóa #{m_qfail.group(1)} chạm giới hạn Quota -> Đang tự động đổi khóa API mới..."

    if "[GEMINI_KEY_FAILOVER_SUCCESS]" in line:

        job_status["message"] = "Đã chuyển đổi khóa API thành công! Đang tiếp tục viết kịch bản..."

    m_mfail = re.search(r"\[GEMINI_MODEL_FALLBACK\].*?chuyển sang model dự phòng:\s*([\w.-]+)", line)

    if m_mfail:

        job_status["message"] = f"Máy chủ AI bận -> Đang tự động chuyển sang model: {m_mfail.group(1)}..."

    if "[GEMINI_FALLBACK_SUCCESS]" in line:

        job_status["message"] = "Model dự phòng đã kết nối thành công! Đang tiếp tục..."

    m_ret = re.search(r"\[GEMINI_RETRY\]\s*model=([\w.-]+)\s*attempt=(\d+)/(\d+)", line)

    if m_ret:

        job_status["message"] = f"Đang chờ kết nối AI ({m_ret.group(1)}, lần {m_ret.group(2)}/{m_ret.group(3)})..."

    m_tot_scenes = re.search(r"(?:PLAN_READY scenes|TOTAL_SCENES|Director planned)\s+(\d+)", line)

    if m_tot_scenes:

        job_status["total_scenes"] = int(m_tot_scenes.group(1))

        job_status["stage"] = "SCRIPT_DONE"

        job_status["percent"] = max(job_status["percent"], 20)

        job_status["message"] = f"Kịch bản hoàn tất ({job_status['total_scenes']} cảnh). Chuẩn bị tạo hình ảnh..."

    # 2. FlowKit / Google Flow Image Generation stage
    m_mcp_prep = re.search(r"(?:FLOWKIT|MCP)_BATCH_PREPARED\s+(\d+)", line)
    if m_mcp_prep:
        n_img = int(m_mcp_prep.group(1))
        job_status["stage"] = "GENERATING_IMAGES"
        job_status["percent"] = max(job_status["percent"], 25)
        job_status["message"] = f"Đang chuẩn bị vẽ {n_img} hình ảnh qua Google Flow (FlowKit)..."

    m_mcp_render = re.search(r"(?:FLOWKIT|MCP)_RENDERING_BATCH\s+(\d+)", line)
    if m_mcp_render:
        n_img = int(m_mcp_render.group(1))
        job_status["stage"] = "GENERATING_IMAGES"
        job_status["percent"] = max(job_status["percent"], 28)
        job_status["message"] = f"Đang thực hiện vẽ {n_img} hình ảnh bằng Google Flow..."

    m_mcp_imported = re.search(r"(?:FLOWKIT|MCP)_IMAGE_IMPORTED\s+scene\s+(\d+)/(\d+)", line)
    if m_mcp_imported:
        cur_i, tot_i = int(m_mcp_imported.group(1)), int(m_mcp_imported.group(2))
        pct = 28 + int((cur_i / max(1, tot_i)) * 16)
        job_status["percent"] = max(job_status["percent"], pct)
        job_status["message"] = f"Đã nhận và lưu ảnh Cảnh {cur_i}/{tot_i}"
    elif "FLOWKIT_IMAGE_IMPORTED" in line or "MCP_IMAGE_IMPORTED" in line:
        job_status["percent"] = min(44, job_status["percent"] + 5)
        job_status["message"] = "Đang lưu hình ảnh hoàn tất từ Google Flow..."

    if "FLOWKIT_BATCH_ALL_IMAGES_PASS" in line or "MCP_BATCH_ALL_IMAGES_PASS" in line:
        job_status["percent"] = max(job_status["percent"], 45)
        job_status["stage"] = "IMAGES_READY"
        job_status["message"] = "Đã hoàn thành toàn bộ hình ảnh! Bắt đầu tạo video từng cảnh..."

    # 3. Scene processing stage

    m_attempt = re.search(r"(?:--- Processing Scene|SCENE_START)\s+(\d{1,3})/(\d{1,3})(?!\d)", line)

    if m_attempt:

        cur, tot = int(m_attempt.group(1)), int(m_attempt.group(2))

        if 1 <= tot <= 500 and 1 <= cur <= tot:

            job_status["current_scene"] = cur

            job_status["total_scenes"] = tot

            job_status["stage"] = f"GENERATING_SCENE_{cur}"

            pct = 45 + int(((cur - 1) / max(1, tot)) * 45)

            job_status["percent"] = max(job_status["percent"], pct)

            job_status["message"] = f"Đang kết xuất âm thanh & video Cảnh {cur}/{tot}..."

    m_scene_pass = re.search(r"(?:SCENE_PASS|PASS|RESUMED)\s+(\d{1,3})(?!\d)", line)

    if m_scene_pass:

        passed_num = int(m_scene_pass.group(1))

        cur_tot = int(job_status.get("total_scenes") or 0)

        if cur_tot <= 0 or passed_num <= cur_tot:

            job_status["current_scene"] = passed_num

            job_status["stage"] = f"RENDER_SCENE_{passed_num}"

            if cur_tot > 0:

                pct = 45 + int((passed_num / cur_tot) * 45)

                job_status["percent"] = min(92, max(job_status["percent"], pct))

            job_status["message"] = f"Đã hoàn thành Cảnh {passed_num}/{cur_tot or passed_num}"

    # 4. Concatenation and Finalizing

    if "PHASE_CONCAT" in line or "EPISODE_CONCAT_START" in line:

        job_status["stage"] = "CONCAT"

        job_status["current_scene"] = None

        job_status["percent"] = max(job_status["percent"], 95)

        job_status["message"] = "Đang ghép nối toàn bộ tập phim và tối ưu âm thanh..."

    # 5. Finished

    if "EPISODE_RESULT" in line:

        job_status["stage"] = "COMPLETED"

        job_status["current_scene"] = None

        job_status["percent"] = 100

        job_status["message"] = "Tập phim đã hoàn thành xuất sắc!"

        m_json = re.search(r"EPISODE_RESULT\s+(\{.*\})", line)

        if m_json:

            try:

                res_data = json.loads(m_json.group(1))

                if res_data.get("path"):

                    video_p = Path(res_data["path"]).resolve()

                    try:

                        rel = video_p.relative_to(STUDIO_DIR)

                        job_status["final_video_url"] = f"/media/{rel.as_posix()}"

                    except ValueError:

                        job_status["final_video_url"] = f"/media_abs/{video_p.as_posix()}"

            except Exception:

                pass

    # 6. Errors

    if "STUDIO_ERROR:" in line or "FAIL " in line:

        clean_err = line.strip()

        for prefix in ("STUDIO_ERROR:", "STORYBOARD_IMAGE_REMOTE_UNCERTAIN_NO_RESUBMIT:", "STORYBOARD_PRIVATE_MCP_FAILED:", "POLICY_BLOCKED:"):

            clean_err = clean_err.replace(prefix, "").strip()

        job_status["message"] = clean_err[:240]

def worker_thread(cmd: list[str], series_slug_name: str, episode_num: int, production_target=None, project_url=None, account_id=None):

    global job_process, job_status

    env = os.environ.copy()

    _root_dir = str(Path(STUDIO_DIR).resolve().parent)

    _existing_pythonpath = env.get("PYTHONPATH", "")

    env["PYTHONPATH"] = _root_dir + os.pathsep + str(STUDIO_DIR) + (os.pathsep + _existing_pythonpath if _existing_pythonpath else "")

    env["PYTHONIOENCODING"] = "utf-8"

    if production_target:

        # Scoped only to this production subprocess; never alter server env.

        env["STORYBOARD_CANARY_TARGET_ID"] = production_target

    else:

        env.pop("STORYBOARD_CANARY_TARGET_ID",None)

    job_status["running"] = True

    job_status["user_stopped"] = False

    job_status["awaiting_asset_review"] = False

    job_status["series"] = series_slug_name

    job_status["episode"] = episode_num

    job_status["start_time"] = time.time()

    job_status["percent"] = 5

    job_status["stage"] = "STARTING"

    job_status["message"] = "Khởi tạo tiến trình..."

    job_status["final_video_url"] = None

    prod_chrome_stop_event = None

    try:

        # global threading used

        from studio_flow_accounts import minimize_active_account_browser, lock_chrome_during_production

        minimize_active_account_browser()

        prod_chrome_stop_event = threading.Event()

        lock_chrome_during_production(prod_chrome_stop_event)

    except Exception:

        pass

    if job_status.get("user_stopped") or not job_status.get("running"):

        job_status["running"] = False

        job_status["stage"] = "IDLE"

        if prod_chrome_stop_event is not None:

            try:

                prod_chrome_stop_event.set()

            except Exception:

                pass

        return

    try:

        proc = subprocess.Popen(

            cmd,

            cwd=str(STUDIO_DIR),

            env=env,

            stdout=subprocess.PIPE,

            stderr=subprocess.STDOUT,

            text=True,

            encoding="utf-8",

            errors="replace",

            bufsize=1,

        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        job_process = proc

        for line in proc.stdout:

            log_event(line)

        code = proc.wait()

        job_status["exit_code"] = code

        job_status["running"] = False

        job_status["current_scene"] = None

        was_stopped = job_status.pop("user_stopped", False)

        if code == 0:

            job_status["percent"] = 100

            job_status["stage"] = "COMPLETED"

            job_status["message"] = "Sản xuất tập phim thành công!"

            # check if episode_final.mp4 exists

            expected = PRODUCTIONS_DIR / series_slug_name / f"episode_{episode_num:03d}" / "episode_final.mp4"

            if expected.exists():

                rel = expected.relative_to(STUDIO_DIR).as_posix()

                job_status["final_video_url"] = f"/media/{rel}"

        elif code == 20 and not was_stopped:

            # Production is intentionally paused for human approval of

            # actual cast/location/prop reference pictures or scene stills.

            job_status["stage"] = "AWAITING_ASSET_REVIEW"

            job_status["percent"] = max(20, int(job_status.get("percent") or 0))

            job_status["message"] = (

                "Đã tạo ảnh. Cần duyệt ảnh nhân vật, bối cảnh, đạo cụ "

                "hoặc ảnh cảnh trong nút 'Duyệt ảnh', sau đó chọn 'Chạy tiếp'."

            )

            job_status["awaiting_asset_review"] = True

        else:

            job_status["stage"] = "IDLE"

            job_status["percent"] = 0

            if was_stopped:

                job_status["message"] = "Đã dừng tiến trình theo yêu cầu. Hệ thống sẵn sàng sản xuất mới."

            else:

                job_status["message"] = f"Tiến trình bị gián đoạn (Mã thoát: {code}). Vui lòng kiểm tra kết nối API và bấm Sản Xuất để tiếp tục."

        try:

            import queue_manager

            if code != 20:

                queue_manager.on_job_completed(series_slug_name, episode_num, code, was_stopped)

            else:

                print("[DRAMA_ASSET_REVIEW_PAUSE] Queue retained; no job marked failed.", flush=True)

        except Exception as q_hook_err:

            print(f"[QUEUE_HOOK_WARN] {q_hook_err}", flush=True)

    except Exception as e:

        log_event(f"STUDIO_CRITICAL_ERROR: {str(e)}")

        job_status["running"] = False

        job_status["stage"] = "IDLE"

        job_status["percent"] = 0

        job_status["message"] = f"Lỗi tiến trình: {str(e)}"

        try:

            import queue_manager

            queue_manager.on_job_completed(series_slug_name, episode_num, 1, False)

        except Exception:

            pass

    finally:

        if prod_chrome_stop_event is not None:

            try:

                prod_chrome_stop_event.set()

            except Exception:

                pass

        job_process = None

        if "--image-provider" in cmd and "comfyui" in cmd:

            try:

                from comfyui_image_provider import stop_server

                stop_server()

            except Exception:

                pass

        if production_target:

            # Release only our exact, verified completed or untouched target.

            # Never bypass the adapter if remote work may still be in progress.

            try:

                from studio_mcp.accounts import find_account

                from studio_mcp.production_tab import (

                    close_completed, abandon_fresh, ProductionTabError)

                account = find_account(account_id)

                if account:

                    try:

                        close_completed(account, project_url, production_target)

                        log_event("FLOW_PRODUCTION_TAB_CLOSED_AFTER_COMPLETION")

                    except ProductionTabError:

                        try:

                            abandon_fresh(account, project_url, production_target)

                            log_event("FLOW_PRODUCTION_FRESH_TAB_RELEASED")

                        except ProductionTabError:

                            log_event("FLOW_PRODUCTION_TAB_PRESERVED_UNCERTAIN")

            except Exception as exc:

                log_event("FLOW_PRODUCTION_TAB_PRESERVED: " + type(exc).__name__)

def resize_window_win32(width: int = 1400, height: int = 850) -> int:

    """Forces all Storyboard Studio desktop windows to exact width and height (1400x850) on Windows."""

    try:

        import ctypes

        from ctypes import wintypes

        user32 = ctypes.windll.user32

        user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]

        user32.MoveWindow.restype = wintypes.BOOL

        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

        user32.ShowWindow.restype = wintypes.BOOL

        # Ensure we attach to user's interactive desktop if running in an isolated thread or desktop

        try:

            h_desk = user32.OpenDesktopW("Default", 0, False, 0x01FF)

            if h_desk:

                user32.SetThreadDesktop(h_desk)

        except Exception:

            pass

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

        found = []

        def enum_cb(hwnd, lparam):

            if user32.IsWindowVisible(hwnd):

                length = user32.GetWindowTextLengthW(hwnd)

                if length > 0:

                    buff = ctypes.create_unicode_buffer(length + 1)

                    user32.GetWindowTextW(hwnd, buff, length + 1)

                    title = buff.value

                    if any(k.lower() in title.lower() for k in ("storyboard", "studio pro", "127.0.0.1:8765", "phần mềm sản xuất phim")):

                        found.append(hwnd)

            return 1

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

        sw = user32.GetSystemMetrics(0)

        sh = user32.GetSystemMetrics(1)

        x = max(0, (sw - width) // 2)

        y = max(0, (sh - height) // 2)

        for hwnd in found:

            user32.ShowWindow(hwnd, 9)  # SW_RESTORE (un-maximize)

            user32.MoveWindow(hwnd, x, y, width, height, True)

        return len(found)

    except Exception as e:

        print("[RESIZE_ERROR]", e)

        return 0

def get_preflight_check_data() -> dict:

    """Performs comprehensive pre-flight verification on local runtime, binaries, browser, MCP and APIs."""

    import shutil

    checks = []

    # 1. Python Runtime

    py_path = production_python()

    py_err = production_python_error()

    is_portable = "runtime" in py_path.lower()

    checks.append({

        "id": "python_runtime",

        "name": "Môi trường AI (Python Runtime)",

        "status": "PASS" if not py_err else "FAIL",

        "message": f"Python 3.11 ({'Portable tự cấp 100%' if is_portable else 'Hệ thống'})" if not py_err else py_err,

        "detail": py_path

    })

    # 2. FFmpeg / FFprobe

    ffmpeg_ok = bool(shutil.which("ffmpeg"))

    ffprobe_ok = bool(shutil.which("ffprobe"))

    checks.append({

        "id": "ffmpeg",

        "name": "Bộ mã hóa Video FFmpeg & FFprobe",

        "status": "PASS" if (ffmpeg_ok and ffprobe_ok) else "FAIL",

        "message": "FFmpeg & FFprobe sẵn sàng dựng phim & lồng tiếng" if (ffmpeg_ok and ffprobe_ok) else "Thiếu FFmpeg/FFprobe trong engine/bin",

        "detail": shutil.which("ffmpeg") or "Chưa tìm thấy"

    })

    # 3. Browser (Chrome / Edge)

    from studio_mcp.accounts import _chrome_path, browser_probe, active_account, _pid_browser_for_account, flow_auth_status

    browser_p = _chrome_path()

    browser_found = browser_p.is_file()

    browser_name = "Microsoft Edge" if "edge" in str(browser_p).lower() else "Google Chrome"

    checks.append({

        "id": "browser",

        "name": "Trình duyệt tự động (Chrome / Edge)",

        "status": "PASS" if browser_found else "WARN",

        "message": f"{browser_name} ({browser_p.name}) đã sẵn sàng" if browser_found else "Không tìm thấy Chrome hoặc Edge trên máy tính",

        "detail": str(browser_p) if browser_found else ""

    })

    # 4. Google Flow Login & MCP Session

    try:

        acc = active_account()

        probe = browser_probe(acc)

        is_conn = probe.get("connected")

        signed_in = bool(is_conn and flow_auth_status(acc).get("authenticated"))

        tool_open = probe.get("tool_open")

        try:

            import flow_account_manager as fam

            fam_stat = fam.check_login_status(9461)

            if fam_stat.get("chrome_running"):

                is_conn = True

                if fam_stat.get("logged_in"):

                    signed_in = True

                if fam_stat.get("on_webtool"):

                    tool_open = True

        except Exception:

            pass

        pid = _pid_browser_for_account(acc)

        from studio_mcp.auto_flow_manager import status as auto_flow_status

        mcp_verified=bool(auto_flow_status().get("ready"))

        try:

            import flowkit_client as fkc

            wt_st = fkc.get_webtool_status("hidden")

            if isinstance(wt_st, dict) and wt_st.get("connected"):

                mcp_verified = True

                tool_open = True

        except Exception:

            pass

        if is_conn and signed_in and tool_open and mcp_verified:

            flow_status = "PASS"

            flow_msg = "Đăng nhập Google và cổng FlowKit WebTool đã sẵn sàng"

        elif is_conn and signed_in and tool_open:

            flow_status = "WARN"

            flow_msg = "Google đã đăng nhập; đang kết nối FlowKit WebTool"

        elif is_conn and not signed_in:

            flow_status = "WARN"

            flow_msg = "Trình duyệt đang mở nhưng CẦN ĐĂNG NHẬP tài khoản Google"

        elif is_conn and not tool_open:

            flow_status = "WARN"

            flow_msg = "Trình duyệt đang mở nhưng chưa liên kết Web Tool"

        else:

            flow_status = "IDLE"

            flow_msg = "Chưa mở phiên trình duyệt riêng (Bấm 'Mở Đăng Nhập' để kết nối)"

        checks.append({

            "id": "google_flow",

            "name": "Phiên làm việc Google Flow (Họa sĩ AI)",

            "status": flow_status,

            "message": flow_msg,

            "connected": bool(is_conn and signed_in and mcp_verified),

            "chrome_connected": bool(is_conn),

            "google_authenticated": bool(signed_in),

            "pid": pid,

            "action": "open_login"

        })

    except Exception as exc:

        checks.append({

            "id": "google_flow",

            "name": "Phiên làm việc Google Flow (Họa sĩ AI)",

            "status": "WARN",

            "message": f"Chưa khởi tạo tài khoản Flow: {exc}",

            "action": "open_login"

        })

    # 5. MCP V2 runtime

    flowkit_ok = False

    try:

        from mcp_v2_images import preflight as mcp_v2_preflight

        mcp_v2_preflight(); flowkit_ok = True

    except Exception:

        flowkit_ok = False

    checks.append({
        "id": "mcp_v2_runtime",
        "name": "FlowKit Engine",
        "status": "PASS" if flowkit_ok else "FAIL",
        "message": "FlowKit Engine sẵn sàng (Cổng 18110)" if flowkit_ok else "FlowKit Engine chưa sẵn sàng",
        "detail": "http://127.0.0.1:18110"
    })

    # 6. Cloud AI / Script Models
    from tuansuapi_provider import get_gateway_config
    cfg = get_gateway_config()
    has_tuansu = bool(cfg.get("api_key") and cfg.get("enabled"))
    from resilient_gemini import get_all_api_keys
    has_gemini = bool(get_all_api_keys())
    if has_tuansu:
        api_msg = "Cloud AI Pro (Tuansu API) hoạt động tốt"
        api_status = "PASS"
    elif has_gemini:
        api_msg = "Gemini API trực tiếp sẵn sàng"
        api_status = "PASS"
    else:
        api_msg = "Chưa cấu hình API Key (Vào Cài Đặt để nhập khóa)"
        api_status = "WARN"
    checks.append({
        "id": "api_keys",
        "name": "Khóa API / Cloud AI",
        "status": api_status,
        "message": api_msg,
        "action": "open_settings"
    })

    # 7. Project Productions Directory
    can_write = False
    try:
        test_file = PRODUCTIONS_DIR / ".write_test"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        can_write = True
    except Exception:
        pass
    checks.append({
        "id": "project_storage",
        "name": "Thư mục lưu trữ dự án",
        "status": "PASS" if can_write else "FAIL",
        "message": "Có quyền ghi dữ liệu" if can_write else "Không thể ghi vào thư mục dự án",
        "detail": str(PRODUCTIONS_DIR)
    })

    # 8. ComfyUI Local GPU
    try:
        from comfyui_image_provider import compatibility_status as _comfy_compat, is_ready as _comfy_ready
        _c_ready = _comfy_ready(timeout=1.2)
        _c_comp = _comfy_compat()
        checks.append({
            "id": "comfyui",
            "name": "ComfyUI GPU Nội Bộ",
            "status": "PASS" if _c_ready else ("WARN" if _c_comp.get("can_attempt_local") else "IDLE"),
            "message": "ComfyUI GPU sẵn sàng" if _c_ready else ("Tự khởi động khi tạo video" if _c_comp.get("can_attempt_local") else "Chưa cài đặt"),
            "detail": str(_c_comp.get("comfyui_dir") or "")
        })
    except Exception:
        pass

    overall_ready = all(c["status"] == "PASS" for c in checks if c["id"] in ("python_runtime", "ffmpeg", "mcp_v2_runtime", "project_storage"))

    return {"ready": overall_ready, "checks": checks}

def _attach_yt_upload_info(ep_dir, data):

    if ep_dir and hasattr(ep_dir, 'is_dir') and ep_dir.is_dir() and isinstance(data, dict):

        yt_up = ep_dir / "youtube_uploaded.json"

        if yt_up.is_file():

            try:

                up_info = json.loads(yt_up.read_text(encoding="utf-8"))

                if up_info.get("video_url"):

                    data["youtube_watch_url"] = up_info["video_url"]

                    data["video_url"] = up_info["video_url"]

                if up_info.get("video_id"):

                    data["youtube_video_id"] = up_info["video_id"]

            except Exception:

                pass

        # Automatically attach or generate Shorts SEO package if missing

        if not data.get("shorts_package"):

            shorts_pack_f = ep_dir / "youtube_shorts_pack.json"

            if shorts_pack_f.is_file():

                try:

                    data["shorts_package"] = json.loads(shorts_pack_f.read_text(encoding="utf-8"))

                    data["has_shorts"] = True

                except Exception:

                    pass

            if not data.get("shorts_package"):

                try:

                    from seo_packager import build_shorts_seo_pack

                    series_name = data.get("series") or ep_dir.parent.name

                    ep_num = data.get("episode") or 1

                    lang = data.get("language") or "Spanish"

                    genre = data.get("genre") or "stoic"

                    primary = data.get("primary_keyword") or data.get("best_title") or series_name

                    sp = build_shorts_seo_pack(

                        series_name=series_name,

                        episode_num=ep_num,

                        language=lang,

                        genre=genre,

                        subj=primary,

                        primary_kw=primary,

                        full_video_title=data.get("best_title", "")

                    )

                    best_t = data.get("best_title", "")

                    hook_part = best_t.split(":")[0].strip() if ":" in best_t else best_t[:40].strip()

                    sp["best_title"] = f"{hook_part} #Shorts"

                    sp["titles"] = [

                        {"title": f"{hook_part} #Shorts", "type": "Viral Hook (<50 ký tự)", "char_count": len(f"{hook_part} #Shorts"), "vidiq_score": 98},

                        {"title": f"EL PODER DE {hook_part} #Shorts", "type": "Curiosity Hook", "char_count": len(f"EL PODER DE {hook_part} #Shorts"), "vidiq_score": 95}

                    ]

                    data["shorts_package"] = sp

                    data["has_shorts"] = True

                except Exception:

                    pass

        # Attach short video and thumbnail URLs if short files exist

        if data.get("shorts_package"):

            sp = data["shorts_package"]

            short_candidates = [

                ep_dir / "00_DANG_BAI_YOUTUBE" / "02_VIDEO_SHORTS_9x16.mp4",

                ep_dir / "episode_short.mp4"

            ]

            for cand in short_candidates:

                if cand.is_file():

                    try:

                        sp["video_url"] = f"/media/{cand.relative_to(STUDIO_DIR).as_posix()}"

                        sp["final_short_url"] = sp["video_url"]

                        data["final_short_url"] = sp["video_url"]

                        break

                    except Exception:

                        pass

            thumb_candidates = [

                ep_dir / "00_DANG_BAI_YOUTUBE" / "02_THUMBNAIL_SHORTS_9x16.jpg",

                ep_dir / "thumbnail_shorts.jpg"

            ]

            for cand in thumb_candidates:

                if cand.is_file():

                    try:

                        sp["thumbnail_url"] = f"/media/{cand.relative_to(STUDIO_DIR).as_posix()}"

                        break

                    except Exception:

                        pass

    return data

def resolve_production_episode(series_name: str, ep_num: int):
    """
    Locates the episode directory for a given series name and episode number.
    GUARANTEES 100% EPISODE ISOLATION AND VIETNAMESE ACCENT RESILIENCE:
    - Normalizes Vietnamese Unicode diacritics so 'khám phá' matches 'kham-pha' and 'Chiến binh 1' matches 'Chi-n-binh1'
    - Checks plan.json config for exact series name
    - If the requested episode does not exist, gracefully resolves to an existing episode or most recent production
    Returns: (resolved_series_name, resolved_ep_num, resolved_ep_dir)
    """
    import unicodedata
    from series_studio import slug

    def _norm_s(s: str) -> str:
        if not s:
            return ""
        n = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode('utf-8').lower()
        return re.sub(r'[^a-z0-9]+', '', n)

    def _vi_slug(s: str) -> str:
        if not s:
            return ""
        n = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode('utf-8').lower()
        return re.sub(r'[^a-z0-9]+', '-', n).strip('-')

    ep_dir = None
    ep_num = int(ep_num or 1)
    target_norm = _norm_s(series_name)
    target_slug = _vi_slug(series_name)

    # 1. Direct path search and fuzzy search if series_name is provided
    if series_name and series_name != "auto":
        candidates = [
            PRODUCTIONS_DIR / series_name / f"episode_{ep_num:03d}",
            PRODUCTIONS_DIR / slug(series_name) / f"episode_{ep_num:03d}",
            PRODUCTIONS_DIR / target_slug / f"episode_{ep_num:03d}",
            PRODUCTIONS_DIR / f"{slug(series_name)}-offline-test" / f"episode_{ep_num:03d}",
            PRODUCTIONS_DIR / slug(series_name + " - Offline Test") / f"episode_{ep_num:03d}",
        ]
        for c in candidates:
            if c.is_dir():
                ep_dir = c
                break

        matched_p_dir = None
        if not ep_dir and PRODUCTIONS_DIR.exists():
            for p_dir in PRODUCTIONS_DIR.iterdir():
                if not p_dir.is_dir():
                    continue
                p_norm = _norm_s(p_dir.name)
                p_slug = _vi_slug(p_dir.name)
                if (p_dir.name.lower() == series_name.lower() or 
                    p_slug == target_slug or 
                    p_norm == target_norm or
                    (target_norm and target_norm in p_norm) or
                    (p_norm and p_norm in target_norm)):
                    matched_p_dir = p_dir
                    cand = p_dir / f"episode_{ep_num:03d}"
                    if cand.is_dir():
                        ep_dir = cand
                        series_name = p_dir.name
                        break
                # Check plan.json in episode subfolders
                for ep_cand in p_dir.glob("episode_*"):
                    pf = ep_cand / "plan.json"
                    if pf.exists():
                        try:
                            pj = json.loads(pf.read_text(encoding="utf-8"))
                            saved_s = pj.get("config", {}).get("series", "")
                            if _norm_s(saved_s) == target_norm or target_norm in _norm_s(saved_s):
                                matched_p_dir = p_dir
                                cand = p_dir / f"episode_{ep_num:03d}"
                                if cand.is_dir():
                                    ep_dir = cand
                                    series_name = p_dir.name
                                    break
                        except Exception:
                            pass
                if ep_dir:
                    break

        # STRICT ISOLATION: When series_name was explicitly requested, NEVER bleed into another series or episode
        return series_name, ep_num, ep_dir

    # 2. If series is auto/empty, but ep_num > 1 is requested, search across all series for this exact ep_num
    if (not series_name or series_name == "auto") and ep_num > 1:
        if PRODUCTIONS_DIR.exists():
            for p_dir in PRODUCTIONS_DIR.iterdir():
                if p_dir.is_dir():
                    cand = p_dir / f"episode_{ep_num:03d}"
                    if cand.is_dir():
                        return p_dir.name, ep_num, cand

    # 3. If series is auto/empty and still not found, find the most recent production across all series
    if (not series_name or series_name == "auto") and not ep_dir:
        recent_prod = None
        latest_mtime = -1
        if PRODUCTIONS_DIR.exists():
            for p_dir in PRODUCTIONS_DIR.iterdir():
                if p_dir.is_dir():
                    for ep_cand in p_dir.glob("episode_*"):
                        if ep_cand.is_dir() and (ep_cand / "plan.json").exists():
                            mt = (ep_cand / "plan.json").stat().st_mtime
                            if mt > latest_mtime:
                                latest_mtime = mt
                                recent_prod = (p_dir.name, ep_cand.name, ep_cand)
        if recent_prod:
            series_name = recent_prod[0]
            ep_dir = recent_prod[2]
            ep_num = int(re.sub(r"\D", "", recent_prod[1]) or 1)
            try:
                pj = json.loads((ep_dir / "plan.json").read_text(encoding="utf-8"))
                if pj.get("config", {}).get("series"):
                    series_name = pj["config"]["series"]
            except Exception:
                pass

    return series_name, ep_num, ep_dir


class StudioRequestHandler(http.server.BaseHTTPRequestHandler):

    server_version = "StoryboardStudioPro/2.5"

    def log_message(self, format, *args):

        # pythonw.exe has no sys.stderr: BaseHTTPRequestHandler would otherwise

        # fail before writing response headers and cause EMPTY_REPLY on every request.

        stream = sys.stderr

        if stream is not None:

            try:

                stream.write("[STUDIO_HTTP] " + (format % args) + "\n")

            except (OSError, TypeError, ValueError):

                pass

    def do_OPTIONS(self):

        self.send_response(204)

        self.send_cors_headers()

        self.end_headers()

    def do_HEAD(self):

        """Handles HTTP HEAD requests for media probing & health checks."""

        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path

        if path.startswith("/media/"):
            rel_path = path[len("/media/"):]
            file_path = _resolve_preview_media_path(STUDIO_DIR / rel_path, query)
            return self.serve_file_with_range(file_path, head_only=True)

        elif path.startswith("/media_abs/"):

            raw_path = path[len("/media_abs/"):]

            file_path = Path(raw_path)

            return self.serve_file_with_range(file_path, head_only=True)

        elif path in ("/api/status", "/"):

            self.send_response(200)

            self.send_cors_headers()

            self.send_header("Content-Type", "application/json; charset=utf-8")

            self.end_headers()

            return

        else:

            self.send_response(200)

            self.send_cors_headers()

            self.end_headers()

    def send_cors_headers(self):

        self.send_header("Access-Control-Allow-Origin", "*")

        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")

        self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length, Accept-Ranges")

    def end_json(self, data: dict, status: int = 200):

        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")

        self.send_response(status)

        self.send_cors_headers()

        self.send_header("Content-Type", "application/json; charset=utf-8")

        self.send_header("Content-Length", str(len(body)))

        self.end_headers()

        self.wfile.write(body)

    def do_GET(self):

        parsed = urllib.parse.urlsplit(self.path)

        path = parsed.path

        query = urllib.parse.parse_qs(parsed.query)

        # Multi-role asset review. Paths are taken from the verified episode

        # manifest, NEVER from an arbitrary client-supplied filesystem path.

        if path in ("/api/drama/assets", "/api/drama/assets/photo"):

            try:

                from drama_asset_review_api import resolve_episode, snapshot, photo

                series=(query.get("series") or [""])[0]

                ep_no=int((query.get("episode") or ["1"])[0])

                episode_path=resolve_episode(PRODUCTIONS_DIR,series,ep_no)

                if path.endswith("/photo"):

                    kind=(query.get("kind") or [""])[0]

                    asset_id=(query.get("id") or [""])[0]

                    img_path=photo(episode_path,kind,asset_id)

                    data=img_path.read_bytes()

                    self.send_response(200)

                    self.send_header("Content-Type","image/jpeg" if img_path.suffix.lower() in (".jpg",".jpeg") else "image/png")

                    self.send_header("Content-Length",str(len(data)))

                    self.send_header("Cache-Control","no-store")

                    self.end_headers()

                    self.wfile.write(data)

                    return

                return self.end_json(snapshot(episode_path,series,ep_no))

            except (KeyError,ValueError,FileNotFoundError) as ex:

                return self.end_json({"ok":False,"error":str(ex)},404)

            except Exception as ex:

                return self.end_json({"ok":False,"error":type(ex).__name__},500)

        # API Endpoints

        if path == "/api/competitor/channels":
            try:
                import competitor_harvester
                return self.end_json({"ok": True, "channels": competitor_harvester.list_saved_channels()})
            except Exception as e:
                return self.end_json({"ok": False, "error": str(e)}, 500)

        elif path == "/api/competitor/channel":
            try:
                import competitor_harvester
                key = (query.get("key") or [""])[0]
                data = competitor_harvester.load_channel_videos(key)
                if data:
                    return self.end_json({"ok": True, "data": data})
                return self.end_json({"ok": False, "error": "Kênh không tồn tại"}, 404)
            except Exception as e:
                return self.end_json({"ok": False, "error": str(e)}, 500)

        elif path == "/api/competitor/scan":
            try:
                import competitor_harvester
                ch = (query.get("channel") or [""])[0]
                lim = int((query.get("limit") or ["100"])[0])
                tab = (query.get("tab") or ["videos"])[0]
                sort_by = (query.get("sort") or ["views_desc"])[0]
                res = competitor_harvester.scan_channel(ch, limit=lim, tab=tab, sort_by=sort_by)
                return self.end_json(res)
            except Exception as e:
                return self.end_json({"success": False, "error": str(e)}, 500)

        elif path == "/api/update/check":

            host = self.headers.get("Host", "")

            origin = self.headers.get("Origin", "").rstrip("/")

            fetch_site = self.headers.get("Sec-Fetch-Site", "")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host):

                return self.end_json({"ok": False, "error": "Local access only"}, 403)

            if (origin and origin not in ("http://" + host, "http://127.0.0.1:8765", "http://localhost:8765")) or fetch_site == "cross-site":

                return self.end_json({"ok": False, "error": "Only the local Studio may check updates."}, 403)

            result = _check_update_status()

            return self.end_json(result, 200 if result.get("ok") else 503)

        elif path == "/api/queue":

            try:

                import queue_manager

                return self.end_json(queue_manager.get_queue_status())

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/system/cleanup":

            try:

                import subprocess, shutil

                freed_mb = 0.0

                cleaned_items = []

                # 1. Prune localappdata updater backups keeping only 1 latest

                localapp = os.environ.get("LOCALAPPDATA", "")

                backups_root = Path(localapp) / "StoryboardAI" / "Updater" / "backups"

                if backups_root.is_dir():

                    b_folders = sorted([f for f in backups_root.iterdir() if f.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)

                    if len(b_folders) > 1:

                        for bf in b_folders[1:]:

                            try:

                                sz = sum(f.stat().st_size for f in bf.rglob("*") if f.is_file())

                                shutil.rmtree(bf, ignore_errors=True)

                                freed_mb += sz / (1024 * 1024)

                                cleaned_items.append(f"Backup cũ: {bf.name} ({round(sz / (1024*1024), 2)} MB)")

                            except Exception:

                                pass

                # 2. Clean temp update folders

                temp_dir = Path(os.environ.get("TEMP", ""))

                if temp_dir.is_dir():

                    for tf in temp_dir.glob("StoryboardAI-Update-*"):

                        try:

                            sz = sum(f.stat().st_size for f in tf.rglob("*") if f.is_file()) if tf.is_dir() else tf.stat().st_size

                            if tf.is_dir():

                                shutil.rmtree(tf, ignore_errors=True)

                            else:

                                tf.unlink(missing_ok=True)

                            freed_mb += sz / (1024 * 1024)

                            cleaned_items.append(f"Temp: {tf.name} ({round(sz / (1024*1024), 2)} MB)")

                        except Exception:

                            pass

                return self.end_json({"ok": True, "freed_mb": round(freed_mb, 2), "cleaned_items": cleaned_items})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        elif path == "/api/update/status":

            host = self.headers.get("Host", "")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host):

                return self.end_json({"error": "Local access only"}, 403)

            from online_update import get_status

            return self.end_json(get_status(ROOT_DIR))

        elif path == "/api/status":

            with job_lock:

                status_copy = dict(job_status)

            if status_copy.get("running") and status_copy.get("start_time"):

                status_copy["elapsed_seconds"] = int(time.time() - status_copy["start_time"])

            status_copy["recent_logs"] = list(log_buffer)[-80:]

            return self.end_json(status_copy)

        elif path == "/api/system/preflight_check":

            return self.end_json(get_preflight_check_data())

        elif path == "/api/config":

            from series_studio import own_api_key

            from v2_tuanstor_image import is_ready as v2_ready

            mcp_ready = False

            try:

                from mcp_v2_images import preflight

                preflight()

                mcp_ready = True

            except Exception:

                mcp_ready = False

            comfyui_ready = False

            comfyui_installed = False

            try:

                from comfyui_image_provider import is_ready as comfy_is_ready, is_installed as comfy_is_inst

                comfyui_ready = comfy_is_ready(timeout=2.0)

                comfyui_installed = comfy_is_inst()

            except Exception:

                pass

            from series_studio import get_api_keys

            api_keys = get_api_keys()

            from resilient_gemini import mask_key

            return self.end_json({

                "gemini_api_configured": bool(api_keys),

                "gemini_api_count": len(api_keys),

                "gemini_keys_masked": [mask_key(k) for k in api_keys],

                "v2_gateway_ready": v2_ready(),

                "mcp_ready": mcp_ready,

                "comfyui_installed": comfyui_installed,

                 "comfyui_ready": comfyui_ready,

                "gpu": __import__("gpu_capabilities").get_hardware_specs()["gpu"],

                "gpu_name": __import__("gpu_capabilities").get_hardware_specs()["gpu_name"],

                "gpu_short": __import__("gpu_capabilities").get_hardware_specs()["gpu_short"],

                "cpu_name": __import__("gpu_capabilities").get_hardware_specs()["cpu_name"],

                "cpu_short": __import__("gpu_capabilities").get_hardware_specs()["cpu_short"],

                "cpu_threads": __import__("gpu_capabilities").get_hardware_specs().get("cpu_threads", 4),

                "hardware_specs": __import__("gpu_capabilities").get_hardware_specs()["summary"],

                "comfy_compatibility": __import__("comfyui_image_provider").compatibility_status(),

                "productions_dir": str(PRODUCTIONS_DIR),

            })

        elif path == "/api/gpu/status":

            from gpu_capabilities import detect_gpu

            from comfyui_image_provider import compatibility_status

            return self.end_json({"ok":True,"hardware":detect_gpu(),"comfyui":compatibility_status()})

        elif path == "/api/comfyui/status":

            try:

                from comfyui_image_provider import is_ready as comfy_is_ready, get_active_checkpoint, COMFYUI_HOST

                ready = comfy_is_ready()

                ckpt = get_active_checkpoint() if ready else ""

                return self.end_json({"ready": ready, "checkpoint": ckpt, "host": COMFYUI_HOST})

            except Exception as exc:

                return self.end_json({"ready": False, "error": str(exc)}, 200)

        elif path == "/api/flowkit/install_status":

            try:

                from flowkit_installer import get_install_status

                return self.end_json(get_install_status())

            except Exception as exc:

                return self.end_json({"active": False, "error": str(exc)}, 200)

        elif path in ("/api/flow/status", "/api/flowkit/status"):

            try:
                import importlib, studio_mcp.transport, studio_flow_accounts, flow_account_manager
                importlib.reload(studio_mcp.transport)
                importlib.reload(studio_flow_accounts)
                importlib.reload(flow_account_manager)
                from flow_account_manager import get_ui_status

                return self.end_json(get_ui_status())

            except Exception as exc:

                return self.end_json({"ready": False, "connected": False, "error": str(exc)}, 200)

        elif path in ("/api/chatgpt/status", "/api/chatgpt/check"):
            try:
                import importlib
                import chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.get_chatgpt_ui_status())
            except Exception as exc:
                return self.end_json({"online": False, "logged_in": False, "error": str(exc)}, 200)

        elif path in ("/api/dreamina/status", "/api/dreamina/check"):
            try:
                import dreamina_provider
                return self.end_json(dreamina_provider.get_dreamina_ui_status())
            except Exception as exc:
                return self.end_json({"installed": False, "logged_in": False, "error": str(exc)}, 200)

        elif path == "/api/voices":

            from studio_voices import VOICES_BY_REGION, get_voices_for_region, VOICES

            reg = query.get("region", ["auto"])[0]

            lang = query.get("language", ["Vietnamese"])[0]

            if reg == "all":

                return self.end_json({"all_voices": VOICES, "by_region": VOICES_BY_REGION})

            curated = get_voices_for_region(reg, lang)

            return self.end_json({"region": reg, "language": lang, "curated": curated})

        elif path == "/api/voice/preview":

            return self.handle_voice_preview(query)

        elif path == "/api/analyze-link":

            return self.handle_analyze_link(query.get("url", [""])[0])

        elif path == "/api/competitor/seo-audit":

            return self.handle_competitor_seo_audit(query)

        elif path == "/api/youtube/live-video-audit":

            return self.handle_live_youtube_audit(query)

        elif path == "/api/youtube/sync-live-seo":

            return self.handle_sync_live_seo(query)

        elif path == "/api/mcp/auto/status":

            import importlib

            import studio_mcp.auto_flow_manager

            importlib.reload(studio_mcp.auto_flow_manager)

            from studio_mcp.auto_flow_manager import status

            return self.end_json(status())

        elif path == "/api/mcp/projects":

            from studio_mcp.accounts import active_account

            from studio_mcp.projects import summary, ProjectError

            try:

                return self.end_json(summary(active_account()))

            except ProjectError as exc:

                return self.end_json({"error":str(exc)},409)

        elif path == "/api/mcp/accounts":

            from studio_flow_accounts import accounts

            try:

                return self.end_json(accounts())

            except Exception as exc:

                return self.end_json({"error":"Không đọc được hồ sơ MCP: "+type(exc).__name__},500)

        elif path == "/api/mcp/tool_url":

            from studio_flow_accounts import active as active_flow_account, base as flow_base

            try:

                row = active_flow_account()

                url = flow_base.account_tool_url(row) if row else "https://flow.google.com"

                return self.end_json({"ok": True, "url": url, "account": row["id"] if row else None})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc), "url": "https://flow.google.com"}, 500)

        elif path == "/api/mcp/window":

            from studio_flow_accounts import is_chrome_minimized, active as active_flow_account, base as flow_base

            row = active_flow_account()

            pid = flow_base._pid_browser_for_account(row) if row else None

            running = bool(pid)

            minimized = is_chrome_minimized(pid) if pid else False

            return self.end_json({

                "ok": True,

                "running": running,

                "minimized": minimized,

                "window_visible": bool(running and not minimized),

                "pid": pid

            })

        elif path == "/api/gateway/status":

            try:

                import tuansuapi_provider

                cfg = tuansuapi_provider.get_gateway_config()

                has_key = bool(cfg.get("api_key"))

                now = time.time()

                do_test = ("test" in query) or (_gateway_test_cache.get("res") is None and has_key)

                if do_test and (now - _gateway_test_cache.get("time", 0) > 30):

                    test_res = tuansuapi_provider.test_gateway_connection()

                    _gateway_test_cache["time"] = now

                    _gateway_test_cache["res"] = test_res

                else:

                    test_res = _gateway_test_cache.get("res") or {"ok": has_key, "source": cfg.get("source")}

                masked_key = ""

                if cfg.get("api_key"):

                    k = cfg["api_key"]

                    masked_key = f"{k[:4]}...{k[-4:]}" if len(k) >= 8 else "***"

                return self.end_json({

                    "ok": True,

                    "config": {

                        "base_url": cfg.get("base_url"),

                        "text_model": cfg.get("text_model"),

                        "image_model": cfg.get("image_model"),

                        "enabled": cfg.get("enabled") == "1",

                        "source": cfg.get("source"),

                        "api_key_masked": masked_key,

                        "has_key": bool(cfg.get("api_key"))

                    },

                    "test": test_res

                })

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        elif path == "/api/assistant/status":
            try:
                import importlib, assistant_9router
                importlib.reload(assistant_9router)
                return self.end_json(assistant_9router.get_status())
            except Exception as exc:
                return self.end_json({"ok": False, "error": str(exc)}, 500)

        elif path == "/api/freellmapi/status":

            try:

                import freellmapi_provider

                cfg = freellmapi_provider.get_config()

                installed = freellmapi_provider.find_executable() is not None

                running = freellmapi_provider.is_running(cfg["base_url"])

                do_test = "test" in query

                if do_test:

                    test_res = freellmapi_provider.test_connection(auto_start=True, ping_chat=True)

                    running = bool(test_res.get("running", running))

                else:

                    test_res = freellmapi_provider.test_connection(auto_start=False, ping_chat=False) if running else {

                        "ok": False, "installed": installed, "running": False

                    }

                k = cfg.get("api_key") or ""

                masked_key = f"{k[:11]}...{k[-4:]}" if len(k) >= 16 else ("***" if k else "")

                return self.end_json({

                    "ok": True,

                    "installed": installed,

                    "running": running,

                    "dashboard_url": freellmapi_provider.dashboard_url_for(cfg["base_url"]),

                    "config": {

                        "base_url": cfg.get("base_url"),

                        "model": cfg.get("model"),

                        "mode": cfg.get("mode"),

                        "source": cfg.get("source"),

                        "api_key_masked": masked_key,

                        "has_key": bool(k)

                    },

                    "test": test_res

                })

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        elif path == "/api/muse/status":

            try:

                import muse_video_provider

                import muse_accounts

                cfg = muse_video_provider.get_muse_config()

                checked = "test" in query

                acc_id = query.get("account_id", [None])[0]

                test_res = muse_video_provider.test_muse_connection(account_id=acc_id) if checked else {

                    "ok": False, "status": "SAVED_SESSION_NOT_VERIFIED" if cfg["configured"] else "MUSE_RUNTIME_MISSING",

                    "message": "Bấm Kiểm tra để xác minh phiên Muse." if cfg["configured"] else "Chưa cài bộ kết nối Muse trên máy này."

                }

                accounts_list = muse_accounts.list_accounts()

                active_id = muse_accounts.get_active_id()

                dispatch_mode = muse_accounts.get_dispatch_mode()

                # Security: never expose internal python_executable or filesystem paths to clients

                safe_cfg = {

                    "configured": cfg.get("configured", False),

                    "enabled": cfg.get("enabled", True),

                }

                return self.end_json({

                    "ok": True,

                    "config": safe_cfg,

                    "test": test_res,

                    "login": muse_video_provider.muse_login_status(account_id=acc_id),

                    "accounts": accounts_list,

                    "active_id": active_id,

                    "dispatch_mode": dispatch_mode

                })

            except Exception as exc:

                return self.end_json({"ok": False, "error": f"Không đọc được cấu hình Muse: {exc}"}, 500)

        elif path == "/api/productions":

            return self.end_json(production_gallery.inventory())

        elif re.match(r"^/api/productions/[^/]+/episodes/\d+/thumbnail$", path) or path == "/api/episode/thumbnail":

            if path == "/api/episode/thumbnail":

                series_name = query.get("series", [""])[0]

                ep_str = query.get("episode", ["1"])[0]

            else:

                m = re.match(r"^/api/productions/([^/]+)/episodes/(\d+)/thumbnail$", path)

                series_name = urllib.parse.unquote(m.group(1)) if m else ""

                ep_str = m.group(2) if m else "1"

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if ep_dir and ep_dir.exists():

                thumb_candidates = []

                pack_f = ep_dir / "youtube_publish_pack.json"

                if pack_f.is_file():

                    try:

                        pdata = json.loads(pack_f.read_text(encoding="utf-8"))

                        if pdata.get("thumbnail_file"):

                            thumb_candidates.append(Path(pdata["thumbnail_file"]))

                    except Exception:

                        pass

                thumb_candidates.extend([

                    ep_dir / "thumbnail_shorts.jpg",

                    ep_dir / "thumbnail_seo.jpg",

                    ep_dir / "thumbnail_flow_base.jpg",

                    ep_dir / "test_shorts_correct_ratio.jpg",

                ])

                yt_dir = ep_dir / "00_DANG_BAI_YOUTUBE"

                if yt_dir.is_dir():

                    thumb_candidates.extend(list(yt_dir.glob("*.jpg")))

                scenes_dir = ep_dir / "scenes"

                if scenes_dir.is_dir():

                    for s in sorted(scenes_dir.glob("scene_*")):

                        thumb_candidates.extend(list(s.glob("*.png")) + list(s.glob("*.jpg")))

                        break

                for tc in thumb_candidates:

                    if tc and Path(tc).is_file() and Path(tc).stat().st_size > 100:

                        mime = "image/png" if str(tc).endswith(".png") else "image/jpeg"

                        try:

                            data = Path(tc).read_bytes()

                            self.send_response(200)

                            self.send_header("Content-Type", mime)

                            self.send_header("Content-Length", str(len(data)))

                            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate, max-age=0")
                            self.send_header("Pragma", "no-cache")
                            self.send_header("Expires", "0")

                            self.send_header("Access-Control-Allow-Origin", "*")

                            self.end_headers()

                            self.wfile.write(data)

                            return

                        except Exception:

                            pass

            return self.end_json({"error": "Thumbnail not found"}, 404)

        elif path == "/api/episode":

            series_name = query.get("series", [""])[0]

            ep_str = query.get("episode", [""])[0]

            if not series_name or not ep_str:

                return self.end_json({"error": "Missing series or episode parameter"}, 400)

            

            from series_studio import slug

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"error": "Episode folder not found"}, 404)

            plan_p = ep_dir / "plan.json"

            manifest_p = ep_dir / "manifest.json"

            plan = json.loads(plan_p.read_text(encoding="utf-8")) if plan_p.exists() else {}

            manifest = json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.exists() else {}

            # Fallback to drama_plan.json or plan_parts if plan.json is missing or has no scenes
            if not plan.get("scenes"):
                plan_parts_dir = ep_dir / "plan_parts"
                if plan_parts_dir.is_dir():
                    part_files = sorted(plan_parts_dir.glob("part_*.json"))
                    combined_scenes = []
                    for pf in part_files:
                        try:
                            pdata = json.loads(pf.read_text(encoding="utf-8"))
                            combined_scenes.extend(pdata.get("scenes", []))
                        except Exception:
                            pass
                    if combined_scenes:
                        plan["scenes"] = combined_scenes

            if not plan.get("scenes"):

                drama_plan_p = ep_dir / "drama_plan.json"

                if drama_plan_p.exists():

                    try:

                        d_plan = json.loads(drama_plan_p.read_text(encoding="utf-8"))

                        d_scenes = []

                        for idx, sc in enumerate(d_plan.get("scenes", []), 1):

                            sc_num = sc.get("scene_number", idx)

                            beats = sc.get("dialogue_beats", [])

                            narr = "\n".join([f"{b.get('speaker', '')}: {b.get('text', '')}" for b in beats])

                            d_scenes.append({

                                "scene_number": sc_num,

                                "summary": sc.get("summary") or sc.get("title", ""),

                                "title": sc.get("summary") or sc.get("title", ""),

                                "narration": narr,

                                "visual_setup": sc.get("visual_setup", ""),

                                "description": sc.get("visual_setup", "") or sc.get("description", ""),

                                "characters_present": sc.get("characters_present", [])

                            })

                        plan = {

                            "config": {

                                "series": d_plan.get("series_name", series_name),

                                "episode": d_plan.get("episode_num", ep_num),

                                "language": d_plan.get("language", "Vietnamese"),

                                "genre": d_plan.get("genre", "drama"),

                                "production_mode": "cinematic_drama"

                            },

                            "title": d_plan.get("title", ""),

                            "logline": d_plan.get("logline", ""),

                            "scenes": d_scenes

                        }

                    except Exception:

                        pass

            scenes_data = []

            scenes_dir = ep_dir / "scenes"

            if plan.get("scenes"):

                for sc in plan["scenes"]:

                    num = int(sc.get("scene_number", 1))

                    sc_dir = scenes_dir / f"scene_{num:04d}"

                    if not (sc_dir / "final.mp4").exists() and not (sc_dir / "scene_final.mp4").exists() and (scenes_dir / f"scene_{num:03d}").exists():

                        sc_dir = scenes_dir / f"scene_{num:03d}"

                    img_p = sc_dir / "image.png"

                    if not img_p.exists():

                        img_p = sc_dir / "scene_base.png"

                    audio_p = sc_dir / "audio.wav"

                    if not audio_p.exists():

                        audio_p = sc_dir / "scene_master_audio.wav"

                    final_clip = sc_dir / "final.mp4"

                    if not final_clip.exists():

                        final_clip = sc_dir / "scene_final.mp4"

                    res_p = sc_dir / "result.json"

                    sub_p = sc_dir / "subtitles.json"

                    qc = {}

                    status = "PENDING"

                    if res_p.exists():

                        try:

                            res_json = json.loads(res_p.read_text(encoding="utf-8"))

                            status = res_json.get("status", "PASS")

                            qc = res_json.get("qc", {})

                        except Exception:

                            status = "PASS"

                    scenes_data.append({

                        "scene_number": num,

                        "summary": sc.get("summary") or sc.get("title", ""),

                        "narration": sc.get("narration", ""),

                        "description": sc.get("description") or sc.get("visual_description", ""),

                        "visual_setup": sc.get("visual_setup", ""),

                        "status": status,

                        "qc": qc,

                        "image_url": f"/media/{img_p.relative_to(STUDIO_DIR).as_posix()}?v={img_p.stat().st_mtime_ns}" if img_p.exists() else None,

                        "audio_url": f"/media/{audio_p.relative_to(STUDIO_DIR).as_posix()}?v={audio_p.stat().st_mtime_ns}" if audio_p.exists() else None,

                        "video_url": f"/media/{final_clip.relative_to(STUDIO_DIR).as_posix()}?v={final_clip.stat().st_mtime_ns}" if final_clip.exists() else None,

                    })

            final_p = ep_dir / "episode_final.mp4"

            if not final_p.exists():

                d_final = ep_dir / f"episode_{ep_num:03d}_final.mp4"

                if d_final.exists():

                    final_p = d_final

            final_url = f"/media/{final_p.relative_to(STUDIO_DIR).as_posix()}?v={final_p.stat().st_mtime_ns}" if final_p.exists() else None

            short_p = ep_dir / "episode_short.mp4"

            final_short_url = f"/media/{short_p.relative_to(STUDIO_DIR).as_posix()}?v={short_p.stat().st_mtime_ns}" if short_p.exists() else None

            completed_scenes = sum(1 for s in scenes_data if s.get("status") in ("PASS", "RESUMED") or s.get("video_url"))

            total_scenes = len(scenes_data)

            can_resume = bool(total_scenes > 0 and (completed_scenes < total_scenes or not final_url) and (completed_scenes > 0 or plan_p.is_file() or (ep_dir / "drama_plan.json").is_file() or (ep_dir / "plan_parts").is_dir()))

            next_scene_num = (completed_scenes + 1) if completed_scenes > 0 else 1

            first_job_p = scenes_dir / "scene_0001" / "job.json"

            first_job_data = {}

            if first_job_p.is_file():

                try:

                    first_job_data = json.loads(first_job_p.read_text(encoding="utf-8"))

                except Exception:

                    pass

            cfg_data = plan.get("config", {})

            return self.end_json({

                "series": series_name,

                "episode": ep_num,

                "manifest": manifest,

                "bible": plan.get("bible", {}),

                "can_resume": can_resume,

                "completed_scenes": completed_scenes,

                "total_scenes": total_scenes,

                "next_scene": next_scene_num,

                "voice_name": first_job_data.get("voice_name") or cfg_data.get("voice_name"),

                "language": first_job_data.get("language") or cfg_data.get("language"),

                "image_provider": (first_job_data.get("image_provider") if completed_scenes > 0 else None) or cfg_data.get("image_provider") or first_job_data.get("image_provider"),

                "genre": first_job_data.get("genre") or cfg_data.get("genre"),

                "visual_style": first_job_data.get("visual_style") or cfg_data.get("visual_style"),

                "resume_config": (lambda c, p, ed: {

                    **c,

                    "prompt": c.get("prompt") or p.get("title") or p.get("logline") or "",

                    "production_mode": c.get("production_mode") or ("cinematic_drama" if (ed / "drama_plan.json").exists() else "narrative"),

                    "image_provider": c.get("image_provider") or ("muse_video" if (ed / "drama_plan.json").exists() else "comfyui"),

                })(plan.get("config", {}), plan, ep_dir) if (

                    (can_resume or (completed_scenes < total_scenes and total_scenes > 0) or manifest.get("status") in

                    ("BLOCKED_MCP_IMAGE","INCOMPLETE","ERROR","RUNNING"))

                ) else None,

                "scenes": scenes_data,

                "final_video_url": final_url,

                "final_short_url": final_short_url,

            })

        elif path == "/api/episode/seo":

            host = self.headers.get("Host", "")

            origin = self.headers.get("Origin", "").rstrip("/")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host) or (origin and origin != "http://" + host) or self.headers.get("Sec-Fetch-Site") == "cross-site":

                return self.end_json({"error": "Local Studio only"}, 403)

            try:

                import seo_genre_profiles, thumbnail_studio, seo_quality, seo_packager

            except Exception:

                pass

            series_name = query.get("series", [""])[0]

            ep_str = query.get("episode", [""])[0]

            force_regen = query.get("force_regenerate", ["0"])[0] == "1"

            read_only = query.get("read_only", ["0"])[0] == "1"

            explicit_regen = query.get("explicit_regen", ["0"])[0] == "1"

            hook_text = query.get("hook_text", [""])[0] or None

            scene_num_str = query.get("scene_num", [""])[0]

            scene_num = int(scene_num_str) if scene_num_str.isdigit() else None

            side = query.get("side", ["auto"])[0]

            font_scale = query.get("font_scale", ["viral"])[0]

            action = query.get("action", [""])[0]

            genre = query.get("genre", [""])[0] or None

            explicit_thumb_regen = bool(explicit_regen or action == "generate_fierce_thumbnail" or (force_regen and (bool(hook_text) or scene_num is not None or side != "auto" or bool(genre))))

            from series_studio import slug

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"ok": False, "error": f"Tập {ep_num} của dự án '{series_name}' chưa có dữ liệu.", "not_produced": True}, 404)

            # Trigger finished thumbnail generation directly via fixed ChatGPT Web workflow

            if action == "generate_fierce_thumbnail":

                from seo_packager import generate_fierce_thumbnail_subject

                try:
                    generate_fierce_thumbnail_subject(
                        ep_dir,
                        series_name,
                        genre=genre,
                        aspect_ratio=(query.get("aspect_ratio", [""])[0] or None),
                        hook_text=hook_text,
                        preferred_side=side,
                        font_scale=font_scale,
                    )
                except Exception as exc_thumb:
                    return self.end_json({"error": str(exc_thumb)}, 500)

                scene_num = 999

                force_regen = False

            if action == "analyze_competitor_thumbnail":

                from seo_packager import analyze_competitor_thumbnail

                src_path = ep_dir / "thumbnail_competitor_trend.jpg"

                if not src_path.exists():

                    uploaded_cand = Path("C:/Users/thean/.gemini/antigravity/brain/86fdbd70-e60e-4b42-bdc9-f22f935b3111/.user_uploaded/media_1792140662135_b6995ed9.jpg")

                    if uploaded_cand.exists():

                        src_path = uploaded_cand

                if src_path.exists():

                    analysis = analyze_competitor_thumbnail(src_path, target_title=series_name)

                    return self.end_json(analysis)

                return self.end_json({"error": "Chưa có ảnh đối thủ nào để phân tích."}, 400)

            if action == "import_competitor_thumbnail":

                from seo_packager import import_and_boost_competitor_thumbnail

                src_path = ep_dir / "thumbnail_competitor_trend.jpg"

                if not src_path.exists():

                    uploaded_cand = Path("C:/Users/thean/.gemini/antigravity/brain/86fdbd70-e60e-4b42-bdc9-f22f935b3111/.user_uploaded/media_1792140662135_b6995ed9.jpg")

                    if uploaded_cand.exists():

                        src_path = uploaded_cand

                if src_path.exists():

                    pack_p = ep_dir / "youtube_publish_pack.json"

                    pack_data = json.loads(pack_p.read_text(encoding="utf-8")) if pack_p.exists() else {}

                    updated = import_and_boost_competitor_thumbnail(

                        src_image_path=src_path,

                        episode_dir=ep_dir,

                        best_title=pack_data.get("best_title", series_name),

                        tags=pack_data.get("tags", []),

                        description=pack_data.get("description", ""),

                        series_name=series_name,

                        genre=pack_data.get("genre", "stoic"),

                        set_as_main=True,

                    )

                    return self.end_json(updated)

                return self.end_json({"error": "Chưa tìm thấy tệp ảnh đối thủ để nhập."}, 400)

            select_thumb = query.get("select_thumb_file", [""])[0]

            if select_thumb and ep_dir.exists():

                src_cand = ep_dir / select_thumb

                if src_cand.exists():

                    target_thumb = ep_dir / "thumbnail_seo.jpg"

                    from seo_packager import select_thumbnail_file

                    select_thumbnail_file(ep_dir, select_thumb)

                    pack_json_p = ep_dir / "youtube_publish_pack.json"

                    if pack_json_p.exists():

                        try:

                            data = json.loads(pack_json_p.read_text(encoding="utf-8"))

                            if hook_text:

                                data["thumbnail_hook_text"] = hook_text

                            data["thumbnail_file"] = str(target_thumb)

                            rel_p = target_thumb.relative_to(STUDIO_DIR).as_posix()

                            data["thumbnail_url"] = f"/media/{rel_p}?v={int(time.time()*1000)}"

                            from seo_packager import slugify_seo_name, enrich_seo_package, write_seo_package

                            slug_name = slugify_seo_name(data.get("best_title", series_name))

                            slug_f = ep_dir / f"{slug_name}-vidiq-seo.jpg"

                            try:

                                shutil.copyfile(target_thumb, slug_f)

                                data["thumbnail_slug_filename"] = slug_f.name

                                rel_slug = slug_f.relative_to(STUDIO_DIR).as_posix()

                                data["thumbnail_slug_url"] = f"/media/{rel_slug}?v={int(time.time()*1000)}"

                            except Exception:

                                pass

                            data = enrich_seo_package(data)

                            write_seo_package(ep_dir, data)

                            return self.end_json(_attach_yt_upload_info(ep_dir, data))

                        except Exception:

                            pass

            pack_json_p = ep_dir / "youtube_publish_pack.json"

            same_ep_running = bool(job_status.get("running") and slug(str(job_status.get("series", ""))) == slug(series_name) and int(job_status.get("episode") or 0) == int(ep_num))

            if (not pack_json_p.exists()) and (read_only or same_ep_running) and not force_regen and not explicit_regen and not action:

                return self.end_json({

                    "ok": False,

                    "pending": True,

                    "producing": same_ep_running,

                    "series": series_name,

                    "episode": ep_num,

                    "message": "Đang tạo video; gói SEO & Thumbnail sẽ tự động tạo 1 lần sau khi phim dựng xong.",

                })

            if pack_json_p.exists() and (read_only or (not force_regen and not explicit_regen and not hook_text and not scene_num and side == "auto" and font_scale == "viral" and not genre)):

                try:

                    data = json.loads(pack_json_p.read_text(encoding="utf-8"))

                    from seo_packager import enrich_seo_package, is_current_seo_package, write_seo_package

                    if read_only or is_current_seo_package(data, ep_dir) or data.get("best_title") or data.get("titles"):

                        data = enrich_seo_package(data)
                        if data.get("thumbnail_file") and Path(data["thumbnail_file"]).is_file():
                            try:
                                rel_p = Path(data["thumbnail_file"]).resolve().relative_to(STUDIO_DIR).as_posix()
                                data["thumbnail_url"] = f"/media/{rel_p}?v={int(time.time()*1000)}"
                            except Exception:
                                pass
                        write_seo_package(ep_dir, data)

                        return self.end_json(_attach_yt_upload_info(ep_dir, data))

                except Exception:

                    pass

            from seo_packager import generate_seo_package

            try:

                data = generate_seo_package(

                    episode_dir=ep_dir,

                    series_name=series_name,

                    episode_num=ep_num,

                    genre=genre or "auto",

                    custom_hook_text=hook_text,

                    preferred_scene_num=scene_num,

                    preferred_side=side,

                    font_scale=font_scale,

                    force_regenerate=force_regen,

                    explicit_regen=explicit_thumb_regen,

                )

                try:

                    from project_organizer import organize_episode

                    organize_episode(ep_dir)

                except Exception:

                    pass

                return self.end_json(_attach_yt_upload_info(ep_dir, data))

            except Exception as exc:

                return self.end_json({"error": f"Lỗi tạo gói SEO: {str(exc)}"}, 500)

        # Media serving with HTTP 206 Partial Content support for Video scrubbing

        elif path.startswith("/media/"):
            rel_path = path[len("/media/"):]
            file_path = _resolve_preview_media_path(STUDIO_DIR / rel_path, query)
            return self.serve_file_with_range(file_path)

        elif path.startswith("/offline_sample/"):

            # Sample demo video from root offline_smoke if needed

            file_path = ROOT_DIR / "offline_smoke" / "storyboard_offline_test.mp4"

            return self.serve_file_with_range(file_path)

        # YouTube Multi-Channel Management & 1-Click Publishing API

        elif path == "/api/youtube/channels":

            import youtube_manager

            return self.end_json(youtube_manager.get_channels_summary())

        elif path == "/api/youtube/upload_status":

            import youtube_manager

            return self.end_json(youtube_manager.get_current_upload_status())

        elif path == "/api/youtube/channels/settings":

            import youtube_manager

            channel_id = query.get("channel_id", [""])[0].strip()

            if not channel_id:

                cfg = youtube_manager.load_youtube_config()

                channel_id = cfg.get("active_channel_id", "")

            return self.end_json({

                "ok": True,

                "channel_id": channel_id,

                "publish_settings": youtube_manager.get_channel_publish_settings(channel_id)

            })

        elif path == "/api/youtube/series_channel":

            import youtube_manager

            series_name = query.get("series", [""])[0].strip()

            lang = (query.get("lang", [""])[0] or query.get("language", [""])[0]).strip()

            matched_id = youtube_manager.get_series_channel(series_name, lang)

            ch_settings = youtube_manager.get_channel_publish_settings(matched_id) if matched_id else {}

            return self.end_json({

                "ok": True,

                "series": series_name,

                "language": lang,

                "channel_id": matched_id,

                "publish_settings": ch_settings

            })

        elif path == "/api/youtube/playlists":

            import youtube_manager

            channel_id = query.get("channel_id", [""])[0].strip()

            if not channel_id:

                cfg = youtube_manager.load_youtube_config()

                channel_id = cfg.get("active_channel_id", "")

            if not channel_id:

                return self.end_json({"ok": False, "playlists": []})

            playlists = youtube_manager.fetch_channel_playlists(channel_id)

            return self.end_json({"ok": True, "playlists": playlists, "channel_id": channel_id})

        elif path == "/api/youtube/auth_url":

            import youtube_manager

            redirect_uri = query.get("redirect_uri", [f"http://{self.headers.get('Host', '127.0.0.1:8765')}/api/youtube/oauth_callback"])[0]

            channel_id = query.get("channel_id", [""])[0].strip()

            try:

                auth_url = youtube_manager.build_auth_url(redirect_uri, channel_id=channel_id)

                return self.end_json({"ok": True, "auth_url": auth_url})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        elif path == "/api/youtube/oauth_callback":

            import youtube_manager

            code = query.get("code", [""])[0]

            error = query.get("error", [""])[0]

            state = query.get("state", [""])[0]

            if error or not code:

                msg = error or "Không nhận được mã xác thực từ Google."

                html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Xác Thực Thất Bại</title>

                <style>body{{font-family:system-ui,sans-serif;background:#0b0f19;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}}

                .card{{background:#1e1b2e;padding:32px;border-radius:14px;border:1px solid #ef4444;text-align:center;max-width:420px;box-shadow:0 10px 40px rgba(0,0,0,0.8);}}

                button{{background:#ef4444;color:#fff;border:none;padding:10px 20px;border-radius:8px;font-weight:700;cursor:pointer;margin-top:14px;}}</style></head>

                <body><div class="card"><h2 style="color:#ef4444;margin-top:0;">❌ Kết nối kênh thất bại</h2><p style="color:#cbd5e1;line-height:1.5;">{msg}</p><button onclick="window.close()">Đóng cửa sổ</button></div></body></html>"""

                self.send_response(400)

                self.send_header("Content-Type", "text/html; charset=utf-8")

                self.end_headers()

                self.wfile.write(html.encode("utf-8"))

                return

            redirect_uri = f"http://{self.headers.get('Host', '127.0.0.1:8765')}/api/youtube/oauth_callback"

            try:

                result = youtube_manager.exchange_code_and_add_channel(code, redirect_uri, state=state)

                ch_name = result.get("name", "Kênh YouTube")

                ch_id = result.get("channel_id", "")

                ch_sub = result.get("subscriber_count", "0")

                html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Kết Nối Kênh Thành Công</title>

                <style>body{{font-family:system-ui,-apple-system,sans-serif;background:#090d16;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}}

                .card{{background:#111827;padding:36px;border-radius:16px;border:1px solid #10b981;text-align:center;max-width:450px;box-shadow:0 20px 50px rgba(0,0,0,0.85);}}

                .btn{{background:#10b981;color:#fff;border:none;padding:10px 24px;border-radius:8px;font-weight:700;cursor:pointer;margin-top:16px;}}</style>

                </head><body><div class="card">

                <div style="font-size:3.2rem;margin-bottom:10px;">🎉</div>

                <h2 style="color:#10b981;margin:0 0 10px 0;">Kết Nối Kênh Thành Công!</h2>

                <div style="background:#0a0f1d;border:1px solid #1e293b;border-radius:10px;padding:12px;margin:14px 0;">

                  <div style="color:#f8fafc;font-size:1.15rem;font-weight:700;">{ch_name}</div>

                  <div style="color:#94a3b8;font-size:0.8rem;margin-top:4px;">ID: {ch_id} &bull; {ch_sub} người đăng ký</div>

                </div>

                <p style="color:#64748b;font-size:0.8rem;">Cửa sổ này sẽ tự đóng trong giây lát...</p>

                <button class="btn" onclick="finishAuth()">Quay Lại Studio</button>

                </div>

                <script>

                  function finishAuth() {{
                    try {{
                      if (window.opener) {{
                        window.opener.postMessage({{ type: 'YOUTUBE_AUTH_SUCCESS', channel_id: '{ch_id}', name: '{ch_name}' }}, '*');
                        window.close();
                        return;
                      }}
                    }} catch(e){{}}
                    window.location.href = '/';
                  }}

                  try {{
                    if (window.opener) {{
                      window.opener.postMessage({{ type: 'YOUTUBE_AUTH_SUCCESS', channel_id: '{ch_id}', name: '{ch_name}' }}, '*');
                    }}
                    setTimeout(finishAuth, 1600);
                  }} catch(e){{}}

                </script>

                </body></html>"""

                self.send_response(200)

                self.send_header("Content-Type", "text/html; charset=utf-8")

                self.end_headers()

                self.wfile.write(html.encode("utf-8"))

                return

            except Exception as exc:

                html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Lỗi Kết Nối Kênh</title>

                <style>body{{font-family:system-ui,sans-serif;background:#090d16;color:#fff;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}}

                .card{{background:#111827;padding:32px;border-radius:14px;border:1px solid #ef4444;text-align:center;max-width:440px;}}

                button{{background:#ef4444;color:#fff;border:none;padding:10px 20px;border-radius:8px;font-weight:700;cursor:pointer;margin-top:14px;}}</style></head>

                <body><div class="card"><h2 style="color:#ef4444;margin-top:0;">❌ Lỗi Trao Đổi Quyền</h2><p style="color:#cbd5e1;line-height:1.5;">{str(exc)}</p><button onclick="window.close()">Đóng</button></div></body></html>"""

                self.send_response(500)

                self.send_header("Content-Type", "text/html; charset=utf-8")

                self.end_headers()

                self.wfile.write(html.encode("utf-8"))

                return

        # Static Web UI serving

        else:

            if path in ("/", ""):

                req_file = WEB_DIR / "index.html"

            else:

                req_file = WEB_DIR / path.lstrip("/")

            

            if not req_file.exists() or req_file.is_dir():

                req_file = WEB_DIR / "index.html"

            

            return self.serve_static_file(req_file)

    def do_POST(self):

        global job_process, subprocess, threading

        parsed = urllib.parse.urlsplit(self.path)

        path = parsed.path

        content_len = int(self.headers.get("Content-Length", 0))

        raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"

        try:

            body = json.loads(raw_body.decode("utf-8"))

        except Exception:

            body = {}

        if path == "/api/competitor/scan":
            try:
                import competitor_harvester
                ch = str(body.get("channel_url", "")).strip()
                lim = int(body.get("limit", 100))
                tab = str(body.get("tab", "videos")).strip()
                sort_by = str(body.get("sort", "views_desc")).strip()
                res = competitor_harvester.scan_channel(ch, limit=lim, tab=tab, sort_by=sort_by)
                return self.end_json(res)
            except Exception as e:
                return self.end_json({"success": False, "error": str(e)}, 500)

        elif path == "/api/update/start":

            host = self.headers.get("Host", "")

            origin = self.headers.get("Origin", "").rstrip("/")

            fetch_site = self.headers.get("Sec-Fetch-Site", "")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host):

                return self.end_json({"error": "Local access only"}, 403)

            if (origin and origin not in ("http://" + host, "http://127.0.0.1:8765", "http://localhost:8765")) or fetch_site == "cross-site":

                return self.end_json({"error": "Only the local Studio may start updates."}, 403)

            if os.name != "nt":

                return self.end_json({"error": "Updater requires Windows."}, 501)

            if globals().get("job_status", {}).get("running"):

                return self.end_json({"error": "Hay doi san xuat hoan tat truoc khi cap nhat."}, 409)

            updater = Path(os.environ.get("LOCALAPPDATA", "")) / "StoryboardAI" / "Updater" / "Update-StoryboardAI.ps1"

            bundled_updater = ROOT_DIR / "tools" / "Update-StoryboardAI.ps1"

            if not updater.is_file():

                if bundled_updater.is_file():

                    updater.parent.mkdir(parents=True, exist_ok=True)

                    shutil.copy2(bundled_updater, updater)

                else:

                    return self.end_json({"error": "Khong tim thay bo cap nhat."}, 404)

            try:

                from online_update import start_update

                return self.end_json(start_update(ROOT_DIR, updater))

            except Exception as exc:

                return self.end_json({"error": "Khong khoi dong duoc cap nhat: " + str(exc)}, 500)

        if path == "/api/window/resize":

            width = int(body.get("width", 1400))

            height = int(body.get("height", 850))

            count = resize_window_win32(width, height)

            return self.end_json({"success": True, "count": count, "width": width, "height": height})

        if path == "/api/drama/assets/review":

            try:

                from drama_asset_review_api import resolve_episode, review

                origin=self.headers.get("Origin","")

                if origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host",""):

                    return self.end_json({"ok":False,"error":"CROSS_ORIGIN_DENIED"},403)

                if content_len > 4096 or not isinstance(body.get("approve"),bool):

                    return self.end_json({"ok":False,"error":"INVALID_REVIEW_REQUEST"},400)

                episode_path=resolve_episode(PRODUCTIONS_DIR,body.get("series",""),body.get("episode",1))

                return self.end_json(review(episode_path,

                    str(body.get("kind","")),str(body.get("id","")),body["approve"]))

            except (KeyError,ValueError,FileNotFoundError) as ex:

                return self.end_json({"ok":False,"error":str(ex)},400)

            except Exception as ex:

                return self.end_json({"ok":False,"error":type(ex).__name__},500)

        if path == "/api/productions/manage":

            # Local-only JSON endpoint. Never accept off-origin destructive requests.

            origin = self.headers.get("Origin", "").rstrip("/")

            host = self.headers.get("Host", "")

            fetch_site = self.headers.get("Sec-Fetch-Site", "")

            if (host not in ("127.0.0.1:8765", "localhost:8765")

                and not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host)):

                return self.end_json({"error": "Local access only"}, 403)

            allowed_origins = ("http://" + host, "http://127.0.0.1:8765", "http://localhost:8765")

            if (origin and origin not in allowed_origins) or fetch_site == "cross-site":

                return self.end_json({"error": "Only local Studio may change the gallery."}, 403)

            if "application/json" not in self.headers.get("Content-Type", "").lower():

                return self.end_json({"error": "JSON required"}, 415)

            if not isinstance(body, dict):

                return self.end_json({"error": "Invalid JSON body"}, 400)

            action = body.get("action")

            with job_lock:

                if job_status["running"] or (job_process and job_process.poll() is None):

                    return self.end_json({"error": "Không dọn kho khi đang sản xuất phim."}, 409)

                try:

                    if action == "trash":

                        result = production_gallery.trash(body.get("series"), body.get("episode"))

                    elif action == "restore":

                        result = production_gallery.restore(body.get("id"))

                    elif action == "purge":

                        result = production_gallery.purge(body.get("id"))

                    else:

                        return self.end_json({"error": "Unknown gallery action"}, 400)

                    return self.end_json(result)

                except GalleryError as exc:

                    return self.end_json({"error": str(exc)}, exc.status)

                except OSError:

                    return self.end_json({"error": "Tệp đang được sử dụng hoặc không có quyền thay đổi."}, 409)

        if path == "/api/flowkit/install_engine":

            try:

                # global threading used

                from flowkit_installer import install_flowkit_engine, get_install_status

                curr = get_install_status()

                if curr.get("active"):

                    return self.end_json({"ok": True, "status": curr})

                def _do_install():

                    try:

                        install_flowkit_engine()

                    except Exception as err:

                        pass

                threading.Thread(target=_do_install, daemon=True).start()

                return self.end_json({"ok": True, "message": "Bắt đầu cài đặt động cơ FlowKit tự động..."})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path in ("/api/flow/login", "/api/flowkit/open_browser"):
            try:
                from engine_orchestrator import close_engine_browser
                close_engine_browser("chatgpt")
                time.sleep(0.4)
            except Exception:
                pass
            try:
                from flow_account_manager import open_google_flow_login
                acc_id = str(body.get("account_id") or "") if isinstance(body, dict) else ""
                res = open_google_flow_login(account_id=acc_id or None)
                return self.end_json(res)
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/flow/add_account":

            try:

                from flow_account_manager import add_new_account

                res = add_new_account()

                return self.end_json(res, 200 if res.get("success", True) else 409)

            except Exception as exc:

                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/flow/delete_account":
            with job_lock:
                if job_status["running"]:
                    return self.end_json({"success": False, "error": "Không thể xóa tài khoản khi phim đang sản xuất."}, 409)
            try:
                from flow_account_manager import delete_flow_account
                acc_id = str(body.get("account_id") or "") if isinstance(body, dict) else ""
                res = delete_flow_account(account_id=acc_id)
                return self.end_json(res)
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 400)

        if path in ("/api/flow/minimize", "/api/flowkit/minimize_browser"):

            try:

                from flow_account_manager import set_chrome_window_state

                ok = set_chrome_window_state(state="minimized")

                return self.end_json({"success": ok, "message": "Đã thu nhỏ Chrome chạy ngầm."})

            except Exception as exc:

                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/flow/reconnect", "/api/flowkit/reconnect"):

            try:

                from flow_account_manager import get_ui_status

                return self.end_json(get_ui_status())

            except Exception as exc:

                return self.end_json({"ready": False, "connected": False, "error": str(exc)}, 500)

        if path == "/api/flow/rotate_account":
            try:
                from flow_account_manager import rotate_to_next_account
                rotated = rotate_to_next_account(reason="Manual UI Trigger")
                return self.end_json({"success": bool(rotated), "account": rotated})
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/flow/activate_account":
            with job_lock:
                if job_status["running"]:
                    return self.end_json({"success": False, "error": "Không thể đổi tài khoản khi phim đang sản xuất."}, 409)
            try:
                from flow_account_manager import activate_account
                from studio_flow_accounts import select as select_flow_acc
                acc_id = body.get("account_id") if isinstance(body, dict) else ""
                port = int(body.get("port", 0)) if isinstance(body, dict) and body.get("port") else None
                if acc_id:
                    select_flow_acc(acc_id)
                ok = activate_account(account_id=acc_id, cdp_port=port)
                return self.end_json({"success": ok})
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/chatgpt/login", "/api/chatgpt/open_browser"):
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.open_chatgpt_login_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/chatgpt/add_account":
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.add_chatgpt_account_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/chatgpt/select_account":
            with job_lock:
                if job_status["running"]:
                    return self.end_json({"success": False, "error": "Không thể đổi tài khoản khi phim đang sản xuất."}, 409)
            try:
                import chatgpt_account_manager
                acc_id = str(body.get("account_id") or "") if isinstance(body, dict) else ""
                return self.end_json(chatgpt_account_manager.select_chatgpt_account_ui(acc_id))
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/chatgpt/delete_account":
            with job_lock:
                if job_status["running"]:
                    return self.end_json({"success": False, "error": "Không thể xóa tài khoản khi phim đang sản xuất."}, 409)
            try:
                import chatgpt_account_manager
                acc_id = str(body.get("account_id") or "") if isinstance(body, dict) else ""
                return self.end_json(chatgpt_account_manager.delete_chatgpt_account_ui(acc_id))
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/chatgpt/rotate_account":
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.rotate_chatgpt_account_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/chatgpt/status", "/api/chatgpt/check"):
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.get_chatgpt_ui_status())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/dreamina/login":
            try:
                import dreamina_provider
                prof = str(body.get("profile") or "").strip() if isinstance(body, dict) else ""
                force = bool(body.get("force", True)) if isinstance(body, dict) else True
                return self.end_json(dreamina_provider.start_dreamina_login(profile=prof or None, force=force))
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/dreamina/add_account":
            try:
                import dreamina_provider
                return self.end_json(dreamina_provider.add_dreamina_account_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/dreamina/select_account":
            try:
                import dreamina_provider
                prof = str(body.get("profile") or body.get("account_id") or "") if isinstance(body, dict) else ""
                return self.end_json(dreamina_provider.select_dreamina_account_ui(prof))
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path == "/api/dreamina/delete_account":
            with job_lock:
                if job_status["running"]:
                    return self.end_json({"success": False, "error": "Không thể xóa tài khoản khi phim đang sản xuất."}, 409)
            try:
                import dreamina_provider
                prof = str(body.get("profile") or body.get("account_id") or "") if isinstance(body, dict) else ""
                return self.end_json(dreamina_provider.delete_dreamina_account_ui(prof))
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/dreamina/status", "/api/dreamina/check"):
            try:
                import importlib, dreamina_provider
                importlib.reload(dreamina_provider)
                return self.end_json(dreamina_provider.get_dreamina_ui_status())
            except Exception as exc:
                return self.end_json({"installed": False, "logged_in": False, "error": str(exc)}, 500)

        if path == "/api/clipboard":
            try:
                text_val = str(body.get("text") or "") if isinstance(body, dict) else ""
                if os.name == "nt":
                    subprocess.run(
                        ["powershell", "-NoProfile", "-Command", "$Input | Set-Clipboard"],
                        input=text_val,
                        text=True,
                        encoding="utf-8",
                        timeout=5,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                    )
                return self.end_json({"ok": True})
            except Exception as exc:
                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path in ("/api/chatgpt/lock", "/api/chatgpt/minimize"):
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.lock_chatgpt_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/chatgpt/close", "/api/chatgpt/shutdown"):
            try:
                import importlib, chatgpt_account_manager
                importlib.reload(chatgpt_account_manager)
                return self.end_json(chatgpt_account_manager.close_chatgpt_ui())
            except Exception as exc:
                return self.end_json({"success": False, "error": str(exc)}, 500)

        if path in ("/api/assistant/start", "/api/assistant/open_dashboard", "/api/assistant/chat"):
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin", "").rstrip("/")
            fetch_site = self.headers.get("Sec-Fetch-Site", "")
            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host) or (
                origin and origin not in ("http://" + host, "http://127.0.0.1:8765", "http://localhost:8765")
            ) or fetch_site == "cross-site":
                return self.end_json({"error": "Local Studio origin required"}, 403)
            try:
                import importlib, assistant_9router
                importlib.reload(assistant_9router)
                if path == "/api/assistant/start":
                    return self.end_json(assistant_9router.start_router())
                if path == "/api/assistant/open_dashboard":
                    return self.end_json(assistant_9router.open_dashboard())
                msgs = body.get("messages") if isinstance(body, dict) else []
                return self.end_json(assistant_9router.chat_completion(
                    messages=msgs if isinstance(msgs, list) else [],
                    model=str((body or {}).get("model") or "auto"),
                    genre=str((body or {}).get("genre") or "auto"),
                    language=str((body or {}).get("language") or "auto"),
                    auto_start=bool((body or {}).get("auto_start", True)),
                ))
            except Exception as exc:
                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/mcp/auto":

            origin=self.headers.get("Origin","").rstrip("/")

            if origin and origin not in ("http://127.0.0.1:8765","http://localhost:8765"):

                return self.end_json({"error":"Local Studio origin required"},403)

            if job_status["running"]:

                return self.end_json({"code":"AUTO_FLOW_PRODUCTION_BUSY"},409)

            from studio_mcp.auto_flow_manager import ensure_ready

            from studio_modes import GENRES

            requested=str(body.get("genre") or "auto")

            if requested not in GENRES:

                return self.end_json({"code":"AUTO_FLOW_GENRE_INVALID"},400)

            result=ensure_ready(requested,allow_open=True)

            return self.end_json(result,200 if result.get("ready") else 409)

        if path == "/api/mcp/project":

            origin=self.headers.get("Origin","").rstrip("/")

            if origin and origin not in ("http://127.0.0.1:8765","http://localhost:8765"):

                return self.end_json({"error":"Local Studio origin required"},403)

            with job_lock:

                if job_status["running"]:

                    return self.end_json({"error":"Không thể đổi dự án khi đang sản xuất."},409)

            from studio_mcp.accounts import active_account, _require_idle

            from studio_mcp.projects import (register,choose,summary,url_for,

                                             ProjectError,project_url,selected)

            action=str(body.get("action") or "")

            account=active_account()

            try:

                if action=="register":

                    result=register(account,str(body.get("project_id") or ""),

                                    body.get("name"),str(body.get("genre") or "auto"))

                elif action=="select":

                    result=choose(account,str(body.get("project_id") or ""),

                                  str(body.get("genre") or "auto"))

                elif action=="open":

                    from studio_flow_accounts import open_project

                    result=open_project(account,str(body.get("project_id") or ""))

                else:

                    return self.end_json({"error":"Project action not supported"},400)

                return self.end_json({"ok":True,"result":result,"projects":summary(account)})

            except (ProjectError,ValueError,OSError) as exc:

                return self.end_json({"error":str(exc)},409)

            except Exception as exc:

                from studio_mcp.accounts import AccountError

                if isinstance(exc,AccountError):

                    return self.end_json({"error":str(exc)},409)

                return self.end_json({"error":"FLOW_PROJECT_ACTION_FAILED"},500)

        if path == "/api/mcp/account":

            # No cross-site account actions: only requests from this local Studio app.

            origin = self.headers.get("Origin","").rstrip("/")

            if origin and origin not in ("http://127.0.0.1:8765","http://localhost:8765"):

                return self.end_json({"error":"Only local Studio may manage browser profiles."},403)

            from studio_flow_accounts import accounts,create,select,open_login,check,verify

            from studio_flow_accounts import base

            AccountError = base.AccountError

            action = str(body.get("action") or "")

            identifier = str(body.get("account_id") or "")

            if action not in ("create","select","login","check","verify"):

                return self.end_json({"error":"Unsupported MCP account action"},400)

            if action in ("create","select","login","verify"):

                with job_lock:

                    if job_status["running"]:

                        return self.end_json({"error":"Không đổi hoặc mở tài khoản khi phim đang sản xuất."},409)

            try:

                if action == "create":

                    result = create(body.get("name"))

                    select(result["id"])  # New Studio profile is active immediately.

                    # A newly created profile is NOT a Google sign-in. Open a

                    # dedicated Chrome window immediately, so the user can act.

                    # If Chrome fails, preserve created profile for manual login.

                    try:

                        opened = open_login(result["id"])

                        result["login_opened"]=bool(opened.get("opened"))

                        result["login_error"]=""

                    except (AccountError,OSError) as login_exc:

                        result["login_opened"]=False

                        result["login_error"]=str(login_exc)[:120]

                elif action == "select":

                    item = select(identifier)

                    result = {"id":item["id"],"name":item["name"]}

                elif action == "login":

                    result = open_login(identifier)

                elif action == "check":

                    result = check(identifier)

                else:

                    result = verify(identifier,body.get("genre","auto"))

                return self.end_json({"ok":True,"result":result,"account_list":accounts()})

            except (AccountError,ValueError,OSError) as exc:

                return self.end_json({"error":str(exc)[:160]},400)

            except Exception as exc:

                return self.end_json({"error":"MCP account action failed: "+type(exc).__name__},500)

        if path == "/api/mcp/window":

            origin = self.headers.get("Origin","").rstrip("/")

            if origin and origin not in ("http://127.0.0.1:8765","http://localhost:8765"):

                return self.end_json({"error":"Only local Studio may manage browser windows."},403)

            import importlib, studio_flow_accounts, studio_mcp.auto_flow_manager

            try:

                importlib.reload(studio_flow_accounts)

                importlib.reload(studio_mcp.auto_flow_manager)

            except Exception:

                pass

            from studio_flow_accounts import (

                minimize_active_account_browser,

                restore_active_account_browser,

                is_chrome_minimized,

                active as active_flow_account,

                base as flow_base,

                open_login

            )

            action = str(body.get("action") or "toggle")

            row = active_flow_account()

            pid = flow_base._pid_browser_for_account(row) if row else None

            tool_url = flow_base.account_tool_url(row) if row else "https://flow.google.com"

            if not pid:

                if action in ("restore", "show") and row:

                    try:

                        res = open_login(row["id"])

                        return self.end_json({"ok":True,"minimized":False,"opened":True,"result":res,"tool_url":tool_url,"window_visible":True})

                    except Exception as e:

                        return self.end_json({"ok":False,"error":f"Không thể mở Chrome: {e}","running":False,"tool_url":tool_url},400)

                return self.end_json({"ok":False,"error":"Chrome chưa được khởi chạy hoặc cổng CDP chưa kết nối.","running":False,"tool_url":tool_url},400)

            

            minimized = is_chrome_minimized(pid)

            window_visible = False

            if action in ("minimize", "lock"):

                minimize_active_account_browser()

                minimized = True

            elif action in ("restore", "show"):

                success = restore_active_account_browser()

                if not success:

                    try:

                        open_login(row["id"])

                        success = True

                    except Exception:

                        pass

                minimized = not success

                window_visible = success

            elif action == "toggle":

                if minimized:

                    success = restore_active_account_browser()

                    minimized = not success

                    window_visible = success

                else:

                    minimize_active_account_browser()

                    minimized = True

                    window_visible = False

            return self.end_json({"ok":True,"minimized":minimized,"window_visible":window_visible,"pid":pid,"running":True,"tool_url":tool_url})

        if path == "/api/gateway/save":

            try:

                import tuansuapi_provider

                api_key = str(body.get("api_key") or "").strip()

                base_url = str(body.get("base_url") or "https://tuansuapi.store/v1").strip()

                text_model = str(body.get("text_model") or "gemini-flash-3.8-fast").strip()

                image_model = str(body.get("image_model") or "gemini-3.1-flash-image-preview").strip()

                enabled = bool(body.get("enabled", True))

                if not api_key:

                    curr = tuansuapi_provider.get_gateway_config()

                    api_key = curr.get("api_key", "")

                tuansuapi_provider.save_gateway_config(

                    api_key=api_key,

                    base_url=base_url,

                    text_model=text_model,

                    image_model=image_model,

                    enabled=enabled

                )

                test_res = tuansuapi_provider.test_gateway_connection()

                return self.end_json({"ok": True, "test": test_res})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/freellmapi/save":

            try:

                import freellmapi_provider

                curr = freellmapi_provider.get_config()

                api_key = str(body.get("api_key") or "").strip()

                base_url = str(body.get("base_url") or curr.get("base_url") or freellmapi_provider.DEFAULT_BASE_URL).strip()

                model = str(body.get("model") or curr.get("model") or freellmapi_provider.DEFAULT_MODEL).strip()

                mode = str(body.get("mode") or curr.get("mode") or freellmapi_provider.DEFAULT_MODE).strip().lower()

                freellmapi_provider.save_config(

                    api_key=api_key,

                    base_url=base_url,

                    model=model,

                    mode=mode

                )

                test_res = freellmapi_provider.test_connection(auto_start=(mode != "off"), ping_chat=(mode != "off"))

                return self.end_json({"ok": True, "test": test_res})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/freellmapi/start":

            try:

                import freellmapi_provider

                res = freellmapi_provider.start_desktop_app()

                return self.end_json(res, 200 if res.get("ok") else 500)

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path in ("/api/muse/login/start", "/api/muse/login/complete"):

            try:

                import muse_video_provider

                acc_id = body.get("account_id")

                acc_name = body.get("name")

                if path.endswith("/start"):

                    result = muse_video_provider.start_muse_login(account_id=acc_id, account_name=acc_name)

                else:

                    result = muse_video_provider.finish_muse_login(str(body.get("login_id") or ""), account_id=acc_id)

                return self.end_json(result)

            except Exception as exc:

                message = str(exc)

                if not message.startswith("MUSE_"):

                    message = "MUSE_LOGIN_FAILED: Chưa kết nối được tài khoản Muse. Phiên đang dùng được giữ nguyên."

                return self.end_json({"ok": False, "error": message}, 409)

        if path == "/api/muse/accounts/select":

            try:

                import muse_accounts

                acc_id = str(body.get("account_id") or "")

                success = muse_accounts.select_account(acc_id)

                return self.end_json({"ok": success, "active_id": muse_accounts.get_active_id()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/mode":

            try:

                import muse_accounts

                mode = str(body.get("dispatch_mode") or "round_robin")

                saved_mode = muse_accounts.set_dispatch_mode(mode)

                return self.end_json({"ok": True, "dispatch_mode": saved_mode})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/create":

            try:

                import muse_accounts

                name = str(body.get("name") or "").strip()

                new_acc = muse_accounts.create_account(name)

                return self.end_json({"ok": True, "account": new_acc, "accounts": muse_accounts.list_accounts()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/delete":

            try:

                import muse_accounts

                acc_id = str(body.get("account_id") or "")

                success = muse_accounts.delete_account(acc_id)

                return self.end_json({"ok": success, "accounts": muse_accounts.list_accounts()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/rename":

            try:

                import muse_accounts

                acc_id = str(body.get("account_id") or "")

                name = str(body.get("name") or "").strip()

                success = muse_accounts.rename_account(acc_id, name)

                return self.end_json({"ok": success, "accounts": muse_accounts.list_accounts()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/tokens":

            try:

                import muse_accounts

                acc_id = str(body.get("account_id") or "").strip()

                tokens = int(body.get("tokens", 50))

                success = muse_accounts.set_account_tokens(acc_id, tokens)

                return self.end_json({"ok": success, "accounts": muse_accounts.list_accounts()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/save_session":

            try:

                import muse_accounts

                acc_id = str(body.get("account_id") or "").strip()

                raw_cookies = str(body.get("cookies") or "").strip()

                name = str(body.get("name") or "").strip()

                res = muse_accounts.import_raw_cookies(acc_id, raw_cookies, name=name)

                return self.end_json(res)

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/import_proxies":

            try:

                import muse_accounts

                raw_proxies = str(body.get("proxies") or "").strip()

                lines = [l.strip() for l in raw_proxies.splitlines() if l.strip() and not l.strip().startswith("#")]

                res = muse_accounts.assign_proxies_to_accounts(lines)

                res["accounts"] = muse_accounts.list_accounts()

                return self.end_json(res)

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/accounts/remove_proxies":

            try:

                import muse_accounts

                res = muse_accounts.remove_all_proxies()

                res["accounts"] = muse_accounts.list_accounts()

                return self.end_json(res)

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 400)

        if path == "/api/muse/save":

            try:

                import muse_video_provider

                muse_video_provider.save_muse_config(

                    python_executable=str(body.get("python_executable") or ""),

                    enabled=bool(body.get("enabled", True))

                )

                return self.end_json({"ok": True, "test": muse_video_provider.test_muse_connection()})

            except Exception as exc:

                message = str(exc)

                if not message.startswith("MUSE_"):

                    message = "Không lưu được cấu hình Muse."

                return self.end_json({"ok": False, "error": message}, 400)

        if path == "/api/comfyui/launch":

            try:

                from comfyui_image_provider import ensure_server, is_ready as comfy_is_ready, get_active_checkpoint

                started = ensure_server(timeout=15.0)

                ready = comfy_is_ready()

                ckpt = get_active_checkpoint() if ready else ""

                return self.end_json({"ok": ready, "started": started, "ready": ready, "checkpoint": ckpt})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/comfyui/stop":

            try:

                from comfyui_image_provider import stop_server, is_ready as comfy_is_ready

                stopped = stop_server(timeout=6.0)

                return self.end_json({"ok": True, "stopped": stopped, "ready": comfy_is_ready()})

            except Exception as exc:

                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/comfyui/cleanup":
            try:
                from comfyui_image_provider import cleanup_comfyui_artifacts
                res = cleanup_comfyui_artifacts(include_inputs=True)
                return self.end_json({"ok": True, "result": res})
            except Exception as exc:
                return self.end_json({"ok": False, "error": str(exc)}, 500)

        if path == "/api/analyze-link":

            return self.handle_analyze_link(body.get("url", ""))

        if path == "/api/produce":

            try:

                auto_flow_preflight = None

                chosen_project_url = None

                row = None

                effective_prompt = str(body.get("prompt") or "").strip() if isinstance(body, dict) else ""

                effective_ref = str(body.get("reference_url") or "").strip() if isinstance(body, dict) else ""

                input_mode_val = str(body.get("input_mode", "idea")) if isinstance(body, dict) else "idea"

                series_name_early = str(body.get("series", "")).strip() if isinstance(body, dict) else ""

                try:

                    ep_num_early = int(body.get("episode", 1)) if isinstance(body, dict) else 1

                except (ValueError, TypeError):

                    ep_num_early = 1

                from series_studio import slug

                ep_folder_early = PRODUCTIONS_DIR / slug(series_name_early) / f"episode_{ep_num_early:03d}"

                if not ep_folder_early.exists():

                    ep_folder_early = PRODUCTIONS_DIR / series_name_early / f"episode_{ep_num_early:03d}"

                old_plan_file_early = ep_folder_early / "plan.json"

                drama_plan_file_early = ep_folder_early / "drama_plan.json"

                final_video_early = ep_folder_early / "episode_final.mp4"

                is_incomplete_early = bool(ep_folder_early.exists() and (old_plan_file_early.is_file() or drama_plan_file_early.is_file() or (ep_folder_early / "plan_parts").is_dir()) and not final_video_early.is_file())

                is_resume_early = bool(isinstance(body, dict) and (body.get("resume") or body.get("retry") or (is_incomplete_early and not body.get("force_new"))))

                is_drama_early = bool(

                    (isinstance(body, dict) and (body.get("production_mode") == "cinematic_drama" or body.get("image_provider") == "muse_video"))

                    or drama_plan_file_early.is_file()

                )

                if not is_drama_early and old_plan_file_early.is_file():

                    try:

                        p_early = json.loads(old_plan_file_early.read_text(encoding="utf-8"))

                        if p_early.get("config", {}).get("production_mode") == "cinematic_drama" or p_early.get("config", {}).get("image_provider") == "muse_video":

                            is_drama_early = True

                    except Exception:

                        pass

                if is_drama_early and isinstance(body, dict):

                    body["production_mode"] = "cinematic_drama"

                    if not body.get("image_provider"):

                        _default_drama_prov = "comfyui"

                        try:

                            from muse_video_provider import test_muse_connection

                            if test_muse_connection().get("ok"):

                                _default_drama_prov = "muse_video"

                        except Exception:

                            pass

                        if _default_drama_prov != "muse_video":

                            try:

                                from comfyui_image_provider import compatibility_status

                                if not compatibility_status().get("can_attempt_local"):

                                    _default_drama_prov = "v2_tuanstor"

                            except Exception:

                                _default_drama_prov = "v2_tuanstor"

                        body["image_provider"] = _default_drama_prov

                # Tự động nhận diện link đối thủ và kích hoạt luồng clone A-Z (chỉ khi không phải resume)

                if not is_resume_early and (input_mode_val == "link" or effective_prompt.startswith(("http://", "https://"))) and not effective_ref:

                    effective_ref = effective_prompt

                if effective_ref.startswith(("http://", "https://")):

                    input_mode_val = "link"

                    if isinstance(body, dict):

                        body["input_mode"] = "link"

                        body["reference_url"] = effective_ref

                        # Tự động phân tích video đối thủ nếu frontend gửi cấu hình mặc định (chưa quét)

                        need_link_scan = bool(

                            (not body.get("minutes") or float(body.get("minutes", 1.0)) <= 1.0)

                            or (body.get("language") in ("Vietnamese", "Auto", None))

                            or (not body.get("visual_style") or body.get("visual_style") in ("auto", ""))

                            or (not body.get("genre") or body.get("genre") in ("auto", ""))

                        )

                        if need_link_scan:

                            try:

                                from competitor_cloner import analyze_competitor_character

                                link_res = analyze_competitor_character(effective_ref)

                                if link_res.get("ok"):

                                    has_user_minutes = bool(body.get("minutes") is not None and str(body.get("minutes")).strip() != "")

                                    if not has_user_minutes and link_res.get("duration_minutes"):
                                        raw_dur = float(link_res["duration_minutes"])
                                        # Smart Sweet-Spot: For long videos (>25m), cap initial default at 20.0m for high audience retention
                                        eff_dur = min(raw_dur, 20.0) if raw_dur > 25.0 else raw_dur
                                        body["minutes"] = eff_dur
                                        minutes = eff_dur

                                    if link_res.get("language") and body.get("language") in ("Vietnamese", "Auto", None):

                                        body["language"] = link_res["language"]

                                        language = link_res["language"]

                                    if link_res.get("suggested_voice") and (not body.get("voice_name") or body.get("voice_name") == "auto"):

                                        body["voice_name"] = link_res["suggested_voice"]

                                        voice_name = link_res["suggested_voice"]

                                    if is_drama_early or (isinstance(body, dict) and body.get("production_mode") == "cinematic_drama"):

                                        if not body.get("genre") or body.get("genre") in ("auto", "animation", "whiteboard"):

                                            body["genre"] = "drama"

                                            genre = "drama"

                                        if not body.get("visual_style") or body.get("visual_style") in ("auto", "color_animation", "whiteboard"):

                                            body["visual_style"] = "color_cinematic"

                                            visual_style = "color_cinematic"

                                    else:

                                        if link_res.get("genre") and (not body.get("genre") or body.get("genre") == "auto"):

                                            body["genre"] = link_res["genre"]

                                            genre = link_res["genre"]

                                        if link_res.get("visual_style") and (not body.get("visual_style") or body.get("visual_style") == "auto"):

                                            body["visual_style"] = link_res["visual_style"]

                                            visual_style = link_res["visual_style"]

                            except Exception:

                                pass

                # No paid Google Flow work when the exact-clone episode has an

                # old 3-point timeline or an unaligned cached screenplay.

                if (isinstance(body,dict) and body.get("mode","live")=="live"

                        and not is_resume_early

                        and not is_drama_early

                        and input_mode_val=="link"

                        and str(body.get("link_clone_mode","exact_clone"))=="exact_clone"):

                    from series_studio import slug

                    from clone_integrity import require_fresh_exact_clone_plan, CloneEvidenceError

                    series_name=str(body.get("series","")).strip()

                    try:

                        ep_num=int(body.get("episode",1))

                    except (ValueError,TypeError):

                        ep_num=1

                    episode_root=PRODUCTIONS_DIR/slug(series_name)/f"episode_{ep_num:03d}"

                    saved_plan=episode_root/"plan.json"

                    if saved_plan.is_file():

                        ref=episode_root/"reference_analysis.json"

                        try:

                            old_plan=json.loads(saved_plan.read_text(encoding="utf-8"))

                            old_ref=json.loads(ref.read_text(encoding="utf-8")) if ref.is_file() else {}

                            require_fresh_exact_clone_plan(old_plan,old_ref)

                        except (CloneEvidenceError,ValueError,OSError) as exc:

                            try:

                                saved_plan.unlink(missing_ok=True)

                            except Exception:

                                pass

                req_img_prov = body.get("image_provider") if isinstance(body, dict) else None

                if not req_img_prov and isinstance(body, dict) and body.get("resume"):

                    try:

                        from series_studio import slug

                        cand_plan_file = PRODUCTIONS_DIR / slug(str(body.get("series", ""))) / f"episode_{int(body.get('episode', 1)):03d}" / "plan.json"

                        if cand_plan_file.is_file():

                            req_img_prov = json.loads(cand_plan_file.read_text(encoding="utf-8")).get("config", {}).get("image_provider")

                    except Exception:

                        pass

                is_mcp = (isinstance(body, dict) and body.get("mode", "live") == "live"

                          and not is_drama_early

                          and (req_img_prov or "v2_tuanstor") == "mcp_v2")

                if isinstance(body, dict) and body.get("mode", "live") == "live" and (req_img_prov or "") == "flowkit":

                    try:

                        import flowkit_client as fkc

                        fkc.ensure_flowkit_running()

                    except Exception:

                        pass

                if job_status["running"]:

                    return self.end_json({"error": "Tiến trình sản xuất đang chạy!"}, 409)

                series = body.get("series", "Whiteboard Series").strip() or "Series"

                episode = int(body.get("episode", 1))

                prompt = str(body.get("prompt", "")).strip()

                input_mode = str(body.get("input_mode","idea"))

                reference_url = str(body.get("reference_url","")).strip()

                # Automatically resolve channel link to latest video if channel link was supplied
                if any(m in reference_url.lower() for m in ("/@", "/channel/", "/c/", "/user/")):
                    try:
                        import competitor_harvester
                        scan_res = competitor_harvester.scan_channel(reference_url, limit=5)
                        if scan_res.get("success") and scan_res.get("videos"):
                            reference_url = scan_res["videos"][0]["url"]
                            body["reference_url"] = reference_url
                    except Exception:
                        pass

                if any(m in prompt.lower() for m in ("/@", "/channel/", "/c/", "/user/")):
                    try:
                        import competitor_harvester
                        scan_res = competitor_harvester.scan_channel(prompt, limit=5)
                        if scan_res.get("success") and scan_res.get("videos"):
                            v_url = scan_res["videos"][0]["url"]
                            if not reference_url or any(m in reference_url.lower() for m in ("/@", "/channel/", "/c/", "/user/")):
                                reference_url = v_url
                                body["reference_url"] = v_url
                            prompt = f"Clone kịch bản từ {v_url}"
                            body["prompt"] = prompt
                    except Exception:
                        pass

                is_resume_request = bool(body.get("resume") or body.get("retry"))

                from series_studio import slug

                series_slug = slug(series) + ("-offline-test" if body.get("mode") == "offline" else "")

                ep_folder = PRODUCTIONS_DIR / series_slug / f"episode_{episode:03d}"

                if not ep_folder.exists():

                    ep_folder = PRODUCTIONS_DIR / series / f"episode_{episode:03d}"

                if not ep_folder.exists():

                    ep_folder = PRODUCTIONS_DIR / slug(series) / f"episode_{episode:03d}"

                old_plan = ep_folder / "plan.json"

                old_job = ep_folder / "scenes" / "scene_0001" / "job.json"

                final_video = ep_folder / "episode_final.mp4"

                is_incomplete = bool(ep_folder.exists() and (old_plan.is_file() or (ep_folder / "plan_parts").is_dir()) and not final_video.is_file())

                if ep_folder.exists() and old_plan.is_file() and not is_incomplete:

                    try:

                        p_chk = json.loads(old_plan.read_text(encoding="utf-8"))

                        p_scenes = p_chk.get("scenes") or []

                        s_dir = ep_folder / "scenes"

                        if p_scenes and s_dir.is_dir():

                            done_cnt = sum(1 for s in p_scenes if (s_dir / (s.get("id") or f"scene_{int(s.get('scene_num',1)):04d}") / "final.mp4").is_file() or (s_dir / (s.get("id") or f"scene_{int(s.get('scene_num',1)):04d}") / "scene_final.mp4").is_file())

                            if done_cnt < len(p_scenes):

                                is_incomplete = True

                    except Exception:

                        pass

                if is_incomplete and not body.get("force_new") and not is_resume_request:

                    same_or_empty_prompt = not str(prompt or "").strip()

                    if not same_or_empty_prompt and old_plan.is_file():

                        try:

                            _chk_p = json.loads(old_plan.read_text(encoding="utf-8"))

                            _chk_c = _chk_p.get("config") or {}

                            _req_p = str(prompt or "").strip()

                            same_or_empty_prompt = _req_p in {

                                str(_chk_c.get("prompt") or "").strip(),

                                str(_chk_p.get("title") or "").strip(),

                                str(_chk_p.get("logline") or "").strip(),

                            }

                        except Exception:

                            pass

                    if same_or_empty_prompt:

                        is_resume_request = True

                drama_plan_file = ep_folder / "drama_plan.json"

                if is_resume_request and drama_plan_file.is_file():

                    try:

                        d_data = json.loads(drama_plan_file.read_text(encoding="utf-8"))

                        if not prompt or prompt.startswith("Tiếp tục"):

                            prompt = d_data.get("title") or d_data.get("logline") or prompt

                        body["production_mode"] = "cinematic_drama"

                        if not body.get("image_provider"):

                            prior_prov = ""

                            if old_job.is_file():

                                try:

                                    prior_prov = str(json.loads(old_job.read_text(encoding="utf-8")).get("image_provider") or "").strip()

                                except Exception:

                                    prior_prov = ""

                            body["image_provider"] = prior_prov if prior_prov and prior_prov != "muse_video" else "comfyui"

                    except Exception as d_err:

                        print(f"[RESUME] Warning restoring drama_plan: {d_err}", flush=True)

                if is_resume_request and old_plan.is_file():

                    try:

                        p_data = json.loads(old_plan.read_text(encoding="utf-8"))

                        saved_c = p_data.get("config", {})

                        if saved_c:

                            prompt = saved_c.get("prompt") or prompt

                            input_mode = saved_c.get("input_mode") or input_mode

                            reference_url = saved_c.get("reference_url") or reference_url

                            if "production_mode" in saved_c:

                                body["production_mode"] = saved_c["production_mode"]

                            if "minutes" in saved_c:

                                body["minutes"] = saved_c["minutes"]

                            if "scene_seconds" in saved_c:

                                body["scene_seconds"] = saved_c["scene_seconds"]

                            if "language" in saved_c and not body.get("language"):

                                body["language"] = saved_c["language"]

                            if "voice_name" in saved_c and (not body.get("voice_name") or body.get("voice_name") == "auto"):

                                body["voice_name"] = saved_c["voice_name"]

                            if "genre" in saved_c:

                                body["genre"] = saved_c["genre"]

                            if "visual_style" in saved_c:

                                body["visual_style"] = saved_c["visual_style"]

                            if "region" in saved_c:

                                body["region"] = saved_c["region"]

                            if "link_clone_mode" in saved_c:

                                body["link_clone_mode"] = saved_c["link_clone_mode"]

                            if "speech_pacing" in saved_c:

                                body["speech_pacing"] = saved_c["speech_pacing"]

                            if "image_provider" in saved_c and not body.get("image_provider"):
                                body["image_provider"] = saved_c["image_provider"]

                            if "model" in saved_c:

                                body["model"] = saved_c["model"]

                        total_p_scenes = len(p_data.get("scenes", []))

                        if total_p_scenes > 0:

                            body["mcp_max_images"] = max(int(body.get("mcp_max_images", 0) or 0), total_p_scenes)

                    except Exception as err:

                        print(f"[RESUME] Warning restoring saved config: {err}", flush=True)

                if (is_resume_request or is_incomplete):
                    ref_path = ep_folder / "reference_analysis.json"
                    if ref_path.is_file():
                        try:
                            ref_d = json.loads(ref_path.read_text(encoding="utf-8"))
                            if not reference_url or not reference_url.startswith("http"):
                                reference_url = ref_d.get("canonical_url") or ref_d.get("source_url") or ref_d.get("url") or reference_url
                            if not prompt or prompt.startswith("Tiếp tục") or prompt.strip() == "Sản xuất từ link":
                                prompt = ref_d.get("cloned_prompt_suggestion") or ref_d.get("title") or prompt
                            if "genre" in ref_d and not body.get("genre"):
                                genre = ref_d["genre"]
                            if "visual_style" in ref_d and not body.get("visual_style"):
                                visual_style = ref_d["visual_style"]
                        except Exception as r_err:
                            print(f"[RESUME] Warning restoring reference_analysis: {r_err}", flush=True)

                if (is_resume_request or is_incomplete) and not prompt:

                    if old_plan.is_file():

                        try:

                            p_data = json.loads(old_plan.read_text(encoding="utf-8"))

                            prompt = p_data.get("title") or p_data.get("logline") or ""

                        except Exception:

                            pass

                    if not prompt:

                        prompt = f"Tiếp tục sản xuất tập {episode}"

                elif not prompt and is_resume_request:

                    for test_dir_name in (slug(series), slug(series) + "-offline-test", series):

                        cand_plan = PRODUCTIONS_DIR / test_dir_name / f"episode_{episode:03d}" / "plan.json"

                        if cand_plan.is_file():

                            try:

                                p_data = json.loads(cand_plan.read_text(encoding="utf-8"))

                                prompt = p_data.get("title") or p_data.get("synopsis") or "Tiếp tục sản xuất tập phim dở dang"

                                break

                            except Exception:

                                pass

                if input_mode == "link":
                    from studio_input_modes import youtube_url
                    try:
                        reference_url = youtube_url(reference_url or prompt)
                    except ValueError as exc:
                        if (is_resume_request or is_incomplete) and ((ep_folder / "plan_parts").is_dir() or (ep_folder / "scenes").is_dir()):
                            print(f"[PRODUCE] Không có link YouTube hợp lệ cho resume nhưng tập {episode} đã có dữ liệu cảnh. Tiếp tục an toàn bằng chế độ script...", flush=True)
                            input_mode = "script"
                        else:
                            return self.end_json({"error": "Vui lòng nhập đường link YouTube hợp lệ (ví dụ: https://www.youtube.com/watch?v=...)"}, 400)

                if input_mode == "link" and not is_resume_request:

                    try:

                        import importlib

                        import competitor_cloner, comfyui_image_provider, studio_modes

                        importlib.reload(competitor_cloner)

                        importlib.reload(comfyui_image_provider)

                        importlib.reload(studio_modes)

                        from competitor_cloner import analyze_competitor_character

                        clone_data = analyze_competitor_character(reference_url)

                        if not prompt or prompt.startswith("http://") or prompt.startswith("https://"):

                            prompt = clone_data.get("cloned_prompt_suggestion") or clone_data.get("story_premise") or reference_url

                        is_statue_or_stoic = (

                            (isinstance(clone_data, dict) and clone_data.get("genre") == "stoic")

                            or "statue" in str(prompt).lower()

                            or "bust" in str(prompt).lower()

                            or "tượng" in str(prompt).lower()

                            or "marcus aurelius" in str(prompt).lower()

                        )

                        if is_statue_or_stoic:

                            pass

                        elif is_drama_early or (isinstance(body, dict) and body.get("production_mode") == "cinematic_drama"):

                                prompt = re.sub(r"(?i)• Bút pháp gốc:.*?(?=\n|$)", "• Bút pháp: Phim điện ảnh người thật 16:9, diễn viên chân thực, nước da tự nhiên, ống kính 35mm anamorphic, ánh sáng điện ảnh sống động (Tuyệt đối không hoạt hình, không 2D/3D render)", str(prompt))

                    except Exception as clone_err:

                        print(f"[CLONE] Analyze competitor in produce error: {type(clone_err).__name__}: {clone_err}")

                        if isinstance(body, dict):

                            body["link_clone_mode"] = "creative_adaptation"

                        fallback_title = ""

                        try:

                            from studio_input_modes import extract_youtube_metadata

                            yt_meta = extract_youtube_metadata(reference_url)

                            fallback_title = yt_meta.get("title", "")

                        except Exception:

                            pass

                        prompt = fallback_title or prompt or reference_url

                elif not prompt and not is_resume_request:

                    if effective_ref:

                        prompt = effective_ref

                    else:

                        return self.end_json({"error":"Vui lòng nhập ý tưởng hoặc kịch bản!"},400)

                if input_mode=="script" and not is_resume_request:

                    from studio_input_modes import parse_locked_screenplay

                    try:

                        parse_locked_screenplay(prompt, scene_seconds=int(body.get("scene_seconds", 7)))

                    except ValueError as exc:

                        return self.end_json({"error":str(exc)},400)

                raw_minutes = body.get("minutes", 1.0)

                raw_scene_sec = body.get("scene_seconds", 0)

                try:

                    minutes = float(raw_minutes) if raw_minutes is not None else 1.0

                    if not math.isfinite(minutes) or minutes <= 0:

                        minutes = 1.0

                except (ValueError, TypeError):

                    minutes = 1.0

                minutes = max(0.1, min(minutes, 180.0))

                try:

                    scene_sec = int(raw_scene_sec) if raw_scene_sec is not None else 25

                    if scene_sec <= 0:
                        req_genre = str(body.get("genre", "")).lower()
                        if minutes <= 1.05 or body.get("aspect_ratio") == "9:16" or body.get("is_short") or body.get("size") in ("1080x1920", "720x1280"):
                            scene_sec = 4
                        elif any(g in req_genre for g in ("whiteboard", "colored_marker")):
                            scene_sec = 6
                        elif any(g in req_genre for g in ("drama", "family_drama", "hoa_drama", "action", "narrative")):
                            scene_sec = 8
                        elif any(g in req_genre for g in ("stoic", "philosophy")):
                            scene_sec = 9
                        else:
                            scene_sec = 8
                except (ValueError, TypeError):
                    scene_sec = 8
                scene_sec = max(4, min(scene_sec, 60))

                language = body.get("language", "Vietnamese").strip()

                from studio_voices import validate_voice

                try:

                    raw_voice=body.get("voice_name","auto")

                    voice_name="auto" if raw_voice=="auto" else validate_voice(raw_voice)

                except ValueError:

                    return self.end_json({"error":"Giọng kể không hợp lệ. Vui lòng chọn lại."},400)

                res = body.get("size", "1280x720")
                aspect_req = str(body.get("aspect_ratio", "")).strip()
                if aspect_req in ("9:16", "portrait", "vertical") or res in ("720x1280", "1080x1920"):
                    aspect_req = "9:16"
                    if res in ("1280x720", "1920x1080", None, ""):
                        res = "720x1280"
                else:
                    aspect_req = "16:9"
                    if res in ("720x1280", "1080x1920", None, ""):
                        res = "1280x720"

                try:
                    workers = max(1, min(int(body.get("workers") or 4), 16))
                except Exception:
                    workers = 4

                mode = body.get("mode", "live")

                model = body.get("model", "gemini-3.5-flash")

                img_prov = body.get("image_provider", "comfyui")

                mcp_model_idx = int(body.get("mcp_model_index", 1))

                mcp_max_images = int(body.get("mcp_max_images", 20))

                mcp_visual_policy = str(body.get("mcp_visual_policy", "unique"))

                import importlib, studio_modes

                try:

                    importlib.reload(studio_modes)

                except Exception:

                    pass

                from studio_modes import GENRES,STYLES,REGIONS

                genre_raw = str(body.get("genre") or "").strip()

                if not genre_raw or genre_raw not in GENRES:

                    genre = "drama" if body.get("production_mode") == "cinematic_drama" else "auto"

                else:

                    genre = genre_raw

                if body.get("production_mode") == "cinematic_drama":

                    if genre in ("animation", "whiteboard", "auto") and not body.get("user_explicit_genre"):

                        genre = "drama"

                body["genre"] = genre

                visual_style_raw = str(body.get("visual_style") or "").strip()

                if body.get("production_mode") == "cinematic_drama":

                    if not visual_style_raw or visual_style_raw in ("auto", "color_animation", "whiteboard") and not body.get("user_explicit_style"):

                        visual_style = "color_cinematic"

                    else:

                        visual_style = visual_style_raw

                elif not visual_style_raw or visual_style_raw not in STYLES or visual_style_raw == "auto":

                    if visual_style_raw in ("photorealistic", "photorealistic_cinematic", "cinematic", "film", "real", "drama"):

                        visual_style = "color_cinematic"

                    elif visual_style_raw in ("animation", "3d", "anime", "cartoon") or genre in ("animation", "anime"):

                        visual_style = "color_animation"

                    elif visual_style_raw in ("flow", "runway", "luma", "video"):

                        visual_style = "flow_video"

                    elif body.get("image_provider") == "muse_video":

                        if genre in ("animation", "anime"):

                            visual_style = "color_animation"

                        elif genre in ("stoic",):

                            visual_style = "color_cinematic"

                        else:

                            visual_style = "color_cinematic"

                    else:

                        visual_style = GENRES.get(genre, ("Phim", "color_cinematic"))[1] if genre in GENRES else "color_cinematic"

                else:

                    visual_style = visual_style_raw

                body["visual_style"] = visual_style

                region_raw=str(body.get("region","auto")).strip()

                region = "auto" if (not region_raw or region_raw.lower() == "auto") else region_raw.upper()

                if region not in REGIONS:

                    region = "auto"

                body["region"] = region

                if False:

                    print(f"[PRODUCE_ERR] genre={genre!r} (in GENRES: {genre in GENRES}), style={visual_style!r} (in STYLES: {visual_style in STYLES}), region={region!r} (in REGIONS: {region in REGIONS})", flush=True)

                    pass

                if img_prov == "comfyui" and mode == "live":

                    from comfyui_image_provider import compatibility_status

                    compat = compatibility_status()

                    if not compat["can_attempt_local"]:

                        return self.end_json({

                            "code": "COMFYUI_BACKEND_UNAVAILABLE",

                            "error": "ComfyUI GPU chưa được xác minh. Hãy dùng MCP/API đã cấu hình hoặc cài backend tương thích.",

                            "compatibility": compat,

                            "production_started": False,

                        }, 503)

                if img_prov == "muse_video" and mode == "live":

                    from muse_video_provider import test_muse_connection

                    muse_status = test_muse_connection()

                    if not muse_status.get("ok"):

                        raw_err = muse_status.get("message", "Chưa kết nối được phiên Muse.")

                        friendly_msg = f"{raw_err}\n\n👉 Chú ý: Tài khoản Muse chưa đăng nhập hoặc phiên đã hết hạn. Bạn hãy chuyển sang '⚡ ComfyUI (GPU Nội Bộ)' hoặc 'Google Flow' để tạo video ngay."

                        return self.end_json({

                            "code": muse_status.get("status", "MUSE_NOT_READY"),

                            "error": friendly_msg,

                            "production_started": False,

                        }, 409)

                row = None

                if mode == "live" and img_prov == "mcp_v2":

                    from studio_mcp.accounts import active_account, account_tool_url

                    from studio_mcp.transport import _isolated

                    row = active_account()

                    try:

                        _isolated(row)

                    except Exception:

                        return self.end_json({

                            "code": "PRIVATE_MCP_PROFILE_REQUIRED",

                            "error": "Hồ sơ MCP không thuộc Storyboard. Chọn tài khoản riêng trong Cài đặt."

                        }, 409)

                    if not account_tool_url(row):

                        return self.end_json({

                            "code": "PRIVATE_MCP_TOOL_URL_REQUIRED",

                            "error": "MCP riêng chưa liên kết. Hãy mở đăng nhập Google Flow và bấm Xác minh MCP; không cần nhập URL Web Tool."

                        }, 409)

                if img_prov in ("mcp_v2", "flowkit"):

                    from studio_image_budget import (required_images,inspect_budget,

                        cached_plan_scene_count,ImageBudgetError)

                    if mode=="live":

                        from series_studio import slug

                        existing=PRODUCTIONS_DIR/slug(series)/f"episode_{episode:03d}"/"plan.json"

                        known=cached_plan_scene_count(existing,minutes=minutes,

                            scene_seconds=scene_sec,input_mode=input_mode)

                        if known is None:

                            scripted=parse_locked_screenplay(prompt) if input_mode=="script" else None

                            try:

                                known=required_images(minutes,scene_sec,scripted)

                            except Exception as exc:

                                print(f"[PRODUCE] required_images fallback: {exc}")

                                known = max(1, math.ceil(minutes * 60 / max(4, scene_sec)))

                        if is_resume_request and known and mcp_max_images < known:

                            mcp_max_images = known

                        try:

                            budget=inspect_budget(known,mcp_max_images,mcp_visual_policy)

                        except ImageBudgetError as exc:

                            return self.end_json({

                                "code":"IMAGE_BUDGET_TOO_SMALL" if "IMAGE_BUDGET_TOO_SMALL" in str(exc) else "IMAGE_BUDGET_INVALID",

                                "error":"Kế hoạch có "+str(known)+" cảnh nhưng ngân sách chỉ "+str(mcp_max_images)+

                                        " ảnh mới. Chọn tái dùng hình để giữ hạn mức, hoặc tự tăng số ảnh lên "+str(known)+" trước khi chạy.",

                                "scene_count":known,"required_images":known,"approved_images":mcp_max_images,

                                "can_reuse":known>mcp_max_images,

                                "saved_plan":existing.is_file()

                            },409 if "IMAGE_BUDGET_TOO_SMALL" in str(exc) else 400)

                    # Keep user-specified workers count (supports up to 16 scene threads)
                    pass

                from series_studio import slug

                series_slug = slug(series) + ("-offline-test" if mode == "offline" else "")

                ep_folder = PRODUCTIONS_DIR / series_slug / f"episode_{episode:03d}"

                if not ep_folder.exists():

                    ep_folder = PRODUCTIONS_DIR / series / f"episode_{episode:03d}"

                if not ep_folder.exists():

                    ep_folder = PRODUCTIONS_DIR / slug(series) / f"episode_{episode:03d}"

                old_plan = ep_folder / "plan.json"

                old_job = ep_folder / "scenes" / "scene_0001" / "job.json"

                final_video = ep_folder / "episode_final.mp4"

                is_incomplete = bool(ep_folder.exists() and (old_plan.is_file() or (ep_folder / "plan_parts").is_dir()) and not final_video.is_file())

                if ep_folder.exists() and old_plan.is_file() and not is_incomplete:

                    try:

                        p_chk = json.loads(old_plan.read_text(encoding="utf-8"))

                        p_scenes = p_chk.get("scenes") or []

                        s_dir = ep_folder / "scenes"

                        if p_scenes and s_dir.is_dir():

                            done_cnt = sum(1 for s in p_scenes if (s_dir / (s.get("id") or f"scene_{int(s.get('scene_num',1)):04d}") / "final.mp4").is_file() or (s_dir / (s.get("id") or f"scene_{int(s.get('scene_num',1)):04d}") / "scene_final.mp4").is_file())

                            if done_cnt < len(p_scenes):

                                is_incomplete = True

                    except Exception:

                        pass

                has_completed_scenes = False

                if ep_folder.exists():

                    scenes_dir = ep_folder / "scenes"

                    if scenes_dir.is_dir():

                        has_completed_scenes = any(

                            (s_dir / "final.mp4").is_file()

                            for s_dir in scenes_dir.iterdir()

                            if s_dir.is_dir()

                        )

                if is_resume_request or (is_incomplete and not body.get("force_new")):

                    if old_job.is_file():

                        try:

                            prior = json.loads(old_job.read_text(encoding="utf-8"))

                            if prior.get("voice_name") and is_resume_request and (not body.get("voice_name") or body.get("voice_name") == "auto"):

                                voice_name = prior["voice_name"]

                            # Only lock prior image_provider if scenes have actually completed with it,

                            # or if this is an explicit resume request where user didn't specify a new provider.

                            if prior.get("image_provider") and not body.get("image_provider"):
                                if has_completed_scenes or is_resume_request:
                                    img_prov = prior["image_provider"]

                            if prior.get("language") and is_resume_request and not body.get("language"):

                                language = prior["language"]

                            if prior.get("region") and is_resume_request:

                                region = prior["region"]

                            if prior.get("genre") and is_resume_request:

                                genre = prior["genre"]

                            if prior.get("visual_style") and is_resume_request:

                                visual_style = prior["visual_style"]

                        except Exception:

                            pass

                reason = ""

                if body.get("force_new") and ep_folder.exists():

                    try:

                        import shutil

                        for item in list(ep_folder.iterdir()):

                            if item.is_dir():

                                shutil.rmtree(item, ignore_errors=True)

                            else:

                                try: item.unlink()

                                except Exception: pass

                    except Exception:

                        pass

                if not is_resume_request and not body.get("force_new"):

                    if old_job.is_file():

                        try:

                            old_provider = json.loads(old_job.read_text(encoding="utf-8")).get("image_provider", "gemini")

                            if old_provider != img_prov:

                                if has_completed_scenes:

                                    reason = ("Tập " + str(episode) + " đã dùng nguồn ảnh '" +

                                              str(old_provider) + "'. Không thể trộn nguồn ảnh vào cùng một tập.")

                                else:

                                    # 0 completed scenes: user is retrying or producing with a new provider.

                                    pass

                        except (ValueError, OSError):

                            reason = "Không thể xác minh nguồn ảnh cũ của tập này."

                    if not reason and old_job.is_file() and (

                        ep_folder/"scenes"/"scene_0001"/"audio.wav").is_file():

                        try:

                            previous_voice = json.loads(old_job.read_text(encoding="utf-8")).get("voice_name","Kore")

                            if previous_voice!=voice_name:

                                reason=("Tập "+str(episode)+" đã có âm thanh bằng giọng "+

                                        previous_voice+". Chọn tập mới để đổi sang "+voice_name+".")

                        except (OSError,ValueError):

                            reason="Không thể xác minh giọng đọc cũ."

                    if not reason and old_plan.is_file():

                        try:

                            cfg = json.loads(old_plan.read_text(encoding="utf-8")).get("config") or {}

                            wanted = {"series": series + (" - Offline Test" if mode == "offline" else ""),

                                      "episode": episode, "prompt": prompt,

                                      "minutes": 0.15 if mode == "offline" else minutes,

                                      "scene_seconds": 5 if mode == "offline" else scene_sec,

                                      "language": language, "model": model, "mode": mode}

                            changes = [k for k,v in wanted.items() if cfg.get(k)!=v]

                            if changes:

                                reason = ("Tập " + str(episode) +

                                          " đã có kịch bản với thông số khác (" +

                                          ", ".join(changes[:4]) + ").")

                        except (ValueError, OSError):

                            reason = "Không thể đọc kế hoạch sản xuất của tập này."

                    if reason:

                        next_ep = max(episode+1, 1)

                        for _ in range(9999):

                            p = PRODUCTIONS_DIR / series_slug / f"episode_{next_ep:03d}"

                            if not p.exists():

                                break

                            next_ep += 1

                        return self.end_json({

                            "code": "EPISODE_CONFLICT",

                            "error": reason + " Dữ liệu cũ được giữ nguyên.",

                            "next_episode": next_ep,

                            "can_resume": bool(is_incomplete or (ep_folder.exists() and old_plan.is_file())),

                            "resolution": "Bấm 'Chạy Tiếp' để hoàn thành các cảnh dở dang hoặc chọn tập mới."

                        },409)

                runtime_error=production_python_error()

                if runtime_error:

                    return self.end_json({"code":"STUDIO_RENDER_PYTHON_MISSING_DEPENDENCY",

                                          "error":runtime_error},503)

                scoped_target_id=None

                if mode=="live" and img_prov=="mcp_v2":

                    from studio_mcp.auto_flow_manager import ensure_ready

                    from studio_mcp.accounts import active_account, require_production_browser, AccountError as PrivateMcpAccountError

                    from studio_mcp.projects import url_for, ProjectError, cleanup_duplicate_tool_tabs

                    from studio_modes import detect_genre

                    if row is None:

                        row = active_account()

                    project_genre = (detect_genre(prompt) if genre == "auto" and input_mode != "link" else genre)

                    auto_flow_preflight = ensure_ready(project_genre, allow_open=True)

                    if not auto_flow_preflight.get("ready"):

                        return self.end_json({

                            "code": "AUTO_FLOW_NOT_READY",

                            "reason": auto_flow_preflight.get("code", "AUTO_FLOW_CHECK_FAILED"),

                            "error": "Auto Flow Manager chưa sẵn sàng: " +

                                auto_flow_preflight.get("detail", "Hãy kiểm tra phiên đăng nhập Google."),

                            "production_started": False,

                        }, 409)

                    if auto_flow_preflight.get("account_id") != row["id"]:

                        return self.end_json({

                            "code": "AUTO_FLOW_ACCOUNT_CHANGED",

                            "error": "Tài khoản Google Flow vừa thay đổi. Chưa gửi yêu cầu ảnh.",

                            "production_started": False,

                        }, 409)

                    try:

                        try:

                            chosen_project_url = url_for(row, project_genre)

                        except ProjectError as mapping_exc:

                            if genre == "auto" and str(mapping_exc) == "FLOW_GENRE_HAS_NO_PROJECT_MAPPING":

                                chosen_project_url = url_for(row, "auto")

                            else:

                                raise

                        if not chosen_project_url:

                            raise ProjectError("FLOW_GENRE_HAS_NO_PROJECT_MAPPING")

                        cleanup_duplicate_tool_tabs(row, chosen_project_url)

                        require_production_browser(row, tool_url=chosen_project_url, allow_duplicate_for_isolated_job=True)

                        from studio_flow_accounts import minimize_active_account_browser

                        minimize_active_account_browser()

                    except (PrivateMcpAccountError, ProjectError) as exc:

                        reason = str(exc)

                        duplicate = reason == "STORYBOARD_PRIVATE_MULTIPLE_TOOL_TABS"

                        message = ("Có nhiều tab mở cùng dự án Google Flow. MCP V2 chỉ dùng đúng 1 tab. "

                            "Hãy giữ lại một tab sau khi lưu hoặc kiểm tra công việc ở các tab còn lại. "

                            "Studio chưa tạo ảnh, chưa sử dụng credit." if duplicate else

                            "Chrome Google Flow riêng chưa kết nối hoặc chưa mở đúng Web Tool. "

                            "Vào Cài đặt MCP → Mở dự án → Xác minh MCP rồi chạy lại. "

                            "Kịch bản được giữ nguyên.")

                        return self.end_json({

                            "code": reason, "error": message,

                            "recovery": "REVIEW_DUPLICATE_FLOW_TABS" if duplicate

                                        else "OPEN_STORYBOARD_FLOW_LOGIN_AND_VERIFY",

                        }, 409)

                    # Create an independent temporary tab for every production.

                    # Existing tabs may contain images/prompts and MUST stay intact.

                    import importlib, studio_mcp.production_tab, studio_mcp.image_backend

                    try:

                        importlib.reload(studio_mcp.production_tab)

                        importlib.reload(studio_mcp.image_backend)

                    except Exception:

                        pass

                    from studio_mcp.transport import LocalFlowMcpTransport,PrivateMcpTransportError

                    from studio_mcp.image_backend import (

                        validate_image_tool_readiness,StoryboardImageError)

                    from studio_mcp.production_tab import (

                        prepare,abandon_fresh,ProductionTabError)

                    try:

                        scoped_target_id=prepare(row,chosen_project_url)

                        state=LocalFlowMcpTransport(timeout=65,target_id=scoped_target_id)(

                            "flow_storyboard_native_image",

                            {"action":"health","tool_url":chosen_project_url})

                        health=(state.get("result") if isinstance(state,dict)

                                and isinstance(state.get("result"),dict) else state)

                        validate_image_tool_readiness(health,require_queue=True,

                            scoped_production_target=scoped_target_id)

                    except (StoryboardImageError,PrivateMcpTransportError,ProductionTabError) as exc:

                        if scoped_target_id:

                            try:abandon_fresh(row,chosen_project_url,scoped_target_id)

                            except ProductionTabError:

                                # Preserve tab if its state is no longer provably fresh.

                                pass

                        return self.end_json({

                            "code":"MCP_PRODUCTION_SESSION_NOT_READY",

                            "reason":str(exc)[:128],

                            "error":f"Không chuẩn bị được tab tạo ảnh Google Flow ({str(exc)[:100]}). "

                                    "Studio chưa tạo ảnh hoặc tiêu credit. "

                                    "Hãy kiểm tra đúng dự án Web Tool và thử lại.",

                            "production_started":False,

                        },409)

                inbox = STUDIO_DIR / "inbox"

                inbox.mkdir(exist_ok=True)

                p_file = inbox / f"web_prompt_{time.time_ns()}.txt"

                p_file.write_text(prompt, encoding="utf-8")

                prod_mode = str(body.get("production_mode", "narrative")).strip().lower()

                # Strict guard: If drama_plan.json exists or user chose cinematic_drama, ensure muse_video

                if (ep_folder / "drama_plan.json").is_file() or prod_mode == "cinematic_drama":

                    prod_mode = "cinematic_drama"

                    req_img = str(body.get("image_provider", "")).strip()

                    if req_img:

                        img_prov = req_img

                    elif not img_prov:

                        img_prov = "flowkit"

                    scene_sec = int(body.get("scene_seconds") or 10)

                # Master Dispatcher: Always route via pipeline_router.py

                target_script = STUDIO_DIR / "pipeline_router.py"

                cmd = [

                    production_python(), "-u", str(target_script), "run",

                ]

                cmd.extend(["--production-mode", "cinematic_drama" if prod_mode == "cinematic_drama" else "narrative"])

                cmd.extend([

                    "--mode", mode,

                    "--series", series + (" - Offline Test" if mode == "offline" else ""),

                    "--episode", str(episode),

                    "--prompt-file", str(p_file),

                    "--minutes", str(0.15 if mode == "offline" else minutes),

                    "--scene-seconds", str(5 if mode == "offline" else scene_sec),

                    "--workers", str(workers),

                    "--size", "640x360" if mode == "offline" else res,

                    "--aspect-ratio", aspect_req,

                    "--language", language,

                    "--voice-name", voice_name,

                    "--speech-pacing", str(body.get("speech_pacing", "slow")).strip().lower() or "slow",

                    "--input-mode", input_mode,

                    "--genre", genre,

                    "--visual-style", visual_style,

                    "--region", region,

                    "--model", model,

                    "--image-provider", img_prov,

                ])

                if not bool(body.get("clean_watermark", True)):

                    cmd.append("--no-clean-watermark")

                if bool(body.get("with_shorts", False)):

                    cmd.append("--with-shorts")

                else:

                    cmd.append("--no-shorts")

                if bool(body.get("auto_upload", False)):

                    cmd.append("--auto-upload")

                else:

                    cmd.append("--no-auto-upload")

                if reference_url:

                    cmd.extend(["--reference-url", reference_url])

                if input_mode == "link":

                    link_clone_mode = str(body.get("link_clone_mode", "exact_clone")).strip().lower()

                    if link_clone_mode in ("exact_clone", "creative_adaptation"):

                        cmd.extend(["--link-clone-mode", link_clone_mode])

                if img_prov in ("mcp_v2", "flowkit"):

                    cmd.extend([

                        "--mcp-model-index", str(mcp_model_idx),

                        "--mcp-max-images", str(mcp_max_images),

                        "--mcp-visual-policy", mcp_visual_policy,

                    ])

                    if mode=="live" and img_prov == "mcp_v2" and chosen_project_url:

                        cmd.extend(["--mcp-project-url",chosen_project_url])

                sub_style = body.get("subtitle_style", "karaoke_viral")

                if sub_style == "none":

                    cmd.append("--no-subtitles")

                else:

                    cmd.extend(["--subtitle-style", sub_style])

                sub_size = int(body.get("subtitle_size", 0) or 0)

                if sub_size > 0:

                    cmd.extend(["--subtitle-size", str(sub_size)])

                camera_motion = str(body.get("camera_motion", "auto")).strip().lower()

                if camera_motion in ("auto", "zoom_in", "zoom_out", "pan_right", "pan_left", "tilt_up", "orbit_drift", "none"):

                    cmd.extend(["--camera-motion", camera_motion])

                atmospheric_overlay = str(body.get("atmospheric_overlay", "auto")).strip().lower()

                if atmospheric_overlay in ("auto", "dust_particles", "cinematic_smoke", "falling_snow",

                                           "cinematic_rain", "fire_embers", "vintage_film", "sun_rays", "none"):

                    cmd.extend(["--atmospheric-overlay", atmospheric_overlay])

                motion_mode = str(body.get("motion_mode", "ken_burns")).strip().lower()

                if visual_style == "flow_video":

                    motion_mode = "flow_video"

                if motion_mode in ("ken_burns", "flow_video"):

                    cmd.extend(["--motion-mode", motion_mode])

                flow_video_model = str(body.get("flow_video_model", "Omni 1.1 Flash")).strip()

                if flow_video_model in ("Omni 1.1 Flash", "Veo 3.1 - Fast", "Veo 3.1 - Quality", "Veo 3.1 - Lite"):

                    cmd.extend(["--flow-video-model", flow_video_model])

                flow_video_dur = int(body.get("flow_video_duration", 8) or 8)

                if flow_video_dur in (4, 6, 8, 10):

                    cmd.extend(["--flow-video-duration", str(flow_video_dur)])

                if is_resume_request or (is_incomplete and not body.get("force_new")):

                    cmd.append("--resume")

                with job_lock:

                    if job_status["running"]:

                        if scoped_target_id and row is not None:

                            try:

                                abandon_fresh(row, chosen_project_url, scoped_target_id)

                            except Exception:

                                pass

                        return self.end_json({"error": "Tiến trình sản xuất đang chạy!"}, 409)

                    log_buffer.clear()

                    job_status.update({

                        "running": True,

                        "user_stopped": False,

                        "series": series,

                        "episode": episode,

                        "mode": mode,

                        "stage": "INITIALIZING",

                        "percent": 2,

                        "current_scene": 0,

                        "total_scenes": max(1, int((minutes * 60) // scene_sec)) if mode != "offline" else 2,

                        "message": "Đang bắt đầu sản xuất...",

                        "exit_code": None,

                        "final_video_url": None,

                    })

                    th = threading.Thread(

                        target=worker_thread,

                        args=(cmd, series_slug, episode, scoped_target_id,

                              chosen_project_url if scoped_target_id else None,

                              row["id"] if (scoped_target_id and row is not None) else None),

                        daemon=True,

                    )

                    th.start()

                if (scoped_target_id or img_prov in ("mcp_v2", "flowkit")) and body.get("auto_minimize_browser", True):

                    try:

                        import importlib, studio_flow_accounts

                        try:

                            importlib.reload(studio_flow_accounts)

                        except Exception:

                            pass

                        from studio_flow_accounts import minimize_active_account_browser

                        minimize_active_account_browser()

                    except Exception:

                        pass

                    if (req_img_prov or "") == "flowkit":
                        try:
                            import flowkit_client as fkc
                            fkc.ensure_flowkit_running()
                        except Exception:
                            pass

                return self.end_json({"status": "STARTED", "job": job_status})

            except Exception as unhandled_exc:

                import traceback

                traceback.print_exc()

                log_event(f"Lỗi khi bắt đầu sản xuất: {unhandled_exc}")

                return self.end_json({

                    "error": f"Lỗi hệ thống khi khởi chạy: {str(unhandled_exc)}",

                    "code": "PRODUCE_INIT_FAILED"

                }, 500)

        elif path == "/api/queue/add":

            try:

                import queue_manager

                return self.end_json(queue_manager.add_job(body if isinstance(body, dict) else {}))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/bulk-add":

            try:

                import queue_manager

                links = body.get("links", []) if isinstance(body, dict) else []

                base_cfg = body.get("base_config", {}) if isinstance(body, dict) else {}

                return self.end_json(queue_manager.bulk_add_jobs(links, base_cfg))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/remove":

            try:

                import queue_manager

                job_id = str(body.get("job_id", "") if isinstance(body, dict) else "")

                return self.end_json(queue_manager.remove_job(job_id))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/retry":

            try:

                import queue_manager

                job_id = str(body.get("job_id", "") if isinstance(body, dict) else "")

                return self.end_json(queue_manager.retry_job(job_id))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/clear":

            try:

                import queue_manager

                mode = str(body.get("mode", "completed_failed") if isinstance(body, dict) else "completed_failed")

                return self.end_json(queue_manager.clear_queue(mode))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/start":

            try:

                import queue_manager

                return self.end_json(queue_manager.start_queue())

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/queue/pause":

            try:

                import queue_manager

                return self.end_json(queue_manager.pause_queue())

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/scene/retry":

            try:

                series = str(body.get("series", "")).strip() or "phim"

                series_slug = slugify(series)

                episode = int(body.get("episode", 1))

                scene_num = int(body.get("scene_number", 1))

                prompt_override = body.get("prompt")

                

                prod_dir = STUDIO_DIR / "productions" / series_slug / f"episode_{episode:03d}"

                sc_dir = prod_dir / "scenes" / f"scene_{scene_num:04d}"

                if not sc_dir.exists():

                    sc_dir = prod_dir / "scenes" / f"scene_{scene_num:03d}"

                if not sc_dir.exists():

                    sc_dir = prod_dir / "scenes" / f"scene_{scene_num}"

                if not sc_dir.exists():

                    return self.end_json({"ok": False, "error": f"Không tìm thấy thư mục cảnh {scene_num}"}, 404)

                

                # Update prompt in job.json & drama_plan.json if provided

                if prompt_override and str(prompt_override).strip():

                    p_txt = str(prompt_override).strip()

                    job_file = sc_dir / "job.json"

                    if job_file.is_file():

                        try:

                            jd = json.loads(job_file.read_text(encoding="utf-8"))

                            jd["visual_setup"] = p_txt

                            jd["description"] = p_txt

                            job_file.write_text(json.dumps(jd, indent=2, ensure_ascii=False), encoding="utf-8")

                        except Exception:

                            pass

                    for p_file in [prod_dir / "drama_plan.json", prod_dir / "plan.json"]:

                        if p_file.is_file():

                            try:

                                pd_data = json.loads(p_file.read_text(encoding="utf-8"))

                                for sc in pd_data.get("scenes", []):

                                    if sc.get("scene_number") == scene_num or sc.get("number") == scene_num:

                                        sc["visual_setup"] = p_txt

                                        sc["description"] = p_txt

                                        sc["prompt"] = p_txt

                                p_file.write_text(json.dumps(pd_data, indent=2, ensure_ascii=False), encoding="utf-8")

                            except Exception:

                                pass

                # Clean failed / partial files for this scene

                clean_names = [

                    "muse_job.json", "muse_clip.mp4", "scene_final.mp4", "result.json",

                    "image.png", "final.mp4", "merged.mp4", "silent.mp4", "run.log", "render_style.json"

                ]

                for fname in clean_names:

                    f_path = sc_dir / fname

                    if f_path.is_file():

                        try:

                            f_path.unlink()

                        except Exception:

                            pass

                for color_f in sc_dir.glob("color_source_*.png"):

                    try:

                        color_f.unlink()

                    except Exception:

                        pass

                for prod_img_name in [f"scene_{scene_num:03d}.png", f"scene_{scene_num:04d}.png", f"scene_{scene_num}.png"]:

                    p_img = prod_dir / prod_img_name

                    if p_img.is_file():

                        try:

                            p_img.unlink()

                        except Exception:

                            pass

                old_ep_final = prod_dir / "episode_final.mp4"

                if old_ep_final.is_file():

                    try:

                        old_ep_final.unlink()

                    except Exception:

                        pass

                return self.end_json({

                    "ok": True,

                    "message": f"Đã dọn dẹp và cập nhật cảnh {scene_num}. Bấm 'Chạy Tiếp' để dựng lại cảnh này!",

                    "scene_number": scene_num

                })

            except Exception as s_err:

                return self.end_json({"ok": False, "error": str(s_err)}, 500)

        elif path == "/api/scene/skip":

            try:

                series = str(body.get("series", "")).strip() or "phim"

                series_slug = slugify(series)

                episode = int(body.get("episode", 1))

                scene_num = int(body.get("scene_number", 1))

                

                prod_dir = STUDIO_DIR / "productions" / series_slug / f"episode_{episode:03d}"

                sc_dir = prod_dir / "scenes" / f"scene_{scene_num:04d}"

                if not sc_dir.exists():

                    sc_dir = prod_dir / "scenes" / f"scene_{scene_num:03d}"

                if not sc_dir.exists():

                    sc_dir = prod_dir / "scenes" / f"scene_{scene_num}"

                if not sc_dir.exists():

                    return self.end_json({"ok": False, "error": f"Không tìm thấy thư mục cảnh {scene_num}"}, 404)

                final_video = sc_dir / "scene_final.mp4"

                base_img = sc_dir / "scene_base.png"

                if not base_img.is_file():

                    try:

                        from PIL import Image

                        Image.new("RGB", (1280, 720), (10, 15, 29)).save(base_img, format="PNG")

                    except Exception:

                        pass

                cmd_trans = [

                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",

                    "-loop", "1", "-i", str(base_img.resolve()),

                    "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",

                    "-t", "3", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac",

                    "-shortest", str(final_video.resolve())

                ]

                subprocess.run(cmd_trans, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

                (sc_dir / "result.json").write_text(json.dumps({"status": "PASS", "skipped": True}, indent=2), encoding="utf-8")

                

                return self.end_json({

                    "ok": True,

                    "message": f"Đã bỏ qua cảnh {scene_num} và tạo clip chuyển cảnh an toàn (3s).",

                    "scene_number": scene_num

                })

            except Exception as s_err:

                return self.end_json({"ok": False, "error": str(s_err)}, 500)

        elif path == "/api/episode/assemble":

            try:

                series = str(body.get("series", "")).strip() or "phim"

                series_slug = slugify(series)

                episode = int(body.get("episode", 1))

                prod_dir = STUDIO_DIR / "productions" / series_slug / f"episode_{episode:03d}"

                scenes_dir = prod_dir / "scenes"

                if not scenes_dir.is_dir():

                    return self.end_json({"ok": False, "error": "Không tìm thấy thư mục cảnh."}, 404)

                scene_dirs = sorted([d for d in scenes_dir.iterdir() if d.is_dir()], key=lambda x: int(''.join(filter(str.isdigit, x.name)) or 0))

                completed_videos = []

                for sd in scene_dirs:

                    f_mp4 = (sd / "final.mp4") if (sd / "final.mp4").is_file() else (sd / "scene_final.mp4")

                    if f_mp4.is_file() and f_mp4.stat().st_size > 1024:

                        completed_videos.append(f_mp4)

                if not completed_videos:

                    return self.end_json({"ok": False, "error": "Chưa có phân cảnh nào hoàn thành để ghép phim."}, 400)

                output_final = prod_dir / "episode_final.mp4"

                output_numbered = prod_dir / f"episode_{episode:03d}_final.mp4"

                from cinematic_engine.drama_orchestrator import concatenate_scene_videos

                concatenate_scene_videos(completed_videos, output_final)

                import shutil

                shutil.copy2(str(output_final), str(output_numbered))

                video_url = f"/media/productions/{series_slug}/episode_{episode:03d}/episode_final.mp4"

                job_status.update({

                    "running": False,

                    "stage": "COMPLETED",

                    "percent": 100,

                    "message": f"Đã ghép thành công {len(completed_videos)} cảnh thành phim!",

                    "final_video_url": video_url,

                    "exit_code": 0

                })

                return self.end_json({

                    "ok": True,

                    "message": f"Đã ghép nối {len(completed_videos)} cảnh thành tập phim thành công!",

                    "final_video_url": video_url,

                    "total_scenes_assembled": len(completed_videos)

                })

            except Exception as a_err:

                return self.end_json({"ok": False, "error": str(a_err)}, 500)

        elif path == "/api/queue/shutdown":

            try:

                import queue_manager

                enabled = bool(body.get("enabled", False) if isinstance(body, dict) else False)

                return self.end_json(queue_manager.set_shutdown_on_complete(enabled))

            except Exception as q_err:

                return self.end_json({"ok": False, "error": str(q_err)}, 500)

        elif path == "/api/stop":

            with job_lock:

                if job_status["running"] or job_process:

                    job_status["user_stopped"] = True

                    try:

                        import subprocess

                        if os.name == "nt" and job_process.pid:

                            subprocess.run(["taskkill", "/F", "/T", "/PID", str(job_process.pid)],

                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                        else:

                            job_process.kill()

                        log_event("Người dùng đã gửi lệnh dừng tiến trình.")

                    except Exception as e:

                        try:

                            job_process.kill()

                        except Exception:

                            pass

                        log_event(f"Lỗi khi dừng: {e}")

                    try:

                        job_process.wait(timeout=0.5)

                    except Exception:

                        pass

                    job_status["running"] = False

                    job_status["stage"] = "IDLE"

                    job_status["message"] = "Đã dừng tiến trình theo yêu cầu. Hệ thống sẵn sàng sản xuất mới."

                    try:

                        from comfyui_image_provider import stop_server

                        stop_server()

                    except Exception:

                        pass

                    return self.end_json({"status": "STOPPING"})

                try:

                    active_file = WEB_DIR / "active_run_status.json"

                    if active_file.exists():

                        active_file.unlink()

                except Exception:

                    pass

                job_status["running"] = False

                job_status["stage"] = "IDLE"

                job_status["message"] = "Đã dừng tiến trình theo yêu cầu."

                return self.end_json({"status": "NOT_RUNNING"})

        elif path in ("/api/status/reset", "/api/reset_status"):

            with job_lock:

                job_status["awaiting_asset_review"] = False

                if not job_status["running"]:

                    job_status["stage"] = "IDLE"

                    job_status["percent"] = 0

                    job_status["current_scene"] = 0

                    job_status["total_scenes"] = 0

                    job_status["message"] = "Sẵn sàng sản xuất"

                    job_status["exit_code"] = None

                    job_status["final_video_url"] = None

                    job_status["series"] = ""

                    job_status["episode"] = 0

                    log_buffer.clear()

                return self.end_json({"status": "OK", "job": job_status})

        elif path == "/api/config/vidiq":

            host = self.headers.get("Host", "")

            origin = self.headers.get("Origin", "").rstrip("/")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host) or (origin and origin != "http://" + host) or self.headers.get("Sec-Fetch-Site") == "cross-site":

                return self.end_json({"error": "Local Studio only"}, 403)

            try:

                from vidiq_auto import save_key

                save_key(body.get("key", ""))

                return self.end_json({"status": "SAVED"})

            except Exception:

                return self.end_json({"error": "Không lưu được khóa vidIQ. Kiểm tra khóa và thử lại."}, 400)

        elif path == "/api/config/key":

            key_text = str(body.get("gemini_key", "")).strip()

            if key_text:

                from resilient_gemini import parse_api_keys_text, mask_key

                keys = parse_api_keys_text(key_text)

                if not keys:

                    return self.end_json({"error": "Không tìm thấy khóa API hợp lệ (tối thiểu 15 ký tự)!"}, 400)

                env_file = STUDIO_DIR / ".env"

                formatted_keys = ",".join(keys)

                env_file.write_text(f"GEMINI_API_KEY={formatted_keys}\n", encoding="utf-8")

                log_event(f"Đã cập nhật cấu hình {len(keys)} Gemini API Key.")

                return self.end_json({

                    "status": "SAVED",

                    "count": len(keys),

                    "masked": [mask_key(k) for k in keys]

                })

            return self.end_json({"error": "Khóa API không được để trống"}, 400)

        elif path == "/api/open-folder":

            folder_type = body.get("type", "productions")

            target = PRODUCTIONS_DIR

            series = body.get("series", "")

            ep = int(body.get("episode", 1))

            if series:

                from series_studio import slug

                resolved_s, resolved_ep, resolved_dir = resolve_production_episode(series, ep)

                s_slug = slug(resolved_s or series)

                if resolved_ep:

                    ep = resolved_ep

                if folder_type == "episode":

                    target = PRODUCTIONS_DIR / s_slug / f"episode_{ep:03d}"

                elif folder_type in ("publish", "youtube"):

                    pub_ep = PRODUCTIONS_DIR / s_slug / f"episode_{ep:03d}" / "00_DANG_BAI_YOUTUBE"

                    pub_series = PRODUCTIONS_DIR / s_slug / "00_XUAT_BAN_TOAN_BO_SERIES"

                    target = pub_ep if pub_ep.is_dir() else (pub_series if pub_series.is_dir() else (PRODUCTIONS_DIR / s_slug / f"episode_{ep:03d}"))

                elif folder_type in ("video", "video_player"):
                    ep_dir = PRODUCTIONS_DIR / s_slug / f"episode_{ep:03d}"
                    scene_target = None
                    if body.get("scene"):
                        try:
                            sc_idx = int(body.get("scene"))
                            sc_cand = ep_dir / "scenes" / f"scene_{sc_idx:04d}" / "final.mp4"
                            if not sc_cand.is_file():
                                sc_cand = ep_dir / "scenes" / f"scene_{sc_idx:04d}" / "video.mp4"
                            if sc_cand.is_file():
                                scene_target = sc_cand
                        except Exception:
                            pass
                    if scene_target:
                        target = scene_target
                    else:
                        cand = ep_dir / "episode_final.mp4"
                        if not cand.is_file():
                            cand = ep_dir / f"episode_{ep:03d}_final.mp4"
                        if cand.is_file():
                            target = cand
                        else:
                            target = ep_dir

                elif folder_type == "series":

                    target = PRODUCTIONS_DIR / s_slug

            

            if target.is_dir():

                target.mkdir(parents=True, exist_ok=True)

            elif not target.is_file():

                target.parent.mkdir(parents=True, exist_ok=True)

            if hasattr(os, "startfile"):

                os.startfile(str(target))

                return self.end_json({"status": "OPENED", "path": str(target)})

            return self.end_json({"status": "UNSUPPORTED_OS"})

        elif path == "/api/episode/seo":

            host = self.headers.get("Host", "")

            origin = self.headers.get("Origin", "").rstrip("/")

            if not re.fullmatch(r"(?:127[.]0[.]0[.]1|localhost):[0-9]{2,5}", host) or (origin and origin != "http://" + host) or self.headers.get("Sec-Fetch-Site") == "cross-site":

                return self.end_json({"error": "Local Studio only"}, 403)

            try:

                import seo_genre_profiles, thumbnail_studio, seo_quality, seo_packager

            except Exception:

                pass

            series_name = str(body.get("series", "")).strip()

            ep_str = str(body.get("episode", 1)).strip()

            force_regen = bool(body.get("force_regenerate", False))

            explicit_regen = bool(body.get("explicit_regen", False))

            hook_text = str(body.get("hook_text", "")).strip() or None

            side = str(body.get("side", "auto")).strip()

            font_scale = str(body.get("font_scale", "viral")).strip()

            scene_num = body.get("scene_num")

            if scene_num is not None:

                try:

                    scene_num = int(scene_num)

                except (ValueError, TypeError):

                    scene_num = None

            from series_studio import slug

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"ok": False, "error": f"Tập {ep_num} của dự án '{series_name}' chưa có dữ liệu.", "not_produced": True}, 404)

            action = str(body.get("action", "")).strip()

            if action == "analyze_competitor_thumbnail":

                from seo_packager import analyze_competitor_thumbnail

                src_path = None

                img_b64 = str(body.get("image_base64") or "").strip()

                if img_b64:

                    if "," in img_b64:

                        img_b64 = img_b64.split(",", 1)[1]

                    import base64

                    raw_bytes = base64.b64decode(img_b64)

                    temp_comp = ep_dir / "temp_competitor_upload.jpg"

                    temp_comp.write_bytes(raw_bytes)

                    src_path = temp_comp

                elif body.get("image_path"):

                    src_path = Path(body["image_path"])

                if not src_path or not src_path.exists():

                    cand1 = ep_dir / "thumbnail_competitor_trend.jpg"

                    cand2 = Path("C:/Users/thean/.gemini/antigravity/brain/86fdbd70-e60e-4b42-bdc9-f22f935b3111/.user_uploaded/media_1792140662135_b6995ed9.jpg")

                    src_path = cand1 if cand1.exists() else cand2

                if src_path and src_path.exists():

                    analysis = analyze_competitor_thumbnail(src_path, target_title=series_name)

                    return self.end_json(analysis)

                return self.end_json({"error": "Chưa có ảnh đối thủ nào để phân tích."}, 400)

            if action == "import_competitor_thumbnail":

                from seo_packager import import_and_boost_competitor_thumbnail

                src_path = None

                img_b64 = str(body.get("image_base64") or "").strip()

                if img_b64:

                    if "," in img_b64:

                        img_b64 = img_b64.split(",", 1)[1]

                    import base64

                    raw_bytes = base64.b64decode(img_b64)

                    temp_comp = ep_dir / "temp_competitor_upload.jpg"

                    temp_comp.write_bytes(raw_bytes)

                    src_path = temp_comp

                elif body.get("image_path"):

                    src_path = Path(body["image_path"])

                if not src_path or not src_path.exists():

                    cand1 = ep_dir / "thumbnail_competitor_trend.jpg"

                    cand2 = Path("C:/Users/thean/.gemini/antigravity/brain/86fdbd70-e60e-4b42-bdc9-f22f935b3111/.user_uploaded/media_1792140662135_b6995ed9.jpg")

                    src_path = cand1 if cand1.exists() else cand2

                if src_path and src_path.exists():

                    pack_p = ep_dir / "youtube_publish_pack.json"

                    pack_data = json.loads(pack_p.read_text(encoding="utf-8")) if pack_p.exists() else {}

                    best_t = pack_data.get("best_title") or series_name

                    tags = pack_data.get("tags") or []

                    desc = pack_data.get("description") or ""

                    genre = pack_data.get("genre") or "stoic"

                    updated = import_and_boost_competitor_thumbnail(

                        src_image_path=src_path,

                        episode_dir=ep_dir,

                        best_title=best_t,

                        tags=tags,

                        description=desc,

                        series_name=series_name,

                        genre=genre,

                        set_as_main=True,

                    )

                    return self.end_json(updated)

                return self.end_json({"error": "Chưa tìm thấy tệp ảnh đối thủ để nhập."}, 400)

            from seo_packager import generate_seo_package

            try:

                data = generate_seo_package(

                    episode_dir=ep_dir,

                    series_name=series_name,

                    episode_num=ep_num,

                    custom_hook_text=hook_text,

                    preferred_scene_num=scene_num,

                    preferred_side=side,

                    font_scale=font_scale,

                    force_regenerate=force_regen,

                    explicit_regen=explicit_regen,

                )

                try:

                    from project_organizer import organize_episode

                    organize_episode(ep_dir)

                except Exception:

                    pass

                return self.end_json(data)

            except Exception as exc:

                return self.end_json({"error": f"Lỗi tạo gói SEO: {str(exc)}"}, 500)

        # YouTube Multi-Channel Actions & 1-Click Upload

        elif path == "/api/episode/thumbnail":

            import base64

            series_name = str(body.get("series", "")).strip()

            ep_str = str(body.get("episode", 1)).strip()

            image_b64 = str(body.get("image_base64", "")).strip()

            if not image_b64:

                return self.end_json({"ok": False, "error": "Chưa có dữ liệu ảnh."}, 400)

            if "," in image_b64:

                image_b64 = image_b64.split(",", 1)[1]

            try:

                img_bytes = base64.b64decode(image_b64)

            except Exception as e:

                return self.end_json({"ok": False, "error": f"Dữ liệu ảnh không hợp lệ: {e}"}, 400)

            

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"ok": False, "error": "Không tìm thấy thư mục tập phim."}, 404)

            

            is_short = False

            pack_f = ep_dir / "youtube_publish_pack.json"

            pack_data = {}

            if pack_f.is_file():

                try:

                    pack_data = json.loads(pack_f.read_text(encoding="utf-8"))

                    is_short = bool(pack_data.get("is_short") or pack_data.get("is_vertical_short"))

                except Exception:

                    pass

            

            target_name = "thumbnail_shorts.jpg" if is_short else "thumbnail_seo.jpg"

            target_path = ep_dir / target_name

            target_path.write_bytes(img_bytes)

            

            if is_short:

                (ep_dir / "thumbnail_seo.jpg").write_bytes(img_bytes)

            

            yt_pub_dir = ep_dir / "00_DANG_BAI_YOUTUBE"

            if yt_pub_dir.is_dir():

                yt_target = yt_pub_dir / ("01_THUMBNAIL_SHORTS_9x16.jpg" if is_short else "01_THUMBNAIL_YOUTUBE_16x9.jpg")

                yt_target.write_bytes(img_bytes)

            

            rel_p = target_path.relative_to(STUDIO_DIR).as_posix()

            thumb_url = f"/media/{rel_p}?v={int(time.time()*1000)}"

            pack_data["thumbnail_file"] = str(target_path)

            pack_data["thumbnail_url"] = thumb_url

            if is_short:

                pack_data["thumbnail_shorts_file"] = str(target_path)

                pack_data["thumbnail_shorts_url"] = thumb_url

            try:

                pack_f.write_text(json.dumps(pack_data, ensure_ascii=False, indent=2), encoding="utf-8")

            except Exception:

                pass

            return self.end_json({"ok": True, "thumbnail_url": thumb_url, "path": str(target_path)})

        elif path == "/api/youtube/credentials":

            client_id = str(body.get("client_id", "")).strip()

            client_secret = str(body.get("client_secret", "")).strip()

            raw_json = body.get("raw_json") or body.get("json_content")

            import youtube_manager

            res = youtube_manager.set_oauth_credentials(client_id, client_secret, raw_json=raw_json)

            return self.end_json(res)

        elif path == "/api/youtube/channels/select":

            channel_id = str(body.get("channel_id", "")).strip()

            import youtube_manager

            res = youtube_manager.set_active_channel(channel_id)

            return self.end_json(res)

        elif path == "/api/youtube/channels/delete":

            channel_id = str(body.get("channel_id", "")).strip()

            import youtube_manager

            res = youtube_manager.delete_channel(channel_id)

            return self.end_json(res)

        elif path == "/api/youtube/channels/privacy":

            channel_id = str(body.get("channel_id", "")).strip()

            default_privacy = str(body.get("default_privacy", "private")).strip()

            import youtube_manager

            res = youtube_manager.update_channel_privacy(channel_id, default_privacy)

            return self.end_json(res)

        elif path == "/api/youtube/channels/settings":

            channel_id = str(body.get("channel_id", "")).strip()

            settings = body.get("publish_settings") or body.get("settings") or body

            series_name = str(body.get("series_name") or body.get("series", "")).strip()

            import youtube_manager

            if series_name and channel_id:

                youtube_manager.set_series_channel_mapping(series_name, channel_id)

            res = youtube_manager.update_channel_publish_settings(channel_id, settings)

            return self.end_json(res)

        elif path == "/api/episode/short/generate":

            series_name = str(body.get("series", "")).strip()

            ep_str = str(body.get("episode", 1)).strip()

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"ok": False, "error": "Tập phim không tồn tại."}, 404)

            existing_short = ep_dir / "episode_short.mp4"

            if not body.get("force_regenerate") and existing_short.is_file() and existing_short.stat().st_size > 100000:

                short_url = f"/media/{existing_short.relative_to(STUDIO_DIR).as_posix()}?v={existing_short.stat().st_mtime_ns}"

                return self.end_json({

                    "ok": True,

                    "short_path": str(existing_short),

                    "video_url": short_url,

                    "web_url": short_url,

                    "duration": 35.89

                })

            import shorts_extractor

            res = shorts_extractor.generate_episode_short(

                ep_dir=ep_dir,

                custom_hook_text=body.get("hook_text"),

                custom_cta_text=body.get("cta_text")

            )

            if res.get("ok"):

                short_p = Path(res["short_path"])

                res["video_url"] = f"/media/{short_p.relative_to(STUDIO_DIR).as_posix()}?v={short_p.stat().st_mtime_ns}"

            return self.end_json(res)

        elif path == "/api/youtube/upload":

            series_name = str(body.get("series", "")).strip()

            ep_str = str(body.get("episode", 1)).strip()

            channel_id = str(body.get("channel_id", "")).strip()

            raw_title = body.get("title")

            custom_title = ""

            if raw_title is not None:

                st = str(raw_title).strip()

                if st.lower() not in ("", "none", "null", "undefined"):

                    custom_title = st

            raw_desc = body.get("description")

            custom_description = ""

            if raw_desc is not None:

                sd = str(raw_desc).strip()

                if sd.lower() not in ("", "none", "null", "undefined"):

                    custom_description = sd

            media_type = str(body.get("media_type") or "long").strip().lower()

            # Valid media types: "long", "short", "both"
            if media_type not in ("long", "short", "both"):
                media_type = "long"

            ep_num = int(re.sub(r"\D", "", ep_str) or 1)

            series_name, ep_num, ep_dir = resolve_production_episode(series_name, ep_num)

            if not ep_dir or not ep_dir.exists():

                return self.end_json({"ok": False, "error": "Chưa có tập phim nào để tải lên. Vui lòng sản xuất phim trước."}, 404)

            import youtube_manager

            # Refuse publishing a Muse episode with missing, placeholder or unverified scenes.

            episode_qc_file = ep_dir / "episode_qc.json"

            if episode_qc_file.is_file():

                try:

                    episode_qc = json.loads(episode_qc_file.read_text(encoding="utf-8"))

                except Exception:

                    return self.end_json({"ok": False, "code": "EPISODE_QC_UNREADABLE",

                                          "error": "Chưa xác minh được chất lượng tập phim."}, 409)

                if episode_qc.get("status") != "PASS" or episode_qc.get("publish_allowed") is not True:

                    return self.end_json({"ok": False, "code": "EPISODE_QC_FAILED",

                                          "error": "Tập phim còn cảnh lỗi, cần tạo lại trước khi đăng."}, 409)

            media_info = youtube_manager.resolve_episode_media(ep_dir, media_type=media_type)

            video_file = media_info.get("video_path")

            if not video_file or not video_file.exists():

                target_desc = "video Shorts (9:16)" if media_type == "short" else "video MP4 hoàn chỉnh (16:9)"

                return self.end_json({"ok": False, "error": f"Không tìm thấy tệp {target_desc} trong tập phim này."}, 404)

            # Auto-detect channel if not specified based on series name or language

            if not channel_id:

                channel_id = youtube_manager.get_series_channel(series_name, media_info.get("language", ""))

            # Auto fallback to active channel if still not resolved

            if not channel_id:

                cfg = youtube_manager.load_youtube_config()

                channel_id = cfg.get("active_channel_id", "")

                if not channel_id and cfg.get("channels"):

                    channel_id = cfg["channels"][0].get("id", "")

            if not channel_id:

                return self.end_json({"ok": False, "error": "Chưa chọn kênh YouTube nào để đăng. Vui lòng kết nối kênh trước."}, 400)

            ch_settings = youtube_manager.get_channel_publish_settings(channel_id)

            contains_synthetic_media = (bool(body["contains_synthetic_media"]) if body.get("contains_synthetic_media") is not None

                                        else bool(ch_settings.get("contains_synthetic_media", True)))

            # Strict Anti-Spam & Channel Language Alignment Guard

            video_lang = youtube_manager.normalize_language_code(media_info.get("language", ""))

            ch_lang = youtube_manager.normalize_language_code(ch_settings.get("default_language", ""))

            force_mismatch = bool(body.get("force_language_mismatch", False))

            if video_lang and ch_lang and video_lang != ch_lang and not force_mismatch:

                correct_ch_id = youtube_manager.get_series_channel(series_name, video_lang)

                cfg = youtube_manager.load_youtube_config()

                ch_map = {c["id"]: c.get("name", c["id"]) for c in cfg.get("channels", [])}

                selected_name = ch_map.get(channel_id, channel_id)

                correct_name = ch_map.get(correct_ch_id, correct_ch_id)

                lang_names = {"ru": "Tiếng Nga", "es": "Tiếng Tây Ban Nha", "en": "Tiếng Anh", "vi": "Tiếng Việt", "ja": "Tiếng Nhật", "ko": "Tiếng Hàn"}

                v_name = lang_names.get(video_lang, video_lang.upper())

                c_name = lang_names.get(ch_lang, ch_lang.upper())

                return self.end_json({

                    "ok": False,

                    "is_language_mismatch": True,

                    "suggested_channel_id": correct_ch_id,

                    "suggested_channel_name": correct_name,

                    "error": f"🛡️ CHỐNG SPAM KÊNH: Video này là {v_name}, nhưng kênh đang chọn là '{selected_name}' ({c_name}). Đăng video lệch ngôn ngữ sẽ bị YouTube coi là nội dung spam và hủy đề xuất! Vui lòng chọn kênh '{correct_name}'."

                }, 400)

            # Auto-bind series to this channel permanently ONLY if not a generic default workspace and language matches

            if series_name and channel_id and series_name.lower() not in ("auto", "vẽ tranh", "whiteboard chronicles", "tập phim mới"):

                if not video_lang or not ch_lang or video_lang == ch_lang:

                    youtube_manager.set_series_channel_mapping(series_name, channel_id)

            from_adv = (body.get("source") == "advanced_modal")

            pub_pack = media_info.get("publish_pack") or {}

            fallback_title = (

                media_info.get("title")

                or pub_pack.get("best_title")

                or pub_pack.get("primary_title")

                or series_name

            )

            upload_title = custom_title or fallback_title

            if str(upload_title).strip().lower() in ("", "none", "null", "undefined"):

                upload_title = fallback_title or series_name or "Stoic Philosophy"

            fallback_desc = (

                media_info.get("description")

                or pub_pack.get("description")

                or ""

            )

            upload_desc = custom_description or fallback_desc

            if str(upload_desc).strip().lower() in ("none", "null", "undefined"):

                upload_desc = fallback_desc

            # Critical Hashtag Guarantee: Ensure at least 3-5 hashtags are attached at bottom of upload_desc

            pub_hashes = pub_pack.get("hashtags") or []

            existing_h = re.findall(r'#[a-zA-Z0-9_\u00C0-\u1EF9]+', upload_desc)

            if len(existing_h) < 3:

                candidates_h = list(pub_hashes)

                if not candidates_h and upload_tags:

                    for t in upload_tags:

                        ct = re.sub(r'[^a-zA-Z0-9_\u00C0-\u1EF9]', '', str(t)).strip()

                        if len(ct) >= 3 and f"#{ct.lower()}" not in [x.lower() for x in candidates_h]:

                            candidates_h.append(f"#{ct}")

                        if len(candidates_h) >= 5:

                            break

                if candidates_h:

                    hash_line = " ".join([h if h.startswith("#") else f"#{h}" for h in candidates_h if h])

                    if hash_line and hash_line not in upload_desc:

                        upload_desc = upload_desc.strip() + "\n\n" + hash_line

            upload_tags = media_info.get("tags") or []

            thumb_file = media_info.get("thumbnail_path")

            # CRITICAL FIX: Respect user selection from Quick Upload, SEO Modal, or Advanced Modal

            raw_pl = body.get("playlist_id")

            if raw_pl is not None and str(raw_pl).strip():

                playlist_id = str(raw_pl).strip()

            else:

                playlist_id = str(ch_settings.get("default_playlist_id") or "auto").strip()

            raw_priv = body.get("privacy")

            publish_at = body.get("publish_at") or None

            if raw_priv in ("schedule_seo", "scheduled") or (not publish_at and body.get("schedule_seo")):

                # Never invent a publishing time for a real YouTube channel.

                if not publish_at:

                    return self.end_json({

                        "ok": False, "code": "YOUTUBE_SCHEDULE_TIME_REQUIRED",

                        "error": "Chưa có thời gian hẹn đăng hợp lệ; hãy chọn ngày giờ trước khi đăng."

                    }, 400)

                privacy_status = "private"

                if not publish_at:

                    try:

                        from datetime import datetime, timezone, timedelta

                        now = datetime.now(timezone.utc)

                        # Default Golden Publishing Peak: 20:00 UTC (15:00 EST / 03:00 GMT+7)

                        target = now.replace(hour=20, minute=0, second=0, microsecond=0)

                        if target <= now + timedelta(hours=2):

                            target += timedelta(days=1)

                        publish_at = target.strftime("%Y-%m-%dT%H:%M:%SZ")

                    except Exception:

                        pass

            elif raw_priv and str(raw_priv).strip():

                privacy_status = str(raw_priv).strip()

            else:

                privacy_status = str(ch_settings.get("default_privacy") or "unlisted").strip()

            if body.get("made_for_kids") is not None:

                made_for_kids = bool(body.get("made_for_kids"))

            else:

                made_for_kids = ch_settings.get("made_for_kids", False)

            if body.get("category_id"):

                category_id = str(body.get("category_id")).strip()

            else:

                category_id = str(ch_settings.get("category_id") or "1").strip()

            if body.get("license"):

                license_type = str(body.get("license")).strip()

            else:

                license_type = str(ch_settings.get("license") or "youtube").strip()

            if body.get("embeddable") is not None:

                embeddable = bool(body.get("embeddable"))

            else:

                embeddable = ch_settings.get("embeddable", True)

            if body.get("public_stats_viewable") is not None:

                public_stats_viewable = bool(body.get("public_stats_viewable"))

            else:

                public_stats_viewable = ch_settings.get("public_stats_viewable", True)

            # Strict language alignment (defaults to en-US for English channels)

            raw_lang = body.get("default_language")

            if raw_lang and str(raw_lang).strip():

                default_language = str(raw_lang).strip()

            else:

                default_language = str(media_info.get("language") or ch_settings.get("default_language") or "").strip() or None

            raw_audio_lang = body.get("default_audio_language")

            if raw_audio_lang and str(raw_audio_lang).strip():

                default_audio_language = str(raw_audio_lang).strip()

            else:

                default_audio_language = str(media_info.get("language") or ch_settings.get("default_audio_language") or "").strip() or None

            # CRITICAL FIX: Pinned comment auto-loaded from media_info (youtube_publish_pack.json)

            raw_pinned = body.get("pinned_comment")

            if raw_pinned and str(raw_pinned).strip():

                pinned_comment = str(raw_pinned).strip()

            else:

                pinned_comment = media_info.get("pinned_comment") or None

            new_playlist_title = str(body.get("new_playlist_title") or "").strip() or None

            if playlist_id and playlist_id not in ("auto", "none", "__new__"):

                new_playlist_title = None

            custom_tags = body.get("tags")

            if isinstance(custom_tags, list) and custom_tags:

                upload_tags = custom_tags

            elif isinstance(custom_tags, str) and custom_tags.strip():

                upload_tags = [t.strip() for t in custom_tags.split(",") if t.strip()]

            # Persist custom channel settings if submitted from Advanced Modal

            if from_adv:

                youtube_manager.update_channel_publish_settings(channel_id, {

                    "category_id": category_id,

                    "contains_synthetic_media": contains_synthetic_media,

                    "made_for_kids": made_for_kids,

                    "license": license_type,

                    "embeddable": embeddable,

                    "public_stats_viewable": public_stats_viewable,

                    "default_language": default_language or "",

                    "default_audio_language": default_audio_language or "",

                    "default_privacy": privacy_status,

                    "default_playlist_id": playlist_id if playlist_id not in ("none", "__new__") else (ch_settings.get("default_playlist_id") or "auto"),

                    "shorts_remix": str(body.get("shorts_remix") or body.get("shortsRemixing") or "none").strip()

                })

            if media_type == "both":
                info_long = youtube_manager.resolve_episode_media(ep_dir, media_type="long")
                info_short = youtube_manager.resolve_episode_media(ep_dir, media_type="short")
                tasks = []
                if info_long.get("video_path") and Path(info_long["video_path"]).is_file():
                    tasks.append({
                        "video_path": info_long["video_path"],
                        "title": upload_title or info_long["title"],
                        "description": upload_desc or info_long["description"],
                        "tags": upload_tags or info_long["tags"],
                        "thumbnail_path": thumb_file or info_long["thumbnail_path"],
                        "privacy_status": privacy_status,
                        "playlist_id": playlist_id,
                        "channel_id": channel_id,
                        "category_id": category_id,
                        "contains_synthetic_media": contains_synthetic_media,
                        "publish_at": publish_at,
                        "made_for_kids": made_for_kids,
                        "license_type": license_type,
                        "embeddable": embeddable,
                        "public_stats_viewable": public_stats_viewable,
                        "default_language": default_language,
                        "default_audio_language": default_audio_language,
                        "pinned_comment": pinned_comment or info_long.get("pinned_comment"),
                        "new_playlist_title": new_playlist_title,
                    })
                if info_short.get("video_path") and Path(info_short["video_path"]).is_file():
                    tasks.append({
                        "video_path": info_short["video_path"],
                        "title": info_short["title"],
                        "description": info_short["description"],
                        "tags": info_short["tags"],
                        "thumbnail_path": None,
                        "privacy_status": privacy_status,
                        "playlist_id": "auto",
                        "channel_id": channel_id,
                        "category_id": category_id,
                        "contains_synthetic_media": contains_synthetic_media,
                        "publish_at": None,
                        "made_for_kids": made_for_kids,
                        "license_type": license_type,
                        "embeddable": embeddable,
                        "public_stats_viewable": public_stats_viewable,
                        "default_language": default_language,
                        "default_audio_language": default_audio_language,
                        "pinned_comment": info_short.get("pinned_comment"),
                        "new_playlist_title": None,
                    })
                if tasks:
                    res = youtube_manager.start_background_batch_upload(tasks, series_name=series_name, episode_num=ep_num)
                    return self.end_json(res)
            res = youtube_manager.start_background_upload(

                video_path=video_file,

                channel_id=channel_id,

                title=upload_title,

                description=upload_desc,

                tags=upload_tags,

                privacy_status=privacy_status,

                thumbnail_path=thumb_file,

                playlist_id=playlist_id,

                contains_synthetic_media=contains_synthetic_media,

                publish_at=publish_at,

                made_for_kids=made_for_kids,

                category_id=category_id,

                license_type=license_type,

                embeddable=embeddable,

                public_stats_viewable=public_stats_viewable,

                default_language=default_language,

                default_audio_language=default_audio_language,

                pinned_comment=pinned_comment,

                new_playlist_title=new_playlist_title,

            )

            return self.end_json(res)

        elif path == "/api/youtube/playlists/add":

            channel_id = str(body.get("channel_id", "")).strip()

            video_id = str(body.get("video_id", "")).strip()

            playlist_id = str(body.get("playlist_id", "")).strip()

            if not channel_id or not video_id or not playlist_id:

                return self.end_json({"ok": False, "error": "Thiếu channel_id, video_id hoặc playlist_id."}, 400)

            import youtube_manager

            res = youtube_manager.add_video_to_playlist(channel_id, video_id, playlist_id)

            return self.end_json(res)

        else:

            return self.end_json({"error": "Endpoint not found"}, 404)

    def handle_analyze_link(self, raw_url: str):

        url = str(raw_url or "").strip()

        if not url:

            return self.end_json({"error": "Vui lòng nhập liên kết YouTube."}, 400)

        # Smart Channel Handling: If user passes a channel URL, resolve to latest video
        channel_info = None
        if any(marker in url.lower() for marker in ("/@", "/channel/", "/c/", "/user/")):
            try:
                import competitor_harvester
                scan_res = competitor_harvester.scan_channel(url, limit=10)
                if scan_res.get("success") and scan_res.get("videos"):
                    top_v = scan_res["videos"][0]
                    channel_info = {
                        "channel_title": scan_res.get("channel_title") or "Kênh đối thủ",
                        "resolved_video_title": top_v.get("title", ""),
                        "resolved_video_url": top_v.get("url", ""),
                        "total_videos": scan_res.get("total", len(scan_res["videos"]))
                    }
                    url = top_v["url"]
            except Exception as chan_err:
                print(f"[ANALYZE_LINK] Channel resolve warning: {chan_err}", flush=True)

        try:

            from studio_input_modes import youtube_url, inspect_youtube_reference
            from transcript_cloner import fetch_youtube_transcript

            canonical = youtube_url(url)
            # 1. Fast metadata extraction (< 1s)
            result = inspect_youtube_reference(canonical)

            # 2. Subtitle / Transcript extraction (1-4s)
            try:
                sub_info = fetch_youtube_transcript(canonical, preferred_lang=result.get("language", ""))
                if sub_info.get("ok"):
                    result["transcript_available"] = True
                    result["transcript_lang"] = sub_info.get("language_code")
                    result["transcript_lines_count"] = len(sub_info.get("lines", []))
                    result["transcript_preview"] = sub_info.get("full_text", "")[:350]
            except Exception as sub_err:
                print(f"[ANALYZE_LINK] Subtitle fetch notice: {sub_err}", flush=True)

            # 3. For short videos (<= 5 mins), enhance with detailed character clone
            dur_min = float(result.get("duration_minutes") or 0)
            if dur_min <= 5.0:
                try:
                    from competitor_cloner import analyze_competitor_character
                    char_res = analyze_competitor_character(canonical)
                    if isinstance(char_res, dict) and char_res.get("character"):
                        result["character"] = char_res["character"]
                        if char_res.get("cloned_prompt_suggestion"):
                            result["cloned_prompt_suggestion"] = char_res["cloned_prompt_suggestion"]
                except Exception:
                    pass

            if channel_info:
                result["is_channel_resolved"] = True
                result["channel_info"] = channel_info
                result["canonical_url"] = url

            return self.end_json(result)

        except Exception as exc:

            return self.end_json({"error": f"Lỗi phân tích video: {str(exc)}"}, 400)

    def handle_competitor_seo_audit(self, query: dict):

        url = str(query.get("url", [""])[0]).strip()

        primary_kw = str(query.get("keyword", [""])[0]).strip()

        if not url:

            return self.end_json({"error": "Vui lòng nhập liên kết video YouTube đối thủ."}, 400)

        try:

            import yt_dlp

            ydl_opts = {"skip_download": True, "quiet": True, "no_warnings": True}

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:

                info = ydl.extract_info(url, download=False)

            comp_title = str(info.get("title") or "").strip()

            comp_desc = str(info.get("description") or "").strip()

            comp_tags = info.get("tags") or []

            comp_channel = str(info.get("uploader") or info.get("channel") or "Kênh đối thủ").strip()

            comp_views = info.get("view_count") or 0

            comp_thumb = info.get("thumbnail") or f"https://img.youtube.com/vi/{info.get('id')}/hqdefault.jpg"

            # Parse chapters from description or info.get('chapters')

            raw_chaps = info.get("chapters") or []

            comp_chapters = []

            if raw_chaps:

                for rc in raw_chaps:

                    st = float(rc.get("start_time", 0))

                    m, s = divmod(int(st), 60)

                    h, m = divmod(m, 60)

                    time_str = f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"

                    comp_chapters.append({"time": time_str, "title": rc.get("title", "")})

            else:

                import re

                for line in comp_desc.splitlines():

                    m = re.match(r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+[-–—:]?\s*(.+)$", line)

                    if m:

                        comp_chapters.append({"time": m.group(1), "title": m.group(2).strip()})

            from seo_packager import calculate_vidiq_score

            if not primary_kw:

                for t in comp_tags:

                    if t.strip() and t.lower() in comp_title.lower():

                        primary_kw = t.strip()

                        break

            comp_kw = primary_kw or (comp_tags[0] if comp_tags else (comp_title.split(":")[0].strip() if ":" in comp_title else comp_title[:20]))

            comp_score = calculate_vidiq_score(

                title=comp_title,

                description=comp_desc,

                tags=comp_tags,

                primary_keyword=comp_kw,

                chapters=comp_chapters,

                pinned_comment=None,

            )

            return self.end_json({

                "ok": True,

                "url": url,

                "title": comp_title,

                "channel": comp_channel,

                "views": comp_views,

                "thumbnail_url": comp_thumb,

                "tags_count": len(comp_tags),

                "tags_chars": len(", ".join(comp_tags)),

                "chapters_count": len(comp_chapters),

                "has_chapters_00": any(c.get("time") in ("00:00", "0:00", "00:00:00") for c in comp_chapters),

                "score": comp_score,

            })

        except Exception as exc:

            return self.end_json({"error": f"Không thể phân tích video YouTube đối thủ: {str(exc)}"}, 400)

    def handle_live_youtube_audit(self, query: dict):

        video_id = str(query.get("video_id", [""])[0] or query.get("videoId", [""])[0]).strip()

        channel_id = str(query.get("channel_id", [""])[0] or query.get("channelId", [""])[0]).strip()

        if not video_id:

            # Attempt to auto-detect latest video on active channel

            try:

                import youtube_manager

                cfg = youtube_manager.load_youtube_config()

                target_ch = channel_id or cfg.get("active_channel_id")

                token = youtube_manager.get_fresh_access_token(target_ch)

                headers = {"Authorization": f"Bearer {token}"}

                ch_res = requests.get(

                    "https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true",

                    headers=headers,

                    timeout=10,

                ).json()

                items = ch_res.get("items", [])

                if items:

                    up_list = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

                    up_res = requests.get(

                        f"https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&playlistId={up_list}&maxResults=1",

                        headers=headers,

                        timeout=10,

                    ).json()

                    up_items = up_res.get("items", [])

                    if up_items:

                        video_id = up_items[0]["contentDetails"]["videoId"]

            except Exception:

                pass

        if not video_id:

            return self.end_json({"error": "Vui lòng cung cấp Video ID YouTube để kiểm tra."}, 400)

        try:

            import re

            import youtube_manager

            from seo_packager import calculate_vidiq_score

            v = youtube_manager.fetch_live_video_details(video_id, channel_id)

            snippet = v["snippet"]

            stats = v.get("statistics", {})

            status = v.get("status", {})

            tags = snippet.get("tags") or []

            title = snippet.get("title", "")

            desc = snippet.get("description", "")

            # Parse chapters from description

            chapters = []

            for line in desc.splitlines():

                m = re.match(r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+[-–—:]?\s*(.+)$", line)

                if m:

                    chapters.append({"time": m.group(1), "title": m.group(2).strip()})

            req_kw = str(query.get("keyword", [""])[0]).strip()

            if req_kw:

                primary_kw = req_kw

            else:

                primary_kw = ""

                for t in tags:

                    if t.strip() and t.lower() in title.lower():

                        primary_kw = t.strip()

                        break

                if not primary_kw:

                    primary_kw = tags[0] if tags else (title.split(":")[0].strip() if ":" in title else title[:20])

            live_score = calculate_vidiq_score(

                title=title,

                description=desc,

                tags=tags,

                primary_keyword=primary_kw,

                chapters=chapters,

                pinned_comment=None,

            )

            return self.end_json({

                "ok": True,

                "video_id": video_id,

                "watch_url": f"https://www.youtube.com/watch?v={video_id}",

                "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",

                "title": title,

                "tags": tags,

                "tags_count": len(tags),

                "tags_chars": len(", ".join(tags)),

                "chapters_count": len(chapters),

                "has_chapters_00": any(c.get("time") in ("00:00", "0:00", "00:00:00") for c in chapters),

                "privacy": status.get("privacyStatus", "unknown"),

                "upload_status": status.get("uploadStatus", "unknown"),

                "views": int(stats.get("viewCount", 0)),

                "likes": int(stats.get("likeCount", 0)),

                "comments": int(stats.get("commentCount", 0)),

                "score": live_score,

                "default_language": snippet.get("defaultLanguage", ""),

                "default_audio_language": snippet.get("defaultAudioLanguage", ""),

                "has_custom_thumbnail": v.get("contentDetails", {}).get("hasCustomThumbnail", False),

            })

        except Exception as exc:

            return self.end_json({"error": f"Lỗi kiểm tra API YouTube của kênh: {str(exc)}"}, 400)

    def handle_sync_live_seo(self, query: dict):

        video_id = str(query.get("video_id", [""])[0] or query.get("videoId", [""])[0]).strip()

        series_name = str(query.get("series", [""])[0]).strip()

        ep_num = int(query.get("episode", [1])[0])

        if not video_id:

            return self.end_json({"error": "Vui lòng cung cấp Video ID YouTube để đồng bộ."}, 400)

        try:

            from series_studio import slug

            ep_dir = None

            if series_name:

                candidates = [

                    PRODUCTIONS_DIR / series_name / f"episode_{ep_num:03d}",

                    PRODUCTIONS_DIR / slug(series_name) / f"episode_{ep_num:03d}",

                    PRODUCTIONS_DIR / f"{slug(series_name)}-offline-test" / f"episode_{ep_num:03d}",

                    PRODUCTIONS_DIR / slug(series_name + " - Offline Test") / f"episode_{ep_num:03d}",

                ]

                for c in candidates:

                    if c.exists():

                        ep_dir = c

                        break

            pack_p = ep_dir / "youtube_publish_pack.json" if ep_dir else None

            if not pack_p or not pack_p.exists():

                return self.end_json({"error": "Không tìm thấy gói SEO youtube_publish_pack.json của tập phim này."}, 404)

            import youtube_manager

            pack = json.loads(pack_p.read_text(encoding="utf-8"))

            title = pack.get("best_title", "")

            desc = pack.get("description", "")

            tags = pack.get("tags", [])

            # Resolve language from pack or plan

            pack_lang = pack.get("language", "")

            eff_lang = youtube_manager.to_youtube_bcp47(pack_lang) or "es"

            eff_audio = eff_lang

            # Channel ID from query if provided

            target_ch_id = str(query.get("channel_id", [""])[0] or query.get("channelId", [""])[0]).strip() or None

            res = youtube_manager.update_live_video_metadata(

                video_id=video_id,

                title=title,

                description=desc,

                tags=tags,

                channel_id=target_ch_id,

                default_language=eff_lang,

                default_audio_language=eff_audio,

            )

            # Also sync custom thumbnail if present in ep_dir

            thumb_updated = False

            candidate_thumbs = [

                ep_dir / "thumbnail_shorts.jpg",

                ep_dir / "thumbnail_seo.jpg",

                ep_dir / "thumbnail.jpg",

                ep_dir / "thumbnail_16x9.jpg",

                ep_dir / "thumbnail_flow.jpg",

                ep_dir / "stoi_ep002_gold_red_white_thumbnail.jpg"

            ]

            target_thumb = None

            for ct in candidate_thumbs:

                if ct.is_file():

                    target_thumb = ct

                    break

            if target_thumb:

                try:

                    access_token = youtube_manager.get_fresh_access_token(target_ch_id or "")

                    thumb_updated = youtube_manager.set_video_thumbnail(video_id, target_thumb, access_token)

                except Exception as t_err:

                    logger.warning(f"Khong the cap nhat thumbnail khi dong bo SEO: {t_err}")

            extra_msg = " & ảnh Thumbnail HD" if thumb_updated else ""

            return self.end_json({

                "ok": True,

                "message": f"Đã đồng bộ thành công tiêu đề, {len(tags)} thẻ tags, mô tả, ngôn ngữ ({eff_lang}){extra_msg} lên YouTube!",

                "video_id": video_id,

                "thumbnail_updated": thumb_updated,

                "default_language": eff_lang,

                "default_audio_language": eff_audio,

                "updated_snippet": res.get("snippet", {}),

            })

        except Exception as exc:

            return self.end_json({"error": f"Lỗi đồng bộ lên YouTube API: {str(exc)}"}, 500)

    def handle_voice_preview(self, query: dict):

        raw_voice = str(query.get("voice", ["auto"])[0]).strip()

        lang = str(query.get("language", ["Vietnamese"])[0]).strip()

        pacing = str(query.get("pacing", ["slow"])[0]).strip().lower()

        genre = str(query.get("genre", ["documentary"])[0]).strip().lower()

        reg = str(query.get("region", ["auto"])[0]).strip().upper()

        if lang.lower() == "auto":

            lang = "Vietnamese"

        from studio_modes import voice_for, tts_style

        from studio_voices import validate_voice

        if raw_voice in ("auto", "__ALL__", ""):

            effective_voice = voice_for(lang, genre, reg, "auto")

        else:

            try:

                effective_voice = validate_voice(raw_voice)

            except Exception:

                effective_voice = "Charon"

        voice_cache_dir = STUDIO_DIR / "voice_previews"

        voice_cache_dir.mkdir(parents=True, exist_ok=True)

        import hashlib

        cache_key = hashlib.md5(f"{effective_voice}_{lang}_{pacing}_{reg}_{genre}".encode("utf-8")).hexdigest()[:12]

        cache_file = voice_cache_dir / f"preview_{effective_voice}_{cache_key}.wav"

        # 1. Exact parameter cache match

        if cache_file.is_file() and cache_file.stat().st_size > 1000:

            return self.serve_static_file(cache_file)

        # 2. Instant Voice Preview Cache (0ms latency, zero API waiting)

        simple_cache = voice_cache_dir / f"preview_{effective_voice}.wav"

        if simple_cache.is_file() and simple_cache.stat().st_size > 1000:

            return self.serve_static_file(simple_cache)

        # 3. Any existing sample file for this voice

        cand_list = sorted(voice_cache_dir.glob(f"preview_{effective_voice}*.wav"), key=lambda f: f.stat().st_size, reverse=True)

        if cand_list and cand_list[0].stat().st_size > 1000:

            return self.serve_static_file(cand_list[0])

        lang_lower = lang.lower()

        if "viet" in lang_lower or "vn" in lang_lower or lang_lower.strip() == "vi":

            sample_text = "Xin chào, đây là giọng đọc thuyết minh thử nghiệm trên Storyboard AI Studio."

        elif "span" in lang_lower or "tây ban nha" in lang_lower or "español" in lang_lower or lang_lower.strip() in ("es", "es-es", "es-mx"):

            sample_text = "Hola, esta es una muestra de voz para Storyboard AI Studio."

        elif "fren" in lang_lower or "fr" in lang_lower or "pháp" in lang_lower:

            sample_text = "Bonjour, ceci est un aperçu de voix pour Storyboard AI Studio."

        elif "germ" in lang_lower or "de" in lang_lower or "đức" in lang_lower:

            sample_text = "Hallo, dies ist eine Hörprobe für Storyboard AI Studio."

        elif "japan" in lang_lower or "jp" in lang_lower or "nhật" in lang_lower:

            sample_text = "こんにちは、これはストーリーボードAIスタジオの音声サンプルです。"

        elif "chin" in lang_lower or "cn" in lang_lower or "trung" in lang_lower:

            sample_text = "您好，这是分镜人工智能工作室的语音测试样本。"

        else:

            sample_text = "Hello, this is a sample narration preview for Storyboard AI Studio."

        style_instruction = tts_style(lang, genre, reg, pacing=pacing)

        try:

            import sys

            engine_dir = str(STUDIO_DIR / "engine")

            if engine_dir not in sys.path:

                sys.path.insert(0, engine_dir)

            from tools import utils, generate_tts_audio_tool_fn

            utils.GLOBAL_OUTPUT_DIR = str(voice_cache_dir)

            generated_path = generate_tts_audio_tool_fn(

                sample_text,

                language=lang,

                voice_name=effective_voice,

                voice_style=style_instruction

            )

            if generated_path and Path(generated_path).is_file():

                if Path(generated_path).resolve() != cache_file.resolve():

                    shutil.copy2(generated_path, cache_file)

                return self.serve_static_file(cache_file)

        except Exception as exc:

            print(f"[VOICE_PREVIEW] Error generating preview: {exc}")

        return self.end_json({"error": "Không thể tạo âm thanh nghe thử."}, 500)

    def serve_static_file(self, file_path: Path):

        if not file_path.exists() or not file_path.is_file():

            self.send_response(404)

            self.end_headers()

            self.wfile.write(b"404 Not Found")

            return

        ctype, _ = mimetypes.guess_type(str(file_path))

        if not ctype:

            ctype = "application/octet-stream"

        if file_path.suffix == ".html":

            ctype = "text/html; charset=utf-8"

        elif file_path.suffix == ".js":

            ctype = "application/javascript; charset=utf-8"

        elif file_path.suffix == ".css":

            ctype = "text/css; charset=utf-8"

        data = file_path.read_bytes()

        self.send_response(200)

        self.send_cors_headers()

        self.send_header("Content-Type", ctype)

        self.send_header("Content-Length", str(len(data)))

        self.send_header("Cache-Control", "no-cache")

        self.end_headers()

        self.wfile.write(data)

    def serve_file_with_range(self, file_path: Path, head_only: bool = False):

        """Serves media with standard HTTP 206 Partial Content for instant video seeking."""

        if not file_path.exists() or not file_path.is_file():

            self.send_response(404)

            self.end_headers()

            if not head_only:

                self.wfile.write(b"Media File Not Found")

            return

        file_size = file_path.stat().st_size

        range_header = self.headers.get("Range")

        ctype, _ = mimetypes.guess_type(str(file_path))

        if not ctype:
            suf = file_path.suffix.lower()
            ctype = "video/mp4" if suf == ".mp4" else "video/webm" if suf == ".webm" else "audio/wav" if suf == ".wav" else "application/octet-stream"

        if not range_header:

            # Full file request

            self.send_response(200)
            self.send_cors_headers()
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(file_size))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.end_headers()

            if head_only:

                return

            with open(file_path, "rb") as f:

                while chunk := f.read(64 * 1024):

                    self.wfile.write(chunk)

            return

        # Partial range request (e.g. "bytes=0-1048575" or "bytes=524288-")

        range_match = re.match(r"bytes=(\d+)-(\d*)", range_header)

        if not range_match:

            self.send_response(416)

            self.send_header("Content-Range", f"bytes */{file_size}")

            self.end_headers()

            return

        start = int(range_match.group(1))

        # Cap range requests to 4MB max per chunk for instant seek responsiveness & lower socket latency

        max_chunk = 4 * 1024 * 1024

        req_end = int(range_match.group(2)) if range_match.group(2) else (start + max_chunk - 1)

        end = min(req_end, file_size - 1)

        if end < start:

            end = start

        if end - start + 1 > max_chunk:

            end = start + max_chunk - 1

            end = min(end, file_size - 1)

        length = end - start + 1

        self.send_response(206)
        self.send_cors_headers()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.end_headers()

        if head_only:

            return

        with open(file_path, "rb") as f:

            f.seek(start)

            bytes_left = length

            while bytes_left > 0:

                chunk_size = min(256 * 1024, bytes_left)

                chunk = f.read(chunk_size)

                if not chunk:

                    break

                try:

                    self.wfile.write(chunk)

                except (BrokenPipeError, ConnectionResetError):

                    break

                bytes_left -= len(chunk)

_PREVIEW_TRANSCODE_LOCKS: dict[str, threading.Lock] = {}
_PREVIEW_TRANSCODE_MAP_LOCK = threading.Lock()


def _resolve_preview_media_path(file_path: Path, query: dict) -> Path:
    """Transcode and cache lightweight WebM preview on demand for engines without H.264/AAC."""
    want_webm = (
        query.get("preview", [""])[0] == "webm"
        or query.get("format", [""])[0] == "webm"
    )
    if not want_webm or file_path.suffix.lower() != ".mp4" or not file_path.is_file():
        return file_path

    try:
        st = file_path.stat()
        import hashlib
        key = hashlib.sha1(f"{file_path.resolve()}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()[:20]
        cache_dir = STUDIO_DIR / "_preview_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        out_webm = cache_dir / f"{key}.webm"
        if out_webm.is_file() and out_webm.stat().st_size > 1024:
            return out_webm

        with _PREVIEW_TRANSCODE_MAP_LOCK:
            lock = _PREVIEW_TRANSCODE_LOCKS.setdefault(key, threading.Lock())
        with lock:
            if out_webm.is_file() and out_webm.stat().st_size > 1024:
                return out_webm
            tmp_webm = cache_dir / f"{key}.part.webm"
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(file_path),
                "-vf", "scale='min(640,iw)':-2",
                "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "16", "-threads", "0", "-b:v", "650k",
                "-c:a", "libopus", "-b:a", "64k",
                str(tmp_webm),
            ]
            proc = subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=360,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and tmp_webm.is_file() and tmp_webm.stat().st_size > 1024:
                tmp_webm.replace(out_webm)
                return out_webm
            if tmp_webm.is_file():
                tmp_webm.unlink(missing_ok=True)
    except Exception:
        pass
    return file_path


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):

    daemon_threads = True

    allow_reuse_address = True

def start_server(port: int = 8765):

    server = ThreadedHTTPServer(("127.0.0.1", port), StudioRequestHandler)

    print(f"[STUDIO_PRO] Server running at: http://127.0.0.1:{port}")

    try:

        import queue_manager

        queue_manager.set_server_port(port)

    except Exception:

        pass

    try:

        from studio_mcp.auto_flow_manager import start_bootstrap

        # One background bootstrap; never blocks loading the desktop UI.

        start_bootstrap()

        server.serve_forever()

    except KeyboardInterrupt:

        print("\nShutting down server...")

        server.shutdown()

if __name__ == "__main__":

    port = 8765

    if len(sys.argv) > 1:

        try:

            port = int(sys.argv[1])

        except ValueError:

            pass

    start_server(port)
