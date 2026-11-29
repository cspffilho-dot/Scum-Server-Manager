import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  RefreshCw,
  Trash2,
  ShieldCheck,
  AlertTriangle,
  Crosshair,
  Search,
  CheckSquare,
  Square,
  Package,
  Clock,
  Users,
  X,
} from 'lucide-react';
import { ModuleToolPage } from '@/components/tools/ModuleToolPage';
import { VehicleCleanupMap } from '@/components/vehicles/VehicleCleanupMap';
import { alert } from '@/lib/alert';
import {
  getVehicleCleanupCandidates,
  destroyUnownedVehicles,
  type UnownedVehicleCandidate,
  type VehicleCleanupCandidatesResponse,
} from '@/services/vehicleCleanup';

type FunctionalFilter = 'all' | 'non_functional' | 'functional';

export default function VehicleCleanup() {
  const { t } = useTranslation();
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [snapshot, setSnapshot] = useState<VehicleCleanupCandidatesResponse | null>(null);

  // Filters (applied simultaneously to map and list)
  const [selectedModels, setSelectedModels] = useState<Set<string>>(() => new Set());
  const [functionalFilter, setFunctionalFilter] = useState<FunctionalFilter>('all');
  const [minInactivityHours, setMinInactivityHours] = useState<number>(0);
  const [sectorFilter, setSectorFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [minPlayerDistanceM, setMinPlayerDistanceM] = useState<number>(100);
  const [hideNearbyPlayers, setHideNearbyPlayers] = useState<boolean>(false);

  // Selection & map focus
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [focusedVehicleId, setFocusedVehicleId] = useState<number | null>(null);

  // Double confirmation modal (step 0 = closed, 1 = review, 2 = typed confirmation)
  const [confirmStep, setConfirmStep] = useState<0 | 1 | 2>(0);
  const [confirmInput, setConfirmInput] = useState('');

  const loadCandidates = async () => {
    setLoading(true);
    try {
      const res = await getVehicleCleanupCandidates();
      if (res.success && res.data) {
        setSnapshot(res.data);
        const validSet = new Set(res.data.vehicles.map((v) => v.vehicle_entity_id));
        setSelectedIds((prev) => {
          const next = new Set<number>();
          prev.forEach((id) => {
            if (validSet.has(id)) next.add(id);
          });
          return next;
        });
      } else {
        await alert({
          icon: 'error',
          title: t('tools.vehicleCleanup.errors.loadTitle', { defaultValue: 'Failed to load vehicles' }),
          text: (!res.success ? res.error : undefined) || 'Unknown error',
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.vehicleCleanup.errors.loadTitle', { defaultValue: 'Failed to load vehicles' }),
        text: err?.response?.data?.error || err?.message || 'Unknown error',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCandidates();
  }, []);

  const availableSectors = useMemo(() => {
    if (!snapshot) return [];
    const set = new Set<string>();
    snapshot.vehicles.forEach((v) => {
      if (v.sector) set.add(v.sector);
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [snapshot]);

  const filteredVehicles = useMemo<UnownedVehicleCandidate[]>(() => {
    if (!snapshot) return [];
    const q = searchQuery.trim().toLowerCase();

    return snapshot.vehicles.filter((v) => {
      if (selectedModels.size > 0 && !selectedModels.has(v.model_label)) {
        return false;
      }
      if (functionalFilter === 'non_functional' && v.is_vehicle_functional !== 0) {
        return false;
      }
      if (functionalFilter === 'functional' && v.is_vehicle_functional !== 1) {
        return false;
      }
      if (minInactivityHours > 0) {
        if (v.hours_since_last_access === null || v.hours_since_last_access < minInactivityHours) {
          return false;
        }
      }
      if (sectorFilter !== 'ALL' && v.sector !== sectorFilter) {
        return false;
      }
      if (
        hideNearbyPlayers &&
        minPlayerDistanceM > 0 &&
        v.nearest_player_distance_m !== null &&
        v.nearest_player_distance_m < minPlayerDistanceM
      ) {
        return false;
      }
      if (q) {
        const idStr = String(v.vehicle_entity_id);
        const match =
          idStr.includes(q) ||
          v.model_label.toLowerCase().includes(q) ||
          v.vehicle_class.toLowerCase().includes(q) ||
          v.sector.toLowerCase().includes(q);
        if (!match) return false;
      }
      return true;
    });
  }, [
    snapshot,
    selectedModels,
    functionalFilter,
    minInactivityHours,
    sectorFilter,
    hideNearbyPlayers,
    minPlayerDistanceM,
    searchQuery,
  ]);

  const selectedVehicles = useMemo(() => {
    if (!snapshot) return [];
    return snapshot.vehicles.filter((v) => selectedIds.has(v.vehicle_entity_id));
  }, [snapshot, selectedIds]);

  const selectedBreakdown = useMemo(() => {
    const byModel = new Map<string, number>();
    let scrapCount = 0;
    let funcCount = 0;
    let nearbyCount = 0;
    for (const v of selectedVehicles) {
      byModel.set(v.model_label, (byModel.get(v.model_label) || 0) + 1);
      if (v.is_vehicle_functional === 0) scrapCount++;
      else funcCount++;
      if (
        minPlayerDistanceM > 0 &&
        v.nearest_player_distance_m !== null &&
        v.nearest_player_distance_m < minPlayerDistanceM
      ) {
        nearbyCount++;
      }
    }
    return {
      models: Array.from(byModel.entries()).sort((a, b) => b[1] - a[1]),
      scrapCount,
      funcCount,
      nearbyCount,
    };
  }, [selectedVehicles, minPlayerDistanceM]);

  const toggleModelFilter = (modelLabel: string) => {
    setSelectedModels((prev) => {
      const next = new Set(prev);
      if (next.has(modelLabel)) next.delete(modelLabel);
      else next.add(modelLabel);
      return next;
    });
  };

  const toggleVehicleSelection = (vid: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(vid)) next.delete(vid);
      else next.add(vid);
      return next;
    });
  };

  const selectAllFiltered = () => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      filteredVehicles.forEach((v) => next.add(v.vehicle_entity_id));
      return next;
    });
  };

  const clearSelection = () => {
    setSelectedIds(new Set());
  };

  const openConfirmModal = () => {
    if (selectedIds.size === 0) return;
    if (selectedIds.size > 200) {
      alert({
        icon: 'warning',
        title: t('tools.vehicleCleanup.errors.limitTitle', { defaultValue: 'Selection limit' }),
        text: t('tools.vehicleCleanup.errors.limitText', {
          defaultValue: 'Please select at most 200 vehicles per manual batch.',
        }),
      });
      return;
    }
    setConfirmInput('');
    setConfirmStep(1);
  };

  const closeConfirmModal = () => {
    if (submitting) return;
    setConfirmStep(0);
    setConfirmInput('');
  };

  const confirmTokenKeyword = t('tools.vehicleCleanup.confirm.keyword', { defaultValue: 'EXCLUIR' });
  const isConfirmTokenValid = ['DELETE', 'EXCLUIR'].includes(confirmInput.trim().toUpperCase());

  const handleConfirmDestroy = async () => {
    if (confirmStep !== 2 || !isConfirmTokenValid || submitting) return;
    setSubmitting(true);
    try {
      const res = await destroyUnownedVehicles({
        vehicle_ids: Array.from(selectedIds),
        confirmation_step_1: true,
        confirmation_token: confirmInput.trim().toUpperCase(),
        min_player_distance_m: minPlayerDistanceM,
      });

      if (res.success && res.data) {
        const { destroyed_ids, skipped } = res.data;
        setConfirmStep(0);
        setConfirmInput('');
        setSelectedIds(new Set());

        const skippedMsg =
          skipped.length > 0
            ? ` | ${t('tools.vehicleCleanup.result.skipped', {
                count: skipped.length,
                defaultValue: `${skipped.length} skipped by server safety checks`,
              })}`
            : '';

        await alert({
          icon: destroyed_ids.length > 0 ? 'success' : 'info',
          title: t('tools.vehicleCleanup.result.title', { defaultValue: 'Manual Cleanup Queued' }),
          text: `${t('tools.vehicleCleanup.result.destroyed', {
            count: destroyed_ids.length,
            defaultValue: `${destroyed_ids.length} DestroyVehicle command(s) queued`,
          })}${skippedMsg}`,
        });

        await loadCandidates();
      } else {
        await alert({
          icon: 'error',
          title: t('tools.vehicleCleanup.errors.destroyTitle', { defaultValue: 'Cleanup failed' }),
          text: (!res.success ? res.error : undefined) || 'Unknown error',
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.vehicleCleanup.errors.destroyTitle', { defaultValue: 'Cleanup failed' }),
        text: err?.response?.data?.error || err?.message || 'Unknown error',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const summary = snapshot?.summary;

  return (
    <ModuleToolPage
      title={t('tools.vehicleCleanup.title', { defaultValue: 'Vehicle Cleanup' })}
      subtitle={t('tools.vehicleCleanup.subtitle', {
        defaultValue:
          'Inspect unowned vehicles on the SCUM map, filter by model, and destroy selected vehicles manually with double confirmation.',
      })}
    >
      {/* Top Safety Banner & Refresh */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3 border border-emerald-500/20 bg-emerald-500/5">
        <div className="flex items-center gap-2.5 text-sm text-emerald-200">
          <ShieldCheck size={18} className="text-emerald-400 shrink-0" />
          <div>
            <span className="font-semibold">
              {t('tools.vehicleCleanup.safetyBannerTitle', {
                defaultValue: '100% Manual • Unowned Vehicles Only',
              })}
            </span>
            <span className="text-xs text-white/65 block">
              {t('tools.vehicleCleanup.safetyBannerDesc', {
                defaultValue:
                  'Owned/locked vehicles are automatically excluded and re-verified on the backend before DestroyVehicle runs.',
              })}
            </span>
          </div>
        </div>

        <button
          type="button"
          onClick={loadCandidates}
          disabled={loading}
          className="flex items-center gap-2 px-3 py-2 rounded-lg bg-white/10 hover:bg-white/15 border border-white/15 text-sm font-semibold text-white transition-colors disabled:opacity-50"
        >
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          <span>{t('tools.vehicleCleanup.refresh', { defaultValue: 'Refresh Scan' })}</span>
        </button>
      </div>

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <div className="card p-3">
          <div className="text-[11px] uppercase text-white/45">
            {t('tools.vehicleCleanup.kpi.totalWorld', { defaultValue: 'Total in World' })}
          </div>
          <div className="text-xl font-bold text-white mt-0.5 tabular-nums">
            {summary?.total_in_world ?? '-'}
          </div>
        </div>
        <div className="card p-3 border border-emerald-500/20">
          <div className="text-[11px] uppercase text-emerald-300/75">
            {t('tools.vehicleCleanup.kpi.ownedProtected', { defaultValue: 'Owned (Protected)' })}
          </div>
          <div className="text-xl font-bold text-emerald-300 mt-0.5 tabular-nums">
            {summary?.owned_excluded ?? '-'}
          </div>
        </div>
        <div className="card p-3 border border-sky-500/20">
          <div className="text-[11px] uppercase text-sky-300/75">
            {t('tools.vehicleCleanup.kpi.unownedTotal', { defaultValue: 'Unowned Candidates' })}
          </div>
          <div className="text-xl font-bold text-sky-300 mt-0.5 tabular-nums">
            {summary?.unowned_total ?? '-'}
          </div>
        </div>
        <div className="card p-3 border border-red-500/20">
          <div className="text-[11px] uppercase text-red-300/75">
            {t('tools.vehicleCleanup.kpi.unownedScrap', { defaultValue: 'Non-Functional (Scrap)' })}
          </div>
          <div className="text-xl font-bold text-red-300 mt-0.5 tabular-nums">
            {summary?.unowned_non_functional ?? '-'}
          </div>
        </div>
        <div className="card p-3 border border-amber-500/30 bg-amber-500/5 col-span-2 sm:col-span-1">
          <div className="text-[11px] uppercase text-amber-300/80">
            {t('tools.vehicleCleanup.kpi.selected', { defaultValue: 'Selected' })}
          </div>
          <div className="text-xl font-bold text-amber-300 mt-0.5 tabular-nums">
            {selectedIds.size}
          </div>
        </div>
      </div>

      {/* Filters Card */}
      <div className="card p-4 space-y-4">
        {/* Model filter chips */}
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs uppercase font-semibold text-white/55">
              {t('tools.vehicleCleanup.filters.modelsTitle', { defaultValue: 'Filter Map & List by Model' })}
            </span>
            {selectedModels.size > 0 && (
              <button
                type="button"
                onClick={() => setSelectedModels(new Set())}
                className="text-xs text-scum-orange hover:underline"
              >
                {t('tools.vehicleCleanup.filters.showAllModels', { defaultValue: 'Show all models' })}
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setSelectedModels(new Set())}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors ${
                selectedModels.size === 0
                  ? 'bg-scum-orange/20 border-scum-orange text-scum-orange'
                  : 'bg-white/5 border-white/10 text-white/70 hover:bg-white/10'
              }`}
            >
              {t('tools.vehicleCleanup.filters.allModels', { defaultValue: 'All' })} (
              {snapshot?.vehicles.length ?? 0})
            </button>
            {snapshot?.models.map((m) => {
              const active = selectedModels.has(m.label);
              return (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => toggleModelFilter(m.label)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors ${
                    active
                      ? 'bg-scum-orange/20 border-scum-orange text-scum-orange font-semibold'
                      : 'bg-white/5 border-white/10 text-white/75 hover:bg-white/10'
                  }`}
                >
                  {m.label} <span className="text-white/50">({m.count})</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Secondary filters */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="text-[11px] uppercase text-white/45 block mb-1">
              {t('tools.vehicleCleanup.filters.stateLabel', { defaultValue: 'Condition' })}
            </label>
            <select
              value={functionalFilter}
              onChange={(e) => setFunctionalFilter(e.target.value as FunctionalFilter)}
              style={{ colorScheme: 'dark' }}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1220] border border-white/10 text-white text-xs focus:outline-none focus:ring-2 focus:ring-scum-orange"
            >
              <option value="all">
                {t('tools.vehicleCleanup.filters.stateAll', { defaultValue: 'All unowned' })}
              </option>
              <option value="non_functional">
                {t('tools.vehicleCleanup.filters.stateScrap', { defaultValue: 'Non-functional (Scrap) only' })}
              </option>
              <option value="functional">
                {t('tools.vehicleCleanup.filters.stateFunctional', { defaultValue: 'Functional only' })}
              </option>
            </select>
          </div>

          <div>
            <label className="text-[11px] uppercase text-white/45 block mb-1">
              {t('tools.vehicleCleanup.filters.inactivityLabel', { defaultValue: 'Min. Time Without Interaction' })}
            </label>
            <select
              value={minInactivityHours}
              onChange={(e) => setMinInactivityHours(Number(e.target.value))}
              style={{ colorScheme: 'dark' }}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1220] border border-white/10 text-white text-xs focus:outline-none focus:ring-2 focus:ring-scum-orange"
            >
              <option value={0}>
                {t('tools.vehicleCleanup.filters.inactivityAny', { defaultValue: 'Any time' })}
              </option>
              <option value={6}>
                {t('tools.vehicleCleanup.filters.inactivity6h', { defaultValue: '> 6 hours' })}
              </option>
              <option value={24}>
                {t('tools.vehicleCleanup.filters.inactivity24h', { defaultValue: '> 24 hours (1 day)' })}
              </option>
              <option value={48}>
                {t('tools.vehicleCleanup.filters.inactivity48h', { defaultValue: '> 48 hours (2 days)' })}
              </option>
              <option value={72}>
                {t('tools.vehicleCleanup.filters.inactivity72h', { defaultValue: '> 72 hours (3 days)' })}
              </option>
              <option value={120}>
                {t('tools.vehicleCleanup.filters.inactivity120h', { defaultValue: '> 120 hours (5 days)' })}
              </option>
            </select>
          </div>

          <div>
            <label className="text-[11px] uppercase text-white/45 block mb-1">
              {t('tools.vehicleCleanup.filters.sectorLabel', { defaultValue: 'Sector' })}
            </label>
            <select
              value={sectorFilter}
              onChange={(e) => setSectorFilter(e.target.value)}
              style={{ colorScheme: 'dark' }}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1220] border border-white/10 text-white text-xs focus:outline-none focus:ring-2 focus:ring-scum-orange"
            >
              <option value="ALL">
                {t('tools.vehicleCleanup.filters.allSectors', { defaultValue: 'All sectors' })}
              </option>
              {availableSectors.map((sec) => (
                <option key={sec} value={sec}>
                  {sec}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-[11px] uppercase text-white/45 block mb-1">
              {t('tools.vehicleCleanup.filters.playerDistanceLabel', { defaultValue: 'Min Player Distance (m)' })}
            </label>
            <input
              type="number"
              min={0}
              max={2000}
              value={minPlayerDistanceM}
              onChange={(e) => setMinPlayerDistanceM(Math.max(0, Number(e.target.value) || 0))}
              className="w-full px-3 py-2 rounded-lg bg-[#0b1220] border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-2 focus:ring-scum-orange"
            />
          </div>

          <div>
            <label className="text-[11px] uppercase text-white/45 block mb-1">
              {t('tools.vehicleCleanup.filters.searchLabel', { defaultValue: 'Search ID / Model / Sector' })}
            </label>
            <div className="relative">
              <Search size={13} className="absolute left-2.5 top-2.5 text-white/40" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Ex: Laika, 70019, B2..."
                className="w-full pl-8 pr-3 py-2 rounded-lg bg-[#0b1220] border border-white/10 text-white text-xs focus:outline-none focus:ring-2 focus:ring-scum-orange"
              />
            </div>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-white/75 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={hideNearbyPlayers}
            onChange={(e) => setHideNearbyPlayers(e.target.checked)}
            className="w-4 h-4 rounded border-white/20 bg-white/5 text-scum-orange focus:ring-scum-orange"
          />
          <span>
            {t('tools.vehicleCleanup.filters.hideNearbyPlayers', {
              distance: minPlayerDistanceM,
              defaultValue: `Hide vehicles with an online player closer than ${minPlayerDistanceM}m`,
            })}
          </span>
        </label>
      </div>

      {/* Main 2-column Map + List layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-7">
          <VehicleCleanupMap
            vehicles={filteredVehicles}
            selectedIds={selectedIds}
            onToggleSelect={toggleVehicleSelection}
            focusedVehicleId={focusedVehicleId}
            onFocusVehicle={setFocusedVehicleId}
            minPlayerDistanceM={minPlayerDistanceM}
          />
        </div>

        <div className="lg:col-span-5 card p-4 space-y-3 border border-white/10">
          {/* Action bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-white/10">
            <div className="text-xs font-semibold text-white/80">
              {t('tools.vehicleCleanup.list.showingCount', {
                count: filteredVehicles.length,
                defaultValue: `${filteredVehicles.length} filtered vehicle(s)`,
              })}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={selectAllFiltered}
                disabled={filteredVehicles.length === 0}
                className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-[11px] text-white/80 disabled:opacity-40"
              >
                {t('tools.vehicleCleanup.list.selectFiltered', { defaultValue: 'Select filtered' })}
              </button>
              <button
                type="button"
                onClick={clearSelection}
                disabled={selectedIds.size === 0}
                className="px-2.5 py-1 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-[11px] text-white/80 disabled:opacity-40"
              >
                {t('tools.vehicleCleanup.list.clearSelection', { defaultValue: 'Clear' })}
              </button>
              <button
                type="button"
                onClick={openConfirmModal}
                disabled={selectedIds.size === 0}
                className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-red-600/85 hover:bg-red-600 border border-red-400/40 text-xs font-semibold text-white transition-colors disabled:opacity-40"
              >
                <Trash2 size={13} />
                <span>
                  {t('tools.vehicleCleanup.list.deleteSelected', {
                    count: selectedIds.size,
                    defaultValue: `Delete selected (${selectedIds.size})`,
                  })}
                </span>
              </button>
            </div>
          </div>

          {/* Candidate rows */}
          <div className="max-h-[640px] overflow-y-auto space-y-2 pr-1">
            {filteredVehicles.length === 0 ? (
              <div className="py-10 text-center text-sm text-white/45">
                {loading
                  ? t('tools.vehicleCleanup.list.loading', { defaultValue: 'Scanning SCUM.db...' })
                  : t('tools.vehicleCleanup.list.empty', {
                      defaultValue: 'No unowned vehicles match the current filters.',
                    })}
              </div>
            ) : (
              filteredVehicles.map((v) => {
                const isSelected = selectedIds.has(v.vehicle_entity_id);
                const isFocused = focusedVehicleId === v.vehicle_entity_id;
                const isScrap = v.is_vehicle_functional === 0;
                const playerClose =
                  minPlayerDistanceM > 0 &&
                  v.nearest_player_distance_m !== null &&
                  v.nearest_player_distance_m < minPlayerDistanceM;

                return (
                  <div
                    key={v.vehicle_entity_id}
                    className={`p-2.5 rounded-lg border transition-colors ${
                      isFocused
                        ? 'border-scum-orange/60 bg-scum-orange/10'
                        : isSelected
                          ? 'border-amber-400/50 bg-amber-500/10'
                          : 'border-white/10 bg-[#0b0e13]/60 hover:bg-white/5'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => toggleVehicleSelection(v.vehicle_entity_id)}
                        className="flex items-start gap-2.5 text-left min-w-0 flex-1"
                      >
                        <span className="mt-0.5 text-white/75 shrink-0">
                          {isSelected ? (
                            <CheckSquare size={16} className="text-amber-300" />
                          ) : (
                            <Square size={16} className="text-white/40" />
                          )}
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-xs font-bold text-white">{v.model_label}</span>
                            <span className="text-[10px] font-mono text-white/55">
                              #{v.vehicle_entity_id}
                            </span>
                            {v.sector && (
                              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-white/10 text-white/80">
                                {v.sector}
                              </span>
                            )}
                            <span
                              className={`text-[10px] font-semibold px-1.5 py-0.5 rounded border ${
                                isScrap
                                  ? 'bg-red-500/15 text-red-300 border-red-500/30'
                                  : 'bg-sky-500/15 text-sky-300 border-sky-500/30'
                              }`}
                            >
                              {isScrap
                                ? t('tools.vehicleCleanup.badges.scrapShort', { defaultValue: 'Scrap' })
                                : t('tools.vehicleCleanup.badges.functionalShort', {
                                    defaultValue: 'Functional',
                                  })}
                            </span>
                          </div>

                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-white/60">
                            <span className="inline-flex items-center gap-1">
                              <Clock size={11} />
                              {v.hours_since_last_access !== null
                                ? `${v.hours_since_last_access}h`
                                : '-'}
                            </span>
                            <span className="inline-flex items-center gap-1">
                              <Package size={11} />
                              {v.trunk_items_count}
                            </span>
                            {v.nearest_player_distance_m !== null && (
                              <span
                                className={`inline-flex items-center gap-1 ${
                                  playerClose ? 'text-amber-300 font-semibold' : ''
                                }`}
                              >
                                <Users size={11} />
                                {v.nearest_player_distance_m}m
                              </span>
                            )}
                          </div>
                        </div>
                      </button>

                      <button
                        type="button"
                        onClick={() => setFocusedVehicleId(v.vehicle_entity_id)}
                        className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-white/70 hover:text-white shrink-0"
                        title={t('tools.vehicleCleanup.list.locateOnMap', { defaultValue: 'Locate on map' })}
                      >
                        <Crosshair size={14} />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Mandatory 2-Step Confirmation Modal */}
      {confirmStep > 0 && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
          <div className="card w-full max-w-lg p-5 border border-red-500/40 bg-[#0d1117] space-y-4 shadow-2xl">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2.5 text-red-400">
                <AlertTriangle size={20} className="shrink-0" />
                <h3 className="text-base font-bold text-white">
                  {confirmStep === 1
                    ? t('tools.vehicleCleanup.confirm.step1Title', {
                        defaultValue: 'Confirmation 1/2 — Review Selected Vehicles',
                      })
                    : t('tools.vehicleCleanup.confirm.step2Title', {
                        defaultValue: 'Confirmation 2/2 — Permanent Manual Deletion',
                      })}
                </h3>
              </div>
              <button
                type="button"
                onClick={closeConfirmModal}
                disabled={submitting}
                className="p-1 rounded hover:bg-white/10 text-white/60 hover:text-white"
              >
                <X size={18} />
              </button>
            </div>

            {confirmStep === 1 ? (
              <div className="space-y-3 text-sm text-white/80">
                <p>
                  {t('tools.vehicleCleanup.confirm.step1Desc', {
                    count: selectedVehicles.length,
                    defaultValue: `You selected ${selectedVehicles.length} unowned vehicle(s) for permanent removal via DestroyVehicle.`,
                  })}
                </p>

                <div className="rounded-lg bg-[#0b0e13] border border-white/10 p-3 space-y-2 text-xs">
                  <div className="flex items-center justify-between text-white/75">
                    <span>
                      {t('tools.vehicleCleanup.badges.scrap', { defaultValue: 'Non-functional / Scrap' })}:
                    </span>
                    <span className="font-bold text-red-300">{selectedBreakdown.scrapCount}</span>
                  </div>
                  <div className="flex items-center justify-between text-white/75">
                    <span>
                      {t('tools.vehicleCleanup.badges.functional', { defaultValue: 'Functional' })}:
                    </span>
                    <span className="font-bold text-sky-300">{selectedBreakdown.funcCount}</span>
                  </div>
                  <div className="border-t border-white/10 pt-2 flex flex-wrap gap-1.5">
                    {selectedBreakdown.models.map(([label, cnt]) => (
                      <span
                        key={label}
                        className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-white/80"
                      >
                        {label}: <strong>{cnt}</strong>
                      </span>
                    ))}
                  </div>
                </div>

                {selectedBreakdown.nearbyCount > 0 && (
                  <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-2.5 text-xs text-amber-200 flex items-center gap-2">
                    <AlertTriangle size={15} className="shrink-0" />
                    <span>
                      {t('tools.vehicleCleanup.confirm.nearbySkipNote', {
                        count: selectedBreakdown.nearbyCount,
                        distance: minPlayerDistanceM,
                        defaultValue: `${selectedBreakdown.nearbyCount} selected vehicle(s) have a player closer than ${minPlayerDistanceM}m and will be safely skipped by the backend.`,
                      })}
                    </span>
                  </div>
                )}

                <p className="text-xs text-white/55">
                  {t('tools.vehicleCleanup.confirm.recheckNote', {
                    defaultValue:
                      'Before running DestroyVehicle, the backend re-checks ownership and player proximity to ensure no owned vehicle is ever deleted.',
                  })}
                </p>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={closeConfirmModal}
                    className="px-4 py-2 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-semibold text-white"
                  >
                    {t('tools.vehicleCleanup.confirm.cancel', { defaultValue: 'Cancel' })}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmStep(2)}
                    className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-semibold text-white"
                  >
                    {t('tools.vehicleCleanup.confirm.proceedStep2', {
                      defaultValue: 'Review final confirmation (1/2)',
                    })}
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-3 text-sm text-white/80">
                <p className="text-xs text-red-200 bg-red-500/10 border border-red-500/30 rounded-lg p-3">
                  {t('tools.vehicleCleanup.confirm.step2Warning', {
                    count: selectedVehicles.length,
                    defaultValue: `This action CANNOT be undone. It will send ${selectedVehicles.length} DestroyVehicle command(s) to the SCUM server for verified unowned vehicles.`,
                  })}
                </p>

                <div className="space-y-1.5">
                  <label className="text-xs text-white/75 block">
                    {t('tools.vehicleCleanup.confirm.typeInstruction', {
                      keyword: confirmTokenKeyword,
                      defaultValue: `Type ${confirmTokenKeyword} (or DELETE) below to confirm:`,
                    })}
                  </label>
                  <input
                    type="text"
                    autoFocus
                    value={confirmInput}
                    onChange={(e) => setConfirmInput(e.target.value)}
                    placeholder={confirmTokenKeyword}
                    className="w-full px-3 py-2 rounded-lg bg-[#0b0e13] border border-red-500/40 text-white font-mono text-sm uppercase focus:outline-none focus:ring-2 focus:ring-red-500"
                  />
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setConfirmStep(1)}
                    disabled={submitting}
                    className="px-4 py-2 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    {t('tools.vehicleCleanup.confirm.back', { defaultValue: 'Back' })}
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmDestroy}
                    disabled={!isConfirmTokenValid || submitting}
                    className="px-4 py-2 rounded-lg bg-red-600 hover:bg-red-500 text-xs font-bold text-white disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    {submitting
                      ? t('tools.vehicleCleanup.confirm.deleting', { defaultValue: 'Queueing commands...' })
                      : t('tools.vehicleCleanup.confirm.finalBtn', {
                          count: selectedVehicles.length,
                          defaultValue: `Confirm Permanent Deletion (2/2) — ${selectedVehicles.length}`,
                        })}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </ModuleToolPage>
  );
}
