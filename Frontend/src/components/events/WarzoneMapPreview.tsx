import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ZoomIn, ZoomOut, Map as MapIcon } from 'lucide-react';
import mapImage from '@/assets/maps/Map.webp';
import { MAP_WIDTH, MAP_HEIGHT } from '@/utils/mapCalibration';
import { gameToPixel } from '@/utils/mapCoordinates';

export function calculateScumSectorFromPixel(pixelX: number, pixelY: number): string {
  const quadrantSize = MAP_WIDTH / 5;
  const colIndex = Math.max(0, Math.min(4, Math.floor(pixelX / quadrantSize)));
  const rowIndex = Math.max(0, Math.min(4, Math.floor(pixelY / quadrantSize)));
  const letters = ['D', 'C', 'B', 'A', 'Z'];
  const letter = letters[rowIndex];
  const number = 4 - colIndex;
  return `${letter}${number}`;
}

export function calculateRectSectorsLabel(
  topX: number,
  topY: number,
  bottomX: number,
  bottomY: number
): string {
  const minX = Math.min(topX, bottomX);
  const maxX = Math.max(topX, bottomX);
  const minY = Math.min(topY, bottomY);
  const maxY = Math.max(topY, bottomY);

  const centerPx = gameToPixel((minX + maxX) / 2, (minY + maxY) / 2);
  const sectors: string[] = [calculateScumSectorFromPixel(centerPx.x, centerPx.y)];

  const corners: Array<[number, number]> = [
    [minX, maxY],
    [maxX, maxY],
    [minX, minY],
    [maxX, minY],
  ];

  for (const [cx, cy] of corners) {
    const px = gameToPixel(cx, cy);
    const sec = calculateScumSectorFromPixel(px.x, px.y);
    if (!sectors.includes(sec)) {
      sectors.push(sec);
    }
  }

  return sectors.join(' / ');
}

export interface WarzoneMapPointMarker {
  id: number | string;
  name: string;
  x: number;
  y: number;
  z: number;
}

interface WarzoneMapPreviewProps {
  arenaName: string;
  sectorLabel: string;
  topX: number;
  topY: number;
  bottomX: number;
  bottomY: number;
  status?: 'active' | 'inactive';
  taxiPoints?: WarzoneMapPointMarker[];
  dropPoints?: WarzoneMapPointMarker[];
}

export function WarzoneMapPreview({
  arenaName,
  sectorLabel,
  topX,
  topY,
  bottomX,
  bottomY,
  status = 'inactive',
  taxiPoints = [],
  dropPoints = [],
}: WarzoneMapPreviewProps) {
  const { t } = useTranslation();
  const [zoomToArena, setZoomToArena] = useState(true);

  const geometry = useMemo(() => {
    const minX = Math.min(topX, bottomX);
    const maxX = Math.max(topX, bottomX);
    const minY = Math.min(topY, bottomY);
    const maxY = Math.max(topY, bottomY);
    const hasBounds = Math.abs(maxX - minX) >= 100 && Math.abs(maxY - minY) >= 100;

    let rectLeft = 0;
    let rectTop = 0;
    let rectW = 0;
    let rectH = 0;

    if (hasBounds) {
      const c1 = gameToPixel(minX, maxY);
      const c2 = gameToPixel(maxX, maxY);
      const c3 = gameToPixel(minX, minY);
      const c4 = gameToPixel(maxX, minY);
      const xs = [c1.x, c2.x, c3.x, c4.x];
      const ys = [c1.y, c2.y, c3.y, c4.y];
      rectLeft = Math.min(...xs);
      const rectRight = Math.max(...xs);
      rectTop = Math.min(...ys);
      const rectBottom = Math.max(...ys);
      rectW = Math.max(4, rectRight - rectLeft);
      rectH = Math.max(4, rectBottom - rectTop);
    }

    const mappedTaxi = taxiPoints.map((pt) => ({
      ...pt,
      px: gameToPixel(pt.x, pt.y),
    }));
    const mappedDrop = dropPoints.map((pt) => ({
      ...pt,
      px: gameToPixel(pt.x, pt.y),
    }));

    // Compute Zoomed SVG viewBox when requested and bounds/points exist
    let viewBox = `0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`;
    if (zoomToArena && (hasBounds || mappedTaxi.length > 0 || mappedDrop.length > 0)) {
      const allX: number[] = [];
      const allY: number[] = [];
      if (hasBounds) {
        allX.push(rectLeft, rectLeft + rectW);
        allY.push(rectTop, rectTop + rectH);
      }
      mappedTaxi.forEach((p) => {
        allX.push(p.px.x);
        allY.push(p.px.y);
      });
      mappedDrop.forEach((p) => {
        allX.push(p.px.x);
        allY.push(p.px.y);
      });

      const minPxX = Math.min(...allX);
      const maxPxX = Math.max(...allX);
      const minPxY = Math.min(...allY);
      const maxPxY = Math.max(...allY);

      const cx = (minPxX + maxPxX) / 2;
      const cy = (minPxY + maxPxY) / 2;
      const rawSpan = Math.max(maxPxX - minPxX, maxPxY - minPxY);
      const span = Math.min(MAP_WIDTH, Math.max(180, rawSpan * 1.9 + 40));

      const vx = Math.max(0, Math.min(MAP_WIDTH - span, cx - span / 2));
      const vy = Math.max(0, Math.min(MAP_HEIGHT - span, cy - span / 2));
      viewBox = `${vx.toFixed(1)} ${vy.toFixed(1)} ${span.toFixed(1)} ${span.toFixed(1)}`;
    }

    const markerRadius = zoomToArena ? 3.2 : 5.5;
    const strokeW = zoomToArena ? 1.8 : 2.8;

    return {
      hasBounds,
      rectLeft,
      rectTop,
      rectW,
      rectH,
      mappedTaxi,
      mappedDrop,
      viewBox,
      markerRadius,
      strokeW,
    };
  }, [topX, topY, bottomX, bottomY, taxiPoints, dropPoints, zoomToArena]);

  const isActive = status === 'active';

  return (
    <div className="card p-4 space-y-3 border border-white/10 bg-[#0b0e13]/60">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <MapIcon size={16} className="text-scum-orange shrink-0" />
          <div className="min-w-0">
            <h4 className="text-xs font-bold text-white truncate">
              {t('tools.warzone.mapPreviewTitle', { defaultValue: 'Arena Map Preview' })}
            </h4>
            <p className="text-[10px] text-white/50 truncate">
              {arenaName} ({sectorLabel || '-'})
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setZoomToArena((v) => !v)}
          className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 text-[11px] text-white/80 hover:bg-white/10 hover:text-white transition-colors shrink-0"
        >
          {zoomToArena ? <ZoomOut size={13} /> : <ZoomIn size={13} />}
          <span>
            {zoomToArena
              ? t('tools.warzone.fullMapBtn', { defaultValue: 'Full Map' })
              : t('tools.warzone.zoomArenaBtn', { defaultValue: 'Zoom Arena' })}
          </span>
        </button>
      </div>

      <div className="relative w-full aspect-square rounded-lg overflow-hidden border border-white/10 bg-black">
        <svg viewBox={geometry.viewBox} className="w-full h-full block select-none">
          <image
            href={mapImage}
            x={0}
            y={0}
            width={MAP_WIDTH}
            height={MAP_HEIGHT}
            preserveAspectRatio="none"
          />

          {/* Grid lines when viewing Full Map */}
          {!zoomToArena &&
            [1, 2, 3, 4].map((idx) => {
              const pos = (MAP_WIDTH / 5) * idx;
              return (
                <g key={idx} opacity={0.22}>
                  <line x1={pos} y1={0} x2={pos} y2={MAP_HEIGHT} stroke="#ffffff" strokeWidth={1} />
                  <line x1={0} y1={pos} x2={MAP_WIDTH} y2={pos} stroke="#ffffff" strokeWidth={1} />
                </g>
              );
            })}

          {/* Rectangular Arena Overlay */}
          {geometry.hasBounds && (
            <rect
              x={geometry.rectLeft}
              y={geometry.rectTop}
              width={geometry.rectW}
              height={geometry.rectH}
              fill={isActive ? 'rgba(239, 68, 68, 0.28)' : 'rgba(249, 115, 22, 0.22)'}
              stroke={isActive ? '#ef4444' : '#f97316'}
              strokeWidth={geometry.strokeW}
            />
          )}

          {/* Taxi Points (Blue) */}
          {geometry.mappedTaxi.map((pt) => (
            <g key={`taxi-${pt.id}`}>
              <circle
                cx={pt.px.x}
                cy={pt.px.y}
                r={geometry.markerRadius}
                fill="#3b82f6"
                stroke="#ffffff"
                strokeWidth={geometry.markerRadius * 0.35}
              >
                <title>{`Taxi: ${pt.name}`}</title>
              </circle>
            </g>
          ))}

          {/* Kit Drop Points (Amber) */}
          {geometry.mappedDrop.map((pt) => (
            <g key={`drop-${pt.id}`}>
              <circle
                cx={pt.px.x}
                cy={pt.px.y}
                r={geometry.markerRadius}
                fill="#f59e0b"
                stroke="#111827"
                strokeWidth={geometry.markerRadius * 0.35}
              >
                <title>{`Drop: ${pt.name}`}</title>
              </circle>
            </g>
          ))}
        </svg>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-white/70 pt-1">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-sm bg-red-500/50 border border-red-400" />
            {t('tools.warzone.legendZone', { defaultValue: 'Warzone Area' })}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-500 border border-white" />
            {t('tools.warzone.legendTaxi', { defaultValue: 'Taxi' })} ({taxiPoints.length})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500 border border-black" />
            {t('tools.warzone.legendDrops', { defaultValue: 'Drops' })} ({dropPoints.length})
          </span>
        </div>
      </div>
    </div>
  );
}
