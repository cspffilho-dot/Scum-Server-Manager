import { useEffect, useMemo, useRef, useState, type PointerEvent, type WheelEvent } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Map as MapIcon,
  ExternalLink,
  CheckCircle2,
  Circle,
  AlertTriangle,
  Package,
  Clock,
  Users,
} from 'lucide-react';
import mapImage from '@/assets/maps/Map.webp';
import { MAP_WIDTH, MAP_HEIGHT } from '@/utils/mapCalibration';
import { gameToPixel } from '@/utils/mapCoordinates';
import type { UnownedVehicleCandidate } from '@/services/vehicleCleanup';

interface VehicleCleanupMapProps {
  vehicles: UnownedVehicleCandidate[];
  selectedIds: Set<number>;
  onToggleSelect: (vehicleId: number) => void;
  focusedVehicleId: number | null;
  onFocusVehicle: (vehicleId: number | null) => void;
  minPlayerDistanceM: number;
}

interface ViewState {
  zoom: number;
  cx: number;
  cy: number;
}

const DEFAULT_VIEW: ViewState = {
  zoom: 1,
  cx: MAP_WIDTH / 2,
  cy: MAP_HEIGHT / 2,
};

function clampView(zoom: number, cx: number, cy: number): ViewState {
  const z = Math.max(1, Math.min(8, zoom));
  const span = MAP_WIDTH / z;
  const half = span / 2;
  const clampedX = Math.max(half, Math.min(MAP_WIDTH - half, cx));
  const clampedY = Math.max(half, Math.min(MAP_HEIGHT - half, cy));
  return { zoom: z, cx: clampedX, cy: clampedY };
}

export function VehicleCleanupMap({
  vehicles,
  selectedIds,
  onToggleSelect,
  focusedVehicleId,
  onFocusVehicle,
  minPlayerDistanceM,
}: VehicleCleanupMapProps) {
  const { t } = useTranslation();
  const [view, setView] = useState<ViewState>(DEFAULT_VIEW);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragRef = useRef<{
    active: boolean;
    moved: boolean;
    startX: number;
    startY: number;
    startCx: number;
    startCy: number;
  }>({
    active: false,
    moved: false,
    startX: 0,
    startY: 0,
    startCx: DEFAULT_VIEW.cx,
    startCy: DEFAULT_VIEW.cy,
  });

  const mappedVehicles = useMemo(() => {
    return vehicles
      .filter((v) => v.location_x !== null && v.location_y !== null)
      .map((v) => ({
        vehicle: v,
        px: gameToPixel(v.location_x as number, v.location_y as number),
      }));
  }, [vehicles]);

  const focusedItem = useMemo(
    () => mappedVehicles.find((m) => m.vehicle.vehicle_entity_id === focusedVehicleId) ?? null,
    [mappedVehicles, focusedVehicleId]
  );

  // Center map gently when focusedVehicleId changes externally from list button
  useEffect(() => {
    if (!focusedVehicleId) return;
    const target = mappedVehicles.find((m) => m.vehicle.vehicle_entity_id === focusedVehicleId);
    if (!target) return;
    setView((prev) => clampView(Math.max(prev.zoom, 3.2), target.px.x, target.px.y));
  }, [focusedVehicleId]); // eslint-disable-line react-hooks/exhaustive-deps

  const span = MAP_WIDTH / view.zoom;
  const vx = view.cx - span / 2;
  const vy = view.cy - span / 2;
  const viewBox = `${vx.toFixed(1)} ${vy.toFixed(1)} ${span.toFixed(1)} ${span.toFixed(1)}`;
  const markerRadius = Math.max(1.8, 5.2 / Math.sqrt(view.zoom));
  const strokeWidth = Math.max(0.8, 1.6 / Math.sqrt(view.zoom));

  const gridLines = [216, 432, 648, 864];
  const sectorRows = ['D', 'C', 'B', 'A', 'Z'];
  const sectorCols = ['4', '3', '2', '1', '0'];

  const handleWheel = (e: WheelEvent<SVGSVGElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.28 : 1 / 1.28;
    setView((prev) => clampView(prev.zoom * factor, prev.cx, prev.cy));
  };

  const handlePointerDown = (e: PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    dragRef.current = {
      active: true,
      moved: false,
      startX: e.clientX,
      startY: e.clientY,
      startCx: view.cx,
      startCy: view.cy,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: PointerEvent<SVGSVGElement>) => {
    if (!dragRef.current.active || !svgRef.current) return;
    const dxScreen = e.clientX - dragRef.current.startX;
    const dyScreen = e.clientY - dragRef.current.startY;
    if (Math.abs(dxScreen) > 3 || Math.abs(dyScreen) > 3) {
      dragRef.current.moved = true;
    }
    const rect = svgRef.current.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const scaleX = span / rect.width;
    const scaleY = span / rect.height;
    setView((prev) =>
      clampView(
        prev.zoom,
        dragRef.current.startCx - dxScreen * scaleX,
        dragRef.current.startCy - dyScreen * scaleY
      )
    );
  };

  const handlePointerUp = (e: PointerEvent<SVGSVGElement>) => {
    if (dragRef.current.active) {
      dragRef.current.active = false;
      try {
        e.currentTarget.releasePointerCapture(e.pointerId);
      } catch {
        // ignore if not captured
      }
    }
  };

  const focusedNearbyWarning =
    focusedItem &&
    minPlayerDistanceM > 0 &&
    focusedItem.vehicle.nearest_player_distance_m !== null &&
    focusedItem.vehicle.nearest_player_distance_m < minPlayerDistanceM;

  return (
    <div className="card p-4 space-y-3 border border-white/10 bg-[#0b0e13]/70">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <MapIcon size={16} className="text-scum-orange shrink-0" />
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-white truncate">
              {t('tools.vehicleCleanup.map.title', { defaultValue: 'Unowned Vehicles Map' })}
            </h3>
            <p className="text-[11px] text-white/50 truncate">
              {t('tools.vehicleCleanup.map.subtitle', {
                count: mappedVehicles.length,
                defaultValue: `${mappedVehicles.length} vehicle(s) plotted • Scroll to zoom, drag to pan`,
              })}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setView((prev) => clampView(prev.zoom * 1.4, prev.cx, prev.cy))}
            className="p-1.5 rounded-lg bg-white/5 border border-white/10 text-white/80 hover:bg-white/10 hover:text-white transition-colors"
            title={t('tools.vehicleCleanup.map.zoomIn', { defaultValue: 'Zoom in' })}
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            onClick={() => setView((prev) => clampView(prev.zoom / 1.4, prev.cx, prev.cy))}
            className="p-1.5 rounded-lg bg-white/5 border border-white/10 text-white/80 hover:bg-white/10 hover:text-white transition-colors"
            title={t('tools.vehicleCleanup.map.zoomOut', { defaultValue: 'Zoom out' })}
          >
            <ZoomOut size={14} />
          </button>
          <button
            type="button"
            onClick={() => setView(DEFAULT_VIEW)}
            className="flex items-center gap-1 px-2 py-1 rounded-lg bg-white/5 border border-white/10 text-[11px] text-white/80 hover:bg-white/10 hover:text-white transition-colors"
            title={t('tools.vehicleCleanup.map.reset', { defaultValue: 'Reset map' })}
          >
            <RotateCcw size={12} />
            <span>{Math.round(view.zoom * 100)}%</span>
          </button>
        </div>
      </div>

      <div className="relative w-full aspect-square rounded-lg overflow-hidden border border-white/10 bg-black">
        <svg
          ref={svgRef}
          viewBox={viewBox}
          onWheel={handleWheel}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          className="w-full h-full block select-none cursor-grab active:cursor-grabbing touch-none"
        >
          <image
            href={mapImage}
            x={0}
            y={0}
            width={MAP_WIDTH}
            height={MAP_HEIGHT}
            preserveAspectRatio="none"
          />

          {/* Subtle SCUM 5x5 grid */}
          {gridLines.map((pos) => (
            <g key={pos} opacity={0.28}>
              <line x1={pos} y1={0} x2={pos} y2={MAP_HEIGHT} stroke="#ffffff" strokeWidth={1} />
              <line x1={0} y1={pos} x2={MAP_WIDTH} y2={pos} stroke="#ffffff" strokeWidth={1} />
            </g>
          ))}

          {/* Sector labels */}
          {sectorRows.map((rowL, rIdx) =>
            sectorCols.map((colN, cIdx) => (
              <text
                key={`${rowL}${colN}`}
                x={cIdx * 216 + 14}
                y={rIdx * 216 + 24}
                fill="#ffffff"
                fillOpacity={0.35}
                fontSize={16}
                fontWeight="700"
                pointerEvents="none"
              >
                {rowL}
                {colN}
              </text>
            ))
          )}

          {/* Unowned vehicle markers */}
          {mappedVehicles.map(({ vehicle, px }) => {
            const vid = vehicle.vehicle_entity_id;
            const isSelected = selectedIds.has(vid);
            const isFocused = vid === focusedVehicleId;
            const isScrap = vehicle.is_vehicle_functional === 0;
            const fill = isScrap ? '#ef4444' : '#38bdf8';

            return (
              <g
                key={vid}
                className="cursor-pointer"
                onClick={(e) => {
                  if (dragRef.current.moved) return;
                  e.stopPropagation();
                  onFocusVehicle(vid);
                }}
              >
                {isFocused && (
                  <circle
                    cx={px.x}
                    cy={px.y}
                    r={markerRadius * 2.2}
                    fill="none"
                    stroke="#ffffff"
                    strokeWidth={strokeWidth * 1.1}
                    strokeOpacity={0.9}
                  />
                )}
                {isSelected && (
                  <circle
                    cx={px.x}
                    cy={px.y}
                    r={markerRadius * 1.55}
                    fill="rgba(250, 204, 21, 0.25)"
                    stroke="#facc15"
                    strokeWidth={strokeWidth * 1.2}
                  />
                )}
                <circle
                  cx={px.x}
                  cy={px.y}
                  r={isSelected || isFocused ? markerRadius * 1.1 : markerRadius}
                  fill={fill}
                  stroke="#0b0e13"
                  strokeWidth={strokeWidth}
                >
                  <title>{`${vehicle.model_label} #${vid} (${vehicle.sector || '?'})`}</title>
                </circle>
              </g>
            );
          })}
        </svg>

        {/* Focused vehicle inspector card */}
        {focusedItem && (
          <div className="absolute bottom-2.5 left-2.5 right-2.5 rounded-lg bg-[#0b0e13]/95 border border-white/15 p-3 shadow-2xl backdrop-blur-sm space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-bold text-sm text-white">
                    {focusedItem.vehicle.model_label}
                  </span>
                  <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-white/10 text-white/80">
                    #{focusedItem.vehicle.vehicle_entity_id}
                  </span>
                  {focusedItem.vehicle.sector && (
                    <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-scum-orange/20 text-scum-orange border border-scum-orange/30">
                      {focusedItem.vehicle.sector}
                    </span>
                  )}
                  <span
                    className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${
                      focusedItem.vehicle.is_vehicle_functional === 0
                        ? 'bg-red-500/15 text-red-300 border-red-500/30'
                        : 'bg-sky-500/15 text-sky-300 border-sky-500/30'
                    }`}
                  >
                    {focusedItem.vehicle.is_vehicle_functional === 0
                      ? t('tools.vehicleCleanup.badges.scrap', { defaultValue: 'Non-functional / Scrap' })
                      : t('tools.vehicleCleanup.badges.functional', { defaultValue: 'Functional' })}
                  </span>
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-white/70">
                  <span className="inline-flex items-center gap-1">
                    <Clock size={12} className="text-white/40" />
                    {focusedItem.vehicle.last_access_at
                      ? new Date(focusedItem.vehicle.last_access_at).toLocaleString()
                      : '-'}
                    {focusedItem.vehicle.hours_since_last_access !== null &&
                      ` (${focusedItem.vehicle.hours_since_last_access}h)`}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Package size={12} className="text-white/40" />
                    {t('tools.vehicleCleanup.list.trunkItems', {
                      count: focusedItem.vehicle.trunk_items_count,
                      defaultValue: `${focusedItem.vehicle.trunk_items_count} item(s)`,
                    })}
                  </span>
                  {focusedItem.vehicle.nearest_player_distance_m !== null && (
                    <span
                      className={`inline-flex items-center gap-1 ${
                        focusedNearbyWarning ? 'text-amber-300 font-semibold' : ''
                      }`}
                    >
                      <Users size={12} />
                      {focusedItem.vehicle.nearest_player_distance_m}m
                    </span>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-1.5 shrink-0">
                <a
                  href={`https://scum-map.com/en/shared/scum/island/${(focusedItem.vehicle.location_x as number).toFixed(4)},${(focusedItem.vehicle.location_y as number).toFixed(4)},4`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="p-1.5 rounded-lg bg-white/5 border border-white/10 text-white/70 hover:text-white hover:bg-white/10"
                  title="SCUM Map"
                >
                  <ExternalLink size={14} />
                </a>
                <button
                  type="button"
                  onClick={() => onToggleSelect(focusedItem.vehicle.vehicle_entity_id)}
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                    selectedIds.has(focusedItem.vehicle.vehicle_entity_id)
                      ? 'bg-amber-500/20 border-amber-400/50 text-amber-200 hover:bg-amber-500/30'
                      : 'bg-white/10 border-white/15 text-white hover:bg-white/15'
                  }`}
                >
                  {selectedIds.has(focusedItem.vehicle.vehicle_entity_id) ? (
                    <>
                      <CheckCircle2 size={14} />
                      <span>
                        {t('tools.vehicleCleanup.map.selectedBtn', { defaultValue: 'Selected' })}
                      </span>
                    </>
                  ) : (
                    <>
                      <Circle size={14} />
                      <span>
                        {t('tools.vehicleCleanup.map.selectBtn', { defaultValue: 'Select' })}
                      </span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {focusedNearbyWarning && (
              <div className="flex items-center gap-1.5 text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded px-2 py-1">
                <AlertTriangle size={12} className="shrink-0" />
                <span>
                  {t('tools.vehicleCleanup.badges.playerNearby', {
                    distance: focusedItem.vehicle.nearest_player_distance_m,
                    defaultValue: `Player nearby (${focusedItem.vehicle.nearest_player_distance_m}m) — protected by distance limit`,
                  })}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-[11px] text-white/65">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-red-500 inline-block" />
          {t('tools.vehicleCleanup.map.legendScrap', { defaultValue: 'Unowned non-functional (scrap)' })}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-sky-400 inline-block" />
          {t('tools.vehicleCleanup.map.legendFunctional', { defaultValue: 'Unowned functional' })}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full border-2 border-yellow-400 bg-yellow-400/20 inline-block" />
          {t('tools.vehicleCleanup.map.legendSelected', { defaultValue: 'Selected for deletion' })}
        </span>
      </div>
    </div>
  );
}
