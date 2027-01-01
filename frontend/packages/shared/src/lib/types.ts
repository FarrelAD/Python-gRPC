export type UserRole =
  | "admin"
  | "company_manager"
  | "building_manager"
  | "operator";

export type SiteType = "place1" | "place2";

export interface AuthenticatedUser {
  username: string;
  role: UserRole;
  allowed_buildings: string[];
}

export interface UserSummary {
  username: string;
  role: UserRole;
  allowed_buildings: string[];
  is_active: boolean;
}

export interface CreateUserRequest {
  username: string;
  password: string;
  role: UserRole;
  allowed_buildings: string[];
  is_active?: boolean;
}

export interface UpdateUserRequest {
  password?: string;
  role?: UserRole;
  allowed_buildings?: string[];
  is_active?: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in_s: number;
  user: AuthenticatedUser;
}

export interface AuthStatusResponse {
  auth_required: boolean;
  site: SiteType;
  building_id: string | null;
}

export interface ReadingPayload {
  device_id: string;
  building_id: string;
  device_type: string;
  timestamp_unix_ms: number | null;
  voltage: number;
  current: number;
  active_power: number;
  energy: number;
  frequency: number;
  power_factor: number;
}

export interface DeviceSummaryResponse {
  device_id: string;
  building_id: string;
  device_type: string;
  last_seen_unix_ms: number;
  latest_reading: ReadingPayload;
}

export interface BuildingSummaryResponse {
  building_id: string;
  device_count: number;
  reading_count: number;
  latest_timestamp_ms: number;
  total_active_power_w: number;
  total_energy_kwh: number;
  avg_power_factor: number;
  is_streaming: boolean;
}

export interface TelemetrySummaryResponse {
  building_id: string | null;
  device_id: string | null;
  count: number;
  avg_voltage: number;
  avg_current: number;
  avg_active_power: number;
  max_active_power: number;
  energy_delta_kwh: number;
}

export interface BuildingCommandRequest {
  command_type: string;
  payload: Record<string, unknown>;
}

export type CommandStatus =
  | "dispatched"
  | "acked"
  | "rejected"
  | "building_offline";

export interface BuildingCommandResponse {
  command_id: string;
  building_id: string;
  command_type: string;
  payload: Record<string, unknown>;
  issued_at_unix_ms: number;
  status: CommandStatus;
  ack_message: string | null;
  acked_at_unix_ms: number | null;
}

export interface ReadinessResponse {
  status: "ready" | "degraded" | "not_ready";
  checks: Record<string, string>;
}
