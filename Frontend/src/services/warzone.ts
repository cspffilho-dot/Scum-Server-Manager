import api from './server';
import type { ApiResponse } from './shopAdmin';

export type WarzoneArena = {
  arena_id: number;
  name: string;
  description: string;
  top_x: number;
  top_y: number;
  top_z: number;
  bottom_x: number;
  bottom_y: number;
  bottom_z: number;
  sector_override: string | null;
  sector: string;
  duration_minutes: number;
  schedule_type: 'manual' | 'daily';
  schedule_value: string | null;
  taxi_cooldown_minutes: number;
  taxi_cost?: number;
  drop_interval_minutes: number;
  initial_drop_count: number;
  kill_bonus: number;
  death_penalty: number;
  status: 'inactive' | 'active';
  last_start_time: string | null;
  last_end_time: string | null;
  last_drop_time: string | null;
  next_drop_time: string | null;
  last_warning_time: string | null;
  pending_initial_drops: number;
  discord_message_id: string | null;
  taxi_points_count: number;
  drop_points_count: number;
  kits_count: number;
  drop_rules_count?: number;
  ready: boolean;
  validation_errors: string[];
  created_at: string;
  updated_at: string;
};

export type WarzonePoint = {
  point_id: number;
  arena_id: number;
  name: string;
  x: number;
  y: number;
  z: number;
  last_used_at?: string | null;
};

export type WarzoneDropRule = {
  rule_id?: number;
  arena_id?: number;
  min_players: number;
  drops_count: number;
  interval_minutes: number;
};

export type WarzoneArenaDetails = WarzoneArena & {
  taxi_points: WarzonePoint[];
  drop_points: WarzonePoint[];
  kit_ids: string[];
  drop_rules?: WarzoneDropRule[];
};

export type WarzoneArenaSavePayload = {
  name: string;
  description?: string;
  top_raw?: string;
  bottom_raw?: string;
  top_x?: number;
  top_y?: number;
  top_z?: number;
  bottom_x?: number;
  bottom_y?: number;
  bottom_z?: number;
  sector_override?: string | null;
  duration_minutes: number;
  schedule_type: 'manual' | 'daily';
  schedule_value: string | null;
  taxi_cooldown_minutes: number;
  taxi_cost?: number;
  drop_interval_minutes: number;
  initial_drop_count?: number;
  kill_bonus: number;
  death_penalty: number;
};

export type WarzoneSettings = {
  send_mode: string;
  chat_color: string;
  private_ok_color: string;
  private_err_color: string;
  pre_warning_minutes: string;
  open_reminder_cooldown_minutes: string;
  taxi_min_distance_m: string;
  discord_embed_language: string;
  msg_pre_warning: string;
  msg_start: string;
  msg_kit_drop: string;
  msg_open_reminder: string;
  msg_end: string;
  msg_taxi_inactive: string;
  msg_taxi_unregistered: string;
  msg_taxi_cooldown: string;
  msg_taxi_jailed: string;
  msg_taxi_lobby: string;
  msg_taxi_insufficient_funds: string;
  msg_taxi_success: string;
  msg_kill_bonus: string;
  msg_death_penalty: string;
  msg_squad_tk_penalty: string;
};

export type WarzoneKitUsageMap = Record<string, Array<{ arena_id: number; arena_name: string }>>;

export async function listWarzoneArenas(): Promise<ApiResponse<WarzoneArena[]>> {
  const { data } = await api.get<ApiResponse<WarzoneArena[]>>('/warzone/arenas');
  return data;
}

export async function createWarzoneArena(
  payload: WarzoneArenaSavePayload
): Promise<ApiResponse<{ arena_id: number }>> {
  const { data } = await api.post<ApiResponse<{ arena_id: number }>>('/warzone/arenas', payload);
  return data;
}

export async function getWarzoneArenaDetails(
  arenaId: number
): Promise<ApiResponse<WarzoneArenaDetails>> {
  const { data } = await api.get<ApiResponse<WarzoneArenaDetails>>(`/warzone/arenas/${arenaId}`);
  return data;
}

export async function updateWarzoneArena(
  arenaId: number,
  payload: Partial<WarzoneArenaSavePayload>
): Promise<ApiResponse<void>> {
  const { data } = await api.put<ApiResponse<void>>(`/warzone/arenas/${arenaId}`, payload);
  return data;
}

export async function deleteWarzoneArena(arenaId: number): Promise<ApiResponse<void>> {
  const { data } = await api.delete<ApiResponse<void>>(`/warzone/arenas/${arenaId}`);
  return data;
}

export async function startWarzoneArena(arenaId: number): Promise<ApiResponse<WarzoneArena>> {
  const { data } = await api.post<ApiResponse<WarzoneArena>>(`/warzone/arenas/${arenaId}/start`);
  return data;
}

export async function stopWarzoneArena(arenaId: number): Promise<ApiResponse<WarzoneArena>> {
  const { data } = await api.post<ApiResponse<WarzoneArena>>(`/warzone/arenas/${arenaId}/stop`);
  return data;
}

export async function dropWarzoneKitNow(
  arenaId: number
): Promise<ApiResponse<{ success: boolean; kit_name: string; point_name: string }>> {
  const { data } = await api.post<ApiResponse<{ success: boolean; kit_name: string; point_name: string }>>(
    `/warzone/arenas/${arenaId}/drop-now`
  );
  return data;
}

export async function syncWarzoneTaxiPoints(
  arenaId: number,
  points: Array<{ name: string; x: number; y: number; z: number }>
): Promise<ApiResponse<void>> {
  const { data } = await api.put<ApiResponse<void>>(`/warzone/arenas/${arenaId}/taxi-points/sync`, { points });
  return data;
}

export async function syncWarzoneDropPoints(
  arenaId: number,
  points: Array<{ name: string; x: number; y: number; z: number }>
): Promise<ApiResponse<void>> {
  const { data } = await api.put<ApiResponse<void>>(`/warzone/arenas/${arenaId}/drop-points/sync`, { points });
  return data;
}

export async function syncWarzoneArenaKits(
  arenaId: number,
  kitIds: string[]
): Promise<ApiResponse<void>> {
  const { data } = await api.put<ApiResponse<void>>(`/warzone/arenas/${arenaId}/kits/sync`, { kit_ids: kitIds });
  return data;
}

export async function syncWarzoneDropRules(
  arenaId: number,
  rules: Array<{ min_players: number; drops_count: number; interval_minutes: number }>
): Promise<ApiResponse<WarzoneDropRule[]>> {
  const { data } = await api.put<ApiResponse<WarzoneDropRule[]>>(`/warzone/arenas/${arenaId}/drop-rules/sync`, { rules });
  return data;
}

export async function getWarzoneSettings(): Promise<ApiResponse<WarzoneSettings>> {
  const { data } = await api.get<ApiResponse<WarzoneSettings>>('/warzone/settings');
  return data;
}

export async function updateWarzoneSettings(
  payload: Partial<WarzoneSettings>
): Promise<ApiResponse<WarzoneSettings>> {
  const { data } = await api.put<ApiResponse<WarzoneSettings>>('/warzone/settings', payload);
  return data;
}

export async function resetWarzoneSettings(): Promise<ApiResponse<WarzoneSettings>> {
  const { data } = await api.post<ApiResponse<WarzoneSettings>>('/warzone/settings/reset');
  return data;
}

export async function getWarzoneKitsUsage(): Promise<ApiResponse<WarzoneKitUsageMap>> {
  const { data } = await api.get<ApiResponse<WarzoneKitUsageMap>>('/warzone/kits-usage');
  return data;
}
