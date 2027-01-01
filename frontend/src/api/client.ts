import type {
  IssueLine,
  Kit,
  StockLevel,
  TransferLine,
  BinContent,
  BinCreate,
  BinDetail,
  BinSummary,
  BinUpdate,
  Location,
  LocationCreate,
  InventoryAdjust,
  Item,
  InventoryLog,
  ItemBinSearchHit,
  ItemCreate,
  ItemUpdate,
  PublicConfig,
  AcceptInvitePayload,
  ActionCreate,
  ChangePasswordPayload,
  InventoryAction,
  ForgotPasswordResponse,
  InviteVerifyResponse,
  UserCreatePayload,
  UserCreatedResponse,
  UserListEntry,
  UserProfile,
  UserActivityReport,
  UserUpdatePayload,
  ApiKeyCreatePayload,
  ApiKeyCreatedResponse,
  ApiKeyListEntry,
} from "./types";

/** Empty base = same origin; Vite proxies /api to the backend (works from phone on LAN). */
const API_BASE = import.meta.env.VITE_API_URL?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body instanceof URLSearchParams) {
    headers.set("Content-Type", "application/x-www-form-urlencoded");
  } else if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail)) {
        detail = body.detail
          .map((e: { msg?: string }) => e.msg)
          .filter(Boolean)
          .join("; ");
      }
    } catch {
      /* ignore */
    }
    throw new ApiError(detail, response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export function getPublicConfig() {
  return request<PublicConfig>("/api/config/public");
}

export function getMe(token: string) {
  return request<UserProfile>("/api/auth/me", {}, token);
}

export function listUsers(token: string) {
  return request<UserListEntry[]>("/api/users", {}, token);
}

export function createUser(payload: UserCreatePayload, token: string) {
  return request<UserCreatedResponse>("/api/users", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function resendInvite(userId: string, token: string) {
  return request<UserCreatedResponse>(
    `/api/users/${encodeURIComponent(userId)}/resend-invite`,
    { method: "POST" },
    token,
  );
}

export function verifyInvite(inviteToken: string) {
  const q = encodeURIComponent(inviteToken);
  return request<InviteVerifyResponse>(`/api/auth/invite?token=${q}`);
}

export function acceptInvite(payload: AcceptInvitePayload) {
  return request<{ access_token: string }>("/api/auth/invite/accept", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function changePassword(payload: ChangePasswordPayload, token: string) {
  return request<void>("/api/auth/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function forgotPassword(email: string) {
  return request<ForgotPasswordResponse>("/api/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function updateUser(
  userId: string,
  payload: UserUpdatePayload,
  token: string,
) {
  return request<UserProfile>(`/api/users/${encodeURIComponent(userId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }, token);
}

export function deleteUser(userId: string, token: string) {
  return request<void>(`/api/users/${encodeURIComponent(userId)}`, {
    method: "DELETE",
  }, token);
}

export async function login(email: string, password: string) {
  const body = new URLSearchParams();
  body.set("username", email.trim().toLowerCase());
  body.set("password", password);
  return request<{ access_token: string }>("/api/auth/login", {
    method: "POST",
    body,
  });
}

export function searchItemsInBins(
  query: string,
  token: string,
  locationId?: string | null,
) {
  const params = new URLSearchParams();
  params.set("q", query.trim());
  if (locationId !== undefined && locationId !== null) {
    params.set("location_id", locationId);
  }
  return request<ItemBinSearchHit[]>(
    `/api/search/items?${params.toString()}`,
    {},
    token,
  );
}

export function listActions(token: string) {
  return request<InventoryAction[]>("/api/actions", {}, token);
}

export function createAction(payload: ActionCreate, token: string) {
  return request<InventoryAction>("/api/actions", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function deleteAction(actionId: string, token: string) {
  return request<void>(
    `/api/actions/${encodeURIComponent(actionId)}`,
    { method: "DELETE" },
    token,
  );
}

export function listLocations(token: string) {
  return request<Location[]>("/api/locations", {}, token);
}

export function createLocation(payload: LocationCreate, token: string) {
  return request<Location>("/api/locations", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function deleteLocation(locationId: string, token: string) {
  return request<void>(
    `/api/locations/${encodeURIComponent(locationId)}`,
    { method: "DELETE" },
    token,
  );
}

export function listBins(token: string, locationId?: string | null) {
  const params = new URLSearchParams();
  if (locationId !== undefined && locationId !== null) {
    params.set("location_id", locationId);
  }
  const qs = params.toString();
  return request<BinSummary[]>(`/api/bins${qs ? `?${qs}` : ""}`, {}, token);
}

export function updateBin(
  binId: string,
  payload: BinUpdate,
  token: string,
) {
  return request<BinSummary>(`/api/bins/${encodeURIComponent(binId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }, token);
}

export function deleteBin(binId: string, token: string) {
  return request<void>(`/api/bins/${encodeURIComponent(binId)}`, {
    method: "DELETE",
  }, token);
}

export function createBin(payload: BinCreate, token: string) {
  return request<BinSummary>("/api/bins", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export async function fetchBinQrObjectUrl(binId: string, token: string) {
  const headers = new Headers({ Authorization: `Bearer ${token}` });
  const response = await fetch(
    `${API_BASE}/api/bins/${encodeURIComponent(binId)}/qr`,
    { headers },
  );
  if (!response.ok) {
    throw new ApiError("Could not load QR code", response.status);
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}

export function getBin(binId: string, token: string) {
  return request<BinDetail>(`/api/bins/${encodeURIComponent(binId)}`, {}, token);
}

export function listItems(token: string) {
  return request<Item[]>("/api/items", {}, token);
}

export function createItem(payload: ItemCreate, token: string) {
  return request<Item>("/api/items", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function updateItem(
  itemId: string,
  payload: ItemUpdate,
  token: string,
) {
  return request<Item>(`/api/items/${encodeURIComponent(itemId)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }, token);
}

export function getUserActivityReport(
  token: string,
  params: { userId: string; from?: string; to?: string },
) {
  const search = new URLSearchParams();
  search.set("user_id", params.userId);
  if (params.from) search.set("from", params.from);
  if (params.to) search.set("to", params.to);
  return request<UserActivityReport>(
    `/api/reports/user-activity?${search.toString()}`,
    {},
    token,
  );
}

export function listLogs(
  token: string,
  params?: { bin_id?: string; limit?: number },
) {
  const search = new URLSearchParams();
  if (params?.bin_id) search.set("bin_id", params.bin_id);
  if (params?.limit) search.set("limit", String(params.limit));
  const qs = search.toString();
  return request<InventoryLog[]>(`/api/logs${qs ? `?${qs}` : ""}`, {}, token);
}

export function adjustInventory(
  binId: string,
  payload: InventoryAdjust,
  token: string,
) {
  return request<BinContent>(`/api/bins/${encodeURIComponent(binId)}/adjust`, {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function listApiKeys(token: string) {
  return request<ApiKeyListEntry[]>("/api/api-keys", {}, token);
}

export function createApiKey(payload: ApiKeyCreatePayload, token: string) {
  return request<ApiKeyCreatedResponse>("/api/api-keys", {
    method: "POST",
    body: JSON.stringify(payload),
  }, token);
}

export function revokeApiKey(keyId: string, token: string) {
  return request<void>(`/api/api-keys/${encodeURIComponent(keyId)}`, {
    method: "DELETE",
  }, token);
}

function send<T>(method: string, path: string, token: string, payload?: unknown) {
  return request<T>(
    path,
    { method, body: payload === undefined ? undefined : JSON.stringify(payload) },
    token,
  );
}

export function createCoach(payload: { name: string; notes: string | null }, token: string) {
  return send<BinSummary>("POST", "/api/coaches", token, payload);
}

export function issueToCoach(
  coachId: string,
  payload: { items: IssueLine[]; notes: string | null; kit_id?: string },
  token: string,
) {
  return send<void>("POST", `/api/coaches/${encodeURIComponent(coachId)}/issue`, token, payload);
}

export function returnFromCoach(
  coachId: string,
  payload: { to_bin_id: string; items: TransferLine[]; notes: string | null },
  token: string,
) {
  return send<void>("POST", `/api/coaches/${encodeURIComponent(coachId)}/return`, token, payload);
}

export function removeFromCoach(
  coachId: string,
  payload: { action_id: string; items: TransferLine[]; notes: string | null },
  token: string,
) {
  return send<void>("POST", `/api/coaches/${encodeURIComponent(coachId)}/remove`, token, payload);
}

const stockPath = (itemId: string, rest: string) =>
  `/api/stock/${encodeURIComponent(itemId)}/${rest}`;

export function listStock(token: string) {
  return request<StockLevel[]>("/api/stock", {}, token);
}

export function setThresholds(
  itemId: string,
  payload: { min_quantity: number; target_quantity: number | null },
  token: string,
) {
  return send<StockLevel>("PUT", stockPath(itemId, "thresholds"), token, payload);
}

export function removeThresholds(itemId: string, token: string) {
  return send<StockLevel>("DELETE", stockPath(itemId, "thresholds"), token);
}

export function placeOrder(
  itemId: string,
  payload: { quantity: number; note: string | null },
  token: string,
) {
  return send<StockLevel>("POST", stockPath(itemId, "order"), token, payload);
}

export function cancelOrder(itemId: string, token: string) {
  return send<StockLevel>("DELETE", stockPath(itemId, "order"), token);
}

export function receiveOrder(
  itemId: string,
  payload: { bin_id: string; quantity: number; action_id: string; close_order: boolean },
  token: string,
) {
  return send<StockLevel>("POST", stockPath(itemId, "order/receive"), token, payload);
}

type KitPayload = { name: string; items: TransferLine[] };

export function listKits(token: string) {
  return request<Kit[]>("/api/kits", {}, token);
}

export function saveKit(kitId: string | null, payload: KitPayload, token: string) {
  return kitId
    ? send<Kit>("PUT", `/api/kits/${encodeURIComponent(kitId)}`, token, payload)
    : send<Kit>("POST", "/api/kits", token, payload);
}

export function deleteKit(kitId: string, token: string) {
  return send<void>("DELETE", `/api/kits/${encodeURIComponent(kitId)}`, token);
}
