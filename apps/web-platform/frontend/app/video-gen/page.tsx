"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Film,
  FolderPlus,
  Loader2,
  RefreshCw,
  Send,
  Sparkles,
  Video,
  XCircle,
} from "lucide-react";
import { AppShell } from "../../components/app-shell";
import { api, Episode, Scene } from "../../lib/api";
import { renderMotionStoryboardToWebm, StoryboardMotionFrame } from "../../lib/motion-canvas";

type ProviderMode = "ltx" | "kling" | "motion";

type ProviderStatusData = {
  kling_enabled: boolean;
  kling_configured: boolean;
  aionlabs_enabled: boolean;
  aionlabs_configured: boolean;
  z_ai_enabled: boolean;
  ltx_video_enabled: boolean;
};

type GeneratedClipResult = {
  id: string;
  provider: ProviderMode;
  prompt: string;
  status: "submitted" | "processing" | "succeed" | "failed";
  taskId?: string;
  videoUrl?: string;
  coverUrl?: string;
  errorMessage?: string;
  durationSeconds?: number;
  width?: number;
  height?: number;
  seed?: number;
  frames?: StoryboardMotionFrame[];
  aiDirector?: string;
};

const COMPOSER_INBOX_KEY = "narrativ-composer-inbox-v1";

const LTX_PRESETS = [
  { label: "9:16 Shorts (512×704)", width: 512, height: 704 },
  { label: "16:9 Cinema (704×512)", width: 704, height: 512 },
  { label: "1:1 Square (576×576)", width: 576, height: 576 },
];

const KLING_ASPECT_RATIOS: Array<"16:9" | "9:16" | "1:1"> = ["9:16", "16:9", "1:1"];
const KLING_DURATIONS: Array<"5" | "10"> = ["5", "10"];
const KLING_MODES: Array<"std" | "pro"> = ["std", "pro"];
const KLING_MODELS = ["kling-v2-master", "kling-v1-6", "kling-v1-5", "kling-v1"];

export default function VideoGenPage() {
  const router = useRouter();
  const [statusData, setStatusData] = useState<ProviderStatusData | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState<string | null>(null);

  const [provider, setProvider] = useState<ProviderMode>("ltx");
  const [prompt, setPrompt] = useState("");
  const [negPrompt, setNegPrompt] = useState(
    "worst quality, inconsistent motion, blurry, jittery, distorted, watermark",
  );

  // LTX settings
  const [ltxPresetIdx, setLtxPresetIdx] = useState(0);
  const [ltxDuration, setLtxDuration] = useState("4");
  const [ltxGuidance, setLtxGuidance] = useState(1.0);

  // Kling settings
  const [imageUrl, setImageUrl] = useState("");
  const [aspectRatio, setAspectRatio] = useState<"16:9" | "9:16" | "1:1">("9:16");
  const [klingDuration, setKlingDuration] = useState<"5" | "10">("5");
  const [klingMode, setKlingMode] = useState<"std" | "pro">("std");
  const [klingModel, setKlingModel] = useState("kling-v2-master");
  const [cfgScale, setCfgScale] = useState(0.5);

  // Motion Storyboard settings (100% Free fallback)
  const [motionAspectRatio, setMotionAspectRatio] = useState<"9:16" | "16:9" | "1:1">("9:16");
  const [motionDuration, setMotionDuration] = useState("6");
  const [ltxQuotaHit, setLtxQuotaHit] = useState(false);

  // Generation state
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [currentResult, setCurrentResult] = useState<GeneratedClipResult | null>(null);
  const [history, setHistory] = useState<GeneratedClipResult[]>([]);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Episode / Scene attach state
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [selectedEpisodeId, setSelectedEpisodeId] = useState("");
  const [selectedSceneId, setSelectedSceneId] = useState("");
  const [attaching, setAttaching] = useState(false);
  const [attachMessage, setAttachMessage] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [st, eps] = await Promise.all([
          api.videoGenStatus(),
          api.listEpisodes().catch(() => [] as Episode[]),
        ]);
        setStatusData(st);
        setEpisodes(eps);
        if (eps.length > 0) setSelectedEpisodeId(eps[0].id);
        if (st.kling_enabled && st.kling_configured) {
          setProvider("kling");
        } else if (st.ltx_video_enabled) {
          setProvider("ltx");
        } else {
          setProvider("motion");
        }
      } catch (e) {
        setStatusError(e instanceof Error ? e.message : "Failed to load provider status");
      } finally {
        setStatusLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedEpisodeId) {
      setScenes([]);
      setSelectedSceneId("");
      return;
    }
    api.listScenes(selectedEpisodeId)
      .then((list) => {
        setScenes(list);
        setSelectedSceneId("");
      })
      .catch(() => setScenes([]));
  }, [selectedEpisodeId]);

  useEffect(() => {
    if (
      !currentResult?.taskId ||
      currentResult.provider !== "kling" ||
      currentResult.status === "succeed" ||
      currentResult.status === "failed"
    ) {
      if (pollRef.current) clearInterval(pollRef.current);
      return;
    }

    pollRef.current = setInterval(async () => {
      try {
        const polled = await api.pollKlingVideo(currentResult.taskId!);
        const updated: GeneratedClipResult = {
          ...currentResult,
          status: (polled.status as GeneratedClipResult["status"]) || "processing",
          videoUrl: polled.video_url ?? undefined,
          coverUrl: polled.cover_url ?? undefined,
          errorMessage: polled.error_message ?? undefined,
          durationSeconds: polled.duration_seconds ?? currentResult.durationSeconds,
        };
        setCurrentResult(updated);
        if (updated.status === "succeed" || updated.status === "failed") {
          if (pollRef.current) clearInterval(pollRef.current);
          if (updated.status === "succeed" && updated.videoUrl) {
            setHistory((prev) => [updated, ...prev.slice(0, 9)]);
          }
        }
      } catch {
        // Retry on next tick
      }
    }, 5000);

    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [currentResult]);

  const klingReady = Boolean(statusData?.kling_enabled && statusData?.kling_configured);
  const ltxReady = Boolean(statusData?.ltx_video_enabled);

  const handleLoadFromScene = (sceneId: string) => {
    setSelectedSceneId(sceneId);
    const sc = scenes.find((s) => s.id === sceneId);
    if (sc) {
      const hint = sc.description || sc.dialogue || sc.purpose;
      if (hint) setPrompt(hint);
    }
  };

  const runMotionGeneration = async (cleanPrompt: string) => {
    setError(null);
    setLtxQuotaHit(false);
    setAttachMessage(null);
    setCurrentResult(null);
    setLoading(true);
    try {
      const res = await api.generateStoryboardMotion({
        prompt: cleanPrompt,
        aspect_ratio: motionAspectRatio,
        duration_seconds: parseFloat(motionDuration) || 6.0,
      });
      const rendered = await renderMotionStoryboardToWebm(
        res.frames || [],
        motionAspectRatio,
      );
      const done: GeneratedClipResult = {
        id: `motion_${Date.now()}`,
        provider: "motion",
        prompt: cleanPrompt,
        status: "succeed",
        videoUrl: rendered.videoUrl,
        coverUrl: res.frames?.[0]?.image_url,
        durationSeconds: rendered.durationSeconds,
        width: rendered.width,
        height: rendered.height,
        frames: res.frames,
        aiDirector: res.ai_director,
      };
      setCurrentResult(done);
      setHistory((prev) => [done, ...prev.slice(0, 9)]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Keyframe Motion generation failed");
    } finally {
      setLoading(false);
    }
  };

  const handleGenerate = async () => {
    if (!prompt.trim()) {
      setError("Prompt (မြင်ကွင်းဖော်ပြချက်) ထည့်ပေးပါ");
      return;
    }
    setError(null);
    setLtxQuotaHit(false);
    setAttachMessage(null);
    setCurrentResult(null);

    if (provider === "motion") {
      await runMotionGeneration(prompt.trim());
      return;
    }

    setLoading(true);

    try {
      if (provider === "ltx") {
        const preset = LTX_PRESETS[ltxPresetIdx] || LTX_PRESETS[0];
        const res = await api.generateLtxVideo({
          prompt: prompt.trim(),
          negative_prompt: negPrompt.trim() || undefined,
          duration_seconds: parseFloat(ltxDuration) || 4.0,
          width: preset.width,
          height: preset.height,
          randomize_seed: true,
          guidance_scale: ltxGuidance,
          improve_texture: true,
        });
        const done: GeneratedClipResult = {
          id: `ltx_${Date.now()}`,
          provider: "ltx",
          prompt: prompt.trim(),
          status: "succeed",
          videoUrl: res.video_url,
          durationSeconds: res.duration_seconds,
          width: res.width,
          height: res.height,
          seed: res.seed,
        };
        setCurrentResult(done);
        setHistory((prev) => [done, ...prev.slice(0, 9)]);
      } else {
        const res = await api.generateKlingVideo({
          prompt: prompt.trim(),
          negative_prompt: negPrompt.trim() || undefined,
          model_name: klingModel,
          aspect_ratio: aspectRatio,
          duration: klingDuration,
          mode: klingMode,
          cfg_scale: cfgScale,
          image_url: imageUrl.trim() || undefined,
        });
        const job: GeneratedClipResult = {
          id: `kling_${Date.now()}`,
          provider: "kling",
          prompt: prompt.trim(),
          taskId: res.task_id,
          status: (res.status as GeneratedClipResult["status"]) || "submitted",
          videoUrl: res.video_url ?? undefined,
          coverUrl: res.cover_url ?? undefined,
          errorMessage: res.error_message ?? undefined,
          durationSeconds: res.duration_seconds ?? parseInt(klingDuration, 10),
        };
        setCurrentResult(job);
        if (job.status === "succeed" && job.videoUrl) {
          setHistory((prev) => [job, ...prev.slice(0, 9)]);
        }
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Video generation failed";
      setError(msg);
      if (
        provider === "ltx" &&
        /quota|502|zerogpu|timed out|huggingface|unavailable/i.test(msg)
      ) {
        setLtxQuotaHit(true);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleAttachToEpisode = async () => {
    if (!currentResult?.videoUrl || !selectedEpisodeId) return;
    setAttaching(true);
    setAttachMessage(null);
    setError(null);
    try {
      const saved = await api.attachVideoToEpisode({
        episode_id: selectedEpisodeId,
        scene_id: selectedSceneId || undefined,
        video_url: currentResult.videoUrl,
        title: currentResult.prompt.slice(0, 60) || "ai_clip",
        duration_seconds: currentResult.durationSeconds ? Math.round(currentResult.durationSeconds) : undefined,
        width: currentResult.width,
        height: currentResult.height,
      });
      setAttachMessage(
        `Saved to Episode Asset v${saved.version} (${saved.original_filename}, ${(saved.file_size_bytes / 1024).toFixed(0)} KB)`,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save clip to Episode");
    } finally {
      setAttaching(false);
    }
  };

  const handleSendToComposer = (clip: GeneratedClipResult) => {
    if (!clip.videoUrl) return;
    try {
      const existingRaw = window.localStorage.getItem(COMPOSER_INBOX_KEY);
      const existing = existingRaw ? JSON.parse(existingRaw) : [];
      const item = {
        id: clip.id,
        title: clip.prompt.slice(0, 60) || "AI Generated Clip",
        provider:
          clip.provider === "kling"
            ? "kling_ai"
            : clip.provider === "motion"
              ? "storyboard_motion"
              : "ltx_video",
        duration_seconds: clip.durationSeconds || 5,
        source_url: clip.videoUrl,
        transition: "cross_dissolve",
        subtitle: clip.prompt.slice(0, 80),
      };
      const next = Array.isArray(existing) ? [...existing, item] : [item];
      window.localStorage.setItem(COMPOSER_INBOX_KEY, JSON.stringify(next));
      router.push("/video-composer");
    } catch {
      router.push("/video-composer");
    }
  };

  return (
    <AppShell title="AI Video Generator">
      <div className="vg-header-row">
        <div className="vg-title-group">
          <Sparkles size={22} className="vg-accent-icon" />
          <div>
            <h2>Generate Real AI Video Clips</h2>
            <p className="muted">
              Free Storyboard Motion (Pollinations + Canvas), LTX-Video ZeroGPU &amp; Kling AI — generate clips, save to Episode Assets, or send to Video Composer
            </p>
          </div>
        </div>
      </div>

      {/* Provider status bar */}
      {!statusLoading && (
        <div className="vg-status-bar">
          {statusError && (
            <span className="vg-badge vg-badge--warn">
              <AlertCircle size={13} /> {statusError}
            </span>
          )}
          <span className="vg-badge vg-badge--ok">
            <CheckCircle2 size={13} />
            STORYBOARD MOTION (Free) Ready
          </span>
          <span className={`vg-badge ${ltxReady ? "vg-badge--ok" : "vg-badge--off"}`}>
            {ltxReady ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
            LTX-VIDEO (Free ZeroGPU) {ltxReady ? "Ready" : "Disabled"}
          </span>
          <span className={`vg-badge ${klingReady ? "vg-badge--ok" : "vg-badge--off"}`}>
            {klingReady ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
            KLING AI {!statusData?.kling_configured ? "(Secret not set)" : !statusData?.kling_enabled ? "(Disabled)" : "Ready"}
          </span>
        </div>
      )}

      <div className="vg-layout">
        {/* LEFT — controls */}
        <div className="card vg-form-panel">
          {/* Provider tabs */}
          <div className="vg-provider-tabs">
            <button
              type="button"
              className={`vg-tab ${provider === "motion" ? "is-active" : ""}`}
              onClick={() => setProvider("motion")}
            >
              <Sparkles size={15} /> Motion (Free)
            </button>
            <button
              type="button"
              className={`vg-tab ${provider === "ltx" ? "is-active" : ""}`}
              onClick={() => setProvider("ltx")}
            >
              <Video size={15} /> LTX ZeroGPU
            </button>
            <button
              type="button"
              className={`vg-tab ${provider === "kling" ? "is-active" : ""}`}
              onClick={() => setProvider("kling")}
            >
              <Film size={15} /> Kling AI {klingReady ? "" : "(Setup)"}
            </button>
          </div>

          {/* Optional scene prompt loader */}
          {episodes.length > 0 && (
            <div className="vg-scene-picker">
              <div className="vg-field">
                <label className="vg-label">Target Episode (optional)</label>
                <select
                  className="vg-select"
                  value={selectedEpisodeId}
                  onChange={(e) => setSelectedEpisodeId(e.target.value)}
                >
                  <option value="">— Standalone clip —</option>
                  {episodes.map((ep) => (
                    <option key={ep.id} value={ep.id}>
                      {ep.public_id} — {ep.title}
                    </option>
                  ))}
                </select>
              </div>
              {scenes.length > 0 && (
                <div className="vg-field">
                  <label className="vg-label">Load Prompt from Scene</label>
                  <select
                    className="vg-select"
                    value={selectedSceneId}
                    onChange={(e) => handleLoadFromScene(e.target.value)}
                  >
                    <option value="">— Select scene —</option>
                    {scenes.map((sc) => (
                      <option key={sc.id} value={sc.id}>
                        Scene {sc.scene_number}: {sc.purpose}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          <label className="vg-label" style={{ marginTop: 12 }}>
            Scene Visual Prompt <span className="muted">(English gives best visual fidelity)</span>
          </label>
          <textarea
            className="vg-textarea"
            rows={4}
            placeholder="Cinematic golden hour aerial drone shot over ancient Bagan pagodas surrounded by mist, dramatic rays of sunlight, 4k"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />

          <label className="vg-label" style={{ marginTop: 10 }}>
            Negative Prompt <span className="muted">(optional)</span>
          </label>
          <textarea
            className="vg-textarea"
            rows={2}
            value={negPrompt}
            onChange={(e) => setNegPrompt(e.target.value)}
          />

          {provider === "motion" ? (
            <>
              <h3 className="vg-section-title" style={{ marginTop: 18 }}>Free Keyframe Motion Settings</h3>
              <div className="vg-settings-grid">
                <div className="vg-field">
                  <label className="vg-label">Aspect Ratio</label>
                  <select
                    className="vg-select"
                    value={motionAspectRatio}
                    onChange={(e) => setMotionAspectRatio(e.target.value as "9:16" | "16:9" | "1:1")}
                  >
                    <option value="9:16">9:16 Vertical Shorts</option>
                    <option value="16:9">16:9 Widescreen Cinema</option>
                    <option value="1:1">1:1 Square Feed</option>
                  </select>
                </div>
                <div className="vg-field">
                  <label className="vg-label">Duration</label>
                  <select
                    className="vg-select"
                    value={motionDuration}
                    onChange={(e) => setMotionDuration(e.target.value)}
                  >
                    {["4.5", "6", "9", "12"].map((d) => (
                      <option key={d} value={d}>{d}s (3 Scenes)</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="vg-ok-box" style={{ marginTop: 12, fontSize: 12 }}>
                <CheckCircle2 size={15} />
                <div>
                  Uses Free AI Director + Pollinations FLUX keyframes + Ken Burns Canvas WebM encoder. Zero ZeroGPU quota required.
                </div>
              </div>
            </>
          ) : provider === "ltx" ? (
            <>
              <h3 className="vg-section-title" style={{ marginTop: 18 }}>LTX-Video Settings</h3>
              <div className="vg-settings-grid">
                <div className="vg-field">
                  <label className="vg-label">Resolution / Ratio</label>
                  <select
                    className="vg-select"
                    value={ltxPresetIdx}
                    onChange={(e) => setLtxPresetIdx(Number(e.target.value))}
                  >
                    {LTX_PRESETS.map((p, i) => (
                      <option key={p.label} value={i}>{p.label}</option>
                    ))}
                  </select>
                </div>
                <div className="vg-field">
                  <label className="vg-label">Duration (1–8s)</label>
                  <select
                    className="vg-select"
                    value={ltxDuration}
                    onChange={(e) => setLtxDuration(e.target.value)}
                  >
                    {["2", "3", "4", "5", "6", "8"].map((d) => (
                      <option key={d} value={d}>{d}s</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="vg-field" style={{ marginTop: 12 }}>
                <label className="vg-label">
                  Guidance Scale: <strong>{ltxGuidance.toFixed(1)}</strong>
                </label>
                <input
                  type="range"
                  min={0.5}
                  max={4.0}
                  step={0.1}
                  value={ltxGuidance}
                  onChange={(e) => setLtxGuidance(parseFloat(e.target.value))}
                  style={{ width: "100%", accentColor: "var(--accent)" }}
                />
              </div>
            </>
          ) : (
            <>
              <label className="vg-label" style={{ marginTop: 10 }}>
                Reference Image URL <span className="muted">(optional — image-to-video)</span>
              </label>
              <input
                className="vg-input"
                type="url"
                placeholder="https://..."
                value={imageUrl}
                onChange={(e) => setImageUrl(e.target.value)}
              />

              <h3 className="vg-section-title" style={{ marginTop: 18 }}>Kling AI Settings</h3>
              <div className="vg-settings-grid">
                <div className="vg-field">
                  <label className="vg-label">Aspect Ratio</label>
                  <select
                    className="vg-select"
                    value={aspectRatio}
                    onChange={(e) => setAspectRatio(e.target.value as "16:9" | "9:16" | "1:1")}
                  >
                    {KLING_ASPECT_RATIOS.map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </div>
                <div className="vg-field">
                  <label className="vg-label">Duration</label>
                  <select
                    className="vg-select"
                    value={klingDuration}
                    onChange={(e) => setKlingDuration(e.target.value as "5" | "10")}
                  >
                    {KLING_DURATIONS.map((d) => <option key={d} value={d}>{d}s</option>)}
                  </select>
                </div>
                <div className="vg-field">
                  <label className="vg-label">Mode</label>
                  <select
                    className="vg-select"
                    value={klingMode}
                    onChange={(e) => setKlingMode(e.target.value as "std" | "pro")}
                  >
                    {KLING_MODES.map((m) => (
                      <option key={m} value={m}>{m === "std" ? "Standard" : "Professional"}</option>
                    ))}
                  </select>
                </div>
                <div className="vg-field">
                  <label className="vg-label">Model</label>
                  <select
                    className="vg-select"
                    value={klingModel}
                    onChange={(e) => setKlingModel(e.target.value)}
                  >
                    {KLING_MODELS.map((m) => <option key={m} value={m}>{m}</option>)}
                  </select>
                </div>
              </div>
              <div className="vg-field" style={{ marginTop: 12 }}>
                <label className="vg-label">CFG Scale: <strong>{cfgScale.toFixed(1)}</strong></label>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.1}
                  value={cfgScale}
                  onChange={(e) => setCfgScale(parseFloat(e.target.value))}
                  style={{ width: "100%", accentColor: "var(--accent)" }}
                />
              </div>

              {!klingReady && !statusLoading && (
                <div className="vg-warn-box">
                  <AlertCircle size={15} />
                  <div>
                    <strong>Kling needs setup.</strong> Set <code>KLING_API_KEY</code>, <code>KLING_API_SECRET</code>, and <code>KLING_ENABLED=true</code> in <code>backend/.env</code>, or switch to <strong>LTX-Video (Free)</strong> tab.
                  </div>
                </div>
              )}
            </>
          )}

          {error && <div className="vg-error-box"><XCircle size={15} /> {error}</div>}
          {ltxQuotaHit && prompt.trim() && (
            <div className="vg-warn-box" style={{ flexDirection: "column", gap: 10 }}>
              <div>
                <strong>ZeroGPU Quota Hit or Busy.</strong> Render shared IPs sometimes hit HuggingFace ZeroGPU limits. Generate instantly with our 100% Free Keyframe Motion engine instead:
              </div>
              <button
                type="button"
                className="primary"
                style={{ alignSelf: "flex-start" }}
                onClick={() => {
                  setProvider("motion");
                  void runMotionGeneration(prompt.trim());
                }}
              >
                <Sparkles size={14} /> Generate with Keyframe Motion (Free, No Quota)
              </button>
            </div>
          )}
          {attachMessage && <div className="vg-ok-box"><CheckCircle2 size={15} /> {attachMessage}</div>}

          <button
            type="button"
            className="primary vg-generate-btn"
            onClick={handleGenerate}
            disabled={loading || !prompt.trim() || (provider === "kling" && !klingReady) || (provider === "ltx" && !ltxReady)}
          >
            {loading ? (
              <><Loader2 size={16} className="vg-icon-spin" /> {provider === "motion" ? "Choreographing keyframes & rendering WebM…" : "Generating clip (may take 15–90s)…"}</>
            ) : (
              <><Sparkles size={16} /> Generate Video ({provider === "motion" ? "Keyframe Motion Free" : provider === "ltx" ? "LTX Free" : "Kling AI"})</>
            )}
          </button>
        </div>

        {/* RIGHT — output & history */}
        <div className="vg-result-panel">
          {!currentResult && !loading && (
            <div className="vg-empty">
              <Video size={44} style={{ color: "var(--muted)", marginBottom: 12 }} />
              <p className="muted">Generated AI video clip will appear here</p>
            </div>
          )}

          {(loading || (currentResult && currentResult.status !== "succeed")) && !currentResult?.videoUrl && (
            <div className="card">
              <div className="vg-status-row">
                {currentResult?.status === "failed" ? (
                  <XCircle size={18} className="vg-icon-err" />
                ) : (
                  <Loader2 size={18} className="vg-icon-spin" />
                )}
                <div>
                  <strong>{currentResult ? `Status: ${currentResult.status}` : "Submitting to AI video engine…"}</strong>
                  {currentResult?.taskId && (
                    <p className="muted" style={{ fontSize: 12, margin: "4px 0 0" }}>
                      Task ID: {currentResult.taskId}
                    </p>
                  )}
                </div>
              </div>
              {currentResult && (currentResult.status === "submitted" || currentResult.status === "processing") && (
                <div className="vg-progress-hint">
                  <RefreshCw size={13} className="vg-icon-spin" /> Polling every 5 seconds…
                </div>
              )}
              {currentResult?.status === "failed" && currentResult.errorMessage && (
                <div className="vg-error-box" style={{ marginTop: 12 }}>
                  <XCircle size={15} /> {currentResult.errorMessage}
                </div>
              )}
            </div>
          )}

          {currentResult?.status === "succeed" && currentResult.videoUrl && (
            <div className="card vg-result-card">
              <div className="vg-status-row">
                <CheckCircle2 size={18} className="vg-icon-ok" />
                <strong>Clip Ready</strong>
                <span className="muted" style={{ fontSize: 12 }}>
                  {currentResult.provider.toUpperCase()}
                  {currentResult.durationSeconds ? ` · ${currentResult.durationSeconds}s` : ""}
                  {currentResult.seed ? ` · seed ${currentResult.seed}` : ""}
                </span>
              </div>

              <video
                src={currentResult.videoUrl}
                controls
                className="vg-video"
                poster={currentResult.coverUrl}
              />

              <div className="vg-actions">
                <button
                  type="button"
                  className="primary"
                  onClick={() => handleSendToComposer(currentResult)}
                >
                  <Send size={14} /> Send to Composer
                </button>
                {selectedEpisodeId && !currentResult.videoUrl.startsWith("blob:") && (
                  <button
                    type="button"
                    className="vg-secondary-btn"
                    onClick={handleAttachToEpisode}
                    disabled={attaching}
                  >
                    <FolderPlus size={14} /> {attaching ? "Saving…" : "Save to Episode Assets"}
                  </button>
                )}
                <a
                  className="text-button"
                  href={currentResult.videoUrl}
                  download={currentResult.provider === "motion" ? "storyboard-motion.webm" : "ai-clip.mp4"}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {currentResult.provider === "motion" ? "Download WebM" : "Download MP4"}
                </a>
              </div>

              {currentResult.frames && currentResult.frames.length > 0 && (
                <div style={{ marginTop: 8, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
                  <div className="vg-section-title">
                    AI Director Storyboard Keyframes ({currentResult.aiDirector || "free"})
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
                    {currentResult.frames.map((fr) => (
                      <div key={fr.scene_number} style={{ background: "#0b0f15", border: "1px solid var(--border)", borderRadius: 8, padding: 6 }}>
                        <img
                          src={fr.image_url}
                          alt={fr.caption}
                          style={{ width: "100%", height: 90, objectFit: "cover", borderRadius: 6, marginBottom: 6 }}
                        />
                        <div style={{ fontSize: 11, fontWeight: 600 }}>#{fr.scene_number} {fr.caption}</div>
                        <div className="muted" style={{ fontSize: 10 }}>{fr.motion_effect} · {fr.duration_seconds}s</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {history.length > 0 && (
            <div className="card" style={{ marginTop: 16 }}>
              <h3 className="vg-section-title">Session Generated Clips ({history.length})</h3>
              <div className="vg-history-list">
                {history.map((item) => (
                  <div key={item.id} className="vg-history-item">
                    <div className="vg-history-meta">
                      <strong>{item.provider.toUpperCase()}</strong>
                      <span className="muted">{item.prompt.slice(0, 70)}</span>
                    </div>
                    <div className="vg-history-actions">
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setCurrentResult(item)}
                      >
                        Preview
                      </button>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => handleSendToComposer(item)}
                      >
                        Composer →
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <style>{`
        .vg-header-row { display:flex; align-items:center; justify-content:space-between; margin-bottom:16px; }
        .vg-title-group { display:flex; align-items:center; gap:14px; }
        .vg-title-group h2 { margin:0; font-size:20px; font-weight:700; }
        .vg-title-group p { margin:3px 0 0; font-size:13px; }
        .vg-accent-icon { color: var(--accent); flex-shrink:0; }

        .vg-status-bar { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:18px; }
        .vg-badge { display:inline-flex; align-items:center; gap:5px; padding:5px 11px; border-radius:999px; font-size:12px; font-weight:600; border:1px solid; }
        .vg-badge--ok { border-color:rgba(52,211,153,.3); background:rgba(52,211,153,.08); color:#34d399; }
        .vg-badge--off { border-color:rgba(100,116,139,.3); background:rgba(100,116,139,.06); color:var(--muted); }
        .vg-badge--warn { border-color:rgba(251,191,36,.3); background:rgba(251,191,36,.06); color:#fbbf24; }

        .vg-layout { display:grid; grid-template-columns:1fr 1fr; gap:20px; align-items:start; }
        @media(max-width:960px){ .vg-layout{ grid-template-columns:1fr; } }

        .vg-provider-tabs { display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; margin-bottom:16px; }
        @media(max-width:560px){ .vg-provider-tabs{ grid-template-columns:1fr; } }
        .vg-tab { display:flex; align-items:center; justify-content:center; gap:7px; padding:10px; border-radius:10px; border:1px solid var(--border); background:#0b0f15; color:var(--muted); font-size:13px; font-weight:600; cursor:pointer; transition:all .15s; }
        .vg-tab.is-active { border-color:rgba(216,255,79,.45); background:rgba(216,255,79,.1); color:var(--accent); }

        .vg-scene-picker { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
        @media(max-width:640px){ .vg-scene-picker{ grid-template-columns:1fr; } }

        .vg-section-title { font-size:11px; font-weight:700; color:var(--muted); text-transform:uppercase; letter-spacing:.12em; margin:0 0 10px; }
        .vg-label { font-size:12px; color:var(--muted); display:block; margin-bottom:5px; }
        .vg-textarea, .vg-input, .vg-select { width:100%; background:#0b0d10; border:1px solid var(--border); border-radius:8px; padding:10px; color:var(--text); font-size:13px; }
        .vg-settings-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
        .vg-field { display:grid; gap:4px; }

        .vg-warn-box { display:flex; gap:8px; align-items:flex-start; margin-top:14px; padding:12px; border:1px solid rgba(251,191,36,.3); background:rgba(251,191,36,.06); border-radius:8px; color:#fbbf24; font-size:12px; }
        .vg-warn-box code { background:rgba(0,0,0,.3); padding:1px 5px; border-radius:4px; font-size:11px; }
        .vg-error-box { display:flex; gap:8px; align-items:center; padding:11px; border:1px solid rgba(244,63,94,.3); background:rgba(244,63,94,.06); border-radius:8px; color:#f43f5e; font-size:13px; margin-top:12px; }
        .vg-ok-box { display:flex; gap:8px; align-items:center; padding:11px; border:1px solid rgba(52,211,153,.35); background:rgba(52,211,153,.08); border-radius:8px; color:#34d399; font-size:13px; margin-top:12px; }
        .vg-generate-btn { width:100%; margin-top:16px; display:flex; align-items:center; justify-content:center; gap:8px; padding:12px; font-size:14px; border-radius:10px; }

        .vg-empty { display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:300px; border:1px dashed var(--border); border-radius:12px; margin-top:18px; }
        .vg-status-row { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
        .vg-progress-hint { display:flex; align-items:center; gap:6px; color:var(--muted); font-size:12px; margin-top:10px; }
        .vg-result-card { display:grid; gap:14px; }
        .vg-video { width:100%; max-height:460px; border-radius:8px; border:1px solid var(--border); background:#000; }
        .vg-actions { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
        .vg-actions button.primary { display:inline-flex; align-items:center; gap:6px; }
        .vg-secondary-btn { display:inline-flex; align-items:center; gap:6px; padding:9px 14px; border-radius:8px; border:1px solid var(--border); background:#131c24; color:var(--text); cursor:pointer; font-size:13px; font-weight:600; }
        .vg-secondary-btn:hover { border-color:var(--accent); color:var(--accent); }

        .vg-history-list { display:grid; gap:8px; }
        .vg-history-item { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 10px; border:1px solid var(--border); border-radius:8px; background:#0b0f15; }
        .vg-history-meta { display:grid; gap:2px; font-size:12px; overflow:hidden; }
        .vg-history-actions { display:flex; gap:10px; flex-shrink:0; }

        .vg-icon-ok { color:#34d399; }
        .vg-icon-err { color:#f43f5e; }
        .vg-icon-spin { animation: vg-spin 1s linear infinite; }
        @keyframes vg-spin { to { transform: rotate(360deg); } }
      `}</style>
    </AppShell>
  );
}
