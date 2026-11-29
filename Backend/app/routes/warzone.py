"""Warzone API Routes Blueprint."""

import sqlite3
from flask import Blueprint, jsonify, request

from app.extensions import get_services
from core.auth.decorators import require_admin, require_auth
from core.events.warzone_service import WarzoneService

warzone_bp = Blueprint("warzone", __name__)


def _get_warzone_service() -> WarzoneService:
    services = get_services()
    svc = getattr(services, "warzone_service", None)
    if svc is not None:
        return svc
    ssm_db_path = services.get_ssm_db_path() or "data/SSM.db"
    return WarzoneService.get_instance(ssm_db_path=ssm_db_path, logger=getattr(services, "logger", None))


@warzone_bp.route("/api/warzone/arenas", methods=["GET"])
@require_auth
def list_warzone_arenas():
    services = get_services()
    try:
        wz = _get_warzone_service()
        return jsonify({"success": True, "data": wz.list_arenas()})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error listing arenas: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas", methods=["POST"])
@require_auth
@require_admin
def create_warzone_arena():
    services = get_services()
    try:
        data = request.get_json() or {}
        wz = _get_warzone_service()
        arena_id = wz.create_arena(data)
        return jsonify({"success": True, "data": {"arena_id": arena_id}}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "ARENA_NAME_ALREADY_EXISTS"}), 400
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error creating arena: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>", methods=["GET"])
@require_auth
def get_warzone_arena_details(arena_id: int):
    services = get_services()
    try:
        wz = _get_warzone_service()
        arena = wz.get_arena_details(arena_id)
        if not arena:
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        return jsonify({"success": True, "data": arena})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error getting arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>", methods=["PUT"])
@require_auth
@require_admin
def update_warzone_arena(arena_id: int):
    services = get_services()
    try:
        data = request.get_json() or {}
        wz = _get_warzone_service()
        ok = wz.update_arena(arena_id, data)
        if not ok:
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        return jsonify({"success": True})
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "ARENA_NAME_ALREADY_EXISTS"}), 400
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error updating arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>", methods=["DELETE"])
@require_auth
@require_admin
def delete_warzone_arena(arena_id: int):
    services = get_services()
    try:
        wz = _get_warzone_service()
        ok = wz.delete_arena(arena_id)
        if not ok:
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        return jsonify({"success": True})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error deleting arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/start", methods=["POST"])
@require_auth
@require_admin
def start_warzone_arena(arena_id: int):
    services = get_services()
    try:
        wz = _get_warzone_service()
        res = wz.start_arena(arena_id)
        if not res.get("success"):
            status_code = 404 if res.get("error") == "ARENA_NOT_FOUND" else 400
            return jsonify({"success": False, "error": res.get("error"), "errors": res.get("errors", [])}), status_code
        return jsonify({"success": True, "data": res.get("arena")})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error starting arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/stop", methods=["POST"])
@require_auth
@require_admin
def stop_warzone_arena(arena_id: int):
    services = get_services()
    try:
        wz = _get_warzone_service()
        res = wz.stop_arena(arena_id)
        if not res.get("success"):
            status_code = 404 if res.get("error") == "ARENA_NOT_FOUND" else 400
            return jsonify({"success": False, "error": res.get("error")}), status_code
        return jsonify({"success": True, "data": res.get("arena")})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error stopping arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/drop-now", methods=["POST"])
@require_auth
@require_admin
def drop_warzone_kit_now(arena_id: int):
    services = get_services()
    try:
        wz = _get_warzone_service()
        res = wz.trigger_manual_drop(arena_id)
        if not res.get("success"):
            return jsonify({"success": False, "error": res.get("error", "DROP_FAILED")}), 400
        return jsonify({"success": True, "data": res})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error dropping kit now for arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/taxi-points/sync", methods=["PUT"])
@require_auth
@require_admin
def sync_warzone_taxi_points(arena_id: int):
    services = get_services()
    try:
        data = request.get_json() or {}
        points = data.get("points", [])
        wz = _get_warzone_service()
        if not wz.get_arena(arena_id):
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        wz.sync_taxi_points(arena_id, points)
        return jsonify({"success": True})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error syncing taxi points for arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/drop-points/sync", methods=["PUT"])
@require_auth
@require_admin
def sync_warzone_drop_points(arena_id: int):
    services = get_services()
    try:
        data = request.get_json() or {}
        points = data.get("points", [])
        wz = _get_warzone_service()
        if not wz.get_arena(arena_id):
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        wz.sync_drop_points(arena_id, points)
        return jsonify({"success": True})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error syncing drop points for arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/kits/sync", methods=["PUT"])
@require_auth
@require_admin
def sync_warzone_arena_kits(arena_id: int):
    services = get_services()
    try:
        data = request.get_json() or {}
        kit_ids = data.get("kit_ids", [])
        wz = _get_warzone_service()
        if not wz.get_arena(arena_id):
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        wz.sync_arena_kits(arena_id, kit_ids)
        return jsonify({"success": True})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error syncing kits for arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/arenas/<int:arena_id>/drop-rules/sync", methods=["PUT"])
@require_auth
@require_admin
def sync_warzone_drop_rules(arena_id: int):
    services = get_services()
    try:
        data = request.get_json() or {}
        rules = data.get("rules", [])
        wz = _get_warzone_service()
        if not wz.get_arena(arena_id):
            return jsonify({"success": False, "error": "ARENA_NOT_FOUND"}), 404
        saved = wz.sync_drop_rules(arena_id, rules)
        return jsonify({"success": True, "data": saved})
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error syncing drop rules for arena {arena_id}: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/settings", methods=["GET"])
@require_auth
def get_warzone_settings():
    services = get_services()
    try:
        wz = _get_warzone_service()
        return jsonify({"success": True, "data": wz.get_settings()})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error getting settings: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/settings", methods=["PUT"])
@require_auth
@require_admin
def update_warzone_settings():
    services = get_services()
    try:
        data = request.get_json() or {}
        wz = _get_warzone_service()
        updated = wz.update_settings(data)
        return jsonify({"success": True, "data": updated})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error updating settings: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/settings/reset", methods=["POST"])
@require_auth
@require_admin
def reset_warzone_settings():
    services = get_services()
    try:
        wz = _get_warzone_service()
        reset_vals = wz.reset_settings()
        return jsonify({"success": True, "data": reset_vals})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error resetting settings: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


@warzone_bp.route("/api/warzone/kits-usage", methods=["GET"])
@require_auth
def get_warzone_kits_usage():
    services = get_services()
    try:
        wz = _get_warzone_service()
        return jsonify({"success": True, "data": wz.get_kits_usage_map()})
    except Exception as e:
        if getattr(services, "logger", None):
            services.logger.error(f"[WARZONE] Error getting kits usage map: {e}")
        return jsonify({"success": False, "error": str(e)}), 500
