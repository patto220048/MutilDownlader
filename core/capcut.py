"""Makes a new CapCut (Windows) project that has the chosen videos on its timeline.

A CapCut project is a folder with draft_content.json (timeline) and draft_meta_info.json (title, media bin).
Only a new folder is ever added: existing projects and CapCut's own index (root_meta_info.json) are left alone,
CapCut lists the new folder by itself. Videos are linked where they are, not copied.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from core.projects import IMAGES, _free, clean_name

AUDIO = (".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav")
NO_WINDOW = 0x08000000
PHOTO_US = 5_000_000  # how long a picture stays on the timeline
PHOTO_MAX = 10_800_000_000  # CapCut's own length for a picture


def _home() -> Path:
    # not LOCALAPPDATA: this is CapCut's folder, not ours
    return Path(os.environ.get("USERPROFILE") or Path.home()) / "AppData/Local/CapCut"


def drafts_dir() -> Path | None:
    """Where CapCut keeps its projects (the user can move it in CapCut's settings)."""
    data = _home() / "User Data"
    try:
        cfg = (data / "Config/globalSetting").read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(?m)^currentCustomDraftPath=(.+?)\s*$", cfg)
        if m:
            p = Path(m.group(1).strip('"').replace("\\\\", "\\"))
            if p.is_dir():
                return p
    except OSError:
        pass
    p = data / "Projects/com.lveditor.draft"
    return p if p.is_dir() else None


_PATH = re.compile(r'"(?:path|file_Path|media_path)"\s*:\s*("(?:[^"\\]|\\.)+")')
_read: dict[Path, tuple] = {}  # project file -> (modified, size), media it uses


def _norm(path: str) -> str:
    p = path.replace("\\", "/")
    return (p[4:] if p.startswith("//?/") else p).casefold()


def _media(f: Path) -> set[str]:
    try:
        st = f.stat()
    except OSError:
        _read.pop(f, None)
        return set()
    stamp = (st.st_mtime_ns, st.st_size)
    old = _read.get(f)
    if not old or old[0] != stamp:
        try:
            text = f.read_text(encoding="utf-8-sig", errors="replace")
            _read[f] = old = (stamp, {_norm(json.loads(m)) for m in _PATH.findall(text)})
        except (OSError, ValueError):  # being saved right now: what was known before still holds
            return old[1] if old else set()
    return old[1]


def used_in(paths: list[str], root: Path | None = None) -> dict[str, list[str]]:
    """{file: names of the CapCut projects that use it}, read from CapCut's projects (nothing is written there)."""
    root = root or drafts_dir()
    want = {_norm(p): p for p in paths or [] if p}
    out: dict[str, list[str]] = {}
    if not root or not want:
        return out
    try:
        dirs = sorted(d for d in root.iterdir() if not d.name.startswith(".") and d.is_dir())
    except OSError:
        return out
    for d in dirs:
        for p in (_media(d / "draft_content.json") | _media(d / "draft_meta_info.json")) & want.keys():
            out.setdefault(want[p], []).append(d.name)
    return out


def is_running() -> bool:
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/FO", "CSV", "/NH"], capture_output=True,
                           timeout=10, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return False
    return b"capcut.exe" in r.stdout.lower()


def launch() -> bool:
    exe = _home() / "Apps/CapCut.exe"
    if not exe.is_file():
        return False
    os.startfile(exe)  # type: ignore[attr-defined]
    return True


def parse_info(text: str) -> dict:
    """Length, size, frame rate and sound from what `ffmpeg -i` prints."""
    r = {"us": 0, "w": 0, "h": 0, "fps": 0.0, "audio": "Audio:" in text}
    m = re.search(r"Duration: (\d+):(\d+):(\d+)\.(\d+)", text)
    if m:
        h, mi, s, frac = m.groups()
        r["us"] = (int(h) * 3600 + int(mi) * 60 + int(s)) * 1_000_000 + int(frac.ljust(6, "0")[:6])
    v = next((x for x in text.splitlines() if "Video:" in x and "attached pic" not in x), "")
    m = re.search(r"[ ,](\d{2,5})x(\d{2,5})", v)
    if m:
        r["w"], r["h"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"([\d.]+) fps", v)
    if m:
        r["fps"] = float(m.group(1))
    m = re.search(r"rotation of (-?[\d.]+) degrees", text)
    if m and round(abs(float(m.group(1)))) % 180 == 90:
        r["w"], r["h"] = r["h"], r["w"]
    return r


def probe(path: Path, ffmpeg: str) -> dict:
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return parse_info("")
    return parse_info(r.stderr.decode("utf-8", "replace"))


def _id() -> str:
    return str(uuid.uuid4()).upper()


def _canvas(clips: list[dict]) -> dict:
    """Frame of the project: the shape most of the clips have."""
    n = {"9:16": 0, "16:9": 0, "1:1": 0}
    for c in clips:
        if c["w"] and c["h"]:
            q = c["w"] / c["h"]
            n["9:16" if q < .9 else "16:9" if q > 1.1 else "1:1"] += 1
    ratio = max(n, key=n.get)
    w, h = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}[ratio]
    return {"ratio": ratio, "width": w, "height": h, "background": None}


EMPTY = ("ai_translates audio_balances audio_effects audio_fades audio_track_indexes audios beats canvases chromas "
         "color_curves common_mask digital_humans drafts effects flowers green_screens handwrites hsl images log_color_wheels "
         "loudnesses manual_deformations material_animations material_colors multi_language_refs placeholder_infos placeholders "
         "plugin_effects primary_color_wheels realtime_denoises shapes smart_crops smart_relights sound_channel_mappings speeds "
         "stickers tail_leaders text_templates texts time_marks transitions video_effects video_trackings videos vocal_beautifys "
         "vocal_separations").split()


def content(clips: list[dict]) -> dict:
    """draft_content.json: videos and pictures one after another on the main track, sound files on a sound track."""
    mats: dict[str, list] = {k: [] for k in EMPTY}
    tracks = {"video": [], "audio": []}
    at = {"video": 0, "audio": 0}

    def extra(kind: str, **v) -> str:
        v["id"] = _id()
        mats[kind].append(v)
        return v["id"]

    for c in clips:
        kind = "audio" if c["kind"] == "audio" else "video"
        mid = _id()
        path = Path(c["path"]).as_posix()
        length = PHOTO_US if c["kind"] == "photo" else c["us"]
        refs = [extra("speeds", type="speed", mode=0, speed=1.0, curve_speed=None),
                extra("placeholder_infos", type="placeholder_info", meta_type="none", res_path="", res_text="",
                      error_path="", error_text="")]
        if kind == "video":
            refs.append(extra("canvases", type="canvas_color", color="", blur=0.0, image="", album_image="", image_id="",
                              image_name="", source_platform=0, team_id=""))
        else:
            refs.append(extra("beats", type="beats", enable_ai_beats=False, gear=404, gear_count=0, mode=404,
                              user_beats=[], user_delete_ai_beats=None,
                              ai_beats={"beat_speed_infos": [], "beats_path": "", "beats_url": "", "melody_path": "",
                                        "melody_percents": [0.0], "melody_url": ""}))
        refs += [extra("sound_channel_mappings", type="", audio_channel_mapping=0, is_config_open=False),
                 extra("vocal_separations", type="vocal_separation", choice=0, removed_sounds=[], time_range=None,
                       production_path="", final_algorithm="", enter_from="")]
        if kind == "video":
            mats["videos"].append({
                "id": mid, "type": c["kind"], "path": path, "material_name": Path(path).name,
                "duration": PHOTO_MAX if c["kind"] == "photo" else c["us"], "width": c["w"], "height": c["h"],
                "has_audio": c["audio"], "category_name": "local", "category_id": "", "check_flag": 62978047,
                "crop": {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                         "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0},
                "crop_ratio": "free", "crop_scale": 1.0, "extra_type_option": 0, "source": 0, "source_platform": 0,
                "local_material_id": c["id"], "material_id": "", "material_url": "", "media_path": "",
                "audio_fade": None})
        else:
            mats["audios"].append({
                "id": mid, "type": "extract_music", "name": Path(path).name, "path": path, "duration": c["us"],
                "category_name": "local", "category_id": "", "check_flag": 1, "local_material_id": c["id"], "music_id": c["id"],
                "source_platform": 0, "wave_points": []})
        tracks[kind].append({
            "id": _id(), "material_id": mid, "extra_material_refs": refs,
            "source_timerange": {"start": 0, "duration": length}, "target_timerange": {"start": at[kind], "duration": length},
            "render_timerange": {"start": 0, "duration": 0}, "speed": 1.0, "volume": 1.0, "last_nonzero_volume": 1.0,
            "clip": None if kind == "audio" else {"scale": {"x": 1.0, "y": 1.0}, "rotation": 0.0, "alpha": 1.0,
                                                  "transform": {"x": 0.0, "y": 0.0},
                                                  "flip": {"vertical": False, "horizontal": False}},
            "uniform_scale": None if kind == "audio" else {"on": True, "value": 1.0},
            "hdr_settings": None if kind == "audio" else {"mode": 1, "intensity": 1.0, "nits": 1000},
            "visible": True, "reverse": False, "is_tone_modify": False, "common_keyframes": [], "keyframe_refs": [],
            "enable_adjust": kind == "video", "enable_lut": kind == "video", "group_id": "", "render_index": 0,
            "track_render_index": 0, "track_attribute": 0, "template_id": "", "template_scene": "default",
            "source": "segmentsourcenormal"})
        at[kind] += length
    app = {"os": "windows", "app_id": 359289, "app_source": "cc", "app_version": "", "os_version": "", "device_id": "",
           "hard_disk_id": "", "mac_address": ""}
    seen = [c for c in clips if c["kind"] != "audio"]
    return {
        "id": _id(), "version": 360000, "new_version": "110.0.0", "name": "", "duration": max(at.values()),
        "create_time": 0, "update_time": 0, "fps": 60.0 if any(c["fps"] > 45 for c in seen) else 30.0,
        "is_drop_frame_timecode": False, "color_space": 0, "canvas_config": _canvas(seen),
        "config": {"adjust_max_index": 1, "attachment_info": [], "combination_max_index": 1, "export_range": None,
                   "extract_audio_last_index": 1, "lyrics_recognition_id": "", "lyrics_sync": True, "lyrics_taskinfo": [],
                   "maintrack_adsorb": True, "material_save_mode": 0, "original_sound_last_index": 1,
                   "record_audio_last_index": 1, "sticker_max_index": 1, "subtitle_recognition_id": "", "subtitle_sync": True,
                   "subtitle_taskinfo": [], "system_font_list": [], "video_mute": False, "zoom_info_params": None},
        "tracks": [{"id": _id(), "type": k, "attribute": 0, "flag": 0, "is_default_name": True, "name": "", "segments": s}
                   for k, s in tracks.items() if s],
        "materials": mats, "keyframes": {k: [] for k in ("adjusts", "audios", "effects", "filters", "handwrites", "stickers",
                                                         "texts", "videos")},
        "group_container": None, "keyframe_graph_list": [], "relationships": [], "platform": app,
        "last_modified_platform": app, "mutable_config": None, "cover": None, "retouch_cover": None, "extra_info": None,
        "render_index_track_mode_on": True, "free_render_index_mode_on": False, "static_cover_image_path": "",
        "source": "default", "time_marks": None, "path": ""}


def meta(clips: list[dict], name: str, where: Path, duration: int, now: float) -> dict:
    """draft_meta_info.json: what the project list and the media bin show."""
    us = int(now * 1_000_000)
    bin_ = [{"ai_group_type": "", "create_time": int(now), "duration": PHOTO_US if c["kind"] == "photo" else c["us"],
             "enter_from": 0, "extra_info": Path(c["path"]).name, "file_Path": Path(c["path"]).as_posix(),
             "height": c["h"], "width": c["w"], "id": c["id"], "import_time": int(now), "import_time_ms": us,
             "item_source": 1, "md5": "", "metetype": {"audio": "music"}.get(c["kind"], c["kind"]),
             "roughcut_time_range": {"duration": c["us"] if c["kind"] != "photo" else -1, "start": 0 if c["kind"] != "photo" else -1},
             "sub_time_range": {"duration": -1, "start": -1}, "type": 0} for c in clips]
    return {
        "draft_id": _id(), "draft_name": name, "draft_fold_path": where.as_posix(), "draft_root_path": str(where.parent),
        "draft_removable_storage_device": where.drive, "draft_cover": "draft_cover.jpg", "draft_new_version": "",
        "draft_type": "", "draft_need_rename_folder": False, "draft_is_invisible": False, "draft_is_from_deeplink": "false",
        "draft_enterprise_info": {"draft_enterprise_extra": "", "draft_enterprise_id": "", "draft_enterprise_name": "",
                                  "enterprise_material": []},
        "draft_materials": [{"type": t, "value": bin_ if t == 0 else []} for t in (0, 1, 2, 3, 6, 7, 8)],
        "draft_materials_copied_info": [], "draft_segment_extra_info": [],
        "draft_timeline_materials_size_": sum(os.path.getsize(c["path"]) for c in clips),
        "tm_draft_create": us, "tm_draft_modified": us, "tm_draft_removed": 0, "tm_duration": duration}


def create(files: list[str], name: str, ffmpeg: str, root: Path | None = None) -> dict:
    """Add one new CapCut project. -> {name, path, clips, skipped} or {error}"""
    root = root or drafts_dir()
    if not root:
        return {"error": "Không tìm thấy thư mục dự án của CapCut trên máy này. Hãy mở CapCut một lần rồi thử lại."}
    if not ffmpeg:
        return {"error": "Cần ffmpeg để đọc độ dài video."}
    clips, skipped = [], 0
    for f in files:
        p, ext = Path(f), Path(f).suffix.lower()
        if not p.is_file():
            skipped += 1
            continue
        i = probe(p, ffmpeg)
        kind = "audio" if ext in AUDIO else "photo" if ext in IMAGES else "video"
        if (kind != "photo" and not i["us"]) or (kind != "audio" and not i["w"]):
            skipped += 1
            continue
        clips.append({**i, "path": str(p), "kind": kind, "id": str(uuid.uuid4())})
    if not clips:
        return {"error": "Không có video nào còn file để đưa vào CapCut."}
    where = _free(root / (clean_name(name) or time.strftime("Video %d-%m-%Y")))
    tmp = root / f".mdl_{uuid.uuid4().hex[:8]}"  # CapCut must not see a half-written project
    try:
        tmp.mkdir()
        body = content(clips)
        for n, d in (("draft_content.json", body), ("draft_meta_info.json", meta(clips, where.name, where, body["duration"], time.time()))):
            (tmp / n).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        first = next((c for c in clips if c["kind"] != "audio"), None)
        if first:
            try:
                subprocess.run([ffmpeg, "-v", "error", "-y", "-i", first["path"], "-frames:v", "1", "-vf", "scale=-2:720",
                                str(tmp / "draft_cover.jpg")], stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                               creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                pass  # only the picture in the project list
        os.rename(tmp, where)
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"error": f"Không ghi được vào thư mục CapCut: {e.strerror or e}"}
    return {"name": where.name, "path": str(where), "clips": len(clips), "skipped": skipped}
