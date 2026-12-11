import { useCallback, useEffect, useState, type FormEvent } from "react";

import {
  ApiError,
  createApiKey,
  listApiKeys,
  revokeApiKey,
} from "../../api/client";
import type {
  ApiKeyCreatedResponse,
  ApiKeyListEntry,
  ApiKeyRole,
} from "../../api/types";
import { useAuth } from "../../context/AuthContext";

export function AdminApiKeysPanel() {
  const { token } = useAuth();
  const [keys, setKeys] = useState<ApiKeyListEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [label, setLabel] = useState("");
  const [role, setRole] = useState<ApiKeyRole>("viewer");
  const [creating, setCreating] = useState(false);
  const [freshKey, setFreshKey] = useState<ApiKeyCreatedResponse | null>(null);

  const refresh = useCallback(async () => {
    if (!token) return;
    setKeys(await listApiKeys(token));
  }, [token]);

  useEffect(() => {
    if (!token) return;
    refresh()
      .catch(() => setError("Could not load API keys."))
      .finally(() => setLoading(false));
  }, [token, refresh]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setCreating(true);
    setError(null);
    setFreshKey(null);
    try {
      const created = await createApiKey(
        { label: label.trim(), role },
        token,
      );
      setLabel("");
      setRole("viewer");
      setFreshKey(created);
      await refresh();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not create API key.",
      );
    } finally {
      setCreating(false);
    }
  }

  async function handleRevoke(row: ApiKeyListEntry) {
    if (!token) return;
    if (row.revoked_at) return;
    const ok = window.confirm(
      `Revoke API key “${row.label}”? Agents using it will stop working immediately.`,
    );
    if (!ok) return;
    setError(null);
    try {
      await revokeApiKey(row.id, token);
      await refresh();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not revoke API key.",
      );
    }
  }

  if (loading) {
    return <p className="text-sm text-slate-400">Loading API keys…</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h3 className="font-medium text-white">API keys</h3>
        <p className="mt-1 text-sm text-slate-400">
          For automated agents (equipment manager, MCP, scripts). Each key is
          shown once at creation; store it in a secrets manager. Use{" "}
          <code className="text-amber-200/90">Authorization: Bearer stiq_…</code>{" "}
          on API requests.
        </p>
      </div>

      {freshKey && (
        <div
          className="rounded-xl border border-amber-500/40 bg-amber-950/40 p-4"
          role="status"
        >
          <p className="text-sm font-medium text-amber-100">
            Copy this key now — it will not be shown again.
          </p>
          <p className="mt-2 break-all font-mono text-sm text-white">
            {freshKey.token}
          </p>
          <button
            type="button"
            className="mt-3 rounded-lg bg-amber-500 px-3 py-1.5 text-sm font-medium text-slate-900"
            onClick={() => {
              void navigator.clipboard.writeText(freshKey.token);
            }}
          >
            Copy to clipboard
          </button>
        </div>
      )}

      {error && (
        <p className="text-sm text-red-300" role="alert">
          {error}
        </p>
      )}

      <form
        onSubmit={handleCreate}
        className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:grid-cols-2"
      >
        <label className="block text-sm text-slate-400 sm:col-span-2">
          Label
          <input
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white outline-none focus:border-amber-500"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Equipment manager agent"
            required
          />
        </label>
        <label className="block text-sm text-slate-400">
          Role
          <select
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white outline-none focus:border-amber-500"
            value={role}
            onChange={(e) =>
              setRole(e.target.value as ApiKeyRole)
            }
          >
            <option value="viewer">Viewer (read-only, for agents)</option>
            <option value="operator">Operator (search, bins, adjust)</option>
            <option value="admin">Admin (full API)</option>
          </select>
        </label>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={creating}
            className="w-full rounded-lg bg-amber-500 py-2 text-sm font-semibold text-slate-900 disabled:opacity-50"
          >
            {creating ? "Creating…" : "Generate API key"}
          </button>
        </div>
      </form>

      <ul className="divide-y divide-slate-800 rounded-xl border border-slate-800">
        {keys.length === 0 && (
          <li className="p-4 text-sm text-slate-500">No API keys yet.</li>
        )}
        {keys.map((row) => (
          <li
            key={row.id}
            className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <p className="font-medium text-white">
                {row.label}
                {row.revoked_at && (
                  <span className="ml-2 text-xs font-normal text-red-300">
                    revoked
                  </span>
                )}
              </p>
              <p className="mt-0.5 font-mono text-xs text-slate-500">
                {row.key_prefix} · {row.role} · created by {row.created_by_email}
              </p>
              {row.last_used_at && (
                <p className="text-xs text-slate-600">
                  Last used {new Date(row.last_used_at).toLocaleString()}
                </p>
              )}
            </div>
            {!row.revoked_at && (
              <button
                type="button"
                onClick={() => void handleRevoke(row)}
                className="rounded-lg border border-red-900/80 px-3 py-1.5 text-sm text-red-300 hover:bg-red-950/50"
              >
                Revoke
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}