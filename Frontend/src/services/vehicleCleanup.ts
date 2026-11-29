import api from './server';
import type { ApiResponse } from './shopAdmin';

export interface UnownedVehicleCandidate {
  vehicle_entity_id: number;
  vehicle_class: string;
  model_label: string;
  vehicle_asset_id: string;
  vehicle_alias: string;
  is_vehicle_functional: number;
  location_x: number | null;
  location_y: number | null;
  location_z: number | null;
  sector: string;
  last_access_at: string | null;
  hours_since_last_access: number | null;
  trunk_items_count: number;
  nearest_player_distance_m: number | null;
}

export interface VehicleCleanupModelSummary {
  key: string;
  label: string;
  count: number;
  functional_count: number;
  non_functional_count: number;
}

export interface VehicleCleanupSummary {
  total_in_world: number;
  owned_excluded: number;
  unowned_total: number;
  unowned_functional: number;
  unowned_non_functional: number;
  online_players_checked: number;
}

export interface VehicleCleanupCandidatesResponse {
  summary: VehicleCleanupSummary;
  models: VehicleCleanupModelSummary[];
  vehicles: UnownedVehicleCandidate[];
}

export interface DestroyUnownedVehiclesRequest {
  vehicle_ids: number[];
  confirmation_step_1: boolean;
  confirmation_token: string;
  min_player_distance_m: number;
}

export interface DestroySkippedItem {
  vehicle_entity_id: number;
  reason: 'owned_or_not_found' | 'player_nearby' | string;
  nearest_player_distance_m?: number;
}

export interface DestroyUnownedVehiclesResponse {
  requested: number;
  destroyed_ids: number[];
  skipped: DestroySkippedItem[];
}

export const getVehicleCleanupCandidates = async (): Promise<
  ApiResponse<VehicleCleanupCandidatesResponse>
> => {
  const { data } = await api.get<ApiResponse<VehicleCleanupCandidatesResponse>>(
    '/vehicles/cleanup/candidates'
  );
  return data;
};

export const destroyUnownedVehicles = async (
  payload: DestroyUnownedVehiclesRequest
): Promise<ApiResponse<DestroyUnownedVehiclesResponse>> => {
  const { data } = await api.post<ApiResponse<DestroyUnownedVehiclesResponse>>(
    '/vehicles/cleanup/destroy',
    payload
  );
  return data;
};
