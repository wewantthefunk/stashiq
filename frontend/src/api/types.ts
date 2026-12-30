export type PublicConfig = {
  public_url: string;
  public_url_configured: string | null;
  frontend_base_url: string;
  frontend_port: number;
  lan_ip: string | null;
  phone_url: string;
  localhost_url: string;
  note: string;
};

export type UserProfile = {
  id: string;
  email: string;
  role: "admin" | "operator";
  password_set?: boolean;
};

export type UserListEntry = UserProfile & {
  created_at: string;
};

export type UserCreatePayload = {
  email: string;
  role: "admin" | "operator";
};

export type UserCreatedResponse = UserProfile & {
  email_sent: boolean;
  invite_url: string | null;
};

export type InviteVerifyResponse = {
  email: string;
  valid: boolean;
};

export type AcceptInvitePayload = {
  token: string;
  password: string;
};

export type ChangePasswordPayload = {
  current_password: string;
  new_password: string;
};

export type ForgotPasswordResponse = {
  message: string;
};

export type UserUpdatePayload = {
  role?: "admin" | "operator";
  password?: string;
};

export type ApiKeyRole = "admin" | "operator" | "viewer";

export type ApiKeyCreatePayload = {
  label: string;
  role: ApiKeyRole;
};

export type ApiKeyListEntry = {
  id: string;
  label: string;
  key_prefix: string;
  role: ApiKeyRole;
  created_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  created_by_email: string;
};

export type ApiKeyCreatedResponse = ApiKeyListEntry & {
  token: string;
};

export type InventoryAction = {
  id: string;
  name: string;
};

export type ActionCreate = {
  id: string;
  name: string;
};

export type Location = {
  id: string;
  name: string;
  address: string;
};

export type LocationCreate = {
  id: string;
  name: string;
  address: string;
};

export type BinCreate = {
  id: string;
  name: string;
  location_notes?: string | null;
  location_id?: string | null;
};

export type BinUpdate = {
  location_id?: string | null;
  name?: string;
  location_notes?: string | null;
};

export type ItemCreate = {
  name: string;
  category: string;
  sku?: string | null;
};

export type ItemUpdate = {
  name?: string;
  category?: string;
  sku?: string | null;
};

export type ItemBinSearchHit = {
  bin_id: string;
  bin_name: string;
  location_id: string | null;
  location_name: string | null;
  item: Item;
  quantity: number;
  is_coach: boolean;
};

export type BinSummary = {
  id: string;
  name: string;
  location_notes: string | null;
  location_id: string | null;
  location: Location | null;
  updated_at: string;
  is_empty: boolean;
  is_coach: boolean;
};

export type Item = {
  id: string;
  name: string;
  category: string;
  sku: string | null;
};

export type BinContent = {
  item: Item;
  quantity: number;
  updated_at: string;
};

export type BinDetail = BinSummary & {
  contents: BinContent[];
};

export type ActionSummaryItem = {
  action: string;
  count: number;
};

export type UserActivityReport = {
  user_id: string;
  username: string;
  from_date: string | null;
  to_date: string | null;
  action_summary: ActionSummaryItem[];
  entries: InventoryLog[];
};

export type InventoryLog = {
  api_key_id?: string | null;
  id: string;
  bin_id: string;
  bin_name: string;
  action_id: string | null;
  action_name: string | null;
  item_id: string;
  item_name: string;
  user_id: string | null;
  username: string;
  change_amount: number;
  previous_quantity: number;
  new_quantity: number;
  notes: string | null;
  timestamp: string;
};

export type InventoryAdjust = {
  item_id: string;
  change_amount: number;
  action_id: string;
  notes?: string | null;
};

export type TransferLine = { item_id: string; quantity: number };

export type StockStatus = "out" | "low" | "on_order" | "stocked";

export type StockHolding = { bin_id: string; bin_name: string; quantity: number };

export type StockLevel = {
  item: Item;
  available: number;
  with_coaches: number;
  bins: StockHolding[];
  coaches: StockHolding[];
  min_quantity: number | null;
  target_quantity: number | null;
  status: StockStatus | null;
  needs_order: boolean;
  suggested_order_quantity: number | null;
  order: {
    quantity: number;
    ordered_at: string;
    ordered_by: string;
    note: string | null;
  } | null;
};

export type Kit = {
  id: string;
  name: string;
  items: { item: Item; quantity: number }[];
};

export type IssueLine = TransferLine & { from_bin_id: string | null };
