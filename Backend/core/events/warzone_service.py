"""Warzone Event Service - Arena management, kit drops, /warzone taxi, kill economy, and live Discord card."""

from __future__ import annotations

import json
import math
import os
import random
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from core.database.connector import DatabaseConnector
from core.rcon_queue_manager import RconQueueManager
from core.shop.db import ssm_tx
from core.shop.wallet_service import WalletService
from core.webhooks.manager import WebhooksManager
from utils.logger import StructuredLogger
from utils.rcon_client import parse_listplayers_response
from utils.scum_map_renderer import (
    calculate_rect_sectors,
    parse_raw_coordinates,
    render_warzone_map_png,
)


_CLASS_TYPO_FIXES: Dict[str, str] = {
    "water_051": "Water_05l",
    "emergency_bandage_big_s": "Emergency_bandage_Big",
    "emergency_bandage_big_es": "Emergency_bandage_Big",
    "weapon_mp5": "Weapon_MP5_SD",
}

DEFAULT_WARZONE_SETTINGS: Dict[str, str] = {
    "send_mode": "chat",
    "chat_color": "2",
    "private_ok_color": "6",
    "private_err_color": "7",
    "pre_warning_minutes": "30",
    "open_reminder_cooldown_minutes": "10",
    "taxi_min_distance_m": "80",
    "discord_embed_language": "en",
    "msg_pre_warning": "[WARZONE] {arena} ({sector}) starts in {minutes} min! Everyone can join. Discord-registered players can use /warzone in local chat for a taxi.",
    "msg_start": "[WARZONE] {arena} ({sector}) is NOW ACTIVE until {end_time}! Kill: +{kill_bonus} | Death: -{death_penalty}. Everyone can join; registered players can use /warzone (cooldown: {cooldown} min).",
    "msg_kit_drop": "[WARZONE] {kit} dropped in {arena}! Active until {end_time} - Discord-registered players can use /warzone.",
    "msg_open_reminder": "[WARZONE] {arena} ({sector}) is OPEN until {end_time}! Use /warzone in local chat for a taxi and fight for drops!",
    "msg_end": "[WARZONE] {arena} has ended! Thanks for fighting.",
    "msg_taxi_inactive": "[WARZONE] No Warzone event is currently active.",
    "msg_taxi_unregistered": "[WARZONE] The /warzone taxi is exclusive to Discord-registered players. However, {arena} is open to everyone - you can travel there normally!",
    "msg_taxi_cooldown": "[WARZONE] Cooldown active. Please wait {time_left} before using /warzone again.",
    "msg_taxi_jailed": "[WARZONE] You cannot use /warzone while jailed!",
    "msg_taxi_lobby": "[WARZONE] Please spawn into the world before using /warzone.",
    "msg_taxi_insufficient_funds": "[WARZONE] You need {taxi_cost} coins to use /warzone taxi (your balance: {balance} coins).",
    "msg_taxi_success": "[WARZONE] Teleported to {arena}! Good luck!",
    "msg_kill_bonus": "[WARZONE] +{kill_bonus} coins earned for eliminating {victim} in {arena}!",
    "msg_death_penalty": "[WARZONE] -{death_penalty} coins lost for dying in {arena}.",
    "msg_squad_tk_penalty": "[WARZONE] Squad Team-Kill in {arena}! Both {killer} and {victim} lost {death_penalty} coins.",
}

DEFAULT_WARZONE_DROP_RULES: List[Dict[str, int]] = [
    {"min_players": 1, "drops_count": 0, "interval_minutes": 0},
    {"min_players": 2, "drops_count": 1, "interval_minutes": 10},
    {"min_players": 3, "drops_count": 1, "interval_minutes": 5},
    {"min_players": 4, "drops_count": 2, "interval_minutes": 7},
]

_DISCORD_LABELS: Dict[str, Dict[str, str]] = {
    "en": {
        "active_title": "⚔️ WARZONE ACTIVE — {arena}",
        "active_desc": "The Warzone arena is live! Anyone can join. Discord-registered players can use `/warzone` in local chat for a free random taxi.",
        "active_desc_paid": "The Warzone arena is live! Anyone can join. Discord-registered players can use `/warzone` in local chat for a random taxi ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE ENDED — {arena}",
        "ended_desc": "This Warzone session has finished.",
        "location": "Location & Sector",
        "ends_at": "Ends At",
        "players_in_zone": "Players in Zone",
        "rewards": "Kill / Death Rewards",
        "taxi_cost": "Taxi Cost",
        "taxi_free": "Free",
        "next_drop": "Next Kit Drop",
        "pending_drop": "Waiting for players / Soon",
        "status": "Status",
        "ended_status": "Ended",
        "next_warzone": "Next Warzone",
        "not_scheduled": "Manual / Not scheduled",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "pt-BR": {
        "active_title": "⚔️ WARZONE ATIVA — {arena}",
        "active_desc": "A arena Warzone está aberta! Todos podem participar. Jogadores registrados no Discord podem usar `/warzone` no chat local para táxi gratuito.",
        "active_desc_paid": "A arena Warzone está aberta! Todos podem participar. Jogadores registrados no Discord podem usar `/warzone` no chat local para solicitar táxi ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE ENCERRADA — {arena}",
        "ended_desc": "Esta edição da Warzone foi encerrada.",
        "location": "Área & Setor",
        "ends_at": "Horário de Término",
        "players_in_zone": "Players na Área",
        "rewards": "Bônus Kill / Perda Morte",
        "taxi_cost": "Valor do Táxi",
        "taxi_free": "Grátis",
        "next_drop": "Próximo Kit",
        "pending_drop": "Aguardando jogadores / Em breve",
        "status": "Status",
        "ended_status": "Encerrada",
        "next_warzone": "Próxima Warzone",
        "not_scheduled": "Manual / Sem agendamento",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "es": {
        "active_title": "⚔️ WARZONE ACTIVA — {arena}",
        "active_desc": "¡La arena Warzone está activa! Todos pueden participar. Jugadores registrados en Discord pueden usar `/warzone` en el chat local para taxi gratuito.",
        "active_desc_paid": "¡La arena Warzone está activa! Todos pueden participar. Jugadores registrados en Discord pueden usar `/warzone` en el chat local para solicitar taxi ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE FINALIZADA — {arena}",
        "ended_desc": "Esta sesión de Warzone ha terminado.",
        "location": "Área y Sector",
        "ends_at": "Hora de Fin",
        "players_in_zone": "Jugadores en la Zona",
        "rewards": "Bono Kill / Pérdida Muerte",
        "taxi_cost": "Costo de Taxi",
        "taxi_free": "Gratis",
        "next_drop": "Próximo Kit",
        "pending_drop": "Esperando jugadores / Pronto",
        "status": "Estado",
        "ended_status": "Finalizada",
        "next_warzone": "Próxima Warzone",
        "not_scheduled": "Manual / Sin programación",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "fr": {
        "active_title": "⚔️ WARZONE ACTIVE — {arena}",
        "active_desc": "L'arène Warzone est active ! Tout le monde peut participer. Les joueurs liés à Discord peuvent utiliser `/warzone` dans le chat local pour un taxi gratuit.",
        "active_desc_paid": "L'arène Warzone est active ! Tout le monde peut participer. Les joueurs liés à Discord peuvent utiliser `/warzone` dans le chat local pour un taxi ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE TERMINÉE — {arena}",
        "ended_desc": "Cette session Warzone est terminée.",
        "location": "Zone & Secteur",
        "ends_at": "Fin prévue",
        "players_in_zone": "Joueurs dans la zone",
        "rewards": "Bonus Kill / Perte Mort",
        "taxi_cost": "Coût du Taxi",
        "taxi_free": "Gratuit",
        "next_drop": "Prochain Kit",
        "pending_drop": "En attente de joueurs / Bientôt",
        "status": "Statut",
        "ended_status": "Terminée",
        "next_warzone": "Prochaine Warzone",
        "not_scheduled": "Manuel / Non planifié",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "de": {
        "active_title": "⚔️ WARZONE AKTIV — {arena}",
        "active_desc": "Die Warzone-Arena ist aktiv! Jeder kann teilnehmen. Discord-registrierte Spieler können `/warzone` im lokalen Chat für ein kostenloses Taxi nutzen.",
        "active_desc_paid": "Die Warzone-Arena ist aktiv! Jeder kann teilnehmen. Discord-registrierte Spieler können `/warzone` im lokalen Chat für ein Taxi nutzen ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE BEENDET — {arena}",
        "ended_desc": "Diese Warzone-Runde ist beendet.",
        "location": "Gebiet & Sektor",
        "ends_at": "Endzeit",
        "players_in_zone": "Spieler in der Zone",
        "rewards": "Kill-Bonus / Todesverlust",
        "taxi_cost": "Taxi-Kosten",
        "taxi_free": "Kostenlos",
        "next_drop": "Nächstes Kit",
        "pending_drop": "Warten auf Spieler / Bald",
        "status": "Status",
        "ended_status": "Beendet",
        "next_warzone": "Nächste Warzone",
        "not_scheduled": "Manuell / Nicht geplant",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "ar": {
        "active_title": "⚔️ منطقة الحرب نشطة — {arena}",
        "active_desc": "ساحة Warzone نشطة الآن! يمكن للجميع المشاركة. يمكن للاعبين المسجلين في Discord استخدام `/warzone` في الدردشة المحلية للانتقال مجانًا.",
        "active_desc_paid": "ساحة Warzone نشطة الآن! يمكن للجميع المشاركة. يمكن للاعبين المسجلين في Discord استخدام `/warzone` في الدردشة المحلية لطلب التاكسي ({taxi_cost} coins).",
        "ended_title": "🏁 انتهت منطقة الحرب — {arena}",
        "ended_desc": "انتهت جولة Warzone هذه.",
        "location": "المنطقة والقطاع",
        "ends_at": "وقت الانتهاء",
        "players_in_zone": "اللاعبون في المنطقة",
        "rewards": "مكافأة القتل / خسارة الموت",
        "taxi_cost": "تكلفة التاكسي",
        "taxi_free": "مجاني",
        "next_drop": "الطقم القادم",
        "pending_drop": "بانتظار اللاعبين / قريبًا",
        "status": "الحالة",
        "ended_status": "منتهية",
        "next_warzone": "Warzone القادمة",
        "not_scheduled": "يدوي / غير مجدول",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "nl": {
        "active_title": "⚔️ WARZONE ACTIEF — {arena}",
        "active_desc": "De Warzone-arena is live! Iedereen kan meedoen. Spelers die op Discord geregistreerd zijn kunnen `/warzone` in de lokale chat gebruiken voor een gratis taxi.",
        "active_desc_paid": "De Warzone-arena is live! Iedereen kan meedoen. Spelers die op Discord geregistreerd zijn kunnen `/warzone` in de lokale chat gebruiken voor een taxi ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE BEËINDIGD — {arena}",
        "ended_desc": "Deze Warzone-sessie is afgelopen.",
        "location": "Gebied & Sector",
        "ends_at": "Eindtijd",
        "players_in_zone": "Spelers in Zone",
        "rewards": "Kill Bonus / Dood Verlies",
        "taxi_cost": "Taxikosten",
        "taxi_free": "Gratis",
        "next_drop": "Volgende Kit",
        "pending_drop": "Wachten op spelers / Binnenkort",
        "status": "Status",
        "ended_status": "Beëindigd",
        "next_warzone": "Volgende Warzone",
        "not_scheduled": "Handmatig / Niet gepland",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "ru": {
        "active_title": "⚔️ WARZONE АКТИВНА — {arena}",
        "active_desc": "Арена Warzone активна! Участвовать могут все. Игроки с привязкой Discord могут использовать `/warzone` в локальном чате для бесплатного такси.",
        "active_desc_paid": "Арена Warzone активна! Участвовать могут все. Игроки с привязкой Discord могут использовать `/warzone` в локальном чате для вызова такси ({taxi_cost} coins).",
        "ended_title": "🏁 WARZONE ЗАВЕРШЕНА — {arena}",
        "ended_desc": "Этот раунд Warzone завершен.",
        "location": "Зона и сектор",
        "ends_at": "Окончание",
        "players_in_zone": "Игроков в зоне",
        "rewards": "Бонус за убийство / Штраф за смерть",
        "taxi_cost": "Стоимость такси",
        "taxi_free": "Бесплатно",
        "next_drop": "Следующий набор",
        "pending_drop": "Ожидание игроков / Скоро",
        "status": "Статус",
        "ended_status": "Завершена",
        "next_warzone": "Следующая Warzone",
        "not_scheduled": "Вручную / Не запланировано",
        "footer": "SSM Warzone Engine • /warzone",
    },
    "zh-CN": {
        "active_title": "⚔️ 战区已开启 — {arena}",
        "active_desc": "Warzone 战区现已开放！所有人均可参与。已绑定 Discord 的玩家可在本地聊天输入 `/warzone` 免费随机传送。",
        "active_desc_paid": "Warzone 战区现已开放！所有人均可参与。已绑定 Discord 的玩家可在本地聊天输入 `/warzone` 随机传送（{taxi_cost} coins）。",
        "ended_title": "🏁 战区已结束 — {arena}",
        "ended_desc": "本场 Warzone 活动已结束。",
        "location": "区域与象限",
        "ends_at": "结束时间",
        "players_in_zone": "区域内玩家",
        "rewards": "击杀奖励 / 死亡惩罚",
        "taxi_cost": "传送费用",
        "taxi_free": "免费",
        "next_drop": "下次空投装备包",
        "pending_drop": "等待玩家上线 / 即将投放",
        "status": "状态",
        "ended_status": "已结束",
        "next_warzone": "下一场 Warzone",
        "not_scheduled": "手动开启 / 暂未排期",
        "footer": "SSM Warzone Engine • /warzone",
    },
}


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + str(key) + "}"


def _sanitize_chat_text(text: str) -> str:
    if not text:
        return ""
    cleaned = str(text).replace("\r", " ").replace("\n", " ").replace('"', "'")
    cleaned = "".join(ch for ch in cleaned if ord(ch) >= 32)
    return cleaned.strip()


def _format_template(template: str, variables: Dict[str, Any]) -> str:
    try:
        rendered = str(template or "").format_map(_SafeFormatDict(variables))
    except Exception:
        rendered = str(template or "")
    return _sanitize_chat_text(rendered)


def _is_vehicle(item_class: str) -> bool:
    cls = str(item_class or "").strip()
    return cls.startswith("BPC_") or cls.startswith("BP_")


def _is_heavy_actor(item_class: str) -> bool:
    cls = str(item_class or "").strip()
    return _is_vehicle(cls) or cls.lower().startswith("weapon_")


def _kit_subitem_priority(item_class: str) -> int:
    cls = str(item_class or "").strip()
    if cls.lower().startswith("weapon_"):
        return 0
    if _is_vehicle(cls):
        return 2
    return 1


def _sanitize_asset_name(asset_name: str) -> str:
    cleaned = str(asset_name or "").strip()
    cleaned = _CLASS_TYPO_FIXES.get(cleaned.lower(), cleaned)
    if cleaned.upper().endswith("_ES"):
        cleaned = cleaned[:-3].strip()
    cleaned = _CLASS_TYPO_FIXES.get(cleaned.lower(), cleaned)
    return cleaned


def _build_location_spawnitem_cmd(
    raw_setup: str,
    qty: int,
    x: float,
    y: float,
    z: float,
    executor_steam_id: Optional[str] = None,
) -> str:
    """Build bsbr_scum 0.4.0 compatible SpawnItem command at exact world coordinates without '#', optionally scoped to an admin/drone executor."""
    clean_setup = str(raw_setup or "").strip()
    if clean_setup.upper().endswith("_ES"):
        clean_setup = clean_setup[:-3].strip()

    loc_str = f"{{X={float(x):.3f} Y={float(y):.3f} Z={float(z):.3f}}}"
    prefix = f"as {str(executor_steam_id).strip()} " if str(executor_steam_id or "").strip() else ""
    m_stack = re.match(
        r"^(\S+?)(?:\s+\d+)?\s+(StackCount\s+\d+.*)$",
        clean_setup,
        flags=re.IGNORECASE,
    )
    if m_stack:
        asset_name = _sanitize_asset_name(m_stack.group(1))
        stack_part = m_stack.group(2).strip()
        if _is_vehicle(asset_name):
            return f'{prefix}SpawnVehicle {asset_name} {int(qty)} Location "{loc_str}"'
        return f'{prefix}SpawnItem {asset_name} {int(qty)} {stack_part} Location "{loc_str}"'

    asset_name = _sanitize_asset_name(clean_setup)
    if _is_vehicle(asset_name):
        return f'{prefix}SpawnVehicle {asset_name} {int(qty)} Location "{loc_str}"'
    return f'{prefix}SpawnItem {asset_name} {int(qty)} Location "{loc_str}"'


def _format_duration_short(seconds: int) -> str:
    secs = max(1, int(seconds))
    mins, rem = divmod(secs, 60)
    if mins > 0:
        return f"{mins}m {rem:02d}s"
    return f"{rem}s"


class WarzoneService:
    """Service coordinating Warzone arenas, kit drops, /warzone taxi, PvP economy, and Discord live status."""

    _instance: Optional["WarzoneService"] = None
    _lock = threading.Lock()

    @classmethod
    def get_instance(
        cls,
        ssm_db_path: str = "data/SSM.db",
        config_path: str = "data/config.json",
        logger: Optional[Any] = None,
    ) -> "WarzoneService":
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls(
                    ssm_db_path=ssm_db_path,
                    config_path=config_path,
                    logger=logger,
                )
            return cls._instance

    def __init__(
        self,
        ssm_db_path: str = "data/SSM.db",
        config_path: str = "data/config.json",
        logger: Optional[Any] = None,
    ):
        self.ssm_db_path = ssm_db_path
        self.config_path = config_path
        self.logger = logger or StructuredLogger()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._state_lock = threading.RLock()
        self._last_embed_refresh_ts: float = 0.0
        self._last_drop_check_ts: float = 0.0
        self._admin_ids_cache: Tuple[float, set] = (0.0, set())
        self.ensure_tables()

    def ensure_tables(self) -> None:
        """Create Warzone tables and default settings in SSM.db if missing."""
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_arenas (
                    arena_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT DEFAULT '',
                    top_x REAL NOT NULL DEFAULT 0.0,
                    top_y REAL NOT NULL DEFAULT 0.0,
                    top_z REAL NOT NULL DEFAULT 0.0,
                    bottom_x REAL NOT NULL DEFAULT 0.0,
                    bottom_y REAL NOT NULL DEFAULT 0.0,
                    bottom_z REAL NOT NULL DEFAULT 0.0,
                    sector_override TEXT DEFAULT NULL,
                    duration_minutes INTEGER NOT NULL DEFAULT 60,
                    schedule_type TEXT NOT NULL DEFAULT 'manual',
                    schedule_value TEXT DEFAULT NULL,
                    taxi_cooldown_minutes INTEGER NOT NULL DEFAULT 5,
                    taxi_cost INTEGER NOT NULL DEFAULT 0,
                    drop_interval_minutes INTEGER NOT NULL DEFAULT 10,
                    initial_drop_count INTEGER NOT NULL DEFAULT 2,
                    kill_bonus INTEGER NOT NULL DEFAULT 0,
                    death_penalty INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'inactive',
                    last_start_time TEXT DEFAULT NULL,
                    last_end_time TEXT DEFAULT NULL,
                    last_drop_time TEXT DEFAULT NULL,
                    next_drop_time TEXT DEFAULT NULL,
                    last_warning_time TEXT DEFAULT NULL,
                    last_dropped_kit_id TEXT DEFAULT NULL,
                    last_drop_point_id INTEGER DEFAULT NULL,
                    pending_initial_drops INTEGER NOT NULL DEFAULT 0,
                    discord_message_id TEXT DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur_cols = conn.execute("PRAGMA table_info(warzone_arenas)")
            existing_cols = {str(r[1]) for r in cur_cols.fetchall()}
            if "taxi_cost" not in existing_cols:
                conn.execute("ALTER TABLE warzone_arenas ADD COLUMN taxi_cost INTEGER NOT NULL DEFAULT 0")
            if "drop_rules_configured" not in existing_cols:
                conn.execute("ALTER TABLE warzone_arenas ADD COLUMN drop_rules_configured INTEGER NOT NULL DEFAULT 0")
            if "last_open_reminder_time" not in existing_cols:
                conn.execute("ALTER TABLE warzone_arenas ADD COLUMN last_open_reminder_time TEXT DEFAULT NULL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_drop_rules (
                    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arena_id INTEGER NOT NULL,
                    min_players INTEGER NOT NULL,
                    drops_count INTEGER NOT NULL DEFAULT 1,
                    interval_minutes INTEGER NOT NULL DEFAULT 10,
                    UNIQUE(arena_id, min_players),
                    FOREIGN KEY(arena_id) REFERENCES warzone_arenas(arena_id) ON DELETE CASCADE
                )
                """
            )
            cur_unseeded = conn.execute(
                "SELECT arena_id FROM warzone_arenas WHERE COALESCE(drop_rules_configured, 0) = 0"
            )
            unseeded_ids = [int(r[0]) for r in cur_unseeded.fetchall()]
            for aid in unseeded_ids:
                for rule in DEFAULT_WARZONE_DROP_RULES:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO warzone_drop_rules (arena_id, min_players, drops_count, interval_minutes)
                        VALUES (?, ?, ?, ?)
                        """,
                        (aid, int(rule["min_players"]), int(rule["drops_count"]), int(rule["interval_minutes"])),
                    )
                conn.execute(
                    "UPDATE warzone_arenas SET drop_rules_configured = 1 WHERE arena_id = ?",
                    (aid,),
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_taxi_points (
                    point_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arena_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    z REAL NOT NULL,
                    last_used_at TEXT DEFAULT NULL,
                    FOREIGN KEY(arena_id) REFERENCES warzone_arenas(arena_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_drop_points (
                    point_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arena_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    x REAL NOT NULL,
                    y REAL NOT NULL,
                    z REAL NOT NULL,
                    FOREIGN KEY(arena_id) REFERENCES warzone_arenas(arena_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_arena_kits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arena_id INTEGER NOT NULL,
                    kit_id TEXT NOT NULL,
                    UNIQUE(arena_id, kit_id),
                    FOREIGN KEY(arena_id) REFERENCES warzone_arenas(arena_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_taxi_cooldowns (
                    steam_id TEXT PRIMARY KEY,
                    arena_id INTEGER NOT NULL,
                    last_used_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS warzone_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            for k, v in DEFAULT_WARZONE_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO warzone_settings (key, value) VALUES (?, ?)",
                    (k, v),
                )
            conn.commit()

    def start(self) -> None:
        """Start the Warzone scheduler background thread."""
        try:
            now = datetime.now()
            for arena in self.list_arenas():
                if arena.get("status") == "active" and arena.get("last_start_time"):
                    try:
                        last_start = datetime.fromisoformat(arena["last_start_time"])
                        elapsed_min = (now - last_start).total_seconds() / 60.0
                        if elapsed_min >= int(arena.get("duration_minutes") or 60):
                            self.logger.info(
                                f"[WARZONE] Arena '{arena['name']}' expired while SSM was offline. Stopping..."
                            )
                            self.stop_arena(arena["arena_id"])
                    except Exception as e:
                        self.logger.error(f"[WARZONE] Error checking startup expiration: {e}")
        except Exception as e:
            self.logger.error(f"[WARZONE] Startup recovery error: {e}")

        with self._lock:
            if self._running:
                return
            self._running = True
            self._thread = threading.Thread(
                target=self._scheduler_loop,
                daemon=True,
                name="WarzoneSchedulerThread",
            )
            self._thread.start()
            self.logger.info("[WARZONE] WarzoneService scheduler started")

    def stop(self) -> None:
        """Stop the Warzone scheduler thread."""
        with self._lock:
            if not self._running:
                return
            self._running = False
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None
        self.logger.info("[WARZONE] WarzoneService scheduler stopped")

    # ------------------------------------------------------------------
    # Geometry & Sector Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def is_point_in_arena(arena: Dict[str, Any], x: Optional[float], y: Optional[float]) -> bool:
        """Check whether (x, y) lies inside the arena rectangle (corner-order independent)."""
        if x is None or y is None:
            return False
        try:
            top_x = float(arena["top_x"])
            top_y = float(arena["top_y"])
            bottom_x = float(arena["bottom_x"])
            bottom_y = float(arena["bottom_y"])
            min_x, max_x = min(top_x, bottom_x), max(top_x, bottom_x)
            min_y, max_y = min(top_y, bottom_y), max(top_y, bottom_y)
            if min_x == max_x and min_y == max_y:
                return False
            px, py = float(x), float(y)
            return min_x <= px <= max_x and min_y <= py <= max_y
        except Exception:
            return False

    @staticmethod
    def has_valid_bounds(arena: Dict[str, Any]) -> bool:
        try:
            dx = abs(float(arena.get("top_x", 0.0)) - float(arena.get("bottom_x", 0.0)))
            dy = abs(float(arena.get("top_y", 0.0)) - float(arena.get("bottom_y", 0.0)))
            return dx >= 100.0 and dy >= 100.0
        except Exception:
            return False

    @staticmethod
    def get_arena_sector(arena: Dict[str, Any]) -> str:
        override = str(arena.get("sector_override") or "").strip()
        if override:
            return override
        return calculate_rect_sectors(
            float(arena.get("top_x", 0.0)),
            float(arena.get("top_y", 0.0)),
            float(arena.get("bottom_x", 0.0)),
            float(arena.get("bottom_y", 0.0)),
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def get_settings(self) -> Dict[str, str]:
        result = dict(DEFAULT_WARZONE_SETTINGS)
        try:
            with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                cur = conn.execute("SELECT key, value FROM warzone_settings")
                for k, v in cur.fetchall():
                    if k:
                        result[str(k)] = str(v)
        except Exception as e:
            self.logger.error(f"[WARZONE] Error loading settings: {e}")
        return result

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, str]:
        if not isinstance(updates, dict):
            return self.get_settings()
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            for key in DEFAULT_WARZONE_SETTINGS.keys():
                if key in updates and updates[key] is not None:
                    val = str(updates[key])
                    conn.execute(
                        "INSERT OR REPLACE INTO warzone_settings (key, value) VALUES (?, ?)",
                        (key, val),
                    )
            conn.commit()
        return self.get_settings()

    def reset_settings(self) -> Dict[str, str]:
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            for key, val in DEFAULT_WARZONE_SETTINGS.items():
                conn.execute(
                    "INSERT OR REPLACE INTO warzone_settings (key, value) VALUES (?, ?)",
                    (key, val),
                )
            conn.commit()
        return self.get_settings()

    # ------------------------------------------------------------------
    # Arenas, Points, Kits CRUD
    # ------------------------------------------------------------------

    def _enrich_arena(self, arena: Dict[str, Any], conn: sqlite3.Connection) -> Dict[str, Any]:
        arena_id = int(arena["arena_id"])
        arena["sector"] = self.get_arena_sector(arena)
        cur = conn.execute("SELECT COUNT(*) FROM warzone_taxi_points WHERE arena_id = ?", (arena_id,))
        arena["taxi_points_count"] = int(cur.fetchone()[0] or 0)
        cur = conn.execute("SELECT COUNT(*) FROM warzone_drop_points WHERE arena_id = ?", (arena_id,))
        arena["drop_points_count"] = int(cur.fetchone()[0] or 0)
        cur = conn.execute("SELECT COUNT(*) FROM warzone_arena_kits WHERE arena_id = ?", (arena_id,))
        arena["kits_count"] = int(cur.fetchone()[0] or 0)
        cur = conn.execute("SELECT COUNT(*) FROM warzone_drop_rules WHERE arena_id = ?", (arena_id,))
        arena["drop_rules_count"] = int(cur.fetchone()[0] or 0)
        readiness = self._validate_arena_ready_with_conn(arena, conn)
        arena["ready"] = readiness["ready"]
        arena["validation_errors"] = readiness["errors"]
        return arena

    def list_arenas(self) -> List[Dict[str, Any]]:
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                "SELECT * FROM warzone_arenas ORDER BY CASE WHEN status = 'active' THEN 0 ELSE 1 END, arena_id ASC"
            )
            rows = [dict(r) for r in cur.fetchall()]
            return [self._enrich_arena(r, conn) for r in rows]

    def get_arena(self, arena_id: int) -> Optional[Dict[str, Any]]:
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute("SELECT * FROM warzone_arenas WHERE arena_id = ? LIMIT 1", (int(arena_id),))
            row = cur.fetchone()
            if not row:
                return None
            return self._enrich_arena(dict(row), conn)

    def get_active_arena(self) -> Optional[Dict[str, Any]]:
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute("SELECT * FROM warzone_arenas WHERE status = 'active' LIMIT 1")
            row = cur.fetchone()
            if not row:
                return None
            return self._enrich_arena(dict(row), conn)

    def get_arena_details(self, arena_id: int) -> Optional[Dict[str, Any]]:
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute("SELECT * FROM warzone_arenas WHERE arena_id = ? LIMIT 1", (int(arena_id),))
            row = cur.fetchone()
            if not row:
                return None
            arena = self._enrich_arena(dict(row), conn)

            cur = conn.execute(
                "SELECT point_id, arena_id, name, x, y, z, last_used_at FROM warzone_taxi_points WHERE arena_id = ? ORDER BY point_id ASC",
                (int(arena_id),),
            )
            arena["taxi_points"] = [dict(r) for r in cur.fetchall()]

            cur = conn.execute(
                "SELECT point_id, arena_id, name, x, y, z FROM warzone_drop_points WHERE arena_id = ? ORDER BY point_id ASC",
                (int(arena_id),),
            )
            arena["drop_points"] = [dict(r) for r in cur.fetchall()]

            cur = conn.execute(
                "SELECT kit_id FROM warzone_arena_kits WHERE arena_id = ? ORDER BY id ASC",
                (int(arena_id),),
            )
            arena["kit_ids"] = [str(r[0]) for r in cur.fetchall()]
            arena["drop_rules"] = self.get_drop_rules(arena_id, conn=conn)
            return arena

    @staticmethod
    def _extract_corner_coords(data: Dict[str, Any], prefix: str) -> Tuple[float, float, float]:
        raw = data.get(f"{prefix}_raw")
        if raw:
            parsed = parse_raw_coordinates(str(raw))
            if not parsed:
                raise ValueError(f"INVALID_{prefix.upper()}_COORDS")
            return parsed
        return (
            float(data.get(f"{prefix}_x", 0.0)),
            float(data.get(f"{prefix}_y", 0.0)),
            float(data.get(f"{prefix}_z", 0.0)),
        )

    def create_arena(self, data: Dict[str, Any]) -> int:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("ARENA_NAME_REQUIRED")

        top_x, top_y, top_z = self._extract_corner_coords(data, "top")
        bottom_x, bottom_y, bottom_z = self._extract_corner_coords(data, "bottom")
        description = str(data.get("description") or "").strip()
        sector_override = str(data.get("sector_override") or "").strip() or None
        duration_minutes = max(1, int(data.get("duration_minutes") or 60))
        schedule_type = str(data.get("schedule_type") or "manual").strip().lower()
        if schedule_type not in ("manual", "daily"):
            schedule_type = "manual"
        schedule_value = str(data.get("schedule_value") or "").strip() or None
        taxi_cooldown_minutes = max(0, int(data.get("taxi_cooldown_minutes") if data.get("taxi_cooldown_minutes") is not None else 5))
        taxi_cost = max(0, int(data.get("taxi_cost") or 0))
        drop_interval_minutes = max(1, int(data.get("drop_interval_minutes") or 10))
        initial_drop_count = max(2, int(data.get("initial_drop_count") or 2))
        kill_bonus = max(0, int(data.get("kill_bonus") or 0))
        death_penalty = max(0, int(data.get("death_penalty") or 0))

        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            cur = conn.execute(
                """
                INSERT INTO warzone_arenas (
                    name, description,
                    top_x, top_y, top_z,
                    bottom_x, bottom_y, bottom_z,
                    sector_override, duration_minutes,
                    schedule_type, schedule_value,
                    taxi_cooldown_minutes, taxi_cost, drop_interval_minutes, initial_drop_count,
                    kill_bonus, death_penalty
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    description,
                    top_x,
                    top_y,
                    top_z,
                    bottom_x,
                    bottom_y,
                    bottom_z,
                    sector_override,
                    duration_minutes,
                    schedule_type,
                    schedule_value,
                    taxi_cooldown_minutes,
                    taxi_cost,
                    drop_interval_minutes,
                    initial_drop_count,
                    kill_bonus,
                    death_penalty,
                ),
            )
            arena_id = int(cur.lastrowid)
            for rule in DEFAULT_WARZONE_DROP_RULES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO warzone_drop_rules (arena_id, min_players, drops_count, interval_minutes)
                    VALUES (?, ?, ?, ?)
                    """,
                    (arena_id, int(rule["min_players"]), int(rule["drops_count"]), int(rule["interval_minutes"])),
                )
            conn.execute(
                "UPDATE warzone_arenas SET drop_rules_configured = 1 WHERE arena_id = ?",
                (arena_id,),
            )
            conn.commit()
            return arena_id

    def update_arena(self, arena_id: int, data: Dict[str, Any]) -> bool:
        existing = self.get_arena(arena_id)
        if not existing:
            return False

        name = str(data.get("name") if "name" in data else existing["name"]).strip()
        if not name:
            raise ValueError("ARENA_NAME_REQUIRED")

        if "top_raw" in data or ("top_x" in data and "top_y" in data):
            top_x, top_y, top_z = self._extract_corner_coords(data, "top")
        else:
            top_x, top_y, top_z = float(existing["top_x"]), float(existing["top_y"]), float(existing["top_z"])

        if "bottom_raw" in data or ("bottom_x" in data and "bottom_y" in data):
            bottom_x, bottom_y, bottom_z = self._extract_corner_coords(data, "bottom")
        else:
            bottom_x, bottom_y, bottom_z = float(existing["bottom_x"]), float(existing["bottom_y"]), float(existing["bottom_z"])

        description = str(data.get("description") if "description" in data else (existing.get("description") or "")).strip()
        if "sector_override" in data:
            sector_override = str(data.get("sector_override") or "").strip() or None
        else:
            sector_override = existing.get("sector_override")

        duration_minutes = max(1, int(data.get("duration_minutes") if data.get("duration_minutes") is not None else existing["duration_minutes"]))
        schedule_type = str(data.get("schedule_type") or existing.get("schedule_type") or "manual").strip().lower()
        if schedule_type not in ("manual", "daily"):
            schedule_type = "manual"
        if "schedule_value" in data:
            schedule_value = str(data.get("schedule_value") or "").strip() or None
        else:
            schedule_value = existing.get("schedule_value")

        taxi_cooldown_minutes = max(0, int(data.get("taxi_cooldown_minutes") if data.get("taxi_cooldown_minutes") is not None else existing["taxi_cooldown_minutes"]))
        taxi_cost = max(0, int(data.get("taxi_cost") if data.get("taxi_cost") is not None else (existing.get("taxi_cost") or 0)))
        drop_interval_minutes = max(1, int(data.get("drop_interval_minutes") if data.get("drop_interval_minutes") is not None else existing["drop_interval_minutes"]))
        initial_drop_count = max(2, int(data.get("initial_drop_count") if data.get("initial_drop_count") is not None else existing["initial_drop_count"]))
        kill_bonus = max(0, int(data.get("kill_bonus") if data.get("kill_bonus") is not None else existing["kill_bonus"]))
        death_penalty = max(0, int(data.get("death_penalty") if data.get("death_penalty") is not None else existing["death_penalty"]))

        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute(
                """
                UPDATE warzone_arenas
                SET name = ?, description = ?,
                    top_x = ?, top_y = ?, top_z = ?,
                    bottom_x = ?, bottom_y = ?, bottom_z = ?,
                    sector_override = ?, duration_minutes = ?,
                    schedule_type = ?, schedule_value = ?,
                    taxi_cooldown_minutes = ?, taxi_cost = ?, drop_interval_minutes = ?, initial_drop_count = ?,
                    kill_bonus = ?, death_penalty = ?,
                    updated_at = datetime('now')
                WHERE arena_id = ?
                """,
                (
                    name,
                    description,
                    top_x,
                    top_y,
                    top_z,
                    bottom_x,
                    bottom_y,
                    bottom_z,
                    sector_override,
                    duration_minutes,
                    schedule_type,
                    schedule_value,
                    taxi_cooldown_minutes,
                    taxi_cost,
                    drop_interval_minutes,
                    initial_drop_count,
                    kill_bonus,
                    death_penalty,
                    int(arena_id),
                ),
            )
            conn.commit()
        return True

    def delete_arena(self, arena_id: int) -> bool:
        arena = self.get_arena(arena_id)
        if not arena:
            return False
        if arena.get("status") == "active":
            self.stop_arena(arena_id)
        msg_id = arena.get("discord_message_id")
        if msg_id:
            self._delete_discord_message(msg_id)
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("DELETE FROM warzone_taxi_points WHERE arena_id = ?", (int(arena_id),))
            conn.execute("DELETE FROM warzone_drop_points WHERE arena_id = ?", (int(arena_id),))
            conn.execute("DELETE FROM warzone_arena_kits WHERE arena_id = ?", (int(arena_id),))
            conn.execute("DELETE FROM warzone_drop_rules WHERE arena_id = ?", (int(arena_id),))
            conn.execute("DELETE FROM warzone_taxi_cooldowns WHERE arena_id = ?", (int(arena_id),))
            conn.execute("DELETE FROM warzone_arenas WHERE arena_id = ?", (int(arena_id),))
            conn.commit()
        return True

    def sync_taxi_points(self, arena_id: int, points: List[Dict[str, Any]]) -> None:
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("DELETE FROM warzone_taxi_points WHERE arena_id = ?", (int(arena_id),))
            for idx, pt in enumerate(points or [], start=1):
                name = str(pt.get("name") or f"Taxi {idx}").strip() or f"Taxi {idx}"
                if pt.get("raw") and ("x" not in pt or "y" not in pt or "z" not in pt):
                    parsed = parse_raw_coordinates(str(pt["raw"]))
                    if not parsed:
                        continue
                    x, y, z = parsed
                else:
                    x, y, z = float(pt["x"]), float(pt["y"]), float(pt["z"])
                conn.execute(
                    "INSERT INTO warzone_taxi_points (arena_id, name, x, y, z) VALUES (?, ?, ?, ?, ?)",
                    (int(arena_id), name, x, y, z),
                )
            conn.execute("UPDATE warzone_arenas SET updated_at = datetime('now') WHERE arena_id = ?", (int(arena_id),))
            conn.commit()

    def sync_drop_points(self, arena_id: int, points: List[Dict[str, Any]]) -> None:
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("DELETE FROM warzone_drop_points WHERE arena_id = ?", (int(arena_id),))
            for idx, pt in enumerate(points or [], start=1):
                name = str(pt.get("name") or f"Drop {idx}").strip() or f"Drop {idx}"
                if pt.get("raw") and ("x" not in pt or "y" not in pt or "z" not in pt):
                    parsed = parse_raw_coordinates(str(pt["raw"]))
                    if not parsed:
                        continue
                    x, y, z = parsed
                else:
                    x, y, z = float(pt["x"]), float(pt["y"]), float(pt["z"])
                conn.execute(
                    "INSERT INTO warzone_drop_points (arena_id, name, x, y, z) VALUES (?, ?, ?, ?, ?)",
                    (int(arena_id), name, x, y, z),
                )
            conn.execute("UPDATE warzone_arenas SET updated_at = datetime('now') WHERE arena_id = ?", (int(arena_id),))
            conn.commit()

    def sync_arena_kits(self, arena_id: int, kit_ids: List[str]) -> None:
        unique_ids: List[str] = []
        seen = set()
        for kid in kit_ids or []:
            k_str = str(kid).strip()
            if k_str and k_str not in seen:
                seen.add(k_str)
                unique_ids.append(k_str)

        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("DELETE FROM warzone_arena_kits WHERE arena_id = ?", (int(arena_id),))
            for k_str in unique_ids:
                conn.execute(
                    "INSERT INTO warzone_arena_kits (arena_id, kit_id) VALUES (?, ?)",
                    (int(arena_id), k_str),
                )
            conn.execute("UPDATE warzone_arenas SET updated_at = datetime('now') WHERE arena_id = ?", (int(arena_id),))
            conn.commit()

    def get_drop_rules(self, arena_id: int, conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, int]]:
        """Return player-count drop scaling rules for an arena sorted ascending by min_players."""
        def _query(c: sqlite3.Connection) -> List[Dict[str, int]]:
            c.row_factory = sqlite3.Row
            cur = c.execute(
                """
                SELECT rule_id, arena_id, min_players, drops_count, interval_minutes
                FROM warzone_drop_rules
                WHERE arena_id = ?
                ORDER BY min_players ASC
                """,
                (int(arena_id),),
            )
            return [
                {
                    "rule_id": int(r["rule_id"]),
                    "arena_id": int(r["arena_id"]),
                    "min_players": int(r["min_players"]),
                    "drops_count": int(r["drops_count"]),
                    "interval_minutes": int(r["interval_minutes"]),
                }
                for r in cur.fetchall()
            ]

        if conn is not None:
            return _query(conn)
        with DatabaseConnector.get_connection(self.ssm_db_path) as db_conn:
            return _query(db_conn)

    def sync_drop_rules(self, arena_id: int, rules: List[Dict[str, Any]]) -> List[Dict[str, int]]:
        """Replace dynamic player-count drop rules for an arena."""
        deduped: Dict[int, Dict[str, int]] = {}
        for r in rules or []:
            if not isinstance(r, dict):
                continue
            min_players = max(1, int(r.get("min_players") or 1))
            drops_count = max(0, int(r.get("drops_count") if r.get("drops_count") is not None else 0))
            interval_minutes = 0 if drops_count == 0 else max(1, int(r.get("interval_minutes") or 10))
            deduped[min_players] = {
                "min_players": min_players,
                "drops_count": drops_count,
                "interval_minutes": interval_minutes,
            }

        ordered_rules = sorted(deduped.values(), key=lambda item: item["min_players"])
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute("DELETE FROM warzone_drop_rules WHERE arena_id = ?", (int(arena_id),))
            for rule in ordered_rules:
                conn.execute(
                    """
                    INSERT INTO warzone_drop_rules (arena_id, min_players, drops_count, interval_minutes)
                    VALUES (?, ?, ?, ?)
                    """,
                    (int(arena_id), rule["min_players"], rule["drops_count"], rule["interval_minutes"]),
                )
            conn.execute(
                "UPDATE warzone_arenas SET drop_rules_configured = 1, updated_at = datetime('now') WHERE arena_id = ?",
                (int(arena_id),),
            )
            conn.commit()
        return self.get_drop_rules(arena_id)

    @staticmethod
    def resolve_drop_rule(rules: List[Dict[str, Any]], players_in_zone: int) -> Optional[Dict[str, int]]:
        """Select the highest min_players rule <= players_in_zone; returns None when 0 players or no rule matches."""
        count = int(players_in_zone or 0)
        if count <= 0 or not rules:
            return None
        matching = [r for r in rules if int(r.get("min_players") or 0) <= count]
        if not matching:
            return None
        best = max(matching, key=lambda r: int(r.get("min_players") or 0))
        return {
            "min_players": int(best["min_players"]),
            "drops_count": int(best.get("drops_count") or 0),
            "interval_minutes": int(best.get("interval_minutes") or 0),
        }

    def get_kits_usage_map(self) -> Dict[str, List[Dict[str, Any]]]:
        """Return mapping {kit_id: [{arena_id, arena_name}, ...]} for Kits tab badge display."""
        usage: Dict[str, List[Dict[str, Any]]] = {}
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            cur = conn.execute(
                """
                SELECT wak.kit_id, wa.arena_id, wa.name
                FROM warzone_arena_kits wak
                JOIN warzone_arenas wa ON wa.arena_id = wak.arena_id
                ORDER BY wa.name ASC
                """
            )
            for kit_id, arena_id, arena_name in cur.fetchall():
                usage.setdefault(str(kit_id), []).append(
                    {"arena_id": int(arena_id), "arena_name": str(arena_name)}
                )
        return usage

    # ------------------------------------------------------------------
    # Readiness Validation
    # ------------------------------------------------------------------

    def _get_valid_arena_kits(self, arena_id: int, conn: Optional[sqlite3.Connection] = None) -> List[Dict[str, Any]]:
        def _query(c: sqlite3.Connection) -> List[Dict[str, Any]]:
            c.row_factory = sqlite3.Row
            cur = c.execute(
                """
                SELECT k.kit_id, k.code, k.name, k.enabled
                FROM warzone_arena_kits wak
                JOIN shop_kit k ON k.kit_id = wak.kit_id
                WHERE wak.arena_id = ?
                ORDER BY wak.id ASC
                """,
                (int(arena_id),),
            )
            kits = [dict(r) for r in cur.fetchall()]
            valid: List[Dict[str, Any]] = []
            for kit in kits:
                cur_it = c.execute(
                    "SELECT setup, qty FROM shop_kit_item WHERE kit_id = ? ORDER BY id ASC",
                    (kit["kit_id"],),
                )
                items = [{"setup": str(r["setup"]), "qty": int(r["qty"])} for r in cur_it.fetchall() if str(r["setup"]).strip()]
                if items:
                    kit["items"] = items
                    valid.append(kit)
            return valid

        if conn is not None:
            return _query(conn)
        with DatabaseConnector.get_connection(self.ssm_db_path) as db_conn:
            return _query(db_conn)

    def _validate_arena_ready_with_conn(self, arena: Dict[str, Any], conn: sqlite3.Connection) -> Dict[str, Any]:
        errors: List[str] = []
        if not self.has_valid_bounds(arena):
            errors.append("INVALID_ARENA_BOUNDS")

        arena_id = int(arena["arena_id"])
        valid_kits = self._get_valid_arena_kits(arena_id, conn=conn)
        if len(valid_kits) < 2:
            errors.append("MIN_2_KITS_REQUIRED")

        cur = conn.execute("SELECT COUNT(*) FROM warzone_drop_points WHERE arena_id = ?", (arena_id,))
        drop_count = int(cur.fetchone()[0] or 0)
        if drop_count < 2:
            errors.append("MIN_2_DROP_POINTS_REQUIRED")

        cur = conn.execute("SELECT COUNT(*) FROM warzone_taxi_points WHERE arena_id = ?", (arena_id,))
        taxi_count = int(cur.fetchone()[0] or 0)
        if taxi_count < 1:
            errors.append("MIN_1_TAXI_POINT_REQUIRED")

        return {"ready": len(errors) == 0, "errors": errors}

    def validate_arena_ready(self, arena_id: int) -> Dict[str, Any]:
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute("SELECT * FROM warzone_arenas WHERE arena_id = ? LIMIT 1", (int(arena_id),))
            row = cur.fetchone()
            if not row:
                return {"ready": False, "errors": ["ARENA_NOT_FOUND"]}
            return self._validate_arena_ready_with_conn(dict(row), conn)

    # ------------------------------------------------------------------
    # Players & Cooldown Helpers
    # ------------------------------------------------------------------

    def get_online_players_live(self) -> List[Dict[str, Any]]:
        """Query live connected player positions via RCON ListPlayers, with DB fallback."""
        try:
            rcon_mgr = RconQueueManager.get_instance(self.config_path)
            cb_open, _ = rcon_mgr.is_circuit_open()
            if not cb_open:
                raw = rcon_mgr.execute_command_sync(
                    "ListPlayers",
                    delay_after=0.05,
                    priority=15,
                    timeout=8.0,
                    origin="WARZONE",
                )
                parsed = parse_listplayers_response(raw or "")
                if parsed:
                    return parsed
        except Exception as e:
            self.logger.warn(f"[WARZONE] Live ListPlayers fallback to DB: {e}")

        players: List[Dict[str, Any]] = []
        try:
            with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.execute(
                    "SELECT steam_id, player_name, last_x, last_y, last_z FROM players_online WHERE status = 'online'"
                )
                for row in cur.fetchall():
                    players.append(
                        {
                            "steam_id": str(row["steam_id"]),
                            "name": str(row["player_name"] or ""),
                            "location_x": row["last_x"],
                            "location_y": row["last_y"],
                            "location_z": row["last_z"],
                            "in_lobby": False,
                        }
                    )
        except Exception:
            pass
        return players

    def _get_fantasma_steam_id(self) -> Optional[str]:
        from utils.rcon_executor_helper import get_fantasma_steam_id

        return get_fantasma_steam_id(self._resolve_config_path())

    def _filter_real_players(
        self,
        players: Optional[List[Dict[str, Any]]],
    ) -> List[Dict[str, Any]]:
        """Exclude synthetic [fantasma] pawn/controller from real-player counts and broadcasts."""
        if not players:
            return []
        fantasma_sid = self._get_fantasma_steam_id()
        if not fantasma_sid:
            return list(players)
        return [p for p in players if str(p.get("steam_id") or "").strip() != fantasma_sid]

    def get_players_in_arena(
        self,
        arena: Dict[str, Any],
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """Return real non-lobby players whose position falls inside the arena bounds."""
        players = self._filter_real_players(
            online_players if online_players is not None else self.get_online_players_live()
        )
        inside: List[Dict[str, Any]] = []
        for p in players:
            if p.get("in_lobby"):
                continue
            if self.is_point_in_arena(arena, p.get("location_x"), p.get("location_y")):
                inside.append(p)
        return inside

    def count_players_in_arena(
        self,
        arena: Dict[str, Any],
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        return len(self.get_players_in_arena(arena, online_players=online_players))

    def count_competing_factions_in_arena(
        self,
        arena: Dict[str, Any],
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[int, int]:
        """
        Return (total_players_in_zone, distinct_competing_factions_in_zone).
        Members of the same squad share one faction; solo players each count as one faction.
        Periodic drops require distinct_competing_factions >= 2 so one player or one squad cannot farm drops alone.
        """
        in_zone = self.get_players_in_arena(arena, online_players=online_players)
        if not in_zone:
            return 0, 0

        steam_ids = [str(p.get("steam_id") or "").strip() for p in in_zone if p.get("steam_id")]
        squad_map: Dict[str, str] = {}
        if steam_ids:
            try:
                placeholders = ",".join("?" for _ in steam_ids)
                with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                    cur = conn.execute(
                        f"SELECT player_steam_id, squad_id FROM squad_member_snapshot WHERE player_steam_id IN ({placeholders})",
                        tuple(steam_ids),
                    )
                    for row in cur.fetchall():
                        psid = str(row[0] or "").strip()
                        sqid = str(row[1] or "").strip()
                        if psid and sqid:
                            squad_map[psid] = sqid
            except Exception as e:
                self.logger.debug(f"[WARZONE] Squad lookup fallback (treating as solo): {e}")

        factions = set()
        for sid in steam_ids:
            sqid = squad_map.get(sid)
            if sqid:
                factions.add(("squad", sqid))
            else:
                factions.add(("solo", sid))
        return len(in_zone), len(factions)

    def _get_admin_steam_ids(self) -> set:
        """Collect SteamID64s of admins/drone operators from SCUM ini files and SSM.db."""
        from utils.rcon_executor_helper import get_admin_steam_ids

        return get_admin_steam_ids(self.ssm_db_path, self._resolve_config_path())

    def _select_spawn_executor_steam_id(
        self,
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[str]:
        """Pick silent SpawnItem executor ([fantasma] or online admin/drone) so players never see SpawnItem messages."""
        from utils.rcon_executor_helper import get_admin_steam_ids, select_silent_spawn_executor

        players = online_players
        if players is None and (self._get_fantasma_steam_id() or get_admin_steam_ids(self.ssm_db_path, self._resolve_config_path())):
            players = self.get_online_players_live()

        _mode, executor_sid = select_silent_spawn_executor(
            players,
            self.ssm_db_path,
            config_path=self._resolve_config_path(),
        )
        return executor_sid

    def _is_in_restart_cooldown(self) -> bool:
        try:
            cfg_path = self._resolve_config_path()
            if not cfg_path or not os.path.exists(cfg_path):
                return False
            with open(cfg_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            scheduler_cfg = config.get("scheduler", {})
            if not scheduler_cfg.get("enabled", True):
                return False
            restart_times = scheduler_cfg.get("restart_times", []) or []
            if not restart_times:
                return False
            now = datetime.now()
            for time_str in restart_times:
                try:
                    hour, minute = map(int, str(time_str).split(":"))
                    restart_dt = datetime.combine(now.date(), datetime.min.time().replace(hour=hour, minute=minute))
                    for dt_candidate in (restart_dt, restart_dt - timedelta(days=1)):
                        diff_sec = (now - dt_candidate).total_seconds()
                        if 0.0 <= diff_sec <= 300.0:
                            return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    # ------------------------------------------------------------------
    # RCON Chat Dispatch (In-game ONLY for event notifications)
    # ------------------------------------------------------------------

    def _send_private_chat(self, steam_id: str, message: str, is_error: bool = False, priority: int = 2) -> None:
        settings = self.get_settings()
        color_key = "private_err_color" if is_error else "private_ok_color"
        default_color = "7" if is_error else "6"
        color_raw = str(settings.get(color_key, default_color)).strip()
        chat_type = int(color_raw) if color_raw.isdigit() else int(default_color)
        clean_msg = _sanitize_chat_text(message)
        if not clean_msg:
            return
        rcon_mgr = RconQueueManager.get_instance(self.config_path)
        rcon_mgr.enqueue_command(
            f'SendChat {chat_type} "{clean_msg}" {steam_id}',
            delay_after=0.05,
            priority=priority,
            origin="WARZONE",
        )

    def _broadcast_ingame(self, message: str, priority: int = 10) -> None:
        clean_msg = _sanitize_chat_text(message)
        if not clean_msg:
            return
        settings = self.get_settings()
        mode = str(settings.get("send_mode", "chat")).strip().lower()
        rcon_mgr = RconQueueManager.get_instance(self.config_path)

        if mode == "announce":
            rcon_mgr.enqueue_command(f"Announce {clean_msg}", delay_after=0.1, priority=priority, origin="WARZONE")
            return

        color_raw = str(settings.get("chat_color", "2")).strip()
        chat_type = int(color_raw) if color_raw.isdigit() and int(color_raw) in (0, 2, 3, 4, 6, 7) else 2
        fantasma_sid = self._get_fantasma_steam_id()
        online_ids: List[str] = []
        try:
            players = self._filter_real_players(self.get_online_players_live())
            online_ids = [str(p["steam_id"]) for p in players if p.get("steam_id")]
        except Exception:
            online_ids = []

        if not online_ids:
            try:
                with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                    cur = conn.execute("SELECT steam_id FROM players_online WHERE status = 'online'")
                    online_ids = [
                        str(r[0]) for r in cur.fetchall() if r[0] and str(r[0]).strip() != fantasma_sid
                    ]
            except Exception:
                online_ids = []

        if online_ids:
            for sid in online_ids:
                rcon_mgr.enqueue_command(
                    f'SendChat {chat_type} "{clean_msg}" {sid}',
                    delay_after=0.05,
                    priority=priority,
                    origin="WARZONE",
                )
        else:
            rcon_mgr.enqueue_command(f"Announce {clean_msg}", delay_after=0.1, priority=priority, origin="WARZONE")

    # ------------------------------------------------------------------
    # Arena Lifecycle (Start / Stop / Drops)
    # ------------------------------------------------------------------

    def _template_vars(self, arena: Dict[str, Any], extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        end_time_str = "--:--"
        try:
            start_ref = datetime.fromisoformat(arena["last_start_time"]) if arena.get("last_start_time") else datetime.now()
            end_dt = start_ref + timedelta(minutes=int(arena.get("duration_minutes") or 60))
            end_time_str = end_dt.strftime("%H:%M")
        except Exception:
            pass
        vars_dict: Dict[str, Any] = {
            "arena": arena.get("name") or "Warzone",
            "sector": self.get_arena_sector(arena),
            "end_time": end_time_str,
            "cooldown": int(arena.get("taxi_cooldown_minutes") or 0),
            "taxi_cost": max(0, int(arena.get("taxi_cost") or 0)),
            "kill_bonus": int(arena.get("kill_bonus") or 0),
            "death_penalty": int(arena.get("death_penalty") or 0),
            "minutes": int(self.get_settings().get("pre_warning_minutes") or 30),
        }
        if extra:
            vars_dict.update(extra)
        return vars_dict

    def start_arena(self, arena_id: int) -> Dict[str, Any]:
        with self._state_lock:
            arena = self.get_arena(arena_id)
            if not arena:
                return {"success": False, "error": "ARENA_NOT_FOUND"}

            readiness = self.validate_arena_ready(arena_id)
            if not readiness["ready"]:
                return {"success": False, "error": ", ".join(readiness["errors"]), "errors": readiness["errors"]}

            # Stop any other active Warzone arena
            for other in self.list_arenas():
                if other["arena_id"] != int(arena_id) and other.get("status") == "active":
                    self.stop_arena(other["arena_id"])

            # Delete old ended Discord cards so #events keeps only 1 live Warzone card
            self._cleanup_old_discord_cards(exclude_arena_id=None)

            now = datetime.now()
            now_iso = now.isoformat()
            drop_interval = max(1, int(arena.get("drop_interval_minutes") or 10))
            next_drop_iso = (now + timedelta(minutes=drop_interval)).isoformat()

            with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                conn.execute("DELETE FROM warzone_taxi_cooldowns")
                conn.execute(
                    """
                    UPDATE warzone_arenas
                    SET status = 'active',
                        last_start_time = ?,
                        last_drop_time = NULL,
                        next_drop_time = ?,
                        last_open_reminder_time = NULL,
                        last_dropped_kit_id = NULL,
                        last_drop_point_id = NULL,
                        pending_initial_drops = 1,
                        updated_at = datetime('now')
                    WHERE arena_id = ?
                    """,
                    (now_iso, next_drop_iso, int(arena_id)),
                )
                conn.commit()

            arena = self.get_arena(arena_id) or arena
            settings = self.get_settings()
            start_msg = _format_template(settings["msg_start"], self._template_vars(arena))
            self._broadcast_ingame(start_msg, priority=5)

            # Dispatch initial drops and Discord card async
            threading.Thread(
                target=self._on_arena_started_async,
                args=(int(arena_id),),
                daemon=True,
                name=f"WarzoneStart-{arena_id}",
            ).start()

            return {"success": True, "arena": arena}

    def _on_arena_started_async(self, arena_id: int) -> None:
        try:
            arena = self.get_arena(arena_id)
            if not arena or arena.get("status") != "active":
                return

            players = self.get_online_players_live()
            alive_players = [p for p in self._filter_real_players(players) if not p.get("in_lobby")]

            # Post Discord live card (in #events only, no extra warning messages)
            self._post_or_update_discord_card(arena, status="active", online_players=players, include_image=True)

            if alive_players:
                self._execute_initial_drops(arena_id, online_players=players)
            else:
                self.logger.info(
                    f"[WARZONE] Arena '{arena['name']}' started with 0 alive players; deferring initial kit drops until a player is in the world."
                )
        except Exception as e:
            self.logger.error(f"[WARZONE] Error in _on_arena_started_async({arena_id}): {e}")

    def stop_arena(self, arena_id: int) -> Dict[str, Any]:
        with self._state_lock:
            arena = self.get_arena(arena_id)
            if not arena:
                return {"success": False, "error": "ARENA_NOT_FOUND"}

            now_iso = datetime.now().isoformat()
            with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                conn.execute(
                    """
                    UPDATE warzone_arenas
                    SET status = 'inactive',
                        last_end_time = ?,
                        pending_initial_drops = 0,
                        updated_at = datetime('now')
                    WHERE arena_id = ?
                    """,
                    (now_iso, int(arena_id)),
                )
                conn.execute("DELETE FROM warzone_taxi_cooldowns WHERE arena_id = ?", (int(arena_id),))
                conn.commit()

            arena = self.get_arena(arena_id) or arena
            settings = self.get_settings()
            end_msg = _format_template(settings["msg_end"], self._template_vars(arena))
            self._broadcast_ingame(end_msg, priority=5)

            threading.Thread(
                target=self._post_or_update_discord_card,
                args=(arena, "ended", None, True),
                daemon=True,
                name=f"WarzoneStopCard-{arena_id}",
            ).start()

            return {"success": True, "arena": arena}

    def trigger_manual_drop(self, arena_id: int) -> Dict[str, Any]:
        arena = self.get_arena(arena_id)
        if not arena:
            return {"success": False, "error": "ARENA_NOT_FOUND"}
        if arena.get("status") != "active":
            return {"success": False, "error": "ARENA_NOT_ACTIVE"}
        players = self.get_online_players_live()
        if not any(not p.get("in_lobby") for p in self._filter_real_players(players)):
            return {"success": False, "error": "NO_ALIVE_PLAYERS_ONLINE"}

        result = self._execute_single_random_drop(arena_id, online_players=players)
        if result.get("success"):
            updated = self.get_arena(arena_id)
            if updated:
                threading.Thread(
                    target=self._post_or_update_discord_card,
                    args=(updated, "active", players, False),
                    daemon=True,
                ).start()
        return result

    def _execute_initial_drops(
        self,
        arena_id: int,
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        details = self.get_arena_details(arena_id)
        if not details or details.get("status") != "active":
            return False
        valid_kits = self._get_valid_arena_kits(arena_id)
        drop_points = details.get("drop_points") or []
        if len(valid_kits) < 2 or len(drop_points) < 2:
            return False

        drop_count = max(2, min(int(details.get("initial_drop_count") or 2), len(drop_points)))
        chosen_points = random.sample(drop_points, drop_count)
        chosen_kits = (
            random.sample(valid_kits, drop_count)
            if len(valid_kits) >= drop_count
            else [random.choice(valid_kits) for _ in range(drop_count)]
        )

        # Clear pending_initial_drops before dispatching so scheduler doesn't double-fire
        now = datetime.now()
        players_list = online_players if online_players is not None else self.get_online_players_live()
        players_in_zone, competing_factions = self.count_competing_factions_in_arena(details, online_players=players_list)
        rule = self.resolve_drop_rule(details.get("drop_rules") or [], players_in_zone)
        next_drop_iso: Optional[str] = None
        if (
            competing_factions >= 2
            and rule
            and int(rule["drops_count"]) >= 1
            and int(rule["interval_minutes"]) >= 1
        ):
            next_drop_iso = (now + timedelta(minutes=int(rule["interval_minutes"]))).isoformat()

        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute(
                """
                UPDATE warzone_arenas
                SET pending_initial_drops = 0,
                    last_drop_time = ?,
                    next_drop_time = ?
                WHERE arena_id = ?
                """,
                (now.isoformat(), next_drop_iso, int(arena_id)),
            )
            conn.commit()

        executor_steam_id = self._select_spawn_executor_steam_id(online_players=players_list)
        last_kit_id = None
        last_point_id = None
        for kit, pt in zip(chosen_kits, chosen_points):
            self._drop_kit_at_point(
                details,
                kit,
                pt,
                executor_steam_id=executor_steam_id,
                announce=False,
            )
            last_kit_id = str(kit["kit_id"])
            last_point_id = int(pt["point_id"])

        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute(
                """
                UPDATE warzone_arenas
                SET last_dropped_kit_id = ?,
                    last_drop_point_id = ?,
                    last_drop_time = ?
                WHERE arena_id = ?
                """,
                (last_kit_id, last_point_id, datetime.now().isoformat(), int(arena_id)),
            )
            conn.commit()
        return True

    def _execute_scheduled_drops(
        self,
        arena_id: int,
        drops_count: int,
        interval_minutes: int,
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        details = self.get_arena_details(arena_id)
        if not details or details.get("status") != "active":
            return {"success": False, "error": "ARENA_NOT_ACTIVE"}

        valid_kits = self._get_valid_arena_kits(arena_id)
        drop_points = details.get("drop_points") or []
        if not valid_kits or not drop_points:
            return {"success": False, "error": "MISSING_KITS_OR_DROP_POINTS"}

        actual_count = max(1, min(int(drops_count), len(drop_points)))
        last_kit_id = details.get("last_dropped_kit_id")
        last_point_id = details.get("last_drop_point_id")

        kit_pool = [k for k in valid_kits if str(k["kit_id"]) != str(last_kit_id)] if last_kit_id else valid_kits
        point_pool = [p for p in drop_points if int(p["point_id"]) != int(last_point_id)] if last_point_id else drop_points

        chosen_points = random.sample(point_pool if len(point_pool) >= actual_count else drop_points, actual_count)
        if len(kit_pool) >= actual_count:
            chosen_kits = random.sample(kit_pool, actual_count)
        elif len(valid_kits) >= actual_count:
            chosen_kits = random.sample(valid_kits, actual_count)
        else:
            chosen_kits = [random.choice(kit_pool or valid_kits) for _ in range(actual_count)]

        executor_steam_id = self._select_spawn_executor_steam_id(online_players=online_players)
        any_ok = False
        drops_executed = 0
        last_kit = chosen_kits[-1]
        last_point = chosen_points[-1]
        for kit, pt in zip(chosen_kits, chosen_points):
            if self._drop_kit_at_point(details, kit, pt, executor_steam_id=executor_steam_id):
                any_ok = True
                drops_executed += 1
            last_kit = kit
            last_point = pt

        now = datetime.now()
        safe_interval = max(1, int(interval_minutes or details.get("drop_interval_minutes") or 10))
        with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
            conn.execute(
                """
                UPDATE warzone_arenas
                SET last_drop_time = ?,
                    next_drop_time = ?,
                    last_dropped_kit_id = ?,
                    last_drop_point_id = ?
                WHERE arena_id = ?
                """,
                (
                    now.isoformat(),
                    (now + timedelta(minutes=safe_interval)).isoformat(),
                    str(last_kit["kit_id"]),
                    int(last_point["point_id"]),
                    int(arena_id),
                ),
            )
            conn.commit()
        return {
            "success": any_ok,
            "drops_executed": drops_executed,
            "kit_name": last_kit["name"],
            "point_name": last_point["name"],
        }

    def _execute_single_random_drop(
        self,
        arena_id: int,
        online_players: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        arena = self.get_arena(arena_id)
        interval = max(1, int((arena or {}).get("drop_interval_minutes") or 10))
        res = self._execute_scheduled_drops(
            arena_id,
            drops_count=1,
            interval_minutes=interval,
            online_players=online_players,
        )
        if not res.get("success") and res.get("error"):
            return res
        return {
            "success": bool(res.get("success")),
            "kit_name": res.get("kit_name"),
            "point_name": res.get("point_name"),
        }

    def _drop_kit_at_point(
        self,
        arena: Dict[str, Any],
        kit: Dict[str, Any],
        point: Dict[str, Any],
        executor_steam_id: Optional[str] = None,
        announce: bool = True,
    ) -> bool:
        """Spawn a kit's items at a drop point using safe ordering and small radial offsets."""
        items = kit.get("items") or []
        if not items:
            return False

        rcon_mgr = RconQueueManager.get_instance(self.config_path)
        cb_open, rem = rcon_mgr.is_circuit_open()
        if cb_open:
            self.logger.warn(f"[WARZONE] Skipping drop of '{kit.get('name')}' — RCON circuit breaker open ({rem:.1f}s)")
            return False

        ordered_items = sorted(
            enumerate(items),
            key=lambda pair: (_kit_subitem_priority(pair[1]["setup"]), pair[0]),
        )

        base_x = float(point["x"])
        base_y = float(point["y"])
        base_z = float(point["z"])
        total_units = max(1, sum(max(1, int(sub.get("qty") or 1)) for _, sub in ordered_items))
        unit_seq = 0

        for _orig_idx, sub in ordered_items:
            setup = str(sub["setup"]).strip()
            qty = max(1, int(sub.get("qty") or 1))
            delay_after = 2.0 if _is_heavy_actor(setup) else 1.0

            for _u in range(qty):
                cb_open_loop, _ = rcon_mgr.is_circuit_open()
                if cb_open_loop:
                    self.logger.warn(f"[WARZONE] Aborting remaining subitems of '{kit.get('name')}' — RCON circuit breaker opened")
                    return False

                if total_units == 1:
                    ux, uy = base_x, base_y
                else:
                    angle = (2.0 * math.pi * unit_seq) / float(total_units)
                    ux = base_x + 35.0 * math.cos(angle)
                    uy = base_y + 35.0 * math.sin(angle)

                cmd = _build_location_spawnitem_cmd(
                    setup,
                    1,
                    ux,
                    uy,
                    base_z,
                    executor_steam_id=executor_steam_id,
                )
                rcon_mgr.enqueue_command(cmd, delay_after=delay_after, priority=10, origin="WARZONE")
                unit_seq += 1

        # Announce in game chat ONLY — reveal kit + arena, NEVER the specific drop point name!
        # Suppressed for silent initial drops (where msg_start already announces the Warzone opening).
        if announce:
            settings = self.get_settings()
            drop_msg = _format_template(
                settings["msg_kit_drop"],
                self._template_vars(arena, {"kit": str(kit.get("name") or f"Kit {kit.get('code', '')}")}),
            )
            self._broadcast_ingame(drop_msg, priority=10)
        self.logger.info(
            f"[WARZONE] Kit '{kit.get('name')}' dropped in '{arena.get('name')}' at point '{point.get('name')}' (executor={executor_steam_id or 'default'}, announce={announce})"
        )
        return True

    # ------------------------------------------------------------------
    # Scheduler Loop & Next Scheduled Lookup
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_daily_schedule(schedule_value: Optional[str]) -> Optional[Tuple[int, int, Optional[List[int]]]]:
        if not schedule_value:
            return None
        raw = str(schedule_value).strip()
        time_part = raw
        weekdays: Optional[List[int]] = None
        if "|" in raw:
            time_part, days_part = raw.split("|", 1)
            parsed_days = [int(d.strip()) for d in days_part.split(",") if d.strip().isdigit()]
            if parsed_days:
                weekdays = parsed_days
            elif days_part.strip() == "":
                weekdays = []
        m = re.match(r"^(\d{1,2}):(\d{2})$", time_part.strip())
        if not m:
            return None
        hh, mm = int(m.group(1)), int(m.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        return hh, mm, weekdays

    def compute_next_scheduled_warzone(self, after_dt: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
        """Compute the earliest upcoming scheduled Warzone across all daily arenas (next 8 days)."""
        ref = after_dt or datetime.now()
        best: Optional[Dict[str, Any]] = None

        for arena in self.list_arenas():
            if arena.get("schedule_type") != "daily":
                continue
            parsed = self._parse_daily_schedule(arena.get("schedule_value"))
            if not parsed:
                continue
            hh, mm, weekdays = parsed
            if weekdays is not None and len(weekdays) == 0:
                continue

            for offset in range(0, 8):
                cand_date = (ref + timedelta(days=offset)).date()
                js_weekday = (cand_date.weekday() + 1) % 7
                if weekdays is not None and js_weekday not in weekdays:
                    continue
                cand_dt = datetime.combine(cand_date, datetime.min.time().replace(hour=hh, minute=mm))
                if cand_dt <= ref:
                    continue
                if best is None or cand_dt < best["start_dt"]:
                    best = {
                        "arena_id": int(arena["arena_id"]),
                        "name": str(arena["name"]),
                        "sector": self.get_arena_sector(arena),
                        "start_dt": cand_dt,
                        "start_unix": int(cand_dt.timestamp()),
                    }
                break

        return best

    def _evaluate_active_drops_and_reminder(
        self,
        arena: Dict[str, Any],
        settings: Dict[str, str],
        now: datetime,
        players_cache: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Evaluate anti-same-squad drop eligibility, schedule/execute periodic drops, or broadcast open invite."""
        arena_id = int(arena["arena_id"])
        players_in_zone, competing_factions = self.count_competing_factions_in_arena(
            arena,
            online_players=players_cache,
        )
        rules = self.get_drop_rules(arena_id)
        rule = self.resolve_drop_rule(rules, players_in_zone)

        eligible_for_drops = (
            competing_factions >= 2
            and rule is not None
            and int(rule["drops_count"]) > 0
            and int(rule["interval_minutes"]) > 0
        )

        if not eligible_for_drops:
            if arena.get("next_drop_time") is not None:
                with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                    conn.execute(
                        "UPDATE warzone_arenas SET next_drop_time = NULL WHERE arena_id = ?",
                        (arena_id,),
                    )
                    conn.commit()
                arena = self.get_arena(arena_id) or arena

            reminder_cd_min = max(0, int(settings.get("open_reminder_cooldown_minutes") or 0))
            real_alive = [p for p in self._filter_real_players(players_cache) if not p.get("in_lobby")]
            if reminder_cd_min > 0 and real_alive:
                ref_str = arena.get("last_open_reminder_time") or arena.get("last_start_time")
                try:
                    ref_dt = datetime.fromisoformat(ref_str) if ref_str else now
                except Exception:
                    ref_dt = now
                if (now - ref_dt).total_seconds() >= (reminder_cd_min * 60.0):
                    rem_tpl = settings.get(
                        "msg_open_reminder",
                        DEFAULT_WARZONE_SETTINGS["msg_open_reminder"],
                    )
                    rem_msg = _format_template(rem_tpl, self._template_vars(arena))
                    if rem_msg:
                        self._broadcast_ingame(rem_msg, priority=12)
                    with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                        conn.execute(
                            "UPDATE warzone_arenas SET last_open_reminder_time = ? WHERE arena_id = ?",
                            (now.isoformat(), arena_id),
                        )
                        conn.commit()
                    arena = self.get_arena(arena_id) or arena
            return arena

        base_ref_str = arena.get("last_drop_time") or arena.get("last_start_time")
        try:
            base_ref_dt = datetime.fromisoformat(base_ref_str) if base_ref_str else now
        except Exception:
            base_ref_dt = now
        target_drop_dt = base_ref_dt + timedelta(minutes=int(rule["interval_minutes"]))

        if now >= target_drop_dt:
            self._execute_scheduled_drops(
                arena_id,
                drops_count=int(rule["drops_count"]),
                interval_minutes=int(rule["interval_minutes"]),
                online_players=players_cache,
            )
            arena = self.get_arena(arena_id) or arena
            self._post_or_update_discord_card(arena, status="active", online_players=players_cache, include_image=False)
            self._last_embed_refresh_ts = time.time()
            return arena

        need_update = arena.get("next_drop_time") is None
        if not need_update and arena.get("next_drop_time"):
            try:
                cur_nd = datetime.fromisoformat(str(arena["next_drop_time"]))
                if abs((cur_nd - target_drop_dt).total_seconds()) > 15.0:
                    need_update = True
            except Exception:
                need_update = True
        if need_update:
            with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                conn.execute(
                    "UPDATE warzone_arenas SET next_drop_time = ? WHERE arena_id = ?",
                    (target_drop_dt.isoformat(), arena_id),
                )
                conn.commit()
            arena = self.get_arena(arena_id) or arena
        return arena

    def _scheduler_loop(self) -> None:
        self.logger.info("[WARZONE] Scheduler loop running...")
        while self._running:
            try:
                now = datetime.now()
                arenas = self.list_arenas()
                settings = self.get_settings()
                pre_warn_min = max(1, int(settings.get("pre_warning_minutes") or 30))

                for arena in arenas:
                    arena_id = int(arena["arena_id"])
                    status = arena.get("status")

                    if status == "active":
                        last_start_str = arena.get("last_start_time")
                        if last_start_str:
                            last_start = datetime.fromisoformat(last_start_str)
                            elapsed_min = (now - last_start).total_seconds() / 60.0
                            if elapsed_min >= int(arena.get("duration_minutes") or 60):
                                self.logger.info(f"[WARZONE] Duration elapsed for '{arena['name']}'. Stopping...")
                                self.stop_arena(arena_id)
                                continue

                        if self._is_in_restart_cooldown():
                            continue

                        players_cache: Optional[List[Dict[str, Any]]] = None
                        if int(arena.get("pending_initial_drops") or 0) == 1:
                            players_cache = self.get_online_players_live()
                            if any(not p.get("in_lobby") for p in self._filter_real_players(players_cache)):
                                self._execute_initial_drops(arena_id, online_players=players_cache)
                                arena = self.get_arena(arena_id) or arena

                        next_drop_str = arena.get("next_drop_time")
                        due_by_time = False
                        if next_drop_str:
                            try:
                                due_by_time = now >= datetime.fromisoformat(next_drop_str)
                            except Exception:
                                due_by_time = False

                        if int(arena.get("pending_initial_drops") or 0) == 0 and (
                            due_by_time or (time.time() - self._last_drop_check_ts) >= 30.0
                        ):
                            if players_cache is None:
                                players_cache = self.get_online_players_live()
                            self._last_drop_check_ts = time.time()
                            arena = self._evaluate_active_drops_and_reminder(arena, settings, now, players_cache)

                        # Refresh live player count in Discord card ~every 45s
                        if (time.time() - self._last_embed_refresh_ts) >= 45.0:
                            if players_cache is None:
                                players_cache = self.get_online_players_live()
                            self._post_or_update_discord_card(arena, status="active", online_players=players_cache, include_image=False)
                            self._last_embed_refresh_ts = time.time()

                    elif status == "inactive" and arena.get("schedule_type") == "daily":
                        parsed = self._parse_daily_schedule(arena.get("schedule_value"))
                        if not parsed:
                            continue
                        hh, mm, weekdays = parsed
                        js_weekday = (now.weekday() + 1) % 7
                        if weekdays is not None and js_weekday not in weekdays:
                            continue

                        target_dt = datetime.combine(now.date(), datetime.min.time().replace(hour=hh, minute=mm))
                        minutes_until = (target_dt - now).total_seconds() / 60.0

                        already_started_today = False
                        if arena.get("last_start_time"):
                            try:
                                if datetime.fromisoformat(arena["last_start_time"]).date() == now.date():
                                    already_started_today = True
                            except Exception:
                                pass

                        already_warned_today = False
                        if arena.get("last_warning_time"):
                            try:
                                if datetime.fromisoformat(arena["last_warning_time"]).date() == now.date():
                                    already_warned_today = True
                            except Exception:
                                pass

                        # In-game ONLY pre-start warning (no Discord spam!)
                        if 0.0 < minutes_until <= float(pre_warn_min) and not already_started_today and not already_warned_today:
                            readiness = self.validate_arena_ready(arena_id)
                            if readiness["ready"]:
                                mins_display = max(1, int(math.ceil(minutes_until)))
                                warn_msg = _format_template(
                                    settings["msg_pre_warning"],
                                    self._template_vars(arena, {"minutes": mins_display}),
                                )
                                self._broadcast_ingame(warn_msg, priority=15)
                                with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                                    conn.execute(
                                        "UPDATE warzone_arenas SET last_warning_time = ? WHERE arena_id = ?",
                                        (now.isoformat(), arena_id),
                                    )
                                    conn.commit()

                        # Scheduled start trigger
                        if now >= target_dt and not already_started_today:
                            if not any(a.get("status") == "active" for a in arenas):
                                res = self.start_arena(arena_id)
                                if not res.get("success"):
                                    self.logger.warn(
                                        f"[WARZONE] Scheduled start skipped for '{arena['name']}': {res.get('error')}"
                                    )
            except Exception as e:
                self.logger.error(f"[WARZONE] Error in scheduler loop: {e}")

            time.sleep(10)

    # ------------------------------------------------------------------
    # /warzone Taxi Command
    # ------------------------------------------------------------------

    def handle_taxi_command(self, steam_id: str, player_name: str = "Player") -> Dict[str, Any]:
        """Handle `/warzone` chat (local or global) taxi command with anti-proximity point selection."""
        if not steam_id:
            return {"success": False, "reason": "MISSING_STEAM_ID"}

        settings = self.get_settings()
        arena = self.get_active_arena()
        if not arena:
            msg = _format_template(settings["msg_taxi_inactive"], {"player": player_name})
            self._send_private_chat(steam_id, msg, is_error=True, priority=5)
            return {"success": False, "reason": "WARZONE_INACTIVE"}

        # 1. Check jail status
        try:
            from app.extensions import get_services
            svc = get_services()
            jail_svc = getattr(svc, "squad_tk_jail_service", None)
            if jail_svc and jail_svc.is_player_jailed(steam_id):
                msg = _format_template(settings["msg_taxi_jailed"], self._template_vars(arena, {"player": player_name}))
                self._send_private_chat(steam_id, msg, is_error=True, priority=5)
                return {"success": False, "reason": "PLAYER_JAILED"}
        except Exception as jail_err:
            self.logger.error(f"[WARZONE] Error checking jail status: {jail_err}")

        # 2. Require Discord registration
        discord_linked = False
        try:
            with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                cur = conn.execute(
                    "SELECT discord_user_id FROM players WHERE steam_id = ? LIMIT 1",
                    (str(steam_id),),
                )
                row = cur.fetchone()
                discord_linked = bool(row and str(row[0] or "").strip())
        except Exception as e:
            self.logger.error(f"[WARZONE] Error checking Discord registration: {e}")

        if not discord_linked:
            msg = _format_template(settings["msg_taxi_unregistered"], self._template_vars(arena, {"player": player_name}))
            self._send_private_chat(steam_id, msg, is_error=True, priority=5)
            return {"success": False, "reason": "NOT_DISCORD_REGISTERED"}

        # 3. Cooldown check
        cooldown_min = max(0, int(arena.get("taxi_cooldown_minutes") or 0))
        if cooldown_min > 0:
            try:
                with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                    cur = conn.execute(
                        "SELECT last_used_at FROM warzone_taxi_cooldowns WHERE steam_id = ? LIMIT 1",
                        (str(steam_id),),
                    )
                    cd_row = cur.fetchone()
                    if cd_row and cd_row[0]:
                        last_used = datetime.fromisoformat(str(cd_row[0]))
                        elapsed_sec = (datetime.now() - last_used).total_seconds()
                        required_sec = float(cooldown_min * 60)
                        if elapsed_sec < required_sec:
                            remaining_sec = int(math.ceil(required_sec - elapsed_sec))
                            msg = _format_template(
                                settings["msg_taxi_cooldown"],
                                self._template_vars(
                                    arena,
                                    {
                                        "player": player_name,
                                        "time_left": _format_duration_short(remaining_sec),
                                    },
                                ),
                            )
                            self._send_private_chat(steam_id, msg, is_error=True, priority=5)
                            return {"success": False, "reason": "COOLDOWN_ACTIVE", "remaining_seconds": remaining_sec}
            except Exception as cd_err:
                self.logger.error(f"[WARZONE] Error checking taxi cooldown: {cd_err}")

        # 4. Load taxi points & live player positions
        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.execute(
                "SELECT point_id, name, x, y, z, last_used_at FROM warzone_taxi_points WHERE arena_id = ? ORDER BY point_id ASC",
                (int(arena["arena_id"]),),
            )
            taxi_points = [dict(r) for r in cur.fetchall()]

        if not taxi_points:
            self.logger.warn(f"[WARZONE] Arena '{arena['name']}' has no taxi points configured.")
            return {"success": False, "reason": "NO_TAXI_POINTS"}

        online_players = self._filter_real_players(self.get_online_players_live())
        other_coords: List[Tuple[float, float]] = []
        for p in online_players:
            sid = str(p.get("steam_id") or "")
            if sid == str(steam_id):
                if p.get("in_lobby"):
                    msg = _format_template(settings["msg_taxi_lobby"], self._template_vars(arena, {"player": player_name}))
                    self._send_private_chat(steam_id, msg, is_error=True, priority=5)
                    return {"success": False, "reason": "PLAYER_IN_LOBBY"}
                continue
            if p.get("in_lobby"):
                continue
            if p.get("location_x") is not None and p.get("location_y") is not None:
                other_coords.append((float(p["location_x"]), float(p["location_y"])))

        chosen = self._pick_safest_taxi_point(
            taxi_points=taxi_points,
            other_coords=other_coords,
            min_dist_m=float(settings.get("taxi_min_distance_m") or 80.0),
        )

        # Ensure RCON is available BEFORE deducting taxi fee or setting cooldown
        rcon_mgr = RconQueueManager.get_instance(self.config_path)
        try:
            cb_res = rcon_mgr.is_circuit_open()
            cb_open = bool(cb_res[0]) if isinstance(cb_res, (tuple, list)) and cb_res else False
        except Exception:
            cb_open = False
        if cb_open:
            self.logger.warn(f"[WARZONE] Taxi blocked for {player_name} ({steam_id}): RCON circuit breaker open.")
            return {"success": False, "reason": "RCON_UNAVAILABLE"}

        # Check wallet fee (if taxi_cost > 0) and persist cooldown + last_used_at atomically BEFORE teleport
        taxi_cost = max(0, int(arena.get("taxi_cost") or 0))
        now_iso = datetime.now().isoformat()
        with ssm_tx(self.ssm_db_path) as conn:
            if taxi_cost > 0:
                wallet = WalletService(self.ssm_db_path, logger=self.logger)
                wallet.ensure_wallet_row(conn, str(steam_id))
                bal_row = conn.execute(
                    "SELECT balance FROM wallet WHERE steam_id = ?",
                    (str(steam_id),),
                ).fetchone()
                balance = int(bal_row[0]) if bal_row else 0
                if balance < taxi_cost:
                    msg = _format_template(
                        settings["msg_taxi_insufficient_funds"],
                        self._template_vars(
                            arena,
                            {
                                "player": player_name,
                                "taxi_cost": taxi_cost,
                                "balance": balance,
                            },
                        ),
                    )
                    self._send_private_chat(steam_id, msg, is_error=True, priority=5)
                    return {
                        "success": False,
                        "reason": "INSUFFICIENT_FUNDS",
                        "required": taxi_cost,
                        "balance": balance,
                    }

                wallet.apply_delta(
                    steam_id=str(steam_id),
                    delta=-taxi_cost,
                    reason="warzone_taxi_fee",
                    ref_type="warzone_taxi",
                    ref_id=f"taxi:{arena['arena_id']}:{steam_id}:{now_iso}",
                    meta={
                        "arena_id": int(arena["arena_id"]),
                        "arena_name": arena["name"],
                        "taxi_cost": taxi_cost,
                    },
                    allow_negative=False,
                    conn=conn,
                )

            conn.execute(
                """
                INSERT OR REPLACE INTO warzone_taxi_cooldowns (steam_id, arena_id, last_used_at)
                VALUES (?, ?, ?)
                """,
                (str(steam_id), int(arena["arena_id"]), now_iso),
            )
            conn.execute(
                "UPDATE warzone_taxi_points SET last_used_at = ? WHERE point_id = ?",
                (now_iso, int(chosen["point_id"])),
            )

        # Enqueue RCON Teleport WITHOUT '#' (and deliver NO items!)
        x, y, z = float(chosen["x"]), float(chosen["y"]), float(chosen["z"])
        try:
            rcon_mgr.enqueue_command(
                f"Teleport {x:.3f} {y:.3f} {z:.3f} {steam_id}",
                delay_after=0.5,
                priority=1,
                origin="WARZONE",
            )
        except Exception as tp_err:
            self.logger.error(f"[WARZONE] Failed to enqueue Teleport for {player_name} ({steam_id}): {tp_err}")
            try:
                with ssm_tx(self.ssm_db_path) as conn:
                    if taxi_cost > 0:
                        WalletService(self.ssm_db_path, logger=self.logger).apply_delta(
                            steam_id=str(steam_id),
                            delta=taxi_cost,
                            reason="warzone_taxi_refund",
                            ref_type="warzone_taxi_refund",
                            ref_id=f"taxi_refund:{arena['arena_id']}:{steam_id}:{now_iso}",
                            meta={"arena_id": int(arena["arena_id"]), "error": str(tp_err)},
                            allow_negative=False,
                            conn=conn,
                        )
                    conn.execute("DELETE FROM warzone_taxi_cooldowns WHERE steam_id = ?", (str(steam_id),))
            except Exception as refund_err:
                self.logger.error(f"[WARZONE] Failed to refund taxi fee after Teleport error: {refund_err}")
            return {"success": False, "reason": "RCON_ERROR", "error": str(tp_err)}

        ok_msg = _format_template(settings["msg_taxi_success"], self._template_vars(arena, {"player": player_name}))
        self._send_private_chat(steam_id, ok_msg, is_error=False, priority=2)
        self.logger.info(
            f"[WARZONE] Taxi teleported {player_name} ({steam_id}) to '{arena['name']}' point '{chosen['name']}' ({x:.1f}, {y:.1f}, {z:.1f}) cost={taxi_cost}"
        )
        return {"success": True, "point": chosen, "arena_id": int(arena["arena_id"]), "taxi_cost": taxi_cost}

    @staticmethod
    def _pick_safest_taxi_point(
        taxi_points: List[Dict[str, Any]],
        other_coords: List[Tuple[float, float]],
        min_dist_m: float = 80.0,
    ) -> Dict[str, Any]:
        """Select a random taxi point respecting minimum safe distance from other players and recent use."""
        now = datetime.now()
        scored: List[Tuple[Dict[str, Any], float, bool]] = []

        for pt in taxi_points:
            px, py = float(pt["x"]), float(pt["y"])
            if other_coords:
                min_d = min(math.hypot(px - ox, py - oy) / 100.0 for ox, oy in other_coords)
            else:
                min_d = float("inf")

            recently_used = False
            if pt.get("last_used_at"):
                try:
                    lu = datetime.fromisoformat(str(pt["last_used_at"]))
                    if (now - lu).total_seconds() < 30.0:
                        recently_used = True
                except Exception:
                    pass
            scored.append((pt, min_d, recently_used))

        tier1 = [pt for pt, d, recent in scored if d >= min_dist_m and not recent]
        if tier1:
            return random.choice(tier1)

        tier2 = [pt for pt, d, _recent in scored if d >= min_dist_m]
        if tier2:
            return random.choice(tier2)

        # All points closer than min_dist_m: pick randomly among top 2 farthest points
        scored.sort(key=lambda item: (item[1], not item[2]), reverse=True)
        top_candidates = [item[0] for item in scored[:2]]
        return random.choice(top_candidates)

    # ------------------------------------------------------------------
    # Kill / Death Economy inside Active Warzone
    # ------------------------------------------------------------------

    def process_pvp_kill(
        self,
        *,
        killer_steam_id: str,
        killer_name: str,
        victim_steam_id: str,
        victim_name: str,
        victim_x: Optional[float],
        victim_y: Optional[float],
        killer_x: Optional[float],
        killer_y: Optional[float],
        kill_event_id: str,
    ) -> Dict[str, Any]:
        """Apply Warzone PvP kill bonus / death penalty / squad-TK dual penalty when inside active Warzone."""
        if not killer_steam_id or not victim_steam_id or killer_steam_id == victim_steam_id:
            return {"applied": False, "reason": "INVALID_OR_SUICIDE"}

        arena = self.get_active_arena()
        if not arena:
            return {"applied": False, "reason": "NO_ACTIVE_WARZONE"}

        kill_bonus = max(0, int(arena.get("kill_bonus") or 0))
        death_penalty = max(0, int(arena.get("death_penalty") or 0))
        if kill_bonus == 0 and death_penalty == 0:
            return {"applied": False, "reason": "ZERO_REWARDS"}

        check_x, check_y = (victim_x, victim_y) if (victim_x is not None and victim_y is not None) else (killer_x, killer_y)
        if not self.is_point_in_arena(arena, check_x, check_y):
            return {"applied": False, "reason": "OUTSIDE_WARZONE"}

        settings = self.get_settings()
        wallet = WalletService(self.ssm_db_path, logger=self.logger)

        with ssm_tx(self.ssm_db_path) as conn:
            cur = conn.execute(
                """
                SELECT s1.squad_id
                FROM squad_member_snapshot s1
                JOIN squad_member_snapshot s2 ON s1.squad_id = s2.squad_id
                WHERE s1.player_steam_id = ? AND s2.player_steam_id = ?
                LIMIT 1
                """,
                (str(killer_steam_id), str(victim_steam_id)),
            )
            same_squad = cur.fetchone() is not None

            tvars = self._template_vars(
                arena,
                {
                    "killer": killer_name or "Player",
                    "victim": victim_name or "Player",
                    "kill_bonus": kill_bonus,
                    "death_penalty": death_penalty,
                },
            )

            if same_squad:
                if death_penalty <= 0:
                    return {"applied": False, "reason": "SQUAD_TK_NO_PENALTY"}

                for role, pid in (("killer", str(killer_steam_id)), ("victim", str(victim_steam_id))):
                    wallet.ensure_wallet_row(conn, pid)
                    bal_row = conn.execute("SELECT balance FROM wallet WHERE steam_id = ?", (pid,)).fetchone()
                    bal = int(bal_row[0]) if bal_row else 0
                    debit = min(max(0, bal), death_penalty)
                    res = wallet.apply_delta(
                        steam_id=pid,
                        delta=-debit,
                        reason="warzone_squad_tk_penalty",
                        ref_type="warzone_kill",
                        ref_id=f"{kill_event_id}:tk:{role}:{pid}",
                        meta={
                            "arena_id": int(arena["arena_id"]),
                            "arena_name": arena["name"],
                            "killer_steam_id": str(killer_steam_id),
                            "victim_steam_id": str(victim_steam_id),
                            "configured_penalty": death_penalty,
                        },
                        allow_negative=False,
                        conn=conn,
                    )
                    if not res.already_applied:
                        msg = _format_template(settings["msg_squad_tk_penalty"], tvars)
                        self._send_private_chat(pid, msg, is_error=True, priority=8)

                return {"applied": True, "mode": "squad_tk", "penalty": death_penalty}

            # Normal opposing PvP kill inside Warzone
            if kill_bonus > 0:
                res_k = wallet.apply_delta(
                    steam_id=str(killer_steam_id),
                    delta=kill_bonus,
                    reason="warzone_kill_bonus",
                    ref_type="warzone_kill",
                    ref_id=f"{kill_event_id}:kill:{killer_steam_id}",
                    meta={
                        "arena_id": int(arena["arena_id"]),
                        "arena_name": arena["name"],
                        "victim_steam_id": str(victim_steam_id),
                        "victim_name": victim_name,
                    },
                    conn=conn,
                )
                if not res_k.already_applied:
                    msg_k = _format_template(settings["msg_kill_bonus"], tvars)
                    self._send_private_chat(str(killer_steam_id), msg_k, is_error=False, priority=8)

            if death_penalty > 0:
                v_sid = str(victim_steam_id)
                wallet.ensure_wallet_row(conn, v_sid)
                bal_row = conn.execute("SELECT balance FROM wallet WHERE steam_id = ?", (v_sid,)).fetchone()
                bal = int(bal_row[0]) if bal_row else 0
                debit = min(max(0, bal), death_penalty)
                res_v = wallet.apply_delta(
                    steam_id=v_sid,
                    delta=-debit,
                    reason="warzone_death_penalty",
                    ref_type="warzone_kill",
                    ref_id=f"{kill_event_id}:death:{v_sid}",
                    meta={
                        "arena_id": int(arena["arena_id"]),
                        "arena_name": arena["name"],
                        "killer_steam_id": str(killer_steam_id),
                        "killer_name": killer_name,
                        "configured_penalty": death_penalty,
                    },
                    allow_negative=False,
                    conn=conn,
                )
                if not res_v.already_applied:
                    msg_v = _format_template(settings["msg_death_penalty"], tvars)
                    self._send_private_chat(v_sid, msg_v, is_error=True, priority=8)

        return {"applied": True, "mode": "pvp", "kill_bonus": kill_bonus, "death_penalty": death_penalty}

    # ------------------------------------------------------------------
    # Discord Live Card (ONLY in #events, NO extra warning messages)
    # ------------------------------------------------------------------

    def _resolve_config_path(self) -> str:
        candidates = [
            Path(self.config_path),
            Path(self.ssm_db_path).parent / "config.json",
            Path("data/config.json"),
        ]
        if getattr(sys, "frozen", False):
            candidates.insert(0, Path(sys.executable).resolve().parent / "data" / "config.json")
        for c in candidates:
            if c.exists():
                return str(c)
        return str(self.config_path)

    def _resolve_webhooks_path(self) -> str:
        candidates = [
            Path(self.ssm_db_path).parent / "webhooks.json",
            Path("data/webhooks.json"),
        ]
        if getattr(sys, "frozen", False):
            candidates.insert(0, Path(sys.executable).resolve().parent / "data" / "webhooks.json")
        for c in candidates:
            if c.exists():
                return str(c)
        return "data/webhooks.json"

    def _get_bot_token(self) -> Optional[str]:
        try:
            cfg_path = self._resolve_config_path()
            if not os.path.exists(cfg_path):
                return None
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            return str(cfg.get("discord_bot", {}).get("bot_token") or "").strip() or None
        except Exception:
            return None

    def _get_events_target(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Return (bot_token, channel_id, webhook_url) prioritizing #warzone with #events fallback."""
        bot_token = self._get_bot_token()
        channel_id: Optional[str] = None
        webhook_url: Optional[str] = None
        wh_path = self._resolve_webhooks_path()
        try:
            if os.path.exists(wh_path):
                with open(wh_path, "r", encoding="utf-8") as f:
                    wh_data = json.load(f) or {}
                events_map = wh_data.get("events", {}) if isinstance(wh_data, dict) else {}
                mgr = WebhooksManager(wh_path)

                for key in ("warzone", "events"):
                    node = events_map.get(key, {}) if isinstance(events_map, dict) else {}
                    ch_id = None
                    if isinstance(node, dict):
                        ch_id = str(node.get("target", {}).get("channel", {}).get("id") or "").strip() or None
                    wh_url = mgr.get_webhook(key)
                    if ch_id or wh_url:
                        channel_id = ch_id
                        webhook_url = wh_url
                        break
        except Exception as e:
            self.logger.error(f"[WARZONE] Error resolving #warzone/#events Discord target: {e}")
        return bot_token, channel_id, webhook_url

    def _build_discord_embed(
        self,
        arena: Dict[str, Any],
        status: str = "active",
        online_players: Optional[List[Dict[str, Any]]] = None,
        next_warzone: Optional[Dict[str, Any]] = None,
        lang: Optional[str] = None,
        include_image: bool = True,
    ) -> Dict[str, Any]:
        settings = self.get_settings()
        chosen_lang = str(lang or settings.get("discord_embed_language") or "en")
        labels = _DISCORD_LABELS.get(chosen_lang) or _DISCORD_LABELS["en"]

        arena_name = str(arena.get("name") or "Warzone")
        sector = self.get_arena_sector(arena)
        kill_bonus = int(arena.get("kill_bonus") or 0)
        death_penalty = int(arena.get("death_penalty") or 0)
        taxi_cost = max(0, int(arena.get("taxi_cost") or 0))
        taxi_cost_val = labels["taxi_free"] if taxi_cost == 0 else f"{taxi_cost} coins"

        if str(status).lower() == "active":
            try:
                start_dt = datetime.fromisoformat(arena["last_start_time"]) if arena.get("last_start_time") else datetime.now()
            except Exception:
                start_dt = datetime.now()
            end_dt = start_dt + timedelta(minutes=int(arena.get("duration_minutes") or 60))
            end_unix = int(end_dt.timestamp())

            players_count = self.count_players_in_arena(arena, online_players=online_players)
            next_drop_val = labels["pending_drop"]
            if int(arena.get("pending_initial_drops") or 0) == 0 and arena.get("next_drop_time"):
                try:
                    nd_dt = datetime.fromisoformat(arena["next_drop_time"])
                    nd_unix = int(nd_dt.timestamp())
                    next_drop_val = f"<t:{nd_unix}:R> (<t:{nd_unix}:t>)"
                except Exception:
                    pass

            active_desc = (
                labels["active_desc"]
                if taxi_cost == 0
                else labels.get("active_desc_paid", labels["active_desc"]).format(taxi_cost=taxi_cost)
            )

            embed: Dict[str, Any] = {
                "title": labels["active_title"].format(arena=arena_name),
                "description": active_desc,
                "color": 0xEF4444,
                "fields": [
                    {"name": labels["location"], "value": f"**{arena_name}** (`{sector}`)", "inline": True},
                    {"name": labels["ends_at"], "value": f"<t:{end_unix}:t> (<t:{end_unix}:R>)", "inline": True},
                    {"name": labels["players_in_zone"], "value": f"**{players_count}**", "inline": True},
                    {"name": labels["rewards"], "value": f"+{kill_bonus} / -{death_penalty} coins", "inline": True},
                    {"name": labels["taxi_cost"], "value": taxi_cost_val, "inline": True},
                    {"name": labels["next_drop"], "value": next_drop_val, "inline": True},
                ],
                "footer": {"text": labels["footer"]},
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }
        else:
            next_wz = next_warzone if next_warzone is not None else self.compute_next_scheduled_warzone()
            if next_wz:
                nx_unix = int(next_wz["start_unix"])
                next_wz_val = f"**{next_wz['name']}** (`{next_wz['sector']}`) — <t:{nx_unix}:R> (<t:{nx_unix}:f>)"
            else:
                next_wz_val = labels["not_scheduled"]

            ended_text = labels["ended_status"]
            if arena.get("last_end_time"):
                try:
                    ed_unix = int(datetime.fromisoformat(arena["last_end_time"]).timestamp())
                    ended_text = f"{labels['ended_status']} (<t:{ed_unix}:R>)"
                except Exception:
                    pass

            embed = {
                "title": labels["ended_title"].format(arena=arena_name),
                "description": labels["ended_desc"],
                "color": 0x64748B,
                "fields": [
                    {"name": labels["location"], "value": f"**{arena_name}** (`{sector}`)", "inline": True},
                    {"name": labels["status"], "value": ended_text, "inline": True},
                    {"name": labels["rewards"], "value": f"+{kill_bonus} / -{death_penalty} coins", "inline": True},
                    {"name": labels["next_warzone"], "value": next_wz_val, "inline": False},
                ],
                "footer": {"text": labels["footer"]},
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }

        if include_image:
            embed["image"] = {"url": "attachment://warzone_map.png"}

        return embed

    def _post_or_update_discord_card(
        self,
        arena: Dict[str, Any],
        status: str = "active",
        online_players: Optional[List[Dict[str, Any]]] = None,
        include_image: bool = True,
    ) -> Optional[str]:
        """Post or PATCH the single live Warzone embed in #events."""
        try:
            bot_token, channel_id, webhook_url = self._get_events_target()
            arena_id = int(arena["arena_id"])
            stored_ref = str(arena.get("discord_message_id") or "").strip()

            next_wz = self.compute_next_scheduled_warzone() if str(status).lower() != "active" else None
            png_bytes: Optional[bytes] = None
            if include_image:
                drop_points: List[Dict[str, Any]] = []
                try:
                    arena_id_int = int(arena.get("arena_id") or 0)
                    if arena_id_int > 0:
                        with DatabaseConnector.get_connection(self.ssm_db_path) as conn:
                            conn.row_factory = sqlite3.Row
                            rows = conn.execute(
                                "SELECT x, y, z FROM warzone_drop_points WHERE arena_id = ? ORDER BY point_id ASC",
                                (arena_id_int,),
                            ).fetchall()
                            drop_points = [{"x": float(r["x"]), "y": float(r["y"]), "z": float(r["z"])} for r in rows]
                except Exception:
                    drop_points = []

                png_bytes = render_warzone_map_png(
                    area_name=str(arena.get("name") or "Warzone"),
                    sector_label=self.get_arena_sector(arena),
                    top_x=float(arena.get("top_x", 0.0)),
                    top_y=float(arena.get("top_y", 0.0)),
                    bottom_x=float(arena.get("bottom_x", 0.0)),
                    bottom_y=float(arena.get("bottom_y", 0.0)),
                    status=status,
                    drop_points=drop_points,
                    zoom_to_arena=True,
                )

            has_png = png_bytes is not None
            embed = self._build_discord_embed(
                arena,
                status=status,
                online_players=online_players,
                next_warzone=next_wz,
                include_image=has_png or (not include_image and bool(stored_ref)),
            )

            # Update existing message when present
            if stored_ref.startswith("bot:") and bot_token and channel_id:
                msg_id = stored_ref[4:]
                url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{msg_id}"
                headers = {"Authorization": f"Bot {bot_token}"}
                if png_bytes:
                    payload = {"embeds": [embed], "attachments": [{"id": 0, "filename": "warzone_map.png"}]}
                    res = requests.patch(
                        url,
                        headers=headers,
                        data={"payload_json": json.dumps(payload)},
                        files={"files[0]": ("warzone_map.png", png_bytes, "image/png")},
                        timeout=15,
                    )
                else:
                    res = requests.patch(url, headers=headers, json={"embeds": [embed]}, timeout=15)
                if res.status_code in (200, 201):
                    return stored_ref
                if res.status_code == 404:
                    stored_ref = ""
                else:
                    self.logger.warn(f"[WARZONE] Failed to PATCH bot message {msg_id}: {res.status_code} {res.text}")
                    return stored_ref

            elif stored_ref.startswith("wh:") and webhook_url:
                msg_id = stored_ref[3:]
                url = f"{webhook_url.split('?')[0]}/messages/{msg_id}"
                if png_bytes:
                    payload = {"embeds": [embed], "attachments": [{"id": 0, "filename": "warzone_map.png"}]}
                    res = requests.patch(
                        url,
                        data={"payload_json": json.dumps(payload)},
                        files={"files[0]": ("warzone_map.png", png_bytes, "image/png")},
                        timeout=15,
                    )
                else:
                    res = requests.patch(url, json={"embeds": [embed]}, timeout=15)
                if res.status_code in (200, 201):
                    return stored_ref
                if res.status_code == 404:
                    stored_ref = ""
                else:
                    self.logger.warn(f"[WARZONE] Failed to PATCH webhook message {msg_id}: {res.status_code} {res.text}")
                    return stored_ref

            # Create fresh message (if active or missing previous)
            if bot_token and channel_id:
                url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
                headers = {"Authorization": f"Bot {bot_token}"}
                if png_bytes:
                    payload = {"embeds": [embed]}
                    res = requests.post(
                        url,
                        headers=headers,
                        data={"payload_json": json.dumps(payload)},
                        files={"files[0]": ("warzone_map.png", png_bytes, "image/png")},
                        timeout=15,
                    )
                else:
                    res = requests.post(url, headers=headers, json={"embeds": [embed]}, timeout=15)
                if res.status_code in (200, 201):
                    msg_id = res.json().get("id")
                    if msg_id:
                        ref = f"bot:{msg_id}"
                        self._save_discord_message_id(arena_id, ref)
                        return ref
                self.logger.warn(f"[WARZONE] Bot POST card failed: {res.status_code} {res.text}")

            if webhook_url:
                base_wh = webhook_url.split("?")[0]
                post_url = f"{base_wh}?wait=true"
                if png_bytes:
                    payload = {"embeds": [embed]}
                    res = requests.post(
                        post_url,
                        data={"payload_json": json.dumps(payload)},
                        files={"files[0]": ("warzone_map.png", png_bytes, "image/png")},
                        timeout=15,
                    )
                else:
                    res = requests.post(post_url, json={"embeds": [embed]}, timeout=15)
                if res.status_code in (200, 201):
                    msg_id = res.json().get("id")
                    if msg_id:
                        ref = f"wh:{msg_id}"
                        self._save_discord_message_id(arena_id, ref)
                        return ref
                self.logger.warn(f"[WARZONE] Webhook POST card failed: {res.status_code} {res.text}")
        except Exception as e:
            self.logger.error(f"[WARZONE] Error posting/updating Discord card: {e}")
        return None

    def _save_discord_message_id(self, arena_id: int, ref: Optional[str]) -> None:
        try:
            with DatabaseConnector.get_connection(self.ssm_db_path, write_mode=True) as conn:
                conn.execute(
                    "UPDATE warzone_arenas SET discord_message_id = ? WHERE arena_id = ?",
                    (ref, int(arena_id)),
                )
                conn.commit()
        except Exception as e:
            self.logger.error(f"[WARZONE] Error saving discord_message_id: {e}")

    def _delete_discord_message(self, stored_ref: str) -> None:
        try:
            bot_token, channel_id, webhook_url = self._get_events_target()
            if stored_ref.startswith("bot:") and bot_token and channel_id:
                msg_id = stored_ref[4:]
                requests.delete(
                    f"https://discord.com/api/v10/channels/{channel_id}/messages/{msg_id}",
                    headers={"Authorization": f"Bot {bot_token}"},
                    timeout=10,
                )
            elif stored_ref.startswith("wh:") and webhook_url:
                msg_id = stored_ref[3:]
                requests.delete(f"{webhook_url.split('?')[0]}/messages/{msg_id}", timeout=10)
        except Exception as e:
            self.logger.error(f"[WARZONE] Error deleting Discord card: {e}")

    def _cleanup_old_discord_cards(self, exclude_arena_id: Optional[int] = None) -> None:
        try:
            for arena in self.list_arenas():
                aid = int(arena["arena_id"])
                if exclude_arena_id is not None and aid == exclude_arena_id:
                    continue
                msg_ref = str(arena.get("discord_message_id") or "").strip()
                if msg_ref and arena.get("status") != "active":
                    self._delete_discord_message(msg_ref)
                    self._save_discord_message_id(aid, None)
        except Exception as e:
            self.logger.error(f"[WARZONE] Error cleaning old Discord cards: {e}")
