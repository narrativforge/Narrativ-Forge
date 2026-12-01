"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  Activity,
  KeyRound,
  AlertTriangle,
  ShieldCheck,
  RefreshCw,
  Cpu,
  Zap,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { AppShell } from "../../components/app-shell";
import { api } from "../../lib/api";

interface ProviderTelemetry {
  id: string;
  configured: boolean;
  has_key?: boolean;
  env_var?: string;
  model?: string;
  purpose?: string;
  status: string;
  calls_today: number;
  total_calls: number;
  errors_today: number;
  last_used: string | null;
}

export default function UsagePage() {
  const [providers, setProviders] = useState<ProviderTelemetry[]>([]);
  const [totalCallsToday, setTotalCallsToday] = useState(0);
  const [totalErrorsToday, setTotalErrorsToday] = useState(0);
  const [activeChains, setActiveChains] = useState<Record<string, string[]>>({});
  const [whisperUsage, setWhisperUsage] = useState<{
    audio_minutes: number;
    estimated_neurons: number;
    usage_ratio: number;
    warning: boolean;
    fallback_required: boolean;
  } | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<string>("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>("");

  const fetchMetrics = useCallback(async () => {
    setIsRefreshing(true);
    setError("");
    try {
      const [aiData, whisperData] = await Promise.all([
        api.aiUsage(),
        api.getCloudWhisperUsage().catch(() => null),
      ]);
      const list: ProviderTelemetry[] = Object.entries(aiData.providers || {}).map(([id, info]) => ({
        id,
        ...info,
      }));
      setProviders(list);
      setTotalCallsToday(aiData.total_calls_today ?? 0);
      setTotalErrorsToday(aiData.total_errors_today ?? 0);
      setActiveChains(aiData.active_chains || {});
      setWhisperUsage(whisperData);
      setLastSyncedAt(aiData.timestamp || new Date().toISOString());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to fetch live AI usage metrics");
    } finally {
      setIsRefreshing(false);
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMetrics();
  }, [fetchMetrics]);

  const activeProviders = providers.filter((p) => p.status === "active");
  const exhaustedProviders = providers.filter((p) => p.status.includes("exhausted"));

  return (
    <AppShell title="AI Quota & Telemetry Intelligence">
      <div style={{ display: "grid", gap: "24px", paddingBottom: "40px" }}>
        {/* Top Header Card */}
        <section
          style={{
            background: "#111820",
            border: "1px solid #26323d",
            borderRadius: "16px",
            padding: "24px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "20px",
            boxShadow: "0 8px 32px rgba(0,0,0,0.25)",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "6px" }}>
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "6px",
                  padding: "4px 10px",
                  borderRadius: "999px",
                  fontSize: "11px",
                  fontWeight: 800,
                  textTransform: "uppercase",
                  letterSpacing: "0.1em",
                  background: "rgba(216, 255, 79, 0.12)",
                  color: "#d8ff4f",
                  border: "1px solid rgba(216, 255, 79, 0.25)",
                }}
              >
                <Activity size={13} />
                LIVE BACKEND TELEMETRY · FREE TIER
              </span>
              {lastSyncedAt && (
                <span style={{ color: "#9aa9b5", fontSize: "12px" }}>
                  Synced: {new Date(lastSyncedAt).toLocaleTimeString()}
                </span>
              )}
            </div>
            <h2 style={{ fontSize: "22px", fontWeight: 800, color: "#f4f7f8", margin: 0 }}>
              Free-Plan AI Provider Fleet &amp; Circuit Breaker Status
            </h2>
            <p style={{ color: "#9aa9b5", fontSize: "13px", margin: "6px 0 0" }}>
              Real-time state from <code>/api/v1/ai/usage</code> &amp; <code>/api/v1/cloud-processing/whisper-usage</code>
            </p>
          </div>

          <button
            type="button"
            onClick={fetchMetrics}
            disabled={isRefreshing}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "8px",
              padding: "10px 18px",
              borderRadius: "10px",
              border: "1px solid #26323d",
              background: "#17212b",
              color: "#f4f7f8",
              fontSize: "13px",
              fontWeight: 700,
              cursor: isRefreshing ? "wait" : "pointer",
            }}
          >
            <RefreshCw size={14} className={isRefreshing ? "animate-spin" : ""} style={{ color: "#d8ff4f" }} />
            {isRefreshing ? "Syncing..." : "Sync Metrics"}
          </button>
        </section>

        {error && (
          <div
            role="alert"
            style={{
              padding: "14px 18px",
              borderRadius: "12px",
              border: "1px solid rgba(244, 63, 94, 0.4)",
              background: "rgba(244, 63, 94, 0.1)",
              color: "#fda4af",
              fontSize: "13px",
              display: "flex",
              alignItems: "center",
              gap: "10px",
            }}
          >
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}

        {/* 3 Main Live KPI Cards */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "16px" }}>
          <div style={{ background: "#111820", border: "1px solid #26323d", borderRadius: "14px", padding: "20px" }}>
            <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.12em", color: "#9aa9b5", textTransform: "uppercase" }}>
              AI CALLS RECORDED TODAY
            </div>
            <div style={{ fontSize: "32px", fontWeight: 800, color: "#f4f7f8", marginTop: "10px" }}>
              {loading ? "…" : totalCallsToday}
            </div>
            <div style={{ fontSize: "12px", color: "#9aa9b5", marginTop: "4px" }}>
              In-process live counter across routed free-tier providers
            </div>
          </div>

          <div style={{ background: "#111820", border: "1px solid #26323d", borderRadius: "14px", padding: "20px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.12em", color: "#9aa9b5", textTransform: "uppercase" }}>
                ACTIVE FREE ENGINES
              </span>
              <span style={{ fontSize: "11px", fontWeight: 700, color: "#d8ff4f" }}>
                <Zap size={12} style={{ display: "inline" }} /> Live
              </span>
            </div>
            <div style={{ fontSize: "32px", fontWeight: 800, color: "#d8ff4f", marginTop: "10px" }}>
              {loading ? "…" : `${activeProviders.length} / ${providers.length}`}
            </div>
            <div style={{ fontSize: "12px", color: "#9aa9b5", marginTop: "4px" }}>
              {activeProviders.map((p) => p.id).join(", ") || "Checking active free keys…"}
            </div>
          </div>

          <div style={{ background: "#111820", border: "1px solid #26323d", borderRadius: "14px", padding: "20px" }}>
            <div style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.12em", color: "#9aa9b5", textTransform: "uppercase" }}>
              PROVIDER ERRORS / EXHAUSTED TODAY
            </div>
            <div
              style={{
                fontSize: "32px",
                fontWeight: 800,
                color: totalErrorsToday === 0 && exhaustedProviders.length === 0 ? "#10b981" : "#f59e0b",
                marginTop: "10px",
              }}
            >
              {loading ? "…" : `${totalErrorsToday} err · ${exhaustedProviders.length} tripped`}
            </div>
            <div style={{ fontSize: "12px", color: "#9aa9b5", marginTop: "4px" }}>
              Whisper Free Budget: {whisperUsage ? `${whisperUsage.estimated_neurons.toFixed(0)} / 10,000 neurons (${(whisperUsage.usage_ratio * 100).toFixed(1)}%)` : "0 neurons used"}
            </div>
          </div>
        </div>

        {/* Live Provider Fleet Table */}
        <section style={{ background: "#111820", border: "1px solid #26323d", borderRadius: "16px", padding: "24px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "18px", flexWrap: "wrap", gap: "12px" }}>
            <div>
              <span style={{ fontSize: "11px", fontWeight: 800, letterSpacing: "0.12em", color: "#d8ff4f", textTransform: "uppercase" }}>
                PROVIDER INVENTORY
              </span>
              <h3 style={{ fontSize: "18px", fontWeight: 700, color: "#f4f7f8", margin: "4px 0 0" }}>
                Server-Side Environment Credentials &amp; Live Usage
              </h3>
            </div>
            <span style={{ fontSize: "12px", color: "#9aa9b5" }}>
              Secret values never leave the server
            </span>
          </div>

          <div style={{ display: "grid", gap: "12px" }}>
            {providers.map((prov) => {
              const isActive = prov.status === "active";
              const isExhausted = prov.status.includes("exhausted");
              return (
                <div
                  key={prov.id}
                  style={{
                    background: "#090c10",
                    border: "1px solid #26323d",
                    borderRadius: "12px",
                    padding: "16px 20px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    flexWrap: "wrap",
                    gap: "14px",
                  }}
                >
                  <div style={{ minWidth: "240px", flex: 1 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <KeyRound size={15} style={{ color: isActive ? "#d8ff4f" : "#64748b" }} />
                      <strong style={{ fontSize: "14px", color: "#f4f7f8", textTransform: "uppercase" }}>{prov.id}</strong>
                      <span
                        style={{
                          fontSize: "11px",
                          fontWeight: 700,
                          padding: "2px 8px",
                          borderRadius: "999px",
                          background: isActive
                            ? "rgba(16, 185, 129, 0.14)"
                            : isExhausted
                              ? "rgba(245, 158, 11, 0.14)"
                              : "rgba(100, 116, 139, 0.15)",
                          color: isActive ? "#34d399" : isExhausted ? "#fbbf24" : "#94a3b8",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "4px",
                        }}
                      >
                        {isActive ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                        {prov.status}
                      </span>
                    </div>
                    <div style={{ fontSize: "12px", color: "#9aa9b5", marginTop: "4px" }}>
                      <code>{prov.env_var || `${prov.id.toUpperCase()}_API_KEY`}</code>
                      {prov.model ? ` · Model: ${prov.model}` : ""}
                    </div>
                    {prov.purpose && (
                      <div style={{ fontSize: "11.5px", color: "#71818d", marginTop: "2px" }}>{prov.purpose}</div>
                    )}
                  </div>

                  <div style={{ textAlign: "right", minWidth: "170px" }}>
                    <div style={{ fontSize: "13px", fontWeight: 700, color: "#f4f7f8" }}>
                      {prov.calls_today} calls today · {prov.errors_today} errors
                    </div>
                    <div style={{ fontSize: "11px", color: "#71818d", marginTop: "2px" }}>
                      Total: {prov.total_calls} · Last used: {prov.last_used ? new Date(prov.last_used).toLocaleTimeString() : "Never this boot"}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Active Free Failover Chains */}
        <section style={{ background: "#111820", border: "1px solid #26323d", borderRadius: "16px", padding: "20px" }}>
          <h3 style={{ fontSize: "16px", fontWeight: 700, color: "#f4f7f8", margin: "0 0 14px", display: "flex", alignItems: "center", gap: "8px" }}>
            <Cpu size={16} style={{ color: "#d8ff4f" }} /> Configured Zero-Cost Failover Chains
          </h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "12px" }}>
            {Object.entries(activeChains).map(([chainName, members]) => (
              <div key={chainName} style={{ background: "#090c10", border: "1px solid #26323d", borderRadius: "10px", padding: "12px 14px" }}>
                <div style={{ fontSize: "11px", fontWeight: 700, color: "#d8ff4f", textTransform: "uppercase", marginBottom: "6px" }}>
                  {chainName.replace(/_/g, " ")}
                </div>
                <div style={{ fontSize: "12.5px", color: "#c5d0d8" }}>
                  {Array.isArray(members) ? members.join(" → ") : String(members)}
                </div>
              </div>
            ))}
            <div style={{ background: "#090c10", border: "1px solid #26323d", borderRadius: "10px", padding: "12px 14px" }}>
              <div style={{ fontSize: "11px", fontWeight: 700, color: "#10b981", textTransform: "uppercase", marginBottom: "6px" }}>
                ZERO-COST POLICY
              </div>
              <div style={{ fontSize: "12.5px", color: "#c5d0d8", display: "flex", alignItems: "center", gap: "6px" }}>
                <ShieldCheck size={14} style={{ color: "#10b981" }} /> Strictly free-tier APIs &amp; Edge-TTS only
              </div>
            </div>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
