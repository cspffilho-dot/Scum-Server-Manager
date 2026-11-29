"""
Blueprint: vehicles
"""
from core.database.connector import DatabaseConnector

from flask import Blueprint, jsonify, request, send_file, Response
from app.extensions import get_services
import traceback, os, time, json, hmac, queue, mimetypes, re
from uuid import uuid4
from functools import wraps
from core.auth.decorators import require_auth, require_admin
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional, Set, Tuple
import math
import sqlite3
from .helpers import _get_ssm_database_path, _get_scum_database_path, _ensure_sqlite_wal
from utils.scum_templates_sync import merge_vehicle_templates_from_scum_db, reset_scum_templates_db
from utils.sqlite_queue import submit_sqlite_write as _submit_sqlite_write
from utils.integration_helpers import (
    is_valid_vehicle_asset_signature as _is_valid_vehicle_asset_signature,
    make_signed_vehicle_asset_url as _make_signed_vehicle_asset_url
)

vehicles_bp = Blueprint('vehicles', __name__)

@vehicles_bp.route("/api/vehicles/catalog", methods=["GET"])
@require_auth
def vehicles_get_catalog():
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        ssm_db_path, error = _get_ssm_database_path()
        if error:
            return jsonify({"success": False, "error": error}), 500

        with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT
                    code,
                    setup,
                    display_name,
                    template_vehicle_entity_id,
                    price,
                    image_url
                FROM vehicle_catalog
                WHERE enabled = 1
                ORDER BY code ASC
                """
            )
            rows = cur.fetchall() or []

        items = []
        for row in rows:
            code, setup, display_name, template_vehicle_entity_id, price, image_url = row
            setup_s = "" if setup is None else str(setup)
            display_name_s = "" if display_name is None else str(display_name)
            name_s = display_name_s.strip() or setup_s.strip()
            image_url_s = "" if image_url is None else str(image_url)
            image_url_s = _make_signed_vehicle_asset_url(image_url_s) if image_url_s else ""
            items.append(
                {
                    "code": int(code),
                    "setup": setup_s,
                    "display_name": display_name_s,
                    "name": name_s,
                    "template_vehicle_entity_id": int(template_vehicle_entity_id),
                    "price": int(price or 0),
                    "image_url": image_url_s,
                }
            )

        return jsonify({"success": True, "data": {"items": items, "count": len(items)}})
    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_get_catalog: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/catalog", methods=["GET"])
@require_auth
@require_admin
def vehicles_admin_get_catalog():
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        ssm_db_path, error = _get_ssm_database_path()
        if error:
            return jsonify({"success": False, "error": error}), 500

        with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT
                    code,
                    setup,
                    display_name,
                    template_vehicle_entity_id,
                    price,
                    enabled,
                    image_url
                FROM vehicle_catalog
                ORDER BY code ASC
                """
            )
            rows = cur.fetchall() or []

        items = []
        for row in rows:
            code, setup, display_name, template_vehicle_entity_id, price, enabled, image_url = row
            setup_s = "" if setup is None else str(setup)
            display_name_s = "" if display_name is None else str(display_name)
            name_s = display_name_s.strip() or setup_s.strip()
            image_url_s = "" if image_url is None else str(image_url)
            image_url_s = _make_signed_vehicle_asset_url(image_url_s) if image_url_s else ""
            items.append(
                {
                    "code": int(code),
                    "setup": setup_s,
                    "display_name": display_name_s,
                    "name": name_s,
                    "template_vehicle_entity_id": int(template_vehicle_entity_id),
                    "price": int(price or 0),
                    "enabled": bool(int(enabled or 0)),
                    "image_url": image_url_s,
                }
            )

        return jsonify({"success": True, "data": {"items": items, "count": len(items)}})
    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_get_catalog: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/orders/retry", methods=["POST"])
@require_auth
@require_admin
def vehicles_admin_retry_orders():
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        ssm_db_path, error = _get_ssm_database_path()
        if error:
            return jsonify({"success": False, "error": error}), 500

        payload = request.get_json(force=True, silent=True) or {}
        order_id = (payload.get("order_id") or "").strip() or None
        error_code = (payload.get("error_code") or "").strip() or None

        limit_raw = payload.get("limit", 200)
        try:
            limit_i = int(limit_raw)
        except Exception:
            limit_i = 200
        if limit_i < 1:
            limit_i = 1
        if limit_i > 1000:
            limit_i = 1000

        with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
            if order_id:
                cur = conn.execute(
                    """
                    UPDATE vehicle_order
                    SET status = 'pending',
                        next_attempt_at = NULL,
                        locked_by = NULL,
                        locked_at = NULL,
                        updated_at = datetime('now')
                    WHERE order_id = ?
                      AND status = 'failed'
                    """,
                    (str(order_id),),
                )
                updated = int(cur.rowcount or 0)
                return jsonify({"success": True, "data": {"updated": updated}})

            if error_code:
                cur = conn.execute(
                    """
                    UPDATE vehicle_order
                    SET status = 'pending',
                        next_attempt_at = NULL,
                        locked_by = NULL,
                        locked_at = NULL,
                        updated_at = datetime('now')
                    WHERE order_id IN (
                        SELECT order_id
                        FROM vehicle_order
                        WHERE status = 'failed'
                          AND error_code = ?
                        ORDER BY datetime(updated_at) DESC
                        LIMIT ?
                    )
                    """,
                    (str(error_code), int(limit_i)),
                )
                updated = int(cur.rowcount or 0)
                return jsonify(
                    {
                        "success": True,
                        "data": {"updated": updated, "error_code": str(error_code)},
                    }
                )

            # default: retry any failed
            cur = conn.execute(
                """
                UPDATE vehicle_order
                SET status = 'pending',
                    next_attempt_at = NULL,
                    locked_by = NULL,
                    locked_at = NULL,
                    updated_at = datetime('now')
                WHERE order_id IN (
                    SELECT order_id
                    FROM vehicle_order
                    WHERE status = 'failed'
                    ORDER BY datetime(updated_at) DESC
                    LIMIT ?
                )
                """,
                (int(limit_i),),
            )
            updated = int(cur.rowcount or 0)
            return jsonify({"success": True, "data": {"updated": updated}})

    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_retry_orders: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/templates/sync", methods=["POST"])
@require_auth
@require_admin
def vehicles_admin_sync_templates():
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not server_manager:
            return (
                jsonify({"success": False, "error": "ServerManager not initialized"}),
                500,
            )

        payload = request.get_json(force=True, silent=True) or {}

        force = payload.get("force", False)
        force_b = False
        try:
            if isinstance(force, bool):
                force_b = bool(force)
            elif isinstance(force, (int, float)):
                force_b = bool(int(force))
            else:
                s = str(force).strip().lower()
                force_b = s in ("1", "true", "yes", "y", "on")
        except Exception:
            force_b = False

        service_running = False
        try:
            service_running = bool(server_manager._is_service_running())
        except Exception:
            service_running = False

        source_scum_db = str(payload.get("source_scum_db") or "").strip()
        if not source_scum_db or source_scum_db.strip().lower() in (
            "@config",
            "config",
            "default",
        ):
            try:
                if path_helper:
                    source_scum_db = str(path_helper.get_scum_db_path() or "").strip()
            except Exception:
                source_scum_db = ""

        ids_raw = payload.get("ids")
        if ids_raw is None:
            ids_raw = payload.get("template_vehicle_entity_ids")

        if not source_scum_db:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "source_scum_db is required (or use '@config' to use paths.scum_server.database)",
                    }
                ),
                400,
            )

        if not os.path.exists(source_scum_db):
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "source_scum_db not found",
                        "source_scum_db": source_scum_db,
                    }
                ),
                400,
            )

        if not isinstance(ids_raw, list) or not ids_raw:
            return (
                jsonify({"success": False, "error": "ids (list) is required"}),
                400,
            )

        ids: List[int] = []
        invalid: List[Any] = []
        for v in ids_raw:
            try:
                ids.append(int(v))
            except Exception:
                invalid.append(v)

        if not ids:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "No valid ids provided",
                        "invalid": invalid,
                    }
                ),
                400,
            )

        output_path = "data/templates/SCUM_TEMPLATES.db"
        snapshot_path = None
        used_snapshot = False

        try:
            if service_running and not force_b:
                try:
                    import uuid

                    os.makedirs("data/temp", exist_ok=True)
                    snapshot_path = os.path.join(
                        "data/temp",
                        f"SCUM.db.snapshot.{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.{uuid.uuid4().hex}.db",
                    )

                    # Create consistent snapshot via SQLite Online Backup API.
                    src = sqlite3.connect(source_scum_db, timeout=30.0)
                    try:
                        src.execute("PRAGMA busy_timeout = 30000")
                        dst = sqlite3.connect(snapshot_path, timeout=30.0)
                        try:
                            dst.execute("PRAGMA journal_mode = WAL")
                            src.backup(dst, pages=0, progress=None, sleep=0.05)
                            dst.commit()
                        finally:
                            try:
                                dst.close()
                            except Exception:
                                pass
                    finally:
                        try:
                            src.close()
                        except Exception:
                            pass

                    source_scum_db = snapshot_path
                    used_snapshot = True
                except Exception as snap_e:
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": "Failed to create SCUM.db snapshot while server is running",
                                "code": "SCUMDB_SNAPSHOT_FAILED",
                                "details": str(snap_e),
                            }
                        ),
                        500,
                    )

            report = merge_vehicle_templates_from_scum_db(
                source_scum_db=source_scum_db,
                output_templates_db=output_path,
                template_vehicle_entity_ids=ids,
            )

            name_by_template_id: Dict[int, str] = {}
            try:
                synced_ids_for_name = [int(x) for x in (report.get("synced") or []) if x is not None]
            except Exception:
                synced_ids_for_name = []
            try:
                if synced_ids_for_name and os.path.exists(output_path):
                    with sqlite3.connect(os.path.abspath(output_path), timeout=10.0) as tconn:
                        tconn.execute("PRAGMA busy_timeout = 10000")
                        cols = []
                        try:
                            cols = [str(r[1]) for r in (tconn.execute("PRAGMA table_info('entity')").fetchall() or [])]
                        except Exception:
                            cols = []

                        idx_by_lower = {c.lower(): i for i, c in enumerate(cols)}
                        candidate_cols = [
                            "setup",
                            "display_name",
                            "name",
                            "class",
                            "class_name",
                            "entity_name",
                            "blueprint",
                        ]
                        candidate_idxs = [
                            idx_by_lower[c.lower()]
                            for c in candidate_cols
                            if c.lower() in idx_by_lower
                        ]

                        for tid_i in synced_ids_for_name:
                            try:
                                row = tconn.execute("SELECT * FROM entity WHERE id=?", (int(tid_i),)).fetchone()
                            except Exception:
                                row = None
                            if not row:
                                continue

                            resolved = ""
                            for idx in candidate_idxs:
                                try:
                                    v = row[idx]
                                except Exception:
                                    v = None
                                v_s = "" if v is None else str(v).strip()
                                if v_s:
                                    resolved = v_s
                                    break

                            if not resolved:
                                # Fallback heuristic: SCUM entity.setup is often around index 2
                                try:
                                    v = row[2]
                                except Exception:
                                    v = None
                                resolved = "" if v is None else str(v).strip()

                            if resolved:
                                name_by_template_id[int(tid_i)] = str(resolved)
            except Exception:
                name_by_template_id = {}

            catalog_report = None
            try:
                synced_ids = list(report.get("synced") or [])
                if synced_ids:
                    ssm_db_path, error = _get_ssm_database_path()
                    if error:
                        return jsonify({"success": False, "error": error}), 500

                    _ensure_sqlite_wal(ssm_db_path)

                    with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
                        conn.execute("PRAGMA busy_timeout = 30000")

                        tables = set(
                            [
                                r[0]
                                for r in (
                                    conn.execute(
                                        "SELECT name FROM sqlite_master WHERE type='table'"
                                    ).fetchall()
                                    or []
                                )
                            ]
                        )

                        inserted = 0
                        skipped = 0

                        if "vehicle_catalog" not in tables:
                            skipped = len(synced_ids)
                        else:
                            next_code = 1
                            try:
                                row = conn.execute(
                                    "SELECT COALESCE(MAX(code), 0) + 1 FROM vehicle_catalog"
                                ).fetchone()
                                if row and row[0] is not None:
                                    next_code = int(row[0])
                            except Exception:
                                next_code = 1

                            for tid in synced_ids:
                                try:
                                    tid_i = int(tid)
                                except Exception:
                                    continue

                                resolved_name = str(name_by_template_id.get(int(tid_i), "") or "").strip()
                                default_s = str(tid_i)
                                setup_s = resolved_name or default_s
                                display_s = resolved_name or default_s

                                try:
                                    r = conn.execute(
                                        "SELECT code, setup, display_name FROM vehicle_catalog WHERE template_vehicle_entity_id=? LIMIT 1",
                                        (int(tid_i),),
                                    ).fetchone()
                                    if r:
                                        code_existing = r[0]
                                        setup_existing = "" if r[1] is None else str(r[1]).strip()
                                        display_existing = "" if r[2] is None else str(r[2]).strip()

                                        # Only fill if still defaulted or empty (do not overwrite admin customization)
                                        need_setup = (not setup_existing) or (setup_existing == default_s)
                                        need_display = (not display_existing) or (display_existing == default_s)
                                        if (need_setup or need_display) and resolved_name:
                                            conn.execute(
                                                """
                                                UPDATE vehicle_catalog
                                                SET setup = CASE WHEN ? THEN ? ELSE setup END,
                                                    display_name = CASE WHEN ? THEN ? ELSE display_name END,
                                                    updated_at = datetime('now')
                                                WHERE code = ?
                                                """,
                                                (
                                                    1 if need_setup else 0,
                                                    str(setup_s),
                                                    1 if need_display else 0,
                                                    str(display_s),
                                                    int(code_existing),
                                                ),
                                            )
                                        skipped += 1
                                        continue
                                except Exception:
                                    pass

                                code_i = int(next_code)
                                next_code += 1
                                conn.execute(
                                    """
                                    INSERT INTO vehicle_catalog(
                                        code,
                                        setup,
                                        display_name,
                                        template_vehicle_entity_id,
                                        price,
                                        enabled,
                                        created_at,
                                        updated_at
                                    )
                                    VALUES(?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                                    """,
                                    (
                                        int(code_i),
                                        str(setup_s),
                                        str(display_s),
                                        int(tid_i),
                                        int(0),
                                        int(0),
                                    ),
                                )
                                inserted += 1

                        conn.commit()

                    catalog_report = {
                        "ssm_db_path": ssm_db_path,
                        "inserted": int(inserted),
                        "skipped": int(skipped),
                    }
            except Exception as ce:
                catalog_report = {"error": str(ce)}

            return jsonify(
                {
                    "success": True,
                    "data": {
                        "report": report,
                        "invalid": invalid,
                        "catalog": catalog_report,
                        "diagnostics": {
                            "service_running": bool(service_running),
                            "used_snapshot": bool(used_snapshot),
                        },
                    },
                }
            )
        finally:
            if snapshot_path:
                try:
                    os.remove(snapshot_path)
                except Exception:
                    pass
                try:
                    for suffix in ("-wal", "-shm"):
                        p = f"{snapshot_path}{suffix}"
                        if os.path.exists(p):
                            try:
                                os.remove(p)
                            except Exception:
                                pass
                except Exception:
                    pass
    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_sync_templates: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/templates/reset", methods=["POST"])
@require_auth
@require_admin
def vehicles_admin_reset_templates_db():
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not server_manager:
            return (
                jsonify({"success": False, "error": "ServerManager not initialized"}),
                500,
            )

        payload = request.get_json(force=True, silent=True) or {}
        force = payload.get("force", False)
        force_b = False
        try:
            if isinstance(force, bool):
                force_b = bool(force)
            elif isinstance(force, (int, float)):
                force_b = bool(int(force))
            else:
                s = str(force).strip().lower()
                force_b = s in ("1", "true", "yes", "y", "on")
        except Exception:
            force_b = False

        if server_manager._is_service_running() and not force_b:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "SCUMServer is running. Stop the server before resetting templates DB.",
                        "code": "SERVER_RUNNING",
                        "diagnostics": {
                            "received_payload_keys": sorted(list(payload.keys())),
                            "received_force": payload.get("force", None),
                            "interpreted_force": bool(force_b),
                            "hint": "Send JSON body: {\"force\": true} to bypass this block (endpoint only touches SCUM_TEMPLATES.db / SSM.db).",
                        },
                    }
                ),
                409,
            )

        make_backup = payload.get("make_backup", True)
        make_backup_b = True
        try:
            if isinstance(make_backup, bool):
                make_backup_b = bool(make_backup)
            elif isinstance(make_backup, (int, float)):
                make_backup_b = bool(int(make_backup))
            else:
                s = str(make_backup).strip().lower()
                make_backup_b = s in ("1", "true", "yes", "y", "on")
        except Exception:
            make_backup_b = True

        templates_path = "data/templates/SCUM_TEMPLATES.db"
        report = reset_scum_templates_db(
            templates_db_path=templates_path,
            make_backup=make_backup_b,
        )

        reset_catalog = payload.get("reset_catalog", True)
        reset_orders = payload.get("reset_orders", True)

        def _as_bool(v, default: bool = False) -> bool:
            if v is None:
                return default
            if isinstance(v, bool):
                return bool(v)
            if isinstance(v, (int, float)):
                return bool(int(v))
            s = str(v).strip().lower()
            if s in ("1", "true", "yes", "y", "on"):
                return True
            if s in ("0", "false", "no", "n", "off"):
                return False
            return default

        reset_catalog_b = _as_bool(reset_catalog, default=True)
        reset_orders_b = _as_bool(reset_orders, default=True)

        ssm_report = None
        if reset_catalog_b or reset_orders_b:
            ssm_db_path, error = _get_ssm_database_path()
            if error:
                return jsonify({"success": False, "error": error}), 500

            _ensure_sqlite_wal(ssm_db_path)

            with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
                conn.execute("PRAGMA busy_timeout = 30000")
                tables = set(
                    [
                        r[0]
                        for r in (
                            conn.execute(
                                "SELECT name FROM sqlite_master WHERE type='table'"
                            ).fetchall()
                            or []
                        )
                    ]
                )

                deleted: Dict[str, int] = {}
                if reset_catalog_b and "vehicle_catalog" in tables:
                    cur = conn.execute("DELETE FROM vehicle_catalog")
                    deleted["vehicle_catalog"] = int(cur.rowcount or 0)
                if reset_orders_b and "vehicle_order" in tables:
                    cur = conn.execute("DELETE FROM vehicle_order")
                    deleted["vehicle_order"] = int(cur.rowcount or 0)

                conn.commit()
                ssm_report = {
                    "ssm_db_path": ssm_db_path,
                    "deleted_rows": deleted,
                }

        return jsonify({"success": True, "data": {"report": report, "ssm": ssm_report}})

    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_reset_templates_db: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/catalog/<int:code>", methods=["PATCH"])
@require_auth
@require_admin
def vehicles_admin_patch_catalog_item(code: int):
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        ssm_db_path, error = _get_ssm_database_path()
        if error:
            return jsonify({"success": False, "error": error}), 500

        _ensure_sqlite_wal(ssm_db_path)

        payload = request.get_json(force=True, silent=True) or {}

        def _as_bool(v):
            if v is None:
                return None
            if isinstance(v, bool):
                return bool(v)
            if isinstance(v, (int, float)):
                return bool(int(v))
            s = str(v).strip().lower()
            if s in ("1", "true", "yes", "y", "on"):
                return True
            if s in ("0", "false", "no", "n", "off"):
                return False
            raise ValueError("invalid boolean")

        display_name = payload.get("display_name", None)
        price = payload.get("price", None)
        enabled = payload.get("enabled", None)

        if display_name is not None:
            display_name = str(display_name)

        if price is not None:
            price = int(price)
            if price < 0:
                return jsonify({"success": False, "error": "price must be >= 0"}), 400

        if enabled is not None:
            enabled = 1 if _as_bool(enabled) else 0

        if display_name is None and price is None and enabled is None:
            return jsonify({"success": False, "error": "NO_CHANGES"}), 400

        def _write_txn():
            with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
                conn.execute("PRAGMA busy_timeout = 30000")
                cur = conn.execute(
                    "SELECT code FROM vehicle_catalog WHERE code = ?",
                    (int(code),),
                )
                if not cur.fetchone():
                    conn.rollback()
                    return None

                if display_name is not None:
                    conn.execute(
                        "UPDATE vehicle_catalog SET display_name = ?, updated_at = datetime('now') WHERE code = ?",
                        (display_name, int(code)),
                    )
                if price is not None:
                    conn.execute(
                        "UPDATE vehicle_catalog SET price = ?, updated_at = datetime('now') WHERE code = ?",
                        (int(price), int(code)),
                    )
                if enabled is not None:
                    conn.execute(
                        "UPDATE vehicle_catalog SET enabled = ?, updated_at = datetime('now') WHERE code = ?",
                        (int(enabled), int(code)),
                    )

                cur2 = conn.execute(
                    """
                    SELECT
                        code,
                        setup,
                        display_name,
                        template_vehicle_entity_id,
                        price,
                        enabled,
                        image_url
                    FROM vehicle_catalog
                    WHERE code = ?
                    """,
                    (int(code),),
                )
                row = cur2.fetchone()
                conn.commit()
                return row

        try:
            row = _submit_sqlite_write(_write_txn, timeout_seconds=20.0)
        except queue.Empty:
            return jsonify({"success": False, "error": "DATABASE_BUSY"}), 503
        except sqlite3.OperationalError as oe:
            msg = str(oe or "").lower()
            if "database is locked" in msg or "database locked" in msg:
                return jsonify({"success": False, "error": "DATABASE_BUSY"}), 503
            raise

        if not row:
            return jsonify({"success": False, "error": "CATALOG_ITEM_NOT_FOUND"}), 404

        code_v, setup, display_name, template_vehicle_entity_id, price_v, enabled_v, image_url = row
        setup_s = "" if setup is None else str(setup)
        display_name_s = "" if display_name is None else str(display_name)
        name_s = display_name_s.strip() or setup_s.strip()
        image_url_s = "" if image_url is None else str(image_url)
        image_url_s = _make_signed_vehicle_asset_url(image_url_s) if image_url_s else ""
        item = {
            "code": int(code_v),
            "setup": setup_s,
            "display_name": display_name_s,
            "name": name_s,
            "template_vehicle_entity_id": int(template_vehicle_entity_id),
            "price": int(price_v or 0),
            "enabled": bool(int(enabled_v or 0)),
            "image_url": image_url_s,
        }

        return jsonify({"success": True, "data": {"item": item}})

    except ValueError as e:
        # invalid boolean
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_patch_catalog_item: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/admin/catalog/<int:code>/image", methods=["POST"])
@require_auth
@require_admin
def vehicles_admin_upload_catalog_image(code: int):
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        ssm_db_path, error = _get_ssm_database_path()
        if error:
            return jsonify({"success": False, "error": error}), 500

        file = None
        try:
            file = request.files.get("file")
        except Exception:
            file = None
        if not file or not getattr(file, "filename", ""):
            return jsonify({"success": False, "error": "file is required"}), 400

        filename = secure_filename(str(file.filename))
        ext = os.path.splitext(filename)[1].lower().strip()
        if ext not in (".png", ".jpg", ".jpeg", ".webp"):
            return jsonify({"success": False, "error": "INVALID_FILE_TYPE"}), 400

        # limit: 5 MB
        try:
            file.stream.seek(0, os.SEEK_END)
            size = int(file.stream.tell() or 0)
            file.stream.seek(0)
            if size <= 0:
                return jsonify({"success": False, "error": "EMPTY_FILE"}), 400
            if size > 5 * 1024 * 1024:
                return jsonify({"success": False, "error": "FILE_TOO_LARGE"}), 413
        except Exception:
            pass

        out_dir = os.path.join("data", "imagens", "vehicle")
        os.makedirs(out_dir, exist_ok=True)
        out_name = f"vehicle_{int(code)}_{uuid4().hex}{ext}"
        out_path = os.path.join(out_dir, out_name)
        file.save(out_path)

        image_url = f"/api/vehicles/assets/{out_name}"

        _ensure_sqlite_wal(ssm_db_path)

        def _write_txn():
            with DatabaseConnector.get_connection(ssm_db_path, timeout=30.0, write_mode=True) as conn:
                conn.execute("PRAGMA busy_timeout = 30000")
                cur = conn.execute(
                    "SELECT code FROM vehicle_catalog WHERE code=?",
                    (int(code),),
                )
                if not cur.fetchone():
                    conn.rollback()
                    return None

                # Ensure image_url column exists (if db was created before migration ran)
                cur2 = conn.execute("PRAGMA table_info('vehicle_catalog')")
                cols = {str(r[1]) for r in (cur2.fetchall() or [])}
                if "image_url" not in cols:
                    try:
                        conn.execute("ALTER TABLE vehicle_catalog ADD COLUMN image_url TEXT")
                    except Exception:
                        pass

                conn.execute(
                    "UPDATE vehicle_catalog SET image_url = ?, updated_at = datetime('now') WHERE code = ?",
                    (str(image_url), int(code)),
                )
                row = conn.execute(
                    "SELECT code, image_url FROM vehicle_catalog WHERE code=?",
                    (int(code),),
                ).fetchone()
                conn.commit()
                return row

        try:
            row = _submit_sqlite_write(_write_txn, timeout_seconds=20.0)
        except queue.Empty:
            return jsonify({"success": False, "error": "DATABASE_BUSY"}), 503
        except sqlite3.OperationalError as oe:
            msg = str(oe or "").lower()
            if "database is locked" in msg or "database locked" in msg:
                return jsonify({"success": False, "error": "DATABASE_BUSY"}), 503
            raise

        if not row:
            return jsonify({"success": False, "error": "CATALOG_ITEM_NOT_FOUND"}), 404

        image_url_signed = _make_signed_vehicle_asset_url(str(row[1] or ""))

        return jsonify(
            {
                "success": True,
                "data": {
                    "code": int(row[0]),
                    "image_url": image_url_signed,
                },
            }
        )

    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_admin_upload_catalog_image: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/assets/<path:filename>", methods=["GET"])
def vehicles_get_asset(filename: str):
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        filename = str(filename or "").strip()
        if not filename or filename != os.path.basename(filename):
            return jsonify({"success": False, "error": "INVALID_FILENAME"}), 400

        # Allow access either via Authorization: Bearer <JWT> OR via signed querystring (?exp=...&sig=...)
        authorized = False
        try:
            auth_header = request.headers.get("Authorization", "")
            token = None
            if auth_header.startswith("Bearer "):
                token = auth_header.split(" ", 1)[1].strip()
            if token and auth_manager and hasattr(auth_manager, "validate_token"):
                user = auth_manager.validate_token(token)
                if user:
                    authorized = True
        except Exception:
            authorized = False

        if not authorized:
            exp_raw = request.args.get("exp", "")
            sig = request.args.get("sig", "")
            try:
                exp_i = int(str(exp_raw).strip())
            except Exception:
                exp_i = 0

            now = int(time.time())
            if exp_i and exp_i >= now:
                if _is_valid_vehicle_asset_signature(filename, exp_i, str(sig or "")):
                    authorized = True

        if not authorized:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Authentication required",
                        "code": "AUTH_REQUIRED",
                    }
                ),
                401,
            )

        base_dir = os.path.join("data", "imagens", "vehicle")
        file_path = os.path.join(base_dir, filename)
        if not os.path.exists(file_path):
            return jsonify({"success": False, "error": "NOT_FOUND"}), 404

        mime, _ = mimetypes.guess_type(file_path)
        return send_file(file_path, mimetype=mime or "application/octet-stream")
    except Exception as e:
        if logger:
            logger.error(f"Erro em vehicles_get_asset: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/ownership/history", methods=["GET"])
def get_vehicle_ownership_history():
    """Obter histórico de propriedade de veículos com filtros e paginação"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not log_processor:
            return (
                jsonify({"success": False, "error": "LogProcessor não inicializado"}),
                500,
            )

        # Obter parâmetros de query
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
        steam_id = request.args.get("steam_id")
        vehicle_class = request.args.get("vehicle_class")
        ownership_type = request.args.get("ownership_type")

        # Validar limit
        if limit < 1 or limit > 1000:
            limit = 50
        if offset < 0:
            offset = 0

        # Construir query com filtros
        db_path = log_processor.db_manager.db_path
        with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
            conn.row_factory = sqlite3.Row

            where_conditions = []
            params = []

            if steam_id:
                where_conditions.append("steam_id = ?")
                params.append(steam_id)

            if vehicle_class:
                where_conditions.append("vehicle_class = ?")
                params.append(vehicle_class)

            if ownership_type:
                where_conditions.append("ownership_type = ?")
                params.append(ownership_type)

            where_clause = (
                "WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            )

            # Query para contar total
            count_query = f"SELECT COUNT(*) as total FROM vehicle_ownership_history {where_clause}"
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()["total"]

            # Query para obter dados
            query = f"""
                SELECT * FROM vehicle_ownership_history 
                {where_clause}
                ORDER BY timestamp DESC 
                LIMIT ? OFFSET ?
            """
            params.extend([limit, offset])
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            vehicles = [dict(row) for row in rows]

        return jsonify(
            {
                "success": True,
                "data": {
                    "vehicles": vehicles,
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "count": len(vehicles),
                },
                "timestamp": time.time(),
            }
        )

    except Exception as e:
        logger.error(f"Erro ao obter histórico de veículos: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/ownership/current", methods=["GET"])
def get_vehicle_ownership_current():
    """Obter propriedade atual de veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not log_processor:
            return (
                jsonify({"success": False, "error": "LogProcessor não inicializado"}),
                500,
            )

        # Obter parâmetros de query (filtros opcionais)
        steam_id = request.args.get("steam_id")
        vehicle_class = request.args.get("vehicle_class")

        # Construir query com filtros
        db_path = log_processor.db_manager.db_path
        with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
            conn.row_factory = sqlite3.Row

            where_conditions = []
            params = []

            if steam_id:
                where_conditions.append("steam_id = ?")
                params.append(steam_id)

            if vehicle_class:
                where_conditions.append("vehicle_class = ?")
                params.append(vehicle_class)

            where_clause = (
                "WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            )

            query = f"""
                SELECT * FROM vehicle_current_ownership 
                {where_clause}
                ORDER BY last_ownership_change DESC
            """
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            vehicles = [dict(row) for row in rows]

        return jsonify(
            {
                "success": True,
                "data": {"vehicles": vehicles, "count": len(vehicles)},
                "timestamp": time.time(),
            }
        )

    except Exception as e:
        logger.error(f"Erro ao obter propriedade atual de veículos: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/stats", methods=["GET"])
def get_vehicle_stats():
    """Obter estatísticas de veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not log_processor:
            return (
                jsonify({"success": False, "error": "LogProcessor não inicializado"}),
                500,
            )

        # Usar método do DatabaseManager
        stats = log_processor.db_manager.get_vehicle_stats()

        # Melhorar estatísticas com contagem de veículos funcionais
        db_path = log_processor.db_manager.db_path
        with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
            # Contar veículos funcionais vs não funcionais
            cursor = conn.execute(
                """
                SELECT 
                    COUNT(CASE WHEN is_vehicle_functional = 1 THEN 1 END) as functional,
                    COUNT(CASE WHEN is_vehicle_functional = 0 THEN 1 END) as non_functional
                FROM vehicle_current_ownership
            """
            )
            result = cursor.fetchone()
            functional_count = result[0] if result else 0
            non_functional_count = result[1] if result else 0

        # Combinar estatísticas
        enhanced_stats = {
            **stats,
            "functional_vehicles": functional_count,
            "non_functional_vehicles": non_functional_count,
        }

        return jsonify(
            {"success": True, "data": enhanced_stats, "timestamp": time.time()}
        )

    except Exception as e:
        logger.error(f"Erro ao obter estatísticas de veículos: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/verification/status", methods=["GET"])
def get_vehicle_verification_status():
    """Obter status do serviço de verificação de veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if vehicle_verification_service is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "VehicleVerificationService não inicializado",
                    }
                ),
                500,
            )

        status = vehicle_verification_service.get_status()

        return jsonify({"success": True, "data": status, "timestamp": time.time()})

    except Exception as e:
        logger.error(f"Erro ao obter status do serviço de verificação: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/verification/start", methods=["POST"])
def start_vehicle_verification():
    """Iniciar serviço de verificação de veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if vehicle_verification_service is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "VehicleVerificationService não inicializado",
                    }
                ),
                500,
            )

        result = vehicle_verification_service.start()

        status_code = 200 if result.get("success") else 400

        return jsonify(result), status_code

    except Exception as e:
        logger.error(f"Erro ao iniciar serviço de verificação: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/verification/stop", methods=["POST"])
def stop_vehicle_verification():
    """Parar serviço de verificação de veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if vehicle_verification_service is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "VehicleVerificationService não inicializado",
                    }
                ),
                500,
            )

        result = vehicle_verification_service.stop()

        status_code = 200 if result.get("success") else 400

        return jsonify(result), status_code

    except Exception as e:
        logger.error(f"Erro ao parar serviço de verificação: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/verification/run-now", methods=["POST"])
def run_vehicle_verification_now():
    """Executar verificação de veículos manualmente (fora do agendamento)"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if vehicle_verification_service is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "VehicleVerificationService não inicializado",
                    }
                ),
                500,
            )

        result = vehicle_verification_service.run_verification_now()

        status_code = 200 if result.get("success") else 500

        return jsonify(result), status_code

    except Exception as e:
        logger.error(f"Erro ao executar verificação manual: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


_SQLITE_UTC_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?$")


def _normalize_utc_timestamp(value: Any) -> Any:
    """Converte timestamp UTC do SQLite ('YYYY-MM-DD HH:MM:SS' ou ISO sem TZ) para ISO-8601 com 'Z'."""
    if isinstance(value, str):
        text = value.strip()
        if _SQLITE_UTC_TS_RE.match(text):
            return text.replace(" ", "T", 1) + "Z"
    return value


def _sync_and_enrich_vehicle_locations(
    vehicles: List[Dict[str, Any]],
    log_processor: Any,
    db_path: str,
    logger: Any = None,
) -> None:
    """
    Atualiza sob demanda (Ideia 2) a localização atual (current_location_x/y/z)
    dos veículos ativos via tabela entity do SCUM.db e aplica fallback para
    veículos inativos/desaparecidos/destruídos sem sobrescrever a Loc. tranca (location_x/y/z).
    """
    if not vehicles:
        return

    move_threshold = 100.0
    active_ids = sorted(
        {
            int(v["vehicle_entity_id"])
            for v in vehicles
            if v.get("vehicle_entity_id") is not None and int(v.get("status", 0) or 0) == 0
        }
    )

    live_locations: Dict[int, Dict[str, Any]] = {}
    vehicle_processor = getattr(log_processor, "vehicle_processor", None)
    db_manager = getattr(log_processor, "db_manager", None)

    if active_ids and vehicle_processor and hasattr(
        vehicle_processor, "get_vehicles_live_locations_batch"
    ):
        try:
            live_locations = vehicle_processor.get_vehicles_live_locations_batch(
                active_ids, strict_readonly=True
            )
        except Exception as err:
            if logger:
                logger.warn(f"Falha ao consultar localização ao vivo dos veículos: {err}")

    if live_locations:
        now_iso = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        for v in vehicles:
            vid = v.get("vehicle_entity_id")
            if vid is None:
                continue
            live = live_locations.get(int(vid))
            if not live:
                continue
            if (
                live.get("location_x") is not None
                and live.get("location_y") is not None
                and live.get("location_z") is not None
            ):
                prev_x = v.get("current_location_x")
                prev_y = v.get("current_location_y")
                prev_z = v.get("current_location_z")
                new_x = float(live["location_x"])
                new_y = float(live["location_y"])
                new_z = float(live["location_z"])
                is_zero_origin = abs(new_x) < 1e-6 and abs(new_y) < 1e-6 and abs(new_z) < 1e-6
                moved = (
                    not is_zero_origin
                    and (
                        prev_x is None
                        or prev_y is None
                        or prev_z is None
                        or abs(float(prev_x) - new_x) > move_threshold
                        or abs(float(prev_y) - new_y) > move_threshold
                        or abs(float(prev_z) - new_z) > move_threshold
                    )
                )
                if moved:
                    v["current_location_x"] = live["location_x"]
                    v["current_location_y"] = live["location_y"]
                    v["current_location_z"] = live["location_z"]
                    v["current_location_updated_at"] = now_iso
            if live.get("is_vehicle_functional") is not None:
                v["is_vehicle_functional"] = live["is_vehicle_functional"]

        if db_manager and hasattr(db_manager, "update_vehicles_locations_batch"):
            try:
                db_manager.update_vehicles_locations_batch(live_locations)
            except Exception as err:
                if logger:
                    logger.warn(f"Falha ao persistir localização atual dos veículos: {err}")

    # Fallback para veículos inativos/desaparecidos/destruídos que ainda não têm current_location
    missing_inactive_ids = sorted(
        {
            int(v["vehicle_entity_id"])
            for v in vehicles
            if v.get("vehicle_entity_id") is not None
            and int(v.get("status", 0) or 0) in (1, 2, 3)
            and (v.get("current_location_x") is None or v.get("current_location_y") is None)
        }
    )
    if missing_inactive_ids:
        try:
            fallback_locations: Dict[int, Dict[str, Any]] = {}
            placeholders = ",".join(["?" for _ in missing_inactive_ids])
            with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    f"""
                    SELECT vehicle_id, location_x, location_y, location_z, timestamp
                    FROM vehicle_destruction_events
                    WHERE vehicle_id IN ({placeholders})
                      AND location_x IS NOT NULL
                      AND location_y IS NOT NULL
                      AND NOT (ABS(location_x) < 1e-6 AND ABS(location_y) < 1e-6 AND ABS(COALESCE(location_z, 0.0)) < 1e-6)
                    ORDER BY timestamp DESC, id DESC
                    """,
                    missing_inactive_ids,
                ).fetchall()
                for row in rows:
                    vid = int(row["vehicle_id"])
                    if vid not in fallback_locations:
                        fallback_locations[vid] = {
                            "location_x": row["location_x"],
                            "location_y": row["location_y"],
                            "location_z": row["location_z"],
                            "timestamp": row["timestamp"],
                        }

            if fallback_locations:
                for v in vehicles:
                    vid = v.get("vehicle_entity_id")
                    if vid is None or int(v.get("status", 0) or 0) not in (1, 2, 3):
                        continue
                    if v.get("current_location_x") is not None and v.get("current_location_y") is not None:
                        continue
                    fb = fallback_locations.get(int(vid))
                    if fb:
                        v["current_location_x"] = fb["location_x"]
                        v["current_location_y"] = fb["location_y"]
                        v["current_location_z"] = fb["location_z"]
                        v["current_location_updated_at"] = fb.get("timestamp")
                if db_manager and hasattr(db_manager, "update_vehicles_locations_batch"):
                    try:
                        db_manager.update_vehicles_locations_batch(fallback_locations)
                    except Exception as err:
                        if logger:
                            logger.warn(f"Falha ao persistir fallback de veículos: {err}")
        except Exception as err:
            if logger:
                logger.warn(f"Falha ao buscar fallback de vehicle_destruction_events: {err}")

    for v in vehicles:
        if "current_location_updated_at" in v:
            v["current_location_updated_at"] = _normalize_utc_timestamp(
                v.get("current_location_updated_at")
            )


@vehicles_bp.route("/api/vehicles/player/<steam_id>/by-status", methods=["GET"])
def get_player_vehicles_by_status(steam_id: str):
    """Listar veículos de um player específico agrupados por status ou filtrados"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not log_processor:
            return (
                jsonify({"success": False, "error": "LogProcessor não inicializado"}),
                500,
            )

        # Obter parâmetros de query
        status_param = request.args.get("status")

        # Processar filtro de status
        status_filter = None
        if status_param:
            try:
                # Suporta múltiplos status separados por vírgula (ex: "0,1")
                status_list = [
                    int(s.strip()) for s in status_param.split(",") if s.strip()
                ]
                if status_list:
                    status_filter = status_list
            except ValueError:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "Parâmetro 'status' inválido. Use valores: 0 (Ativo), 1 (Inativo), 2 (Desaparecido), 3 (Destruído) ou múltiplos separados por vírgula",
                        }
                    ),
                    400,
                )

        # Construir query com filtros
        db_path = log_processor.db_manager.db_path
        with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
            conn.row_factory = sqlite3.Row

            # Buscar informações do player (primeiro veículo para pegar nome)
            cursor = conn.execute(
                """
                SELECT DISTINCT player_name, player_id 
                FROM vehicle_current_ownership 
                WHERE steam_id = ? 
                LIMIT 1
            """,
                (steam_id,),
            )
            player_info = cursor.fetchone()

            if not player_info:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": f"Player com Steam ID {steam_id} não encontrado ou não possui veículos",
                        }
                    ),
                    404,
                )

            # Construir condições WHERE
            where_conditions = ["steam_id = ?"]
            params = [steam_id]

            if status_filter:
                if len(status_filter) == 1:
                    where_conditions.append("status = ?")
                    params.append(status_filter[0])
                else:
                    placeholders = ",".join(["?" for _ in status_filter])
                    where_conditions.append(f"status IN ({placeholders})")
                    params.extend(status_filter)

            where_clause = "WHERE " + " AND ".join(where_conditions)

            # Query para contar total
            count_query = f"SELECT COUNT(*) as total FROM vehicle_current_ownership {where_clause}"
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()["total"]

            # Query para obter dados
            query = f"""
                SELECT * FROM vehicle_current_ownership 
                {where_clause}
                ORDER BY status ASC, last_ownership_change DESC
            """
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()

            vehicles = [dict(row) for row in rows]

        # Ideia 2: atualizar localização atual sob demanda ao abrir aba do jogador
        _sync_and_enrich_vehicle_locations(vehicles, log_processor, db_path, logger=logger)

        # Mapear status para texto legível
        status_map = {0: "Ativo", 1: "Inativo", 2: "Desaparecido", 3: "Destruído"}

        # Função para formatar nome do veículo (remover prefixos)
        def format_vehicle_name(vehicle_class):
            if not vehicle_class:
                return "Desconhecido"
            # Remover prefixos comuns
            name = (
                vehicle_class.replace("BPC_", "").replace("BP_", "").replace("_ES", "")
            )
            return name

        # Processar veículos e adicionar campos formatados
        for vehicle in vehicles:
            vehicle["status_text"] = status_map.get(
                vehicle["status"], f"Desconhecido ({vehicle['status']})"
            )
            vehicle["vehicle_class_display"] = format_vehicle_name(
                vehicle.get("vehicle_class")
            )

        # Se não há filtro de status, agrupar por status
        if not status_filter:
            vehicles_by_status = {"0": [], "1": [], "2": [], "3": []}
            summary_by_status = {"0": 0, "1": 0, "2": 0, "3": 0}

            for vehicle in vehicles:
                status_key = str(vehicle["status"])
                vehicles_by_status[status_key].append(vehicle)
                summary_by_status[status_key] = summary_by_status.get(status_key, 0) + 1

            # Remover status vazios
            vehicles_by_status = {k: v for k, v in vehicles_by_status.items() if v}

            response_data = {
                "steam_id": steam_id,
                "player_name": player_info["player_name"],
                "player_id": player_info["player_id"],
                "summary": {"total_vehicles": total, "by_status": summary_by_status},
                "vehicles_by_status": vehicles_by_status,
            }
        else:
            # Com filtro, retornar lista simples
            response_data = {
                "steam_id": steam_id,
                "player_name": player_info["player_name"],
                "player_id": player_info["player_id"],
                "summary": {
                    "total_vehicles": total,
                    "filtered_status": status_filter,
                    "count": len(vehicles),
                },
                "vehicles": vehicles,
            }

        return jsonify(
            {"success": True, "data": response_data, "timestamp": time.time()}
        )

    except Exception as e:
        logger.error(f"Erro ao obter veículos do player {steam_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/players", methods=["GET"])
def get_all_players_vehicles():
    """Listar todos os players e seus veículos"""
    services = get_services()
    logger = getattr(services, 'logger', None)
    auth_manager = getattr(services, 'auth_manager', None)
    config = getattr(services, 'config', {})
    path_helper = getattr(services, 'path_helper', None)
    server_manager = getattr(services, 'server_manager', None)
    shop_service = getattr(services, 'shop_service', None)
    wallet_service = getattr(services, 'wallet_service', None)
    shop_delivery_service = getattr(services, 'shop_delivery_service', None)
    rewards_service = getattr(services, 'rewards_service', None)
    discord_bot_service = getattr(services, 'discord_bot_service', None)
    permission_manager = getattr(services, 'permission_manager', None)
    ini_manager = getattr(services, 'ini_manager', None)
    elevated_users_manager = getattr(services, 'elevated_users_manager', None)
    squad_sync_service = getattr(services, 'squad_sync_service', None)
    survival_stats_sync_service = getattr(services, 'survival_stats_sync_service', None)
    chest_sync_service = getattr(services, 'chest_sync_service', None)
    rankings_update_service = getattr(services, 'rankings_update_service', None)
    vehicle_verification_service = getattr(services, 'vehicle_verification_service', None)
    player_gps_sync_service = getattr(services, 'player_gps_sync_service', None)
    lockpicking_ranking_service = getattr(services, 'lockpicking_ranking_service', None)
    kills_ranking_service = getattr(services, 'kills_ranking_service', None)
    snipers_ranking_service = getattr(services, 'snipers_ranking_service', None)
    chest_inventory_sync_service = getattr(services, 'chest_inventory_sync_service', None)
    log_processor = getattr(services, 'log_processor', None)
    try:
        if not log_processor:
            return (
                jsonify({"success": False, "error": "LogProcessor não inicializado"}),
                500,
            )

        # Obter parâmetros de query
        status_param = request.args.get("status")
        group_by_status = request.args.get("group_by_status", "false").lower() == "true"
        limit = int(request.args.get("limit", 1000))
        offset = int(request.args.get("offset", 0))

        # Validar limit
        if limit < 1 or limit > 10000:
            limit = 1000
        if offset < 0:
            offset = 0

        # Processar filtro de status
        status_filter = None
        if status_param:
            try:
                status_list = [
                    int(s.strip()) for s in status_param.split(",") if s.strip()
                ]
                if status_list:
                    status_filter = status_list
            except ValueError:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "Parâmetro 'status' inválido. Use valores: 0 (Ativo), 1 (Inativo), 2 (Desaparecido), 3 (Destruído) ou múltiplos separados por vírgula",
                        }
                    ),
                    400,
                )

        # Construir query com filtros
        db_path = log_processor.db_manager.db_path
        with DatabaseConnector.get_connection(db_path, timeout=30.0) as conn:
            conn.row_factory = sqlite3.Row

            # Buscar todos os players únicos com veículos
            where_conditions = []
            params = []

            if status_filter:
                if len(status_filter) == 1:
                    where_conditions.append("status = ?")
                    params.append(status_filter[0])
                else:
                    placeholders = ",".join(["?" for _ in status_filter])
                    where_conditions.append(f"status IN ({placeholders})")
                    params.extend(status_filter)

            where_clause = (
                "WHERE " + " AND ".join(where_conditions) if where_conditions else ""
            )

            # Contar total de players
            count_query = f"""
                SELECT COUNT(DISTINCT steam_id) as total 
                FROM vehicle_current_ownership 
                {where_clause}
            """
            cursor = conn.execute(count_query, params)
            total_players = cursor.fetchone()["total"]

            # Contar total de veículos
            vehicles_count_query = f"""
                SELECT COUNT(*) as total 
                FROM vehicle_current_ownership 
                {where_clause}
            """
            cursor = conn.execute(vehicles_count_query, params)
            total_vehicles = cursor.fetchone()["total"]

            # Buscar lista de players únicos
            players_query = f"""
                SELECT DISTINCT 
                    steam_id,
                    player_name,
                    player_id,
                    COUNT(*) as vehicles_count
                FROM vehicle_current_ownership
                {where_clause}
                GROUP BY steam_id, player_name, player_id
                ORDER BY player_name ASC
                LIMIT ? OFFSET ?
            """
            params_with_pagination = params + [limit, offset]
            cursor = conn.execute(players_query, params_with_pagination)
            players_rows = cursor.fetchall()

            # Mapear status para texto legível
            status_map = {0: "Ativo", 1: "Inativo", 2: "Desaparecido", 3: "Destruído"}

            # Função para formatar nome do veículo
            def format_vehicle_name(vehicle_class):
                if not vehicle_class:
                    return "Desconhecido"
                name = (
                    vehicle_class.replace("BPC_", "")
                    .replace("BP_", "")
                    .replace("_ES", "")
                )
                return name

            # Para cada player, buscar seus veículos
            players_data = []
            for player_row in players_rows:
                steam_id_player = player_row["steam_id"]

                # Buscar veículos deste player
                vehicle_where = ["steam_id = ?", "vehicle_entity_id IS NOT NULL"]
                vehicle_params = [steam_id_player]

                if status_filter:
                    if len(status_filter) == 1:
                        vehicle_where.append("status = ?")
                        vehicle_params.append(status_filter[0])
                    else:
                        placeholders = ",".join(["?" for _ in status_filter])
                        vehicle_where.append(f"status IN ({placeholders})")
                        vehicle_params.extend(status_filter)

                vehicle_where_clause = "WHERE " + " AND ".join(vehicle_where)

                # Defensive: deduplicar por vehicle_entity_id (identidade do veículo) caso existam linhas antigas
                # por troca de container (entity_id).
                # Preferir a linha mais recente por vehicle_entity_id.
                vehicles = []
                try:
                    vehicles_query = f"""
                        SELECT * FROM (
                            SELECT
                                vco.*,
                                ROW_NUMBER() OVER (
                                    PARTITION BY vco.vehicle_entity_id
                                    ORDER BY vco.last_ownership_change DESC, vco.updated_at DESC, vco.entity_id DESC
                                ) AS rn
                            FROM vehicle_current_ownership vco
                            {vehicle_where_clause}
                        )
                        WHERE rn = 1
                        ORDER BY status ASC, last_ownership_change DESC
                    """
                    cursor = conn.execute(vehicles_query, vehicle_params)
                    vehicles_rows = cursor.fetchall()
                    vehicles = [dict(row) for row in vehicles_rows]
                    # Remover coluna auxiliar se vier no dict
                    for v in vehicles:
                        v.pop("rn", None)
                except Exception:
                    # Fallback: buscar tudo e deduplicar em Python
                    vehicles_query = f"""
                        SELECT * FROM vehicle_current_ownership
                        {vehicle_where_clause}
                        ORDER BY status ASC, last_ownership_change DESC
                    """
                    cursor = conn.execute(vehicles_query, vehicle_params)
                    vehicles_rows = cursor.fetchall()
                    all_vehicles = [dict(row) for row in vehicles_rows]

                    best_by_vehicle = {}
                    for v in all_vehicles:
                        key = v.get("vehicle_entity_id")
                        if key is None:
                            continue
                        if key not in best_by_vehicle:
                            best_by_vehicle[key] = v
                            continue
                        # manter o mais recente
                        existing = best_by_vehicle[key]
                        if (v.get("last_ownership_change") or "") > (existing.get("last_ownership_change") or ""):
                            best_by_vehicle[key] = v

                    vehicles = list(best_by_vehicle.values())

                # Adicionar campos formatados
                for vehicle in vehicles:
                    vehicle["status_text"] = status_map.get(
                        vehicle["status"], f"Desconhecido ({vehicle['status']})"
                    )
                    vehicle["vehicle_class_display"] = format_vehicle_name(
                        vehicle.get("vehicle_class")
                    )

                # Agrupar por status se solicitado
                if group_by_status:
                    vehicles_by_status = {"0": [], "1": [], "2": [], "3": []}
                    summary_by_status = {"0": 0, "1": 0, "2": 0, "3": 0}

                    for vehicle in vehicles:
                        status_key = str(vehicle["status"])
                        vehicles_by_status[status_key].append(vehicle)
                        summary_by_status[status_key] = (
                            summary_by_status.get(status_key, 0) + 1
                        )

                    # Remover status vazios
                    vehicles_by_status = {
                        k: v for k, v in vehicles_by_status.items() if v
                    }

                    player_data = {
                        "steam_id": steam_id_player,
                        "player_name": player_row["player_name"],
                        "player_id": player_row["player_id"],
                        "vehicles_count": len(vehicles),
                        "summary": {
                            "total": len(vehicles),
                            "by_status": summary_by_status,
                        },
                        "vehicles_by_status": vehicles_by_status,
                    }
                else:
                    player_data = {
                        "steam_id": steam_id_player,
                        "player_name": player_row["player_name"],
                        "player_id": player_row["player_id"],
                        "vehicles_count": len(vehicles),
                        "vehicles": vehicles,
                    }

                players_data.append(player_data)

        # Ideia 2: atualizar localização atual em lote fora da transação de leitura
        all_returned_vehicles: List[Dict[str, Any]] = []
        for pdata in players_data:
            if "vehicles" in pdata:
                all_returned_vehicles.extend(pdata["vehicles"])
            elif "vehicles_by_status" in pdata:
                for slist in pdata["vehicles_by_status"].values():
                    all_returned_vehicles.extend(slist)

        if all_returned_vehicles:
            _sync_and_enrich_vehicle_locations(
                all_returned_vehicles, log_processor, db_path, logger=logger
            )

        response_data = {
            "total_players": total_players,
            "total_vehicles": total_vehicles,
            "count": len(players_data),
            "limit": limit,
            "offset": offset,
        }

        if status_filter:
            response_data["filtered_status"] = status_filter

        response_data["players"] = players_data

        return jsonify(
            {"success": True, "data": response_data, "timestamp": time.time()}
        )

    except Exception as e:
        logger.error(f"Erro ao obter veículos de todos os players: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


# ============================================================================
# LIMPEZA MANUAL DE VEÍCULOS SEM DONO (EXCLUSÃO APENAS VIA CONFIRMAÇÃO DUPLA)
# ============================================================================

def _format_cleanup_model_label(vehicle_class: Optional[str]) -> str:
    """Formata o nome de classe do veículo do SCUM para exibição amigável."""
    if not vehicle_class:
        return "Unknown"
    name = str(vehicle_class).strip()
    for prefix in ("BPC_", "BP_"):
        if name.startswith(prefix):
            name = name[len(prefix):]
    if name.endswith("_ES"):
        name = name[:-3]
    return name.replace("_", " ").strip() or "Unknown"


def _fetch_online_player_coords(
    config_path: Optional[str],
    ssm_db_path: str,
) -> List[Tuple[float, float, Optional[float]]]:
    """Consulta posições dos jogadores conectados (RCON ListPlayers com fallback no SSM.db)."""
    coords: List[Tuple[float, float, Optional[float]]] = []
    try:
        from core.rcon_queue_manager import RconQueueManager
        from utils.rcon_client import parse_listplayers_response

        rcon_mgr = RconQueueManager.get_instance(config_path)
        cb_open, _ = rcon_mgr.is_circuit_open()
        if not cb_open:
            raw = rcon_mgr.execute_command_sync(
                "ListPlayers",
                delay_after=0.05,
                priority=15,
                timeout=6.0,
                origin="VEHICLE_CLEANUP",
            )
            parsed = parse_listplayers_response(raw or "")
            if parsed:
                for p in parsed:
                    if p.get("in_lobby"):
                        continue
                    px = p.get("location_x")
                    py = p.get("location_y")
                    pz = p.get("location_z")
                    if px is not None and py is not None:
                        coords.append((float(px), float(py), float(pz) if pz is not None else None))
                return coords
    except Exception:
        pass

    try:
        with DatabaseConnector.get_connection(ssm_db_path, timeout=15.0) as conn:
            rows = conn.execute(
                "SELECT last_x, last_y, last_z FROM players_online WHERE status = 'online'"
            ).fetchall()
            for px, py, pz in rows:
                if px is not None and py is not None:
                    coords.append((float(px), float(py), float(pz) if pz is not None else None))
    except Exception:
        pass

    return coords


def _load_unowned_vehicles_snapshot(
    scum_db_path: str,
    ssm_db_path: str,
    online_coords: List[Tuple[float, float, Optional[float]]],
) -> Dict[str, Any]:
    """Cruza SCUM.db e SSM.db (somente leitura) para listar apenas veículos sem dono."""
    from utils.scum_db_helper import (
        scum_db_readonly_connection,
        scum_db_readonly_connection_strict,
    )
    from utils.scum_map_renderer import calculate_sector

    owned_vehicle_ids: Set[int] = set()
    owned_container_ids: Set[int] = set()
    with DatabaseConnector.get_connection(ssm_db_path, timeout=20.0) as ssm_conn:
        for vid, eid in ssm_conn.execute(
            "SELECT vehicle_entity_id, entity_id FROM vehicle_current_ownership WHERE status = 0"
        ).fetchall():
            if vid is not None:
                owned_vehicle_ids.add(int(vid))
            if eid is not None:
                owned_container_ids.add(int(eid))

    def _read_scum_db(conn: sqlite3.Connection) -> Dict[str, Any]:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT
                vs.vehicle_entity_id,
                e.class AS vehicle_class,
                vs.vehicle_asset_id,
                vs.vehicle_alias,
                vs.vehicle_last_access_time,
                vs.is_vehicle_functional,
                e.location_x,
                e.location_y,
                e.location_z,
                ve.item_container_entity_id
            FROM vehicle_spawner vs
            INNER JOIN entity e ON e.id = vs.vehicle_entity_id
            LEFT JOIN vehicle_entity ve ON ve.entity_id = vs.vehicle_entity_id
            """
        ).fetchall()

        mounted_ids: Set[int] = set()
        locked_container_ids: Set[int] = set()
        acquired_container_ids: Set[int] = set()
        for query, target in (
            ("SELECT DISTINCT vehicle_entity_id FROM prisoner_vehicle_mountee_info", mounted_ids),
            (
                """
                SELECT DISTINCT ic.runtime_id
                FROM item_containers ic
                WHERE ic.user_profile_id IS NOT NULL
                   OR EXISTS (SELECT 1 FROM item_container_upgrades u WHERE u.item_container_id = ic.id)
                """,
                locked_container_ids,
            ),
            ("SELECT DISTINCT entity_id FROM chest_acquisition WHERE owning_user_profile_id IS NOT NULL", acquired_container_ids),
        ):
            try:
                for r in conn.execute(query).fetchall():
                    if r[0] is not None:
                        target.add(int(r[0]))
            except sqlite3.OperationalError:
                pass

        container_ids = sorted(
            {int(r["item_container_entity_id"]) for r in rows if r["item_container_entity_id"] is not None}
        )
        trunk_counts: Dict[int, int] = {}
        batch_size = 400
        for i in range(0, len(container_ids), batch_size):
            batch = container_ids[i : i + batch_size]
            placeholders = ",".join(["?" for _ in batch])
            try:
                for cid, cnt in conn.execute(
                    f"SELECT parent_entity_id, COUNT(*) FROM entity WHERE parent_entity_id IN ({placeholders}) GROUP BY parent_entity_id",
                    batch,
                ).fetchall():
                    if cid is not None:
                        trunk_counts[int(cid)] = int(cnt or 0)
            except sqlite3.OperationalError:
                pass

        now_epoch = time.time()
        candidates: List[Dict[str, Any]] = []
        model_agg: Dict[str, Dict[str, Any]] = {}
        owned_excluded = 0
        functional_count = 0
        non_functional_count = 0

        for row in rows:
            vid = int(row["vehicle_entity_id"])
            cid = int(row["item_container_entity_id"]) if row["item_container_entity_id"] is not None else None
            is_protected = (
                vid in owned_vehicle_ids
                or (cid is not None and cid in owned_container_ids)
                or vid in mounted_ids
                or (cid is not None and cid in locked_container_ids)
                or (cid is not None and cid in acquired_container_ids)
            )
            if is_protected:
                owned_excluded += 1
                continue

            vclass = row["vehicle_class"] or row["vehicle_asset_id"] or "Unknown"
            model_label = _format_cleanup_model_label(vclass)
            lx = float(row["location_x"]) if row["location_x"] is not None else None
            ly = float(row["location_y"]) if row["location_y"] is not None else None
            lz = float(row["location_z"]) if row["location_z"] is not None else None
            is_func = int(row["is_vehicle_functional"]) if row["is_vehicle_functional"] is not None else 0
            if is_func == 1:
                functional_count += 1
            else:
                non_functional_count += 1

            sector = calculate_sector(lx, ly) if (lx is not None and ly is not None) else ""

            raw_ts = row["vehicle_last_access_time"]
            last_access_at: Optional[str] = None
            hours_since_access: Optional[float] = None
            if raw_ts is not None:
                try:
                    ts_val = int(raw_ts)
                    if ts_val > 0:
                        last_access_at = datetime.fromtimestamp(ts_val, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                        hours_since_access = round(max(0.0, (now_epoch - float(ts_val)) / 3600.0), 1)
                except (TypeError, ValueError, OSError):
                    pass

            nearest_m: Optional[float] = None
            if lx is not None and ly is not None and online_coords:
                for px, py, pz in online_coords:
                    dz = (px - lx) ** 2 + (py - ly) ** 2
                    if pz is not None and lz is not None:
                        dz += (pz - lz) ** 2
                    dist_m = math.sqrt(dz) / 100.0
                    if nearest_m is None or dist_m < nearest_m:
                        nearest_m = dist_m
                if nearest_m is not None:
                    nearest_m = round(nearest_m, 1)

            candidates.append(
                {
                    "vehicle_entity_id": vid,
                    "vehicle_class": vclass,
                    "model_label": model_label,
                    "vehicle_asset_id": row["vehicle_asset_id"] or "",
                    "vehicle_alias": row["vehicle_alias"] or "",
                    "is_vehicle_functional": is_func,
                    "location_x": lx,
                    "location_y": ly,
                    "location_z": lz,
                    "sector": sector,
                    "last_access_at": last_access_at,
                    "hours_since_last_access": hours_since_access,
                    "trunk_items_count": trunk_counts.get(cid, 0) if cid is not None else 0,
                    "nearest_player_distance_m": nearest_m,
                }
            )

            bucket = model_agg.get(model_label)
            if bucket is None:
                bucket = {
                    "key": model_label,
                    "label": model_label,
                    "count": 0,
                    "functional_count": 0,
                    "non_functional_count": 0,
                }
                model_agg[model_label] = bucket
            bucket["count"] += 1
            if is_func == 1:
                bucket["functional_count"] += 1
            else:
                bucket["non_functional_count"] += 1

        candidates.sort(
            key=lambda c: (
                c["is_vehicle_functional"],
                -(c["hours_since_last_access"] if c["hours_since_last_access"] is not None else -1.0),
                c["vehicle_entity_id"],
            )
        )
        models_list = sorted(
            model_agg.values(),
            key=lambda m: (-m["count"], m["label"].lower()),
        )

        return {
            "summary": {
                "total_in_world": len(rows),
                "owned_excluded": owned_excluded,
                "unowned_total": len(candidates),
                "unowned_functional": functional_count,
                "unowned_non_functional": non_functional_count,
                "online_players_checked": len(online_coords),
            },
            "models": models_list,
            "vehicles": candidates,
        }

    try:
        with scum_db_readonly_connection_strict(scum_db_path) as conn:
            return _read_scum_db(conn)
    except Exception:
        with scum_db_readonly_connection(scum_db_path) as conn:
            return _read_scum_db(conn)


@vehicles_bp.route("/api/vehicles/cleanup/candidates", methods=["GET"])
@require_auth
@require_admin
def get_vehicle_cleanup_candidates():
    """Lista veículos sem dono no SCUM.db para visualização e exclusão estritamente manual."""
    services = get_services()
    logger = getattr(services, "logger", None)
    path_helper = getattr(services, "path_helper", None)

    try:
        ssm_db_path, ssm_err = _get_ssm_database_path()
        if ssm_err or not ssm_db_path:
            return jsonify({"success": False, "error": ssm_err or "SSM.db not found"}), 500

        scum_db_path, scum_err = _get_scum_database_path()
        if scum_err or not scum_db_path:
            return jsonify({"success": False, "error": scum_err or "SCUM.db not found"}), 400

        config_path = path_helper.get_application_path("config", "data/config.json") if path_helper else None
        online_coords = _fetch_online_player_coords(config_path, ssm_db_path)
        snapshot = _load_unowned_vehicles_snapshot(scum_db_path, ssm_db_path, online_coords)
        return jsonify({"success": True, "data": snapshot, "timestamp": time.time()})
    except Exception as e:
        if logger:
            logger.error(f"Erro ao listar veículos sem dono para limpeza: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@vehicles_bp.route("/api/vehicles/cleanup/destroy", methods=["POST"])
@require_auth
@require_admin
def destroy_unowned_vehicles_manual():
    """
    Exclui manualmente veículos verificados como SEM DONO via DestroyVehicle RCON.
    Exige confirmação dupla validada no servidor e revalida propriedade antes de enfileirar.
    """
    services = get_services()
    logger = getattr(services, "logger", None)
    path_helper = getattr(services, "path_helper", None)

    try:
        body = request.get_json(silent=True) or {}
        if body.get("confirmation_step_1") is not True:
            return jsonify({"success": False, "error": "CONFIRMATION_STEP_1_REQUIRED"}), 400

        token = str(body.get("confirmation_token") or "").strip().upper()
        if token not in {"DELETE", "EXCLUIR"}:
            return jsonify({"success": False, "error": "CONFIRMATION_TOKEN_INVALID"}), 400

        raw_ids = body.get("vehicle_ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            return jsonify({"success": False, "error": "VEHICLE_IDS_REQUIRED"}), 400

        unique_ids: List[int] = []
        seen_ids: Set[int] = set()
        for item in raw_ids:
            try:
                vid = int(item)
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": f"INVALID_VEHICLE_ID: {item}"}), 400
            if vid <= 0:
                return jsonify({"success": False, "error": f"INVALID_VEHICLE_ID: {item}"}), 400
            if vid not in seen_ids:
                seen_ids.add(vid)
                unique_ids.append(vid)

        if len(unique_ids) > 200:
            return jsonify({"success": False, "error": "MAX_200_VEHICLES_PER_REQUEST"}), 400

        try:
            min_player_distance_m = max(0.0, float(body.get("min_player_distance_m", 100.0) or 0.0))
        except (TypeError, ValueError):
            min_player_distance_m = 100.0

        ssm_db_path, ssm_err = _get_ssm_database_path()
        if ssm_err or not ssm_db_path:
            return jsonify({"success": False, "error": ssm_err or "SSM.db not found"}), 500

        scum_db_path, scum_err = _get_scum_database_path()
        if scum_err or not scum_db_path:
            return jsonify({"success": False, "error": scum_err or "SCUM.db not found"}), 400

        config_path = path_helper.get_application_path("config", "data/config.json") if path_helper else None
        rcon_q = getattr(services, "rcon_queue_manager", None)
        if rcon_q is None:
            from core.rcon_queue_manager import RconQueueManager
            rcon_q = RconQueueManager.get_instance(config_path)

        online_coords = _fetch_online_player_coords(config_path, ssm_db_path)
        snapshot = _load_unowned_vehicles_snapshot(scum_db_path, ssm_db_path, online_coords)
        unowned_by_id = {int(v["vehicle_entity_id"]): v for v in snapshot["vehicles"]}

        destroyed_ids: List[int] = []
        skipped: List[Dict[str, Any]] = []

        for vid in unique_ids:
            candidate = unowned_by_id.get(vid)
            if not candidate:
                skipped.append({"vehicle_entity_id": vid, "reason": "owned_or_not_found"})
                continue

            nearest = candidate.get("nearest_player_distance_m")
            if min_player_distance_m > 0 and nearest is not None and float(nearest) < min_player_distance_m:
                skipped.append(
                    {
                        "vehicle_entity_id": vid,
                        "reason": "player_nearby",
                        "nearest_player_distance_m": nearest,
                    }
                )
                continue

            rcon_q.enqueue_command(f"DestroyVehicle {vid}", priority=25)
            destroyed_ids.append(vid)

        if logger:
            logger.info(
                f"[VEHICLE_CLEANUP] Manual DestroyVehicle queued: {len(destroyed_ids)}/{len(unique_ids)} | skipped={len(skipped)}",
                {"destroyed_ids": destroyed_ids, "skipped": skipped},
            )

        return jsonify(
            {
                "success": True,
                "data": {
                    "requested": len(unique_ids),
                    "destroyed_ids": destroyed_ids,
                    "skipped": skipped,
                },
                "timestamp": time.time(),
            }
        )
    except Exception as e:
        if logger:
            logger.error(f"Erro ao executar limpeza manual de veículos: {e}")
        return jsonify({"success": False, "error": str(e)}), 500



