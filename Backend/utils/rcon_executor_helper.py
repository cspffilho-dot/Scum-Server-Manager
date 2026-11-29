"""Shared helpers for resolving silent RCON spawn executors ([fantasma] or online admins)."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.database.connector import DatabaseConnector

_CACHE_TTL_SEC = 30.0
_cache_lock = threading.Lock()
_fantasma_cache: Dict[str, Tuple[float, Optional[str]]] = {}
_admin_ids_cache: Dict[Tuple[str, str], Tuple[float, Set[str]]] = {}


def clear_executor_caches() -> None:
    """Clear in-memory [fantasma] and admin SteamID caches (useful for tests)."""
    with _cache_lock:
        _fantasma_cache.clear()
        _admin_ids_cache.clear()


def resolve_config_path(
    config_path: Optional[str] = None,
    ssm_db_path: Optional[str] = None,
) -> Optional[str]:
    """Resolve the active SSM config.json path (supports frozen EXE and arbitrary CWDs)."""
    if config_path and os.path.exists(config_path):
        return config_path
    candidates: List[str] = []
    if getattr(sys, "frozen", False):
        candidates.append(str(Path(sys.executable).resolve().parent / "data" / "config.json"))
    if ssm_db_path:
        candidates.append(str(Path(ssm_db_path).resolve().parent / "config.json"))
    candidates.extend(
        [
            os.path.join("data", "config.json"),
            os.path.join("Backend", "data", "config.json"),
            str(Path(__file__).resolve().parent.parent / "data" / "config.json"),
        ]
    )
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    return None


def _load_json_config(resolved_cfg_path: Optional[str]) -> Dict[str, Any]:
    if not resolved_cfg_path or not os.path.exists(resolved_cfg_path):
        return {}
    try:
        with open(resolved_cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def parse_fantasma_steam_id_from_ini(ini_path: Path) -> Optional[str]:
    """Parse [fantasma] steam_id=<17-digit SteamID> from bsbr_scum config.ini."""
    if not ini_path.is_file():
        return None
    try:
        current_section = ""
        with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                if line.startswith("[") and "]" in line:
                    current_section = line[1:line.index("]")].strip().lower()
                    continue
                if current_section == "fantasma" and "=" in line:
                    key, val = line.split("=", 1)
                    if key.strip().lower() == "steam_id":
                        val = val.split("#", 1)[0].split(";", 1)[0].strip().strip('"').strip("'")
                        if val.isdigit() and len(val) == 17:
                            return val
                        return None
    except Exception:
        return None
    return None


def get_fantasma_steam_id(
    config_path: Optional[str] = None,
    ssm_db_path: Optional[str] = None,
) -> Optional[str]:
    """Return configured [fantasma] SteamID from installed bsbr_scum/config.ini (cached 30s)."""
    resolved = resolve_config_path(config_path, ssm_db_path=ssm_db_path) or ""
    now_m = time.monotonic()
    with _cache_lock:
        cached = _fantasma_cache.get(resolved)
        if cached and (now_m - cached[0]) < _CACHE_TTL_SEC:
            return cached[1]

    fantasma_sid: Optional[str] = None
    try:
        cfg = _load_json_config(resolved or None)
        if cfg:
            from utils.config_path_helper import ConfigPathHelper

            binaries_dir = ConfigPathHelper(cfg).get_scum_server_path("binaries_directory")
            if binaries_dir:
                ini_path = Path(binaries_dir) / "ue4ss" / "Mods" / "bsbr_scum" / "config.ini"
                fantasma_sid = parse_fantasma_steam_id_from_ini(ini_path)
    except Exception:
        fantasma_sid = None

    with _cache_lock:
        _fantasma_cache[resolved] = (now_m, fantasma_sid)
    return fantasma_sid


def get_admin_steam_ids(ssm_db_path: str, config_path: Optional[str] = None) -> Set[str]:
    """Collect 17-digit admin/drone SteamIDs from SCUM ini files and SSM.db (cached 30s)."""
    resolved = resolve_config_path(config_path, ssm_db_path=ssm_db_path) or ""
    cache_key = (str(ssm_db_path or ""), resolved)
    now_m = time.monotonic()

    with _cache_lock:
        cached = _admin_ids_cache.get(cache_key)
        if cached and (now_m - cached[0]) < _CACHE_TTL_SEC:
            return set(cached[1])

    admin_ids: Set[str] = set()

    try:
        cfg = _load_json_config(resolved or None)
        if cfg:
            from utils.config_path_helper import ConfigPathHelper

            config_dir = ConfigPathHelper(cfg).get_scum_server_path("config_directory")
            if config_dir:
                for ini_name in ("AdminUsers.ini", "ServerSettingsAdminUsers.ini"):
                    ini_path = Path(config_dir) / ini_name
                    if ini_path.is_file():
                        with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
                            for raw_line in f:
                                line = raw_line.strip()
                                if not line or line.startswith("#") or line.startswith(";"):
                                    continue
                                sid = line.split("[")[0].strip()
                                if sid.isdigit() and len(sid) == 17:
                                    admin_ids.add(sid)
    except Exception:
        pass

    if ssm_db_path:
        try:
            with DatabaseConnector.get_connection(ssm_db_path) as conn:
                for query in (
                    "SELECT steam_id FROM elevated_user",
                    "SELECT steam_id FROM player_permissions WHERE permission_type IN ('admin', 'server_admin')",
                ):
                    try:
                        cur = conn.execute(query)
                        for row in cur.fetchall():
                            sid = str(row[0] or "").strip()
                            if sid.isdigit() and len(sid) == 17:
                                admin_ids.add(sid)
                    except Exception:
                        continue
        except Exception:
            pass

    with _cache_lock:
        _admin_ids_cache[cache_key] = (now_m, set(admin_ids))
    return admin_ids


def select_online_admin_executor(
    online_players: Optional[List[Dict[str, Any]]],
    ssm_db_path: str,
    config_path: Optional[str] = None,
    exclude_steam_id: Optional[str] = None,
) -> Optional[str]:
    """Select an online admin/drone SteamID (excluding fantasma and optional exclude_steam_id)."""
    admin_ids = get_admin_steam_ids(ssm_db_path, config_path)
    if not admin_ids or not online_players:
        return None

    fantasma_sid = get_fantasma_steam_id(config_path, ssm_db_path=ssm_db_path)
    excluded = {s for s in (exclude_steam_id, fantasma_sid) if s}

    in_world_admins: List[str] = []
    any_admins: List[str] = []
    for p in online_players:
        sid = str(p.get("steam_id") or "").strip()
        if not sid or sid in excluded or sid not in admin_ids:
            continue
        any_admins.append(sid)
        if not p.get("in_lobby"):
            in_world_admins.append(sid)

    if in_world_admins:
        return in_world_admins[0]
    if any_admins:
        return any_admins[0]
    return None


def select_silent_spawn_executor(
    online_players: Optional[List[Dict[str, Any]]],
    ssm_db_path: str,
    config_path: Optional[str] = None,
    exclude_steam_id: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """
    Pick the best silent SpawnItem executor for Location-based spawns.

    Returns (mode, executor_steam_id):
      - ("fantasma_as", fantasma_sid): fantasma controller is listed in online_players
      - ("fantasma_bare", None): fantasma is configured in bsbr_scum; send bare SpawnItem ... Location
      - ("admin", admin_sid): online admin/drone not matching exclude_steam_id
      - ("none", None): no silent executor available
    """
    fantasma_sid = get_fantasma_steam_id(config_path, ssm_db_path=ssm_db_path)
    if fantasma_sid and fantasma_sid != exclude_steam_id:
        for p in online_players or []:
            if str(p.get("steam_id") or "").strip() == fantasma_sid:
                return ("fantasma_as", fantasma_sid)
        return ("fantasma_bare", None)

    admin_sid = select_online_admin_executor(
        online_players,
        ssm_db_path,
        config_path=config_path,
        exclude_steam_id=exclude_steam_id,
    )
    if admin_sid:
        return ("admin", admin_sid)

    return ("none", None)
