import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Crosshair,
  Plus,
  Trash2,
  Play,
  Square,
  RefreshCw,
  Settings,
  MapPin,
  Package,
  Navigation,
  MessageSquare,
  RotateCcw,
  AlertTriangle,
  Zap,
  CheckCircle2,
  Coins,
  Clock,
  Calendar,
  Users,
} from 'lucide-react';
import { alert } from '@/lib/alert';
import { getShopAdminKits, type ShopAdminKit } from '@/services/shopAdmin';
import {
  listWarzoneArenas,
  createWarzoneArena,
  getWarzoneArenaDetails,
  updateWarzoneArena,
  deleteWarzoneArena,
  startWarzoneArena,
  stopWarzoneArena,
  dropWarzoneKitNow,
  syncWarzoneTaxiPoints,
  syncWarzoneDropPoints,
  syncWarzoneArenaKits,
  syncWarzoneDropRules,
  getWarzoneSettings,
  updateWarzoneSettings,
  resetWarzoneSettings,
  type WarzoneArena,
  type WarzoneArenaDetails,
  type WarzoneDropRule,
  type WarzonePoint,
  type WarzoneSettings,
} from '@/services/warzone';
import { WarzoneMapPreview, calculateRectSectorsLabel } from './WarzoneMapPreview';

const parseRawCoords = (coordStr: string): { x: number; y: number; z: number } | null => {
  if (!coordStr) return null;
  const str = coordStr.trim();
  const matchScum = str.match(/X=([\d.-]+)[,\s]+Y=([\d.-]+)[,\s]+Z=([\d.-]+)/i);
  if (matchScum) {
    return {
      x: parseFloat(matchScum[1]),
      y: parseFloat(matchScum[2]),
      z: parseFloat(matchScum[3]),
    };
  }
  const cleaned = str.replace(/,/g, ' ').replace(/{/g, ' ').replace(/}/g, ' ').replace(/\|/g, ' ');
  const parts = cleaned
    .split(/\s+/)
    .map((p) => {
      const cleanedVal = p.includes('=') ? p.split('=')[1] : p;
      const pClean = cleanedVal.replace(/[^\d.-]/g, '');
      return pClean ? parseFloat(pClean) : null;
    })
    .filter((v): v is number => v !== null && !isNaN(v));

  if (parts.length >= 3) {
    return { x: parts[0], y: parts[1], z: parts[2] };
  }
  return null;
};

const formatCoordRaw = (x: number, y: number, z: number): string =>
  `{X=${x.toFixed(3)} Y=${y.toFixed(3)} Z=${z.toFixed(3)}}`;

const calculateDurationMinutes = (start: string, end: string): number => {
  const [startH, startM] = start.split(':').map(Number);
  const [endH, endM] = end.split(':').map(Number);
  const startMinutes = startH * 60 + startM;
  let endMinutes = endH * 60 + endM;
  if (endMinutes <= startMinutes) {
    endMinutes += 24 * 60;
  }
  return Math.max(1, endMinutes - startMinutes);
};

const getEndTimeString = (startTime: string | null, durationMinutes: number): string => {
  if (!startTime) return '16:00';
  const timeOnly = startTime.includes('|') ? startTime.split('|')[0] : startTime;
  const [h, m] = timeOnly.split(':').map(Number);
  if (isNaN(h) || isNaN(m)) return '16:00';
  const totalMinutes = h * 60 + m + durationMinutes;
  const endH = Math.floor(totalMinutes / 60) % 24;
  const endM = totalMinutes % 60;
  return `${String(endH).padStart(2, '0')}:${String(endM).padStart(2, '0')}`;
};

const formatDuration = (minutes: number): string => {
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return hrs > 0 ? `${hrs}h${mins > 0 ? `${mins}m` : ''}` : `${mins}min`;
};

const MESSAGE_TEMPLATE_FIELDS: Array<{
  key: keyof WarzoneSettings;
  labelKey: string;
  defaultLabel: string;
  placeholders: string[];
}> = [
  {
    key: 'msg_pre_warning',
    labelKey: 'tools.warzone.msgPreWarning',
    defaultLabel: 'Pre-Start Warning (in-game)',
    placeholders: ['{arena}', '{sector}', '{minutes}'],
  },
  {
    key: 'msg_start',
    labelKey: 'tools.warzone.msgStart',
    defaultLabel: 'Warzone Started (in-game)',
    placeholders: ['{arena}', '{sector}', '{end_time}', '{kill_bonus}', '{death_penalty}', '{cooldown}'],
  },
  {
    key: 'msg_kit_drop',
    labelKey: 'tools.warzone.msgKitDrop',
    defaultLabel: 'Kit Dropped + Ongoing Notice (in-game)',
    placeholders: ['{kit}', '{arena}', '{sector}', '{end_time}'],
  },
  {
    key: 'msg_open_reminder',
    labelKey: 'tools.warzone.msgOpenReminder',
    defaultLabel: 'Open Warzone Invite (0/1 player or same squad)',
    placeholders: ['{arena}', '{sector}', '{end_time}', '{cooldown}', '{taxi_cost}'],
  },
  {
    key: 'msg_end',
    labelKey: 'tools.warzone.msgEnd',
    defaultLabel: 'Warzone Ended (in-game)',
    placeholders: ['{arena}', '{sector}'],
  },
  {
    key: 'msg_taxi_inactive',
    labelKey: 'tools.warzone.msgTaxiInactive',
    defaultLabel: '/warzone — Event Inactive',
    placeholders: ['{player}'],
  },
  {
    key: 'msg_taxi_unregistered',
    labelKey: 'tools.warzone.msgTaxiUnregistered',
    defaultLabel: '/warzone — Discord Not Linked',
    placeholders: ['{player}', '{arena}'],
  },
  {
    key: 'msg_taxi_cooldown',
    labelKey: 'tools.warzone.msgTaxiCooldown',
    defaultLabel: '/warzone — Cooldown Active',
    placeholders: ['{player}', '{time_left}', '{cooldown}'],
  },
  {
    key: 'msg_taxi_jailed',
    labelKey: 'tools.warzone.msgTaxiJailed',
    defaultLabel: '/warzone — Player Jailed',
    placeholders: ['{player}'],
  },
  {
    key: 'msg_taxi_lobby',
    labelKey: 'tools.warzone.msgTaxiLobby',
    defaultLabel: '/warzone — Player in Lobby',
    placeholders: ['{player}'],
  },
  {
    key: 'msg_taxi_insufficient_funds',
    labelKey: 'tools.warzone.msgTaxiInsufficientFunds',
    defaultLabel: '/warzone — Insufficient Balance',
    placeholders: ['{player}', '{arena}', '{taxi_cost}', '{balance}'],
  },
  {
    key: 'msg_taxi_success',
    labelKey: 'tools.warzone.msgTaxiSuccess',
    defaultLabel: '/warzone — Teleport Success',
    placeholders: ['{player}', '{arena}', '{sector}'],
  },
  {
    key: 'msg_kill_bonus',
    labelKey: 'tools.warzone.msgKillBonus',
    defaultLabel: 'PvP Kill Bonus (killer)',
    placeholders: ['{killer}', '{victim}', '{arena}', '{kill_bonus}'],
  },
  {
    key: 'msg_death_penalty',
    labelKey: 'tools.warzone.msgDeathPenalty',
    defaultLabel: 'PvP Death Penalty (victim)',
    placeholders: ['{killer}', '{victim}', '{arena}', '{death_penalty}'],
  },
  {
    key: 'msg_squad_tk_penalty',
    labelKey: 'tools.warzone.msgSquadTkPenalty',
    defaultLabel: 'Squad Team-Kill Penalty (both)',
    placeholders: ['{killer}', '{victim}', '{arena}', '{death_penalty}'],
  },
];

const DISCORD_LANGUAGE_OPTIONS = [
  { value: 'en', label: 'English (en)' },
  { value: 'pt-BR', label: 'Português (pt-BR)' },
  { value: 'es', label: 'Español (es)' },
  { value: 'fr', label: 'Français (fr)' },
  { value: 'de', label: 'Deutsch (de)' },
  { value: 'ar', label: 'العربية (ar)' },
  { value: 'nl', label: 'Nederlands (nl)' },
  { value: 'ru', label: 'Русский (ru)' },
  { value: 'zh-CN', label: '简体中文 (zh-CN)' },
];

const DEFAULT_DROP_RULES: WarzoneDropRule[] = [
  { min_players: 1, drops_count: 0, interval_minutes: 0 },
  { min_players: 2, drops_count: 1, interval_minutes: 10 },
  { min_players: 3, drops_count: 1, interval_minutes: 5 },
  { min_players: 4, drops_count: 2, interval_minutes: 7 },
];

export function WarzoneSection() {
  const { t } = useTranslation();

  // Arenas & selection
  const [arenas, setArenas] = useState<WarzoneArena[]>([]);
  const [selectedArenaId, setSelectedArenaId] = useState<number | null>(null);
  const [selectedDetails, setSelectedDetails] = useState<WarzoneArenaDetails | null>(null);
  const [allKits, setAllKits] = useState<ShopAdminKit[]>([]);
  const [loadingArenas, setLoadingArenas] = useState(false);
  const [loadingDetails, setLoadingDetails] = useState(false);

  // Settings drawer
  const [showSettingsDrawer, setShowSettingsDrawer] = useState(false);
  const [settings, setSettings] = useState<WarzoneSettings | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);

  // Create Arena form
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [createName, setCreateName] = useState('');
  const [createDesc, setCreateDesc] = useState('');
  const [createTopRaw, setCreateTopRaw] = useState('');
  const [createBottomRaw, setCreateBottomRaw] = useState('');
  const [createSectorOverride, setCreateSectorOverride] = useState('');
  const [createScheduleType, setCreateScheduleType] = useState<'manual' | 'daily'>('manual');
  const [createStartTime, setCreateStartTime] = useState('20:00');
  const [createEndTime, setCreateEndTime] = useState('21:00');
  const [createDurationManual, setCreateDurationManual] = useState(60);
  const [createRepeatDays, setCreateRepeatDays] = useState(false);
  const [createWeekdays, setCreateWeekdays] = useState<number[]>([]);
  const [createTaxiCooldown, setCreateTaxiCooldown] = useState(5);
  const [createTaxiCost, setCreateTaxiCost] = useState(0);
  const [createDropInterval, setCreateDropInterval] = useState(10);
  const [createInitialDrops, setCreateInitialDrops] = useState(2);
  const [createKillBonus, setCreateKillBonus] = useState(250);
  const [createDeathPenalty, setCreateDeathPenalty] = useState(100);

  // Inline Edit Arena state
  const [editingArenaId, setEditingArenaId] = useState<number | null>(null);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editTopRaw, setEditTopRaw] = useState('');
  const [editBottomRaw, setEditBottomRaw] = useState('');
  const [editSectorOverride, setEditSectorOverride] = useState('');
  const [editScheduleType, setEditScheduleType] = useState<'manual' | 'daily'>('manual');
  const [editStartTime, setEditStartTime] = useState('20:00');
  const [editEndTime, setEditEndTime] = useState('21:00');
  const [editDurationManual, setEditDurationManual] = useState(60);
  const [editRepeatDays, setEditRepeatDays] = useState(false);
  const [editWeekdays, setEditWeekdays] = useState<number[]>([]);
  const [editTaxiCooldown, setEditTaxiCooldown] = useState(5);
  const [editTaxiCost, setEditTaxiCost] = useState(0);
  const [editDropInterval, setEditDropInterval] = useState(10);
  const [editInitialDrops, setEditInitialDrops] = useState(2);
  const [editKillBonus, setEditKillBonus] = useState(250);
  const [editDeathPenalty, setEditDeathPenalty] = useState(100);

  // Selected arena sub-tabs & in-memory edits
  const [activeSubTab, setActiveSubTab] = useState<'taxi' | 'drops' | 'kits' | 'rules'>('taxi');
  const [editableTaxiPoints, setEditableTaxiPoints] = useState<WarzonePoint[]>([]);
  const [editableDropPoints, setEditableDropPoints] = useState<WarzonePoint[]>([]);
  const [editableKitIds, setEditableKitIds] = useState<string[]>([]);
  const [editableDropRules, setEditableDropRules] = useState<WarzoneDropRule[]>([]);
  const [savingSubItems, setSavingSubItems] = useState(false);

  const [newTaxiName, setNewTaxiName] = useState('');
  const [newTaxiCoord, setNewTaxiCoord] = useState('');
  const [newDropName, setNewDropName] = useState('');
  const [newDropCoord, setNewDropCoord] = useState('');
  const [kitSearch, setKitSearch] = useState('');

  const loadAll = async () => {
    setLoadingArenas(true);
    try {
      const [arenasRes, kitsRes, settingsRes] = await Promise.all([
        listWarzoneArenas(),
        getShopAdminKits(),
        getWarzoneSettings(),
      ]);
      if (arenasRes.success) {
        setArenas(arenasRes.data || []);
      }
      if (kitsRes.success && Array.isArray(kitsRes.data)) {
        setAllKits(kitsRes.data);
      }
      if (settingsRes.success) {
        setSettings(settingsRes.data);
      }
    } catch (e) {
      console.error('[WarzoneSection] Failed to load data:', e);
    } finally {
      setLoadingArenas(false);
    }
  };

  const loadArenaDetails = async (arenaId: number) => {
    setLoadingDetails(true);
    try {
      const res = await getWarzoneArenaDetails(arenaId);
      if (res.success) {
        setSelectedDetails(res.data);
        setEditableTaxiPoints(res.data.taxi_points || []);
        setEditableDropPoints(res.data.drop_points || []);
        setEditableKitIds(res.data.kit_ids || []);
        setEditableDropRules((res.data.drop_rules || []).map((r) => ({ ...r })));
      }
    } catch (e) {
      console.error('[WarzoneSection] Failed to load arena details:', e);
    } finally {
      setLoadingDetails(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    if (selectedArenaId !== null) {
      void loadArenaDetails(selectedArenaId);
    } else {
      setSelectedDetails(null);
      setEditableTaxiPoints([]);
      setEditableDropPoints([]);
      setEditableKitIds([]);
      setEditableDropRules([]);
    }
  }, [selectedArenaId]);

  const createParsedBounds = useMemo(() => {
    const top = parseRawCoords(createTopRaw);
    const bottom = parseRawCoords(createBottomRaw);
    const autoSector =
      top && bottom ? calculateRectSectorsLabel(top.x, top.y, bottom.x, bottom.y) : '';
    return { top, bottom, autoSector };
  }, [createTopRaw, createBottomRaw]);

  const editParsedBounds = useMemo(() => {
    const top = parseRawCoords(editTopRaw);
    const bottom = parseRawCoords(editBottomRaw);
    const autoSector =
      top && bottom ? calculateRectSectorsLabel(top.x, top.y, bottom.x, bottom.y) : '';
    return { top, bottom, autoSector };
  }, [editTopRaw, editBottomRaw]);

  const hasUnsavedSubChanges = useMemo(() => {
    if (!selectedDetails) return false;
    const dbTaxi = selectedDetails.taxi_points || [];
    if (editableTaxiPoints.length !== dbTaxi.length) return true;
    for (let i = 0; i < editableTaxiPoints.length; i++) {
      if (
        editableTaxiPoints[i].name !== dbTaxi[i].name ||
        editableTaxiPoints[i].x !== dbTaxi[i].x ||
        editableTaxiPoints[i].y !== dbTaxi[i].y ||
        editableTaxiPoints[i].z !== dbTaxi[i].z
      ) {
        return true;
      }
    }

    const dbDrop = selectedDetails.drop_points || [];
    if (editableDropPoints.length !== dbDrop.length) return true;
    for (let i = 0; i < editableDropPoints.length; i++) {
      if (
        editableDropPoints[i].name !== dbDrop[i].name ||
        editableDropPoints[i].x !== dbDrop[i].x ||
        editableDropPoints[i].y !== dbDrop[i].y ||
        editableDropPoints[i].z !== dbDrop[i].z
      ) {
        return true;
      }
    }

    const dbKits = selectedDetails.kit_ids || [];
    if (editableKitIds.length !== dbKits.length) return true;
    const setDb = new Set(dbKits);
    for (const k of editableKitIds) {
      if (!setDb.has(k)) return true;
    }

    const normRules = (list: WarzoneDropRule[]) =>
      [...list]
        .map((r) => {
          const drops = Math.max(0, Number(r.drops_count) || 0);
          return {
            min_players: Math.max(1, Number(r.min_players) || 1),
            drops_count: drops,
            interval_minutes: drops === 0 ? 0 : Math.max(1, Number(r.interval_minutes) || 1),
          };
        })
        .sort((a, b) => a.min_players - b.min_players);

    const edRules = normRules(editableDropRules);
    const dbRules = normRules(selectedDetails.drop_rules || []);
    if (edRules.length !== dbRules.length) return true;
    for (let i = 0; i < edRules.length; i++) {
      if (
        edRules[i].min_players !== dbRules[i].min_players ||
        edRules[i].drops_count !== dbRules[i].drops_count ||
        edRules[i].interval_minutes !== dbRules[i].interval_minutes
      ) {
        return true;
      }
    }
    return false;
  }, [selectedDetails, editableTaxiPoints, editableDropPoints, editableKitIds, editableDropRules]);

  const formatValidationMessage = (errors: string[]): string => {
    return errors
      .map((code) => {
        if (code === 'INVALID_ARENA_BOUNDS')
          return t('tools.warzone.errBounds', { defaultValue: 'Invalid rectangular bounds' });
        if (code === 'MIN_2_KITS_REQUIRED')
          return t('tools.warzone.errMinKits', { defaultValue: 'Minimum 2 valid kits required' });
        if (code === 'MIN_2_DROP_POINTS_REQUIRED')
          return t('tools.warzone.errMinDrops', { defaultValue: 'Minimum 2 kit drop points required' });
        if (code === 'MIN_1_TAXI_POINT_REQUIRED')
          return t('tools.warzone.errMinTaxi', { defaultValue: 'Minimum 1 taxi spawn point required' });
        return code;
      })
      .join(', ');
  };

  const handleCreateArena = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createName.trim()) return;
    if (!createParsedBounds.top || !createParsedBounds.bottom) {
      await alert({
        icon: 'warning',
        title: t('tools.warzone.invalidCoordsTitle', { defaultValue: 'Invalid Coordinates' }),
        text: t('tools.warzone.invalidBoundsMsg', {
          defaultValue: 'Please paste valid SCUM coordinates for both Top Corner and Bottom Corner.',
        }),
      });
      return;
    }

    const duration =
      createScheduleType === 'daily'
        ? calculateDurationMinutes(createStartTime, createEndTime)
        : Math.max(5, Number(createDurationManual) || 60);

    let scheduleValue: string | null = null;
    if (createScheduleType === 'daily') {
      scheduleValue = createRepeatDays
        ? `${createStartTime}|${createWeekdays.join(',')}`
        : createStartTime;
    }

    try {
      const res = await createWarzoneArena({
        name: createName.trim(),
        description: createDesc.trim(),
        top_x: createParsedBounds.top.x,
        top_y: createParsedBounds.top.y,
        top_z: createParsedBounds.top.z,
        bottom_x: createParsedBounds.bottom.x,
        bottom_y: createParsedBounds.bottom.y,
        bottom_z: createParsedBounds.bottom.z,
        sector_override: createSectorOverride.trim() || null,
        duration_minutes: duration,
        schedule_type: createScheduleType,
        schedule_value: scheduleValue,
        taxi_cooldown_minutes: Math.max(0, Number(createTaxiCooldown) || 0),
        taxi_cost: Math.max(0, Number(createTaxiCost) || 0),
        drop_interval_minutes: Math.max(1, Number(createDropInterval) || 10),
        initial_drop_count: Math.max(2, Number(createInitialDrops) || 2),
        kill_bonus: Math.max(0, Number(createKillBonus) || 0),
        death_penalty: Math.max(0, Number(createDeathPenalty) || 0),
      });
      if (res.success) {
        setShowCreateForm(false);
        setCreateName('');
        setCreateDesc('');
        setCreateTopRaw('');
        setCreateBottomRaw('');
        setCreateSectorOverride('');
        setCreateTaxiCost(0);
        await loadAll();
        setSelectedArenaId(res.data.arena_id);
        await alert({
          icon: 'success',
          title: t('tools.warzone.successTitle', { defaultValue: 'Success' }),
          text: t('tools.warzone.arenaCreatedMsg', {
            defaultValue: 'Warzone arena created! Configure taxi points, drop points, and at least 2 kits below.',
          }),
        });
      } else {
        await alert({
          icon: 'error',
          title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
          text: res.error || res.message,
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const openEditArena = (arena: WarzoneArena) => {
    setEditingArenaId(arena.arena_id);
    setEditName(arena.name);
    setEditDesc(arena.description || '');
    setEditTopRaw(formatCoordRaw(arena.top_x, arena.top_y, arena.top_z));
    setEditBottomRaw(formatCoordRaw(arena.bottom_x, arena.bottom_y, arena.bottom_z));
    setEditSectorOverride(arena.sector_override || '');
    setEditScheduleType(arena.schedule_type);
    const timeOnly = arena.schedule_value
      ? arena.schedule_value.includes('|')
        ? arena.schedule_value.split('|')[0]
        : arena.schedule_value
      : '20:00';
    setEditStartTime(timeOnly);
    setEditEndTime(getEndTimeString(timeOnly, arena.duration_minutes));
    setEditDurationManual(arena.duration_minutes);
    setEditRepeatDays(Boolean(arena.schedule_value && arena.schedule_value.includes('|')));
    const days =
      arena.schedule_value && arena.schedule_value.includes('|')
        ? arena.schedule_value
            .split('|')[1]
            .split(',')
            .filter((x) => x !== '')
            .map(Number)
        : [];
    setEditWeekdays(days);
    setEditTaxiCooldown(arena.taxi_cooldown_minutes);
    setEditTaxiCost(arena.taxi_cost ?? 0);
    setEditDropInterval(arena.drop_interval_minutes);
    setEditInitialDrops(arena.initial_drop_count || 2);
    setEditKillBonus(arena.kill_bonus);
    setEditDeathPenalty(arena.death_penalty);
  };

  const handleSaveArenaEdit = async (arena: WarzoneArena) => {
    if (!editName.trim() || !editParsedBounds.top || !editParsedBounds.bottom) {
      await alert({
        icon: 'warning',
        title: t('tools.warzone.invalidCoordsTitle', { defaultValue: 'Invalid Coordinates' }),
        text: t('tools.warzone.invalidBoundsMsg', {
          defaultValue: 'Please paste valid SCUM coordinates for both Top Corner and Bottom Corner.',
        }),
      });
      return;
    }

    const duration =
      editScheduleType === 'daily'
        ? calculateDurationMinutes(editStartTime, editEndTime)
        : Math.max(5, Number(editDurationManual) || 60);

    let scheduleValue: string | null = null;
    if (editScheduleType === 'daily') {
      scheduleValue = editRepeatDays ? `${editStartTime}|${editWeekdays.join(',')}` : editStartTime;
    }

    try {
      const res = await updateWarzoneArena(arena.arena_id, {
        name: editName.trim(),
        description: editDesc.trim(),
        top_x: editParsedBounds.top.x,
        top_y: editParsedBounds.top.y,
        top_z: editParsedBounds.top.z,
        bottom_x: editParsedBounds.bottom.x,
        bottom_y: editParsedBounds.bottom.y,
        bottom_z: editParsedBounds.bottom.z,
        sector_override: editSectorOverride.trim() || null,
        duration_minutes: duration,
        schedule_type: editScheduleType,
        schedule_value: scheduleValue,
        taxi_cooldown_minutes: Math.max(0, Number(editTaxiCooldown) || 0),
        taxi_cost: Math.max(0, Number(editTaxiCost) || 0),
        drop_interval_minutes: Math.max(1, Number(editDropInterval) || 10),
        initial_drop_count: Math.max(2, Number(editInitialDrops) || 2),
        kill_bonus: Math.max(0, Number(editKillBonus) || 0),
        death_penalty: Math.max(0, Number(editDeathPenalty) || 0),
      });
      if (res.success) {
        setEditingArenaId(null);
        await loadAll();
        if (selectedArenaId === arena.arena_id) {
          await loadArenaDetails(arena.arena_id);
        }
      } else {
        await alert({
          icon: 'error',
          title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
          text: res.error || res.message,
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const handleDeleteArena = async (arena: WarzoneArena) => {
    const confirm = await alert({
      icon: 'warning',
      title: t('tools.warzone.confirmDeleteTitle', { defaultValue: 'Delete Warzone arena?' }),
      text: t('tools.warzone.confirmDeleteText', {
        name: arena.name,
        defaultValue: `Are you sure you want to delete "${arena.name}" and all its taxi/drop coordinates?`,
      }),
      showCancelButton: true,
      confirmButtonText: t('tools.warzone.deleteBtn', { defaultValue: 'Delete' }),
      cancelButtonText: t('tools.warzone.cancelBtn', { defaultValue: 'Cancel' }),
    });
    if (!confirm.isConfirmed) return;

    try {
      const res = await deleteWarzoneArena(arena.arena_id);
      if (res.success) {
        if (selectedArenaId === arena.arena_id) setSelectedArenaId(null);
        await loadAll();
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const handleStartArena = async (arena: WarzoneArena) => {
    if (!arena.ready) {
      await alert({
        icon: 'warning',
        title: t('tools.warzone.notReadyTitle', { defaultValue: 'Arena Incomplete' }),
        text: formatValidationMessage(arena.validation_errors || []),
      });
      return;
    }
    try {
      const res = await startWarzoneArena(arena.arena_id);
      if (res.success) {
        await loadAll();
        if (selectedArenaId === arena.arena_id) await loadArenaDetails(arena.arena_id);
        await alert({
          icon: 'success',
          title: t('tools.warzone.startedTitle', { defaultValue: 'Warzone Started' }),
          text: t('tools.warzone.startedMsg', {
            name: arena.name,
            defaultValue: `${arena.name} is now active! Initial kits are dropping and the live card is posted in #warzone.`,
          }),
        });
      } else {
        await alert({
          icon: 'error',
          title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
          text: res.error || res.message,
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const handleStopArena = async (arena: WarzoneArena) => {
    try {
      const res = await stopWarzoneArena(arena.arena_id);
      if (res.success) {
        await loadAll();
        if (selectedArenaId === arena.arena_id) await loadArenaDetails(arena.arena_id);
        await alert({
          icon: 'success',
          title: t('tools.warzone.stoppedTitle', { defaultValue: 'Warzone Ended' }),
          text: t('tools.warzone.stoppedMsg', {
            name: arena.name,
            defaultValue: `${arena.name} has been ended and the Discord card updated.`,
          }),
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const handleDropNow = async (arena: WarzoneArena) => {
    try {
      const res = await dropWarzoneKitNow(arena.arena_id);
      if (res.success) {
        await loadAll();
        if (selectedArenaId === arena.arena_id) await loadArenaDetails(arena.arena_id);
        await alert({
          icon: 'success',
          title: t('tools.warzone.dropNowSuccessTitle', { defaultValue: 'Kit Dropped!' }),
          text: `${res.data.kit_name} → ${res.data.point_name}`,
        });
      } else {
        await alert({
          icon: 'error',
          title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
          text: res.error || res.message,
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    }
  };

  const handleAddTaxiPoint = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedArenaId || !newTaxiCoord.trim()) return;
    const parsed = parseRawCoords(newTaxiCoord);
    if (!parsed) {
      await alert({
        icon: 'warning',
        title: t('tools.warzone.invalidCoordsTitle', { defaultValue: 'Invalid Coordinates' }),
        text: t('tools.warzone.invalidPointMsg', {
          defaultValue: 'Could not extract X, Y, Z coordinates.',
        }),
      });
      return;
    }
    const label =
      newTaxiName.trim() ||
      t('tools.warzone.defaultTaxiPointName', {
        num: editableTaxiPoints.length + 1,
        defaultValue: `Taxi ${editableTaxiPoints.length + 1}`,
      });
    setEditableTaxiPoints((prev) => [
      ...prev,
      {
        point_id: -Date.now(),
        arena_id: selectedArenaId,
        name: label,
        x: parsed.x,
        y: parsed.y,
        z: parsed.z,
      },
    ]);
    setNewTaxiName('');
    setNewTaxiCoord('');
  };

  const handleAddDropPoint = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedArenaId || !newDropCoord.trim()) return;
    const parsed = parseRawCoords(newDropCoord);
    if (!parsed) {
      await alert({
        icon: 'warning',
        title: t('tools.warzone.invalidCoordsTitle', { defaultValue: 'Invalid Coordinates' }),
        text: t('tools.warzone.invalidPointMsg', {
          defaultValue: 'Could not extract X, Y, Z coordinates.',
        }),
      });
      return;
    }
    const label =
      newDropName.trim() ||
      t('tools.warzone.defaultDropPointName', {
        num: editableDropPoints.length + 1,
        defaultValue: `Drop ${editableDropPoints.length + 1}`,
      });
    setEditableDropPoints((prev) => [
      ...prev,
      {
        point_id: -Date.now(),
        arena_id: selectedArenaId,
        name: label,
        x: parsed.x,
        y: parsed.y,
        z: parsed.z,
      },
    ]);
    setNewDropName('');
    setNewDropCoord('');
  };

  const toggleKitSelection = (kitId: string) => {
    setEditableKitIds((prev) =>
      prev.includes(kitId) ? prev.filter((id) => id !== kitId) : [...prev, kitId]
    );
  };

  const handleAddDropRule = () => {
    const maxPlayers = editableDropRules.reduce((m, r) => Math.max(m, Number(r.min_players) || 0), 0);
    setEditableDropRules((prev) => [
      ...prev,
      {
        rule_id: -Date.now() - Math.floor(Math.random() * 1000),
        min_players: maxPlayers + 1,
        drops_count: 1,
        interval_minutes: 10,
      },
    ]);
  };

  const handleRestoreDefaultDropRules = () => {
    const base = Date.now();
    setEditableDropRules(
      DEFAULT_DROP_RULES.map((r, idx) => ({
        ...r,
        rule_id: -(base + idx + 1),
      }))
    );
  };

  const handleUpdateDropRuleField = (
    index: number,
    field: 'min_players' | 'drops_count' | 'interval_minutes',
    rawVal: number
  ) => {
    setEditableDropRules((prev) =>
      prev.map((rule, idx) => {
        if (idx !== index) return rule;
        if (field === 'min_players') {
          return { ...rule, min_players: Math.max(1, Number(rawVal) || 1) };
        }
        if (field === 'drops_count') {
          const nextDrops = Math.max(0, Number(rawVal) || 0);
          return {
            ...rule,
            drops_count: nextDrops,
            interval_minutes: nextDrops === 0 ? 0 : Math.max(1, Number(rule.interval_minutes) || 10),
          };
        }
        return {
          ...rule,
          interval_minutes: rule.drops_count === 0 ? 0 : Math.max(1, Number(rawVal) || 1),
        };
      })
    );
  };

  const handleSaveSubItems = async () => {
    if (!selectedArenaId) return;
    const seenPlayers = new Set<number>();
    for (const rule of editableDropRules) {
      const mp = Math.max(1, Number(rule.min_players) || 1);
      if (seenPlayers.has(mp)) {
        await alert({
          icon: 'warning',
          title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
          text: t('tools.warzone.duplicateRulePlayersError', {
            players: mp,
            defaultValue: `Duplicate player count (${mp}) in Drop Rules. Each rule must have a unique minimum player count.`,
          }),
        });
        return;
      }
      seenPlayers.add(mp);
    }

    const normalizedRules = [...editableDropRules]
      .map((r) => {
        const drops = Math.max(0, Number(r.drops_count) || 0);
        return {
          min_players: Math.max(1, Number(r.min_players) || 1),
          drops_count: drops,
          interval_minutes: drops === 0 ? 0 : Math.max(1, Number(r.interval_minutes) || 10),
        };
      })
      .sort((a, b) => a.min_players - b.min_players);

    setSavingSubItems(true);
    try {
      const [r1, r2, r3, r4] = await Promise.all([
        syncWarzoneTaxiPoints(
          selectedArenaId,
          editableTaxiPoints.map((p) => ({ name: p.name, x: p.x, y: p.y, z: p.z }))
        ),
        syncWarzoneDropPoints(
          selectedArenaId,
          editableDropPoints.map((p) => ({ name: p.name, x: p.x, y: p.y, z: p.z }))
        ),
        syncWarzoneArenaKits(selectedArenaId, editableKitIds),
        syncWarzoneDropRules(selectedArenaId, normalizedRules),
      ]);
      if (!r1.success || !r2.success || !r3.success || !r4.success) {
        throw new Error('Failed to sync Warzone configuration');
      }
      await loadAll();
      await loadArenaDetails(selectedArenaId);
      await alert({
        icon: 'success',
        title: t('tools.warzone.successTitle', { defaultValue: 'Success' }),
        text: t('tools.warzone.savedChangesMsg', { defaultValue: 'Warzone changes saved!' }),
      });
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.message || 'Error saving changes',
      });
    } finally {
      setSavingSubItems(false);
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSavingSettings(true);
    try {
      const res = await updateWarzoneSettings(settings);
      if (res.success) {
        setSettings(res.data);
        await alert({
          icon: 'success',
          title: t('tools.warzone.successTitle', { defaultValue: 'Success' }),
          text: t('tools.warzone.settingsSavedMsg', { defaultValue: 'Warzone settings & messages saved!' }),
        });
      }
    } catch (err: any) {
      await alert({
        icon: 'error',
        title: t('tools.warzone.errorTitle', { defaultValue: 'Error' }),
        text: err?.response?.data?.error || err?.message || 'Error',
      });
    } finally {
      setSavingSettings(false);
    }
  };

  const handleResetSettings = async () => {
    const confirm = await alert({
      icon: 'warning',
      title: t('tools.warzone.resetSettingsTitle', { defaultValue: 'Reset to English defaults?' }),
      text: t('tools.warzone.resetSettingsText', {
        defaultValue: 'This will restore all Warzone message templates back to the default English texts.',
      }),
      showCancelButton: true,
      confirmButtonText: t('tools.warzone.resetBtn', { defaultValue: 'Reset Defaults' }),
      cancelButtonText: t('tools.warzone.cancelBtn', { defaultValue: 'Cancel' }),
    });
    if (!confirm.isConfirmed) return;

    try {
      const res = await resetWarzoneSettings();
      if (res.success) {
        setSettings(res.data);
      }
    } catch (err: any) {
      console.error(err);
    }
  };

  const activeArenaCount = arenas.filter((a) => a.status === 'active').length;

  const filteredKits = useMemo(() => {
    const q = kitSearch.trim().toLowerCase();
    if (!q) return allKits;
    return allKits.filter(
      (k) =>
        k.name.toLowerCase().includes(q) ||
        String(k.code).includes(q) ||
        k.kit_id.toLowerCase().includes(q)
    );
  }, [allKits, kitSearch]);

  const formatArenaSchedule = (arena: WarzoneArena): string => {
    if (arena.schedule_type !== 'daily' || !arena.schedule_value) {
      return `${t('tools.warzone.scheduleManual', { defaultValue: 'Manual' })} (${formatDuration(arena.duration_minutes)})`;
    }
    const timePart = arena.schedule_value.includes('|')
      ? arena.schedule_value.split('|')[0]
      : arena.schedule_value;
    const endTime = getEndTimeString(timePart, arena.duration_minutes);
    return `${timePart} - ${endTime}`;
  };

  return (
    <div className="space-y-6">
      <div className="card p-6 space-y-4 border border-scum-orange/20 bg-white/[0.02]">
        {/* Section Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Crosshair className="text-scum-orange" size={22} />
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-bold text-white">
                  {t('tools.warzone.sectionTitle', { defaultValue: 'Warzone Event' })}
                </h2>
                {activeArenaCount > 0 && (
                  <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-red-500/20 border border-red-500/40 text-[10px] font-bold uppercase text-red-300 animate-pulse">
                    {t('tools.warzone.liveBadge', { defaultValue: 'Live' })}
                  </span>
                )}
              </div>
              <p className="text-xs text-white/50">
                {t('tools.warzone.sectionSubtitle', {
                  defaultValue:
                    'Configure Warzone arenas with rectangular bounds, random kit drops, anti-proximity /warzone taxi, PvP kill/death economy, and live #warzone Discord map card.',
                })}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void loadAll()}
              disabled={loadingArenas}
              className="p-2 rounded-lg border border-white/10 bg-white/5 text-white/80 hover:bg-white/10 hover:text-white"
              title={t('tools.warzone.refreshBtn', { defaultValue: 'Refresh' })}
            >
              <RefreshCw size={16} className={loadingArenas ? 'animate-spin' : ''} />
            </button>

            <button
              type="button"
              onClick={() => setShowSettingsDrawer((v) => !v)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
                showSettingsDrawer
                  ? 'border-scum-orange bg-scum-orange/20 text-scum-orange'
                  : 'border-white/10 bg-white/5 text-white/80 hover:bg-white/10 hover:text-white'
              }`}
            >
              <MessageSquare size={14} />
              <span>{t('tools.warzone.messagesSettingsBtn', { defaultValue: 'Messages & Settings' })}</span>
            </button>

            <button
              type="button"
              onClick={() => setShowCreateForm((v) => !v)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-scum-orange bg-scum-orange/15 text-scum-orange text-sm font-semibold hover:bg-scum-orange/25 transition-colors"
            >
              <Plus size={16} />
              <span>{t('tools.warzone.newArenaBtn', { defaultValue: 'New Arena' })}</span>
            </button>
          </div>
        </div>

        {/* Messages & Global Settings Drawer */}
        {showSettingsDrawer && settings && (
          <form
            onSubmit={handleSaveSettings}
            className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-4"
          >
            <div className="flex items-center justify-between gap-2 border-b border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <MessageSquare size={16} className="text-scum-orange" />
                <h3 className="text-sm font-bold text-white">
                  {t('tools.warzone.settingsDrawerTitle', {
                    defaultValue: 'Global Warzone Settings & Editable Messages',
                  })}
                </h3>
              </div>
              <button
                type="button"
                onClick={handleResetSettings}
                className="flex items-center gap-1 px-2.5 py-1 rounded bg-white/5 border border-white/10 text-[11px] text-white/70 hover:text-white hover:bg-white/10"
              >
                <RotateCcw size={12} />
                <span>{t('tools.warzone.resetBtn', { defaultValue: 'Reset Defaults' })}</span>
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.discordEmbedLang', { defaultValue: 'Discord Card Language' })}
                </label>
                <select
                  value={settings.discord_embed_language}
                  onChange={(e) =>
                    setSettings({ ...settings, discord_embed_language: e.target.value })
                  }
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs"
                >
                  {DISCORD_LANGUAGE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.broadcastMode', { defaultValue: 'In-Game Broadcast Mode' })}
                </label>
                <select
                  value={settings.send_mode}
                  onChange={(e) => setSettings({ ...settings, send_mode: e.target.value })}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs"
                >
                  <option value="chat">SendChat (Chat Box)</option>
                  <option value="announce">Announce (Screen Banner)</option>
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.chatColor', { defaultValue: 'Broadcast Chat Color' })}
                </label>
                <select
                  value={settings.chat_color}
                  onChange={(e) => setSettings({ ...settings, chat_color: e.target.value })}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs"
                >
                  <option value="2">2 - Green / Combat</option>
                  <option value="3">3 - Orange</option>
                  <option value="4">4 - Yellow</option>
                  <option value="6">6 - Cyan / Info</option>
                  <option value="7">7 - Red / Alert</option>
                  <option value="0">0 - White / Default</option>
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.preWarningMinutes', { defaultValue: 'Pre-Start Warning (min)' })}
                </label>
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={settings.pre_warning_minutes}
                  onChange={(e) =>
                    setSettings({ ...settings, pre_warning_minutes: e.target.value })
                  }
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs font-mono"
                />
              </div>

              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.openReminderCooldown', { defaultValue: 'Open Invite Cooldown (min, 0=off)' })}
                </label>
                <input
                  type="number"
                  min={0}
                  max={180}
                  value={settings.open_reminder_cooldown_minutes ?? '10'}
                  onChange={(e) =>
                    setSettings({ ...settings, open_reminder_cooldown_minutes: e.target.value })
                  }
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs font-mono"
                />
              </div>

              <div className="space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.taxiMinDist', { defaultValue: 'Taxi Min Safe Distance (m)' })}
                </label>
                <input
                  type="number"
                  min={10}
                  max={1000}
                  value={settings.taxi_min_distance_m}
                  onChange={(e) =>
                    setSettings({ ...settings, taxi_min_distance_m: e.target.value })
                  }
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#0b0e13] border border-white/10 text-white text-xs font-mono"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
              {MESSAGE_TEMPLATE_FIELDS.map((field) => (
                <div
                  key={field.key}
                  className="p-2.5 rounded-lg bg-[#0b0e13]/70 border border-white/5 space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <label className="text-[11px] font-semibold text-white/85">
                      {t(field.labelKey, { defaultValue: field.defaultLabel })}
                    </label>
                    <div className="flex flex-wrap gap-1">
                      {field.placeholders.map((ph) => (
                        <button
                          key={ph}
                          type="button"
                          onClick={() =>
                            setSettings({
                              ...settings,
                              [field.key]: `${settings[field.key]} ${ph}`.trim(),
                            })
                          }
                          className="px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-[9px] font-mono text-scum-orange hover:bg-scum-orange/20"
                          title={t('tools.warzone.insertPlaceholder', {
                            defaultValue: 'Click to append placeholder',
                          })}
                        >
                          {ph}
                        </button>
                      ))}
                    </div>
                  </div>
                  <input
                    type="text"
                    value={settings[field.key] || ''}
                    onChange={(e) => setSettings({ ...settings, [field.key]: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded bg-black/50 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                  />
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="submit"
                disabled={savingSettings}
                className="px-4 py-1.5 rounded-lg bg-scum-orange hover:bg-scum-orange-hover disabled:opacity-50 text-white text-xs font-semibold"
              >
                {savingSettings
                  ? t('tools.warzone.saving', { defaultValue: 'Saving...' })
                  : t('tools.warzone.saveSettingsBtn', { defaultValue: 'Save Settings' })}
              </button>
            </div>
          </form>
        )}

        {/* Create Arena Form */}
        {showCreateForm && (
          <form
            onSubmit={handleCreateArena}
            className="p-4 rounded-xl bg-black/30 border border-white/10 space-y-3"
          >
            <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
              <div className="md:col-span-5 space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.arenaNameLabel', { defaultValue: 'Arena Name (used in announcements)' })}
                </label>
                <input
                  type="text"
                  required
                  placeholder={t('tools.warzone.arenaNamePlaceholder', { defaultValue: 'Ex: Warzone Airfield' })}
                  value={createName}
                  onChange={(e) => setCreateName(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                />
              </div>

              <div className="md:col-span-5 space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.descriptionLabel', { defaultValue: 'Description (optional)' })}
                </label>
                <input
                  type="text"
                  placeholder={t('tools.warzone.descriptionPlaceholder', {
                    defaultValue: 'High-stakes PvP zone with weapon drops...',
                  })}
                  value={createDesc}
                  onChange={(e) => setCreateDesc(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                />
              </div>

              <div className="md:col-span-2 space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.sectorOverrideLabel', { defaultValue: 'Sector (auto/custom)' })}
                </label>
                <input
                  type="text"
                  placeholder={createParsedBounds.autoSector || 'Ex: B2'}
                  value={createSectorOverride}
                  onChange={(e) => setCreateSectorOverride(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                />
              </div>

              {/* Rectangular Area Coordinates */}
              <div className="md:col-span-6 space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.topCornerLabel', { defaultValue: 'Top Corner Coordinate' })}
                </label>
                <input
                  type="text"
                  required
                  placeholder="{X=... Y=... Z=...}"
                  value={createTopRaw}
                  onChange={(e) => setCreateTopRaw(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                />
                {createParsedBounds.top && (
                  <p className="text-[10px] text-green-400 font-mono">
                    X={createParsedBounds.top.x.toFixed(1)} Y={createParsedBounds.top.y.toFixed(1)} Z={createParsedBounds.top.z.toFixed(1)}
                  </p>
                )}
              </div>

              <div className="md:col-span-6 space-y-1">
                <label className="text-[10px] uppercase text-white/50 block">
                  {t('tools.warzone.bottomCornerLabel', { defaultValue: 'Bottom Corner Coordinate' })}
                </label>
                <input
                  type="text"
                  required
                  placeholder="{X=... Y=... Z=...}"
                  value={createBottomRaw}
                  onChange={(e) => setCreateBottomRaw(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                />
                {createParsedBounds.bottom && (
                  <p className="text-[10px] text-green-400 font-mono">
                    X={createParsedBounds.bottom.x.toFixed(1)} Y={createParsedBounds.bottom.y.toFixed(1)} Z={createParsedBounds.bottom.z.toFixed(1)}
                    {createParsedBounds.autoSector ? ` • ${createParsedBounds.autoSector}` : ''}
                  </p>
                )}
              </div>

              {/* Schedule + Intervals + Economy */}
              <div className="md:col-span-12 flex flex-wrap items-end gap-3 pt-1">
                <div className="space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.scheduleModeLabel', { defaultValue: 'Schedule' })}
                  </label>
                  <select
                    value={createScheduleType}
                    onChange={(e) => setCreateScheduleType(e.target.value as 'manual' | 'daily')}
                    className="px-2.5 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded-lg"
                  >
                    <option value="manual">{t('tools.warzone.scheduleManual', { defaultValue: 'Manual Only' })}</option>
                    <option value="daily">{t('tools.warzone.scheduleDaily', { defaultValue: 'Daily Schedule' })}</option>
                  </select>
                </div>

                {createScheduleType === 'daily' ? (
                  <>
                    <div className="w-24 space-y-1">
                      <label className="text-[10px] uppercase text-white/50 block">
                        {t('tools.events.startTime', { defaultValue: 'Start Time' })}
                      </label>
                      <input
                        type="time"
                        value={createStartTime}
                        onChange={(e) => setCreateStartTime(e.target.value)}
                        className="w-full px-2 py-1 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                      />
                    </div>
                    <div className="w-24 space-y-1">
                      <label className="text-[10px] uppercase text-white/50 block">
                        {t('tools.events.endTime', { defaultValue: 'End Time' })}
                      </label>
                      <input
                        type="time"
                        value={createEndTime}
                        onChange={(e) => setCreateEndTime(e.target.value)}
                        className="w-full px-2 py-1 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                      />
                    </div>
                  </>
                ) : (
                  <div className="w-28 space-y-1">
                    <label className="text-[10px] uppercase text-white/50 block">
                      {t('tools.warzone.durationMinutesLabel', { defaultValue: 'Duration (min)' })}
                    </label>
                    <input
                      type="number"
                      min={5}
                      value={createDurationManual}
                      onChange={(e) => setCreateDurationManual(Number(e.target.value))}
                      className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                    />
                  </div>
                )}

                <div className="w-28 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.taxiCooldownLabel', { defaultValue: '/warzone CD (min)' })}
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={createTaxiCooldown}
                    onChange={(e) => setCreateTaxiCooldown(Number(e.target.value))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>

                <div className="w-28 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.taxiCostLabel', { defaultValue: 'Taxi Cost (coins)' })}
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={createTaxiCost}
                    onChange={(e) => setCreateTaxiCost(Number(e.target.value))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>

                <div className="w-28 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.dropIntervalLabel', { defaultValue: 'Drop Interval (min)' })}
                  </label>
                  <input
                    type="number"
                    min={1}
                    value={createDropInterval}
                    onChange={(e) => setCreateDropInterval(Number(e.target.value))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>

                <div className="w-24 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.initialDropsLabel', { defaultValue: 'Initial Drops' })}
                  </label>
                  <input
                    type="number"
                    min={2}
                    value={createInitialDrops}
                    onChange={(e) => setCreateInitialDrops(Math.max(2, Number(e.target.value)))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>

                <div className="w-28 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.killBonusLabel', { defaultValue: 'Kill Bonus' })}
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={createKillBonus}
                    onChange={(e) => setCreateKillBonus(Number(e.target.value))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>

                <div className="w-28 space-y-1">
                  <label className="text-[10px] uppercase text-white/50 block">
                    {t('tools.warzone.deathPenaltyLabel', { defaultValue: 'Death Loss' })}
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={createDeathPenalty}
                    onChange={(e) => setCreateDeathPenalty(Number(e.target.value))}
                    className="w-full px-2 py-1.5 bg-[#0b0e13] border border-white/10 text-white text-xs rounded font-mono text-center"
                  />
                </div>
              </div>

              {createScheduleType === 'daily' && (
                <div className="md:col-span-12 flex flex-wrap items-center gap-3 pt-1">
                  <label className="flex items-center gap-2 text-xs text-white/70 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={createRepeatDays}
                      onChange={(e) => {
                        setCreateRepeatDays(e.target.checked);
                        if (!e.target.checked) setCreateWeekdays([]);
                      }}
                      className="rounded border-white/20 bg-white/5 text-scum-orange focus:ring-scum-orange"
                    />
                    <span>{t('tools.events.chooseDays', { defaultValue: 'Select weekdays' })}</span>
                  </label>
                  {createRepeatDays && (
                    <div className="flex items-center gap-1">
                      {[0, 1, 2, 3, 4, 5, 6].map((idx) => {
                        const isSelected = createWeekdays.includes(idx);
                        return (
                          <button
                            key={idx}
                            type="button"
                            onClick={() =>
                              setCreateWeekdays(
                                isSelected
                                  ? createWeekdays.filter((d) => d !== idx)
                                  : [...createWeekdays, idx].sort((a, b) => a - b)
                              )
                            }
                            className={`w-6 h-6 rounded-full text-[10px] font-bold border transition-all ${
                              isSelected
                                ? 'bg-scum-orange border-scum-orange text-white'
                                : 'bg-white/5 border-white/10 text-white/60 hover:bg-white/10'
                            }`}
                          >
                            {t(`tools.events.dayLetter_${idx}`)}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-white/10">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="px-3 py-1.5 rounded-lg border border-white/10 text-white/80 hover:bg-white/5 text-xs"
              >
                {t('tools.warzone.cancelBtn', { defaultValue: 'Cancel' })}
              </button>
              <button
                type="submit"
                className="px-4 py-1.5 rounded-lg bg-scum-orange hover:bg-scum-orange-hover text-white text-xs font-semibold"
              >
                {t('tools.warzone.saveArenaBtn', { defaultValue: 'Save Warzone Arena' })}
              </button>
            </div>
          </form>
        )}

        {/* Arenas Grid */}
        {arenas.length === 0 ? (
          <div className="text-center py-8 text-white/40 text-sm">
            {t('tools.warzone.noArenas', {
              defaultValue: 'No Warzone arenas configured. Click "New Arena" to get started.',
            })}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {arenas.map((arena) => {
              if (editingArenaId === arena.arena_id) {
                return (
                  <div
                    key={arena.arena_id}
                    onClick={(e) => e.stopPropagation()}
                    className="p-3.5 rounded-xl border border-scum-orange bg-scum-orange/5 space-y-2.5 text-left"
                  >
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block">
                          {t('tools.warzone.arenaNameShort', { defaultValue: 'Arena Name' })}
                        </label>
                        <input
                          type="text"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-xs"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block">
                          {t('tools.warzone.sectorOverrideShort', { defaultValue: 'Sector' })}
                        </label>
                        <input
                          type="text"
                          placeholder={editParsedBounds.autoSector || 'Auto'}
                          value={editSectorOverride}
                          onChange={(e) => setEditSectorOverride(e.target.value)}
                          className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-xs font-mono"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="text-[9px] uppercase text-white/40 block">
                        {t('tools.warzone.descriptionShort', { defaultValue: 'Description' })}
                      </label>
                      <input
                        type="text"
                        value={editDesc}
                        onChange={(e) => setEditDesc(e.target.value)}
                        className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-xs"
                      />
                    </div>

                    <div className="grid grid-cols-1 gap-1.5">
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block">
                          {t('tools.warzone.topCornerLabel', { defaultValue: 'Top Corner Coordinate' })}
                        </label>
                        <input
                          type="text"
                          value={editTopRaw}
                          onChange={(e) => setEditTopRaw(e.target.value)}
                          className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block">
                          {t('tools.warzone.bottomCornerLabel', { defaultValue: 'Bottom Corner Coordinate' })}
                        </label>
                        <input
                          type="text"
                          value={editBottomRaw}
                          onChange={(e) => setEditBottomRaw(e.target.value)}
                          className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block">
                          {t('tools.warzone.scheduleModeLabel', { defaultValue: 'Schedule' })}
                        </label>
                        <select
                          value={editScheduleType}
                          onChange={(e) => setEditScheduleType(e.target.value as 'manual' | 'daily')}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px]"
                        >
                          <option value="manual">Manual</option>
                          <option value="daily">Daily</option>
                        </select>
                      </div>
                      {editScheduleType === 'daily' ? (
                        <>
                          <div>
                            <label className="text-[9px] uppercase text-white/40 block">Start</label>
                            <input
                              type="time"
                              value={editStartTime}
                              onChange={(e) => setEditStartTime(e.target.value)}
                              className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono"
                            />
                          </div>
                          <div>
                            <label className="text-[9px] uppercase text-white/40 block">End</label>
                            <input
                              type="time"
                              value={editEndTime}
                              onChange={(e) => setEditEndTime(e.target.value)}
                              className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono"
                            />
                          </div>
                        </>
                      ) : (
                        <div className="col-span-2">
                          <label className="text-[9px] uppercase text-white/40 block">Duration (min)</label>
                          <input
                            type="number"
                            min={5}
                            value={editDurationManual}
                            onChange={(e) => setEditDurationManual(Number(e.target.value))}
                            className="w-full px-2 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono"
                          />
                        </div>
                      )}
                    </div>

                    {editScheduleType === 'daily' && (
                      <div className="space-y-1">
                        <label className="flex items-center gap-1.5 text-[10px] text-white/60 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={editRepeatDays}
                            onChange={(e) => {
                              setEditRepeatDays(e.target.checked);
                              if (!e.target.checked) setEditWeekdays([]);
                            }}
                          />
                          <span>{t('tools.events.chooseDays', { defaultValue: 'Select weekdays' })}</span>
                        </label>
                        {editRepeatDays && (
                          <div className="flex gap-1">
                            {[0, 1, 2, 3, 4, 5, 6].map((idx) => {
                              const sel = editWeekdays.includes(idx);
                              return (
                                <button
                                  key={idx}
                                  type="button"
                                  onClick={() =>
                                    setEditWeekdays(
                                      sel
                                        ? editWeekdays.filter((d) => d !== idx)
                                        : [...editWeekdays, idx].sort((a, b) => a - b)
                                    )
                                  }
                                  className={`w-5 h-5 rounded-full text-[9px] font-bold border ${
                                    sel
                                      ? 'bg-scum-orange border-scum-orange text-white'
                                      : 'bg-white/5 border-white/10 text-white/50'
                                  }`}
                                >
                                  {t(`tools.events.dayLetter_${idx}`)}
                                </button>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    )}

                    <div className="grid grid-cols-3 gap-1.5">
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.taxiCooldownLabel', { defaultValue: '/warzone CD (min)' })}
                        </label>
                        <input
                          type="number"
                          min={0}
                          value={editTaxiCooldown}
                          onChange={(e) => setEditTaxiCooldown(Number(e.target.value))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.taxiCostLabel', { defaultValue: 'Taxi Cost (coins)' })}
                        </label>
                        <input
                          type="number"
                          min={0}
                          value={editTaxiCost}
                          onChange={(e) => setEditTaxiCost(Number(e.target.value))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.dropIntervalLabel', { defaultValue: 'Drop Interval (min)' })}
                        </label>
                        <input
                          type="number"
                          min={1}
                          value={editDropInterval}
                          onChange={(e) => setEditDropInterval(Number(e.target.value))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.initialDropsLabel', { defaultValue: 'Initial Drops' })}
                        </label>
                        <input
                          type="number"
                          min={2}
                          value={editInitialDrops}
                          onChange={(e) => setEditInitialDrops(Math.max(2, Number(e.target.value)))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.killBonusLabel', { defaultValue: 'Kill Bonus' })}
                        </label>
                        <input
                          type="number"
                          min={0}
                          value={editKillBonus}
                          onChange={(e) => setEditKillBonus(Number(e.target.value))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                      <div>
                        <label className="text-[9px] uppercase text-white/40 block truncate">
                          {t('tools.warzone.deathPenaltyLabel', { defaultValue: 'Death Loss' })}
                        </label>
                        <input
                          type="number"
                          min={0}
                          value={editDeathPenalty}
                          onChange={(e) => setEditDeathPenalty(Number(e.target.value))}
                          className="w-full px-1.5 py-1 rounded bg-[#0b0e13] border border-white/10 text-white text-[11px] font-mono text-center"
                        />
                      </div>
                    </div>

                    <div className="flex justify-between gap-2 pt-2 border-t border-white/10">
                      <button
                        type="button"
                        onClick={() => setEditingArenaId(null)}
                        className="px-2.5 py-1 rounded border border-white/10 text-white/70 text-[11px]"
                      >
                        {t('tools.warzone.cancelBtn', { defaultValue: 'Cancel' })}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleSaveArenaEdit(arena)}
                        className="px-3 py-1 rounded bg-green-600 hover:bg-green-700 text-white text-[11px] font-semibold"
                      >
                        {t('tools.warzone.saveShortBtn', { defaultValue: 'Save' })}
                      </button>
                    </div>
                  </div>
                );
              }

              const isSelected = selectedArenaId === arena.arena_id;
              const isActive = arena.status === 'active';
              return (
                <div
                  key={arena.arena_id}
                  onClick={() => setSelectedArenaId(isSelected ? null : arena.arena_id)}
                  className={`p-3.5 rounded-xl border text-left cursor-pointer transition-all flex flex-col justify-between gap-3 ${
                    isSelected
                      ? 'border-scum-orange bg-scum-orange/5 shadow-lg shadow-scum-orange/5'
                      : 'border-white/10 bg-white/5 hover:bg-white/8 hover:border-white/15'
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <h3 className="font-bold text-white text-sm truncate" title={arena.name}>
                            {arena.name}
                          </h3>
                          <span className="px-1.5 py-0.5 rounded bg-white/10 text-[10px] font-mono font-bold text-scum-orange shrink-0">
                            {arena.sector}
                          </span>
                        </div>
                        <p className="text-[11px] text-white/50 line-clamp-1 mt-0.5">
                          {arena.description ||
                            t('tools.warzone.noDescription', { defaultValue: 'No description' })}
                        </p>
                      </div>
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[9px] font-bold uppercase tracking-wider shrink-0 ${
                          isActive
                            ? 'bg-red-500/20 text-red-300 border border-red-500/40 animate-pulse'
                            : 'bg-white/10 text-white/40'
                        }`}
                      >
                        {isActive
                          ? t('tools.warzone.activeStatus', { defaultValue: 'Active' })
                          : t('tools.warzone.inactiveStatus', { defaultValue: 'Inactive' })}
                      </span>
                    </div>

                    {/* Readiness & Counts */}
                    <div className="flex flex-wrap items-center gap-2 text-[10px] text-white/65 pt-1">
                      <span className="inline-flex items-center gap-1">
                        <Calendar size={11} className="text-scum-orange" />
                        {formatArenaSchedule(arena)}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock size={11} className="text-scum-orange" />
                        CD {arena.taxi_cooldown_minutes}m / Drop {arena.drop_interval_minutes}m
                      </span>
                      <span className="inline-flex items-center gap-1 text-emerald-300">
                        <Coins size={11} />
                        +{arena.kill_bonus} / -{arena.death_penalty} • Taxi:{' '}
                        {(arena.taxi_cost ?? 0) > 0
                          ? `${arena.taxi_cost} coins`
                          : t('tools.warzone.taxiFree', { defaultValue: 'Free' })}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                          arena.taxi_points_count >= 1
                            ? 'bg-blue-500/10 border-blue-500/30 text-blue-300'
                            : 'bg-red-500/10 border-red-500/30 text-red-300'
                        }`}
                      >
                        Taxi: {arena.taxi_points_count}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                          arena.drop_points_count >= 2
                            ? 'bg-amber-500/10 border-amber-500/30 text-amber-300'
                            : 'bg-red-500/10 border-red-500/30 text-red-300'
                        }`}
                      >
                        Drops: {arena.drop_points_count}/2+
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                          arena.kits_count >= 2
                            ? 'bg-green-500/10 border-green-500/30 text-green-300'
                            : 'bg-red-500/10 border-red-500/30 text-red-300'
                        }`}
                      >
                        Kits: {arena.kits_count}/2+
                      </span>
                      {!arena.ready && (
                        <span
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-[10px] text-amber-300"
                          title={formatValidationMessage(arena.validation_errors || [])}
                        >
                          <AlertTriangle size={10} />
                          {t('tools.warzone.incompleteBadge', { defaultValue: 'Setup required' })}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Card Footer Buttons */}
                  <div className="flex items-center justify-between pt-2 border-t border-white/5">
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleDeleteArena(arena);
                        }}
                        className="p-1.5 rounded hover:bg-red-500/10 text-white/40 hover:text-red-400 transition-colors"
                        title={t('tools.warzone.deleteBtn', { defaultValue: 'Delete' })}
                      >
                        <Trash2 size={13} />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          openEditArena(arena);
                        }}
                        className="p-1.5 rounded hover:bg-white/10 text-white/40 hover:text-white transition-colors"
                        title={t('tools.warzone.editBtn', { defaultValue: 'Edit' })}
                      >
                        <Settings size={13} />
                      </button>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {isActive && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleDropNow(arena);
                          }}
                          className="flex items-center gap-1 px-2 py-1 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30 text-[10px] font-semibold hover:bg-amber-500/30 transition-colors"
                          title={t('tools.warzone.dropNowTooltip', {
                            defaultValue: 'Drop 1 random kit immediately',
                          })}
                        >
                          <Zap size={11} />
                          <span>{t('tools.warzone.dropNowBtn', { defaultValue: 'Drop Now' })}</span>
                        </button>
                      )}

                      {isActive ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleStopArena(arena);
                          }}
                          className="flex items-center gap-1 px-2.5 py-1 rounded bg-red-500/25 text-red-300 border border-red-500/30 text-[10px] font-semibold hover:bg-red-500/35 transition-colors"
                        >
                          <Square size={10} />
                          <span>{t('tools.warzone.stopBtn', { defaultValue: 'Stop' })}</span>
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleStartArena(arena);
                          }}
                          className={`flex items-center gap-1 px-2.5 py-1 rounded text-[10px] font-semibold transition-colors ${
                            arena.ready
                              ? 'bg-green-500/25 text-green-300 border border-green-500/30 hover:bg-green-500/35'
                              : 'bg-white/5 text-white/35 border border-white/10 hover:bg-white/10'
                          }`}
                        >
                          <Play size={10} />
                          <span>{t('tools.warzone.startBtn', { defaultValue: 'Start' })}</span>
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Selected Arena Details + Map Preview */}
      {selectedArenaId && selectedDetails && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left Configuration Panel (Taxi Points, Drop Points, Kits) */}
            <div className="lg:col-span-7 card p-5 space-y-4 border border-white/10">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                <div>
                  <h3 className="text-sm font-bold text-white">
                    {selectedDetails.name} ({selectedDetails.sector})
                  </h3>
                  <p className="text-[11px] text-white/50">
                    {t('tools.warzone.detailSubtitle', {
                      defaultValue:
                        'Configure taxi spawns, secret kit drop points, and the Warzone weapon kit pool.',
                    })}
                  </p>
                </div>

                {/* Sub-tabs */}
                <div className="flex items-center gap-1 bg-[#0b0e13] p-1 rounded-lg border border-white/10">
                  <button
                    type="button"
                    onClick={() => setActiveSubTab('taxi')}
                    className={`flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                      activeSubTab === 'taxi'
                        ? 'bg-scum-orange text-white'
                        : 'text-white/60 hover:text-white'
                    }`}
                  >
                    <Navigation size={12} />
                    <span>
                      {t('tools.warzone.tabTaxi', { defaultValue: 'Taxi' })} ({editableTaxiPoints.length})
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveSubTab('drops')}
                    className={`flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                      activeSubTab === 'drops'
                        ? 'bg-scum-orange text-white'
                        : 'text-white/60 hover:text-white'
                    }`}
                  >
                    <MapPin size={12} />
                    <span>
                      {t('tools.warzone.tabDrops', { defaultValue: 'Drops' })} ({editableDropPoints.length})
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveSubTab('kits')}
                    className={`flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                      activeSubTab === 'kits'
                        ? 'bg-scum-orange text-white'
                        : 'text-white/60 hover:text-white'
                    }`}
                  >
                    <Package size={12} />
                    <span>
                      {t('tools.warzone.tabKits', { defaultValue: 'Kits' })} ({editableKitIds.length})
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveSubTab('rules')}
                    className={`flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold transition-colors ${
                      activeSubTab === 'rules'
                        ? 'bg-scum-orange text-white'
                        : 'text-white/60 hover:text-white'
                    }`}
                  >
                    <Users size={12} />
                    <span>
                      {t('tools.warzone.tabDropRules', { defaultValue: 'Drop Rules' })} ({editableDropRules.length})
                    </span>
                  </button>
                </div>
              </div>

              {loadingDetails ? (
                <div className="py-8 text-center text-xs text-white/40">
                  {t('tools.warzone.loadingDetails', { defaultValue: 'Loading arena details...' })}
                </div>
              ) : activeSubTab === 'taxi' ? (
                <div className="space-y-3">
                  <p className="text-xs text-white/60">
                    {t('tools.warzone.taxiHelp', {
                      defaultValue:
                        'Add spawn locations around the Warzone for /warzone. SSM automatically picks a random point farthest from nearby players.',
                    })}
                  </p>
                  <form onSubmit={handleAddTaxiPoint} className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                    <input
                      type="text"
                      placeholder={t('tools.warzone.taxiPointNamePlaceholder', {
                        defaultValue: 'Point name (ex: North Hangar)',
                      })}
                      value={newTaxiName}
                      onChange={(e) => setNewTaxiName(e.target.value)}
                      className="sm:col-span-4 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                    />
                    <input
                      type="text"
                      required
                      placeholder="{X=... Y=... Z=...}"
                      value={newTaxiCoord}
                      onChange={(e) => setNewTaxiCoord(e.target.value)}
                      className="sm:col-span-6 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                    />
                    <button
                      type="submit"
                      className="sm:col-span-2 px-3 py-1.5 rounded-lg bg-scum-orange/20 border border-scum-orange/45 text-scum-orange hover:bg-scum-orange/30 text-xs font-semibold flex items-center justify-center gap-1"
                    >
                      <Plus size={14} />
                      <span>{t('tools.warzone.addBtn', { defaultValue: 'Add' })}</span>
                    </button>
                  </form>

                  <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                    {editableTaxiPoints.length === 0 ? (
                      <div className="text-xs text-white/40 text-center py-4 font-mono">
                        {t('tools.warzone.noTaxiPoints', { defaultValue: 'No taxi points added yet.' })}
                      </div>
                    ) : (
                      editableTaxiPoints.map((pt) => (
                        <div
                          key={pt.point_id}
                          className="flex items-center justify-between gap-2 p-2.5 rounded bg-[#0b0e13]/60 border border-white/5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="font-bold text-white/90 truncate">{pt.name}</div>
                            <div className="font-mono text-[10px] text-white/45 truncate">
                              X: {pt.x.toFixed(2)} | Y: {pt.y.toFixed(2)} | Z: {pt.z.toFixed(2)}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setEditableTaxiPoints((prev) =>
                                prev.filter((item) => item.point_id !== pt.point_id)
                              )
                            }
                            className="p-1 text-white/40 hover:text-red-400 shrink-0"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ) : activeSubTab === 'drops' ? (
                <div className="space-y-3">
                  <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/25 text-xs text-amber-200/90">
                    {t('tools.warzone.dropSecretNote', {
                      defaultValue:
                        'Drop point names are for your internal organization in SSM only — game chat only announces the kit name and Warzone arena name, never the exact spot. Minimum 2 drop points required.',
                    })}
                  </div>
                  <form onSubmit={handleAddDropPoint} className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                    <input
                      type="text"
                      placeholder={t('tools.warzone.dropPointNamePlaceholder', {
                        defaultValue: 'Spot name (ex: Control Tower)',
                      })}
                      value={newDropName}
                      onChange={(e) => setNewDropName(e.target.value)}
                      className="sm:col-span-4 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                    />
                    <input
                      type="text"
                      required
                      placeholder="{X=... Y=... Z=...}"
                      value={newDropCoord}
                      onChange={(e) => setNewDropCoord(e.target.value)}
                      className="sm:col-span-6 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-xs font-mono focus:outline-none focus:ring-1 focus:ring-scum-orange"
                    />
                    <button
                      type="submit"
                      className="sm:col-span-2 px-3 py-1.5 rounded-lg bg-scum-orange/20 border border-scum-orange/45 text-scum-orange hover:bg-scum-orange/30 text-xs font-semibold flex items-center justify-center gap-1"
                    >
                      <Plus size={14} />
                      <span>{t('tools.warzone.addBtn', { defaultValue: 'Add' })}</span>
                    </button>
                  </form>

                  <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                    {editableDropPoints.length === 0 ? (
                      <div className="text-xs text-white/40 text-center py-4 font-mono">
                        {t('tools.warzone.noDropPoints', { defaultValue: 'No drop points added yet.' })}
                      </div>
                    ) : (
                      editableDropPoints.map((pt) => (
                        <div
                          key={pt.point_id}
                          className="flex items-center justify-between gap-2 p-2.5 rounded bg-[#0b0e13]/60 border border-white/5 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="font-bold text-white/90 truncate">{pt.name}</div>
                            <div className="font-mono text-[10px] text-white/45 truncate">
                              X: {pt.x.toFixed(2)} | Y: {pt.y.toFixed(2)} | Z: {pt.z.toFixed(2)}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setEditableDropPoints((prev) =>
                                prev.filter((item) => item.point_id !== pt.point_id)
                              )
                            }
                            className="p-1 text-white/40 hover:text-red-400 shrink-0"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ) : activeSubTab === 'kits' ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs text-white/60">
                      {t('tools.warzone.kitsHelp', {
                        defaultValue:
                          'Select at least 2 weapon kits. Disabled kits (off store) are recommended so players cannot buy them with /kit.',
                      })}
                    </p>
                    <input
                      type="text"
                      placeholder={t('tools.warzone.searchKitsPlaceholder', { defaultValue: 'Filter kits...' })}
                      value={kitSearch}
                      onChange={(e) => setKitSearch(e.target.value)}
                      className="px-2.5 py-1 rounded bg-white/5 border border-white/10 text-white text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                    />
                  </div>

                  <div className="space-y-2 max-h-[290px] overflow-y-auto pr-1">
                    {filteredKits.length === 0 ? (
                      <div className="text-xs text-white/40 text-center py-4 font-mono">
                        {t('tools.warzone.noKitsAvailable', {
                          defaultValue: 'No kits found. Create kits in Tools -> Kits first.',
                        })}
                      </div>
                    ) : (
                      filteredKits.map((kit) => {
                        const checked = editableKitIds.includes(kit.kit_id);
                        const isOffStore = !kit.enabled;
                        const hasItems = (kit.items || []).length > 0;
                        return (
                          <label
                            key={kit.kit_id}
                            className={`flex items-center justify-between gap-3 p-2.5 rounded-lg border cursor-pointer transition-colors ${
                              checked
                                ? 'bg-scum-orange/10 border-scum-orange/50'
                                : 'bg-[#0b0e13]/60 border-white/5 hover:border-white/15'
                            }`}
                          >
                            <div className="flex items-center gap-3 min-w-0">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleKitSelection(kit.kit_id)}
                                className="w-4 h-4 rounded border-white/20 bg-white/5 text-scum-orange focus:ring-scum-orange"
                              />
                              <div className="min-w-0">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="px-1.5 py-0.5 rounded bg-scum-orange/15 text-scum-orange font-mono text-[10px] font-bold">
                                    Kit {kit.code}
                                  </span>
                                  <span className="text-xs font-bold text-white truncate">{kit.name}</span>
                                  {isOffStore ? (
                                    <span className="px-1.5 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-[10px] font-semibold text-emerald-300">
                                      {t('tools.warzone.kitOffStore', {
                                        defaultValue: 'Off Store (Recommended)',
                                      })}
                                    </span>
                                  ) : (
                                    <span
                                      className="px-1.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-[10px] font-semibold text-amber-300"
                                      title={t('tools.warzone.kitInStoreWarning', {
                                        defaultValue:
                                          'Active in store: players can buy via /kit unless disabled in Kits.',
                                      })}
                                    >
                                      {t('tools.warzone.kitInStore', { defaultValue: 'Active in Store' })}
                                    </span>
                                  )}
                                </div>
                                <div className="text-[10px] text-white/45 mt-0.5">
                                  {(kit.items || []).length}{' '}
                                  {t('tools.warzone.itemsLabel', { defaultValue: 'items' })} • {kit.price} coins
                                  {!hasItems && (
                                    <span className="text-red-400 ml-2">
                                      ({t('tools.warzone.emptyKitWarning', { defaultValue: 'Empty kit!' })})
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>
                          </label>
                        );
                      })
                    )}
                  </div>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="p-2.5 rounded-lg bg-blue-500/10 border border-blue-500/25 text-xs text-blue-200/90">
                    {t('tools.warzone.dropRulesHelp', {
                      defaultValue:
                        'Configure how many drops spawn and how often based on the number of players inside the Warzone area. Periodic drops require at least 2 competing squads or solo players (players from the same squad alone keep only the initial loot); all drops pass 1-by-1 through the global RCON queue.',
                    })}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={handleAddDropRule}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-scum-orange/20 border border-scum-orange/45 text-scum-orange hover:bg-scum-orange/30 text-xs font-semibold transition-colors"
                    >
                      <Plus size={14} />
                      <span>{t('tools.warzone.addRuleBtn', { defaultValue: 'Add Rule' })}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleRestoreDefaultDropRules}
                      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white/70 hover:text-white hover:bg-white/10 text-xs transition-colors"
                    >
                      <RotateCcw size={13} />
                      <span>{t('tools.warzone.restoreDefaultRulesBtn', { defaultValue: 'Restore Defaults' })}</span>
                    </button>
                  </div>

                  <div className="space-y-2 max-h-[290px] overflow-y-auto pr-1">
                    {editableDropRules.length === 0 ? (
                      <div className="text-xs text-white/40 text-center py-6 font-mono border border-dashed border-white/10 rounded-lg">
                        {t('tools.warzone.noDropRules', {
                          defaultValue: 'No drop rules configured — periodic drops will not spawn.',
                        })}
                      </div>
                    ) : (
                      editableDropRules.map((rule, idx) => {
                        const isInitialOnly = Number(rule.drops_count) === 0;
                        return (
                          <div
                            key={rule.rule_id ?? `rule-${idx}`}
                            className="grid grid-cols-12 items-end gap-2 p-2.5 rounded-lg bg-[#0b0e13]/60 border border-white/10 text-xs"
                          >
                            <div className="col-span-4">
                              <label className="text-[10px] uppercase text-white/45 block mb-1 truncate">
                                {t('tools.warzone.ruleMinPlayers', { defaultValue: 'Min Players in Zone' })}
                              </label>
                              <input
                                type="number"
                                min={1}
                                value={rule.min_players}
                                onChange={(e) => handleUpdateDropRuleField(idx, 'min_players', Number(e.target.value))}
                                className="w-full px-2.5 py-1.5 rounded bg-white/5 border border-white/10 text-white font-mono text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                              />
                            </div>
                            <div className="col-span-3">
                              <label className="text-[10px] uppercase text-white/45 block mb-1 truncate">
                                {t('tools.warzone.ruleDropsCount', { defaultValue: 'Drops' })}
                              </label>
                              <input
                                type="number"
                                min={0}
                                value={rule.drops_count}
                                onChange={(e) => handleUpdateDropRuleField(idx, 'drops_count', Number(e.target.value))}
                                className="w-full px-2.5 py-1.5 rounded bg-white/5 border border-white/10 text-white font-mono text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                              />
                            </div>
                            <div className="col-span-4">
                              <label className="text-[10px] uppercase text-white/45 block mb-1 truncate">
                                {t('tools.warzone.ruleIntervalMin', { defaultValue: 'Interval (min)' })}
                              </label>
                              {isInitialOnly ? (
                                <div className="px-2 py-1.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[11px] font-semibold text-center truncate">
                                  {t('tools.warzone.ruleInitialOnlyBadge', { defaultValue: 'Initial loot only' })}
                                </div>
                              ) : (
                                <input
                                  type="number"
                                  min={1}
                                  value={rule.interval_minutes}
                                  onChange={(e) =>
                                    handleUpdateDropRuleField(idx, 'interval_minutes', Number(e.target.value))
                                  }
                                  className="w-full px-2.5 py-1.5 rounded bg-white/5 border border-white/10 text-white font-mono text-xs focus:outline-none focus:ring-1 focus:ring-scum-orange"
                                />
                              )}
                            </div>
                            <div className="col-span-1 flex justify-end pb-1">
                              <button
                                type="button"
                                onClick={() =>
                                  setEditableDropRules((prev) => prev.filter((_, itemIdx) => itemIdx !== idx))
                                }
                                className="p-1.5 text-white/40 hover:text-red-400 transition-colors"
                              >
                                <Trash2 size={14} />
                              </button>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Right Live Map Preview */}
            <div className="lg:col-span-5">
              <WarzoneMapPreview
                arenaName={selectedDetails.name}
                sectorLabel={selectedDetails.sector}
                topX={selectedDetails.top_x}
                topY={selectedDetails.top_y}
                bottomX={selectedDetails.bottom_x}
                bottomY={selectedDetails.bottom_y}
                status={selectedDetails.status}
                taxiPoints={editableTaxiPoints.map((p) => ({
                  id: p.point_id,
                  name: p.name,
                  x: p.x,
                  y: p.y,
                  z: p.z,
                }))}
                dropPoints={editableDropPoints.map((p) => ({
                  id: p.point_id,
                  name: p.name,
                  x: p.x,
                  y: p.y,
                  z: p.z,
                }))}
              />
            </div>
          </div>

          {/* Save Changes Bar */}
          <div className="card p-4 flex items-center justify-between border border-white/10 bg-white/[0.02]">
            <div className="text-xs font-medium">
              {hasUnsavedSubChanges ? (
                <span className="text-amber-400 font-semibold flex items-center gap-1.5">
                  <AlertTriangle size={14} />
                  {t('tools.warzone.unsavedChanges', {
                    defaultValue: 'You have unsaved changes in taxi points, drop points, or kits',
                  })}
                </span>
              ) : (
                <span className="text-green-400 font-semibold flex items-center gap-1.5">
                  <CheckCircle2 size={14} />
                  {t('tools.warzone.allSavedStatus', {
                    defaultValue: 'All Warzone points and kits are saved',
                  })}
                </span>
              )}
            </div>
            <button
              type="button"
              disabled={!hasUnsavedSubChanges || savingSubItems}
              onClick={() => void handleSaveSubItems()}
              className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-scum-orange hover:bg-scum-orange-hover disabled:bg-white/5 disabled:text-white/25 text-white text-xs font-semibold transition-colors"
            >
              {savingSubItems
                ? t('tools.warzone.saving', { defaultValue: 'Saving...' })
                : t('tools.warzone.saveChangesBtn', { defaultValue: 'Save Changes' })}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
