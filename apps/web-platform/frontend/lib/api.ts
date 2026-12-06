const rawBase = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/+$/, "");
const sanitizedBase = rawBase.replace("narrativ-forge-api.onrender.com", "narrativ-forge.onrender.com");
export const apiBase = (sanitizedBase && sanitizedBase !== "https://narrativ-forge-api.onrender.com/api/v1")
  ? sanitizedBase
  : (process.env.NODE_ENV === "production" ? "https://narrativ-forge.onrender.com/api/v1" : (sanitizedBase || "http://localhost:8001/api/v1"));

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!apiBase) throw new Error("Backend API configuration is missing.");
  const response = await fetch(apiBase + path, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) {
    let message = `Request failed (HTTP ${response.status})`;
    try {
      const body = await response.json();
      message = typeof body.detail === "string" ? body.detail : body.detail?.message ?? JSON.stringify(body);
    } catch {}
    throw new Error(message);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

async function idempotentRequest<T>(storageKey: string, path: string, init: RequestInit): Promise<T> {
  const key = typeof window === "undefined"
    ? crypto.randomUUID()
    : localStorage.getItem(storageKey) ?? crypto.randomUUID();
  if (typeof window !== "undefined") localStorage.setItem(storageKey, key);
  const result = await request<T>(path, {
    ...init,
    headers: { ...(init.headers ?? {}), "Idempotency-Key": key },
  });
  if (typeof window !== "undefined") localStorage.removeItem(storageKey);
  return result;
}

export type Idea = { id: string; title: string; concept?: string | null; category?: string | null; hook?: string | null; content_warning?: string | null; status: string; created_at: string };
export type Series = { id: string; title: string; description?: string | null; status: string; created_at: string };

export type ManualProductionLog = {
  id: string;
  episode_id?: string | null;
  topic: string;
  category?: string | null;
  hook?: string | null;
  hook_type?: string | null;
  production_time_seconds?: number | null;
  published: boolean;
  views?: number | null;
  shares?: number | null;
  saves?: number | null;
  notes?: string | null;
  created_at: string;
};

export type RecapScene = {
  scene_number: number;
  start_time: string;
  end_time: string;
  visual_description: string;
  burmese_narration: string;
  pacing: string;
  action_required: string;
};
export type RecapScript = {
  job_id: string;
  title: string;
  template: { id: string; name: string; tone: string; hook_style: string; bgm_style: string; description: string; sample_hook: string };
  target_duration_seconds: number;
  total_scenes: number;
  full_script_burmese: string;
  scenes: RecapScene[];
  recommended_aspect_ratio: string;
  bgm_recommendation: string;
  voice_preset: string;
};
export type RecapEditSimulation = {
  render_job_id: string;
  status: string;
  video_title: string;
  aspect_ratio: string;
  resolution: string;
  duration_seconds: number;
  subtitle_language: string;
  subtitle_style: string;
  output_format: string;
  scenes_processed: Array<{ scene_number: number; duration: string; applied_filter: string; subtitle_text: string; transition: string; status: string }>;
};

export type AnalyticsSummary = {
  manual_logs: number;
  published_logs: number;
  social_records: number;
  views: number;
  watch_time_seconds: number;
  shares: number;
  saves: number;
  comments: number;
  average_completion_rate: number;
  by_platform: Array<{ platform: string; records: number; views: number; shares: number; saves: number }>;
  by_hook_type: Array<{ hook_type: string; logs: number; views: number }>;
};

export type SeriesBibleCharacter = { id: string; name: string; role: "protagonist" | "antagonist" | "mentor" | "sidekick"; tone: string; catchphrase: string; traits: string };
export type SeriesBible = { series_id: string; characters: SeriesBibleCharacter[]; updated_at?: string | null };
export type Season = { id: string; series_id: string; season_number: number; title?: string | null; created_at: string };
export type Episode = { id: string; public_id: string; series_id: string; season_id?: string | null; episode_number: number; title: string; category?: string | null; synopsis?: string | null; target_duration_seconds: number; actual_duration_seconds?: number | null; status: string; current_step: string; row_version: number; created_at: string; updated_at: string };
export type Script = { id: string; episode_id: string; version: number; title?: string | null; content: string; status: string; is_current: boolean; row_version: number; created_at: string; updated_at: string };
export type EpisodeUpdateInput = Partial<Omit<Episode, "id" | "row_version" | "created_at" | "updated_at">> & { expected_row_version: number };
export type Scene = { id: string; episode_id: string; script_id?: string | null; scene_number: number; purpose: string; description?: string | null; dialogue?: string | null; duration_seconds?: number | null; created_at: string; updated_at: string };
export type Asset = { id: string; episode_id: string; scene_id?: string | null; asset_type: string; original_filename: string; storage_provider: string; local_path?: string | null; mime_type: string; file_size_bytes: number; version: number; copyright_status: string; is_final: boolean; status: string; created_at: string };
export type ManualPersonaPack = { actor_id: string; actor_name: string; role?: string; voice_binding: Record<string, unknown>; vrm_model_path?: string; character_meta?: Record<string, unknown> };
type UploadPart = { part_number: number; size_bytes: number; checksum_sha256: string };
type UploadSession = {
  id: string;
  episode_id: string;
  asset_type: string;
  mime_type: string;
  expected_size: number;
  chunk_size: number;
  scene_id?: string | null;
  status: string;
  parts: UploadPart[];
  asset?: Asset;
};
class UploadResponseError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}
export type CreateSceneInput = { scene_number: number; script_id?: string; purpose: string; description?: string; dialogue?: string; duration_seconds?: number };
export type ProcessingJob = { id: string; episode_id: string; job_type: string; status: string; progress: number; retry_count: number; input_asset_id?: string | null; output_asset_id?: string | null; error_code?: string | null; error_message?: string | null; created_at: string; completed_at?: string | null };

export const api = {
  health: () => request<{ status: string; service: string }>("/health"),
  aiUsage: () => request<{
    project: string;
    timestamp: string;
    date: string;
    total_calls_today: number;
    total_errors_today?: number;
    exhausted_providers?: string[];
    active_chains: Record<string, string[]>;
    providers: Record<string, {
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
    }>;
  }>("/ai/usage"),
  brainSoulStatus: () => request<{ tables_ready: boolean; active_context_entries: number; total_syntheses: number; latest_synthesis_at: string | null }>("/brain/soul/status"),
  brainSoulSynthesize: (payload: { topic?: string; force?: boolean } = {}) => request<{ status: string; reason?: string }>("/brain/soul/synthesize", { method: "POST", body: JSON.stringify({ topic: "story", force: false, ...payload }) }),
  loginWithSupabase: (access_token: string) => request<{ authenticated: boolean; user: { id: string; email: string; role: string; organization_id: string } }>("/auth/supabase-login", { method: "POST", body: JSON.stringify({ access_token }) }),
  // Used only when public Supabase Auth configuration is absent (local/test builds). Production API rejects this path.
  loginLegacy: (email: string, password: string) => request<{ authenticated: boolean; user: { email: string; role: string } }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<{ authenticated: boolean }>("/auth/logout", { method: "POST" }),
  me: () => request<{ id: string; email: string; role: string }>("/auth/me"),
  requestMagicLink: (email: string) => request<{ requested: boolean; delivery?: string; token?: string }>("/phase4/magic-link/request", { method: "POST", body: JSON.stringify({ email }) }),
  consumeMagicLink: (token: string) => request<{ authenticated: boolean; user: { id: string; email: string; role: string } }>("/phase4/magic-link/consume", { method: "POST", body: JSON.stringify({ token }) }),
  createInvitation: (email: string, role = "viewer") => request<{ id: string; email: string; role: string; expires_at: string; delivery: string; token: string | null }>("/phase4/invitations", { method: "POST", body: JSON.stringify({ email, role }) }),
  acceptInvitation: (token: string, password: string) => request<{ authenticated: boolean; user: { id: string; email: string; role: string } }>("/phase4/invitations/accept", { method: "POST", body: JSON.stringify({ token, password }) }),
  getWorkspace: () => request<{ id: string; name: string; slug: string; plan: string; role: string }>("/phase4/workspace"),
  listTags: () => request<Array<{ id: string; name: string; slug: string }>>("/phase4/tags"),
  createTag: (name: string) => request<{ id: string; name: string; slug: string }>("/phase4/tags", { method: "POST", body: JSON.stringify({ name }) }),
  recordUsage: (metric: string, quantity = 1, unit = "unit", idempotency_key?: string) => request("/phase4/usage", { method: "POST", body: JSON.stringify({ metric, quantity, unit, idempotency_key }) }),
  getUsage: () => request<{ period_start: string; totals: Record<string, number> }>("/phase4/usage"),
  getBilling: () => request("/phase4/billing"),
  createCheckout: (plan: "pro" | "business") => request<{ id: string; url: string; plan: string }>("/phase4/billing/checkout?plan=" + encodeURIComponent(plan), { method: "POST" }),
  createBillingPortal: () => request<{ url: string }>("/phase4/billing/portal", { method: "POST" }),
  getGoogleDriveStatus: (verify = false) =>
    request<{
      connected: boolean;
      provider: string;
      scope?: string | null;
      redirect_uri?: string;
      token_valid?: boolean;
      requires_reauthorization?: boolean;
    }>("/drive/google/status" + (verify ? "?verify=true" : "")),
  getGoogleDriveStartUrl: () => request<{ authorization_url: string }>("/drive/google/start"),
  listHooks: (q?: string) => request<Array<{ id: string; hook_text: string; hook_type: string; topic?: string; emotion?: string; used_count: number; performance_score?: number }>>("/hooks" + (q ? "?q=" + encodeURIComponent(q) : "")),
  listProductionLogs: () => request<ManualProductionLog[]>("/manual-production-logs"),
  createProductionLog: (data: { topic: string; production_time_seconds?: number | null }) => request<ManualProductionLog>("/manual-production-logs", { method: "POST", body: JSON.stringify(data) }),
  analyticsSummary: () => request<AnalyticsSummary>("/analytics"),
  generateRecapScript: (data: { title: string; synopsis: string; template_id: string; duration_seconds: number }) => request<RecapScript>("/recap/generate-script", { method: "POST", body: JSON.stringify(data) }),
  previewRecapEdit: (data: { recap_script: RecapScript; aspect_ratio: string; subtitle_style: string }) => request<RecapEditSimulation>("/recap/auto-edit", { method: "POST", body: JSON.stringify(data) }),
  createHook: (data: { hook_text: string; hook_type?: string; topic?: string; emotion?: string }) => request("/hooks", { method: "POST", body: JSON.stringify(data) }),
  setPlan: (plan: string) => request("/phase4/billing/plan?plan=" + encodeURIComponent(plan), { method: "POST" }),
  createWebhook: (url: string, events: string[]) => request<{ id: string; url: string; events: string[]; secret: string }>("/phase4/webhooks", { method: "POST", body: JSON.stringify({ url, events }) }),
  listWebhooks: () => request<Array<{ id: string; url: string; events: string[]; is_active: boolean }>>("/phase4/webhooks"),
  deleteWebhook: (id: string) => request<{ id: string; is_active: boolean }>(`/phase4/webhooks/${id}`, { method: "DELETE" }),
  createNotification: (event_type: string, payload: Record<string, unknown> = {}) => request<{ id: string; status: string }>("/phase4/notifications", { method: "POST", body: JSON.stringify({ event_type, payload }) }),
  listNotifications: () => request<Array<{ id: string; event_type: string; status: string; attempts: number; created_at: string }>>("/phase4/notifications"),


  listIdeas: () => request<Idea[]>("/ideas"),
  importPersonaPacks: (packs: ManualPersonaPack[]) => request<{ imported: number; skipped: number }>("/characters/import-avatar-batch", { method: "POST", body: JSON.stringify({ packs }) }),
  createIdea: (data: { title: string; concept?: string; category?: string; hook?: string; content_warning?: string }) => request<Idea>("/ideas", { method: "POST", body: JSON.stringify(data) }),
  updateIdea: (id: string, data: Partial<Idea>) => request<Idea>(`/ideas/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteIdea: (id: string) => request<void>(`/ideas/${id}`, { method: "DELETE" }),
  brainstormIdeas: (data: { topic: string; category?: string }) => request<{ ideas: Array<{ title: string; concept: string; category: string; hook: string }>; provider: string }>("/ideas/brainstorm", { method: "POST", body: JSON.stringify(data) }),
  listSeries: () => request<Series[]>("/series"),
  createSeries: (data: { title: string; description?: string }) => request<Series>("/series", { method: "POST", body: JSON.stringify(data) }),
  getSeries: (id: string) => request<Series>(`/series/${id}`),
  getSeriesBible: (id: string) => request<SeriesBible>(`/series/${id}/bible`),
  updateSeriesBible: (id: string, characters: SeriesBibleCharacter[]) => request<SeriesBible>(`/series/${id}/bible`, { method: "PUT", body: JSON.stringify({ characters }) }),
  updateSeries: (id: string, data: Partial<Series>) => request<Series>(`/series/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  listSeasons: (id: string) => request<Season[]>(`/series/${id}/seasons`),
  createSeason: (id: string, data: { season_number: number; title?: string }) => request<Season>(`/series/${id}/seasons`, { method: "POST", body: JSON.stringify(data) }),
  listEpisodes: () => request<Episode[]>("/episodes"),
  createEpisode: (data: { series_id: string; season_id?: string; episode_number: number; title: string; category?: string; synopsis?: string; target_duration_seconds?: number }) => request<Episode>("/episodes", { method: "POST", body: JSON.stringify(data) }),
  getEpisode: (id: string) => request<Episode>(`/episodes/${id}`),
  updateEpisode: (id: string, data: EpisodeUpdateInput) => request<Episode>(`/episodes/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  listScripts: (episodeId: string) => request<Script[]>(`/episodes/${episodeId}/scripts`),
  createScript: (episodeId: string, data: { title?: string; content: string }) => request<Script>(`/episodes/${episodeId}/scripts`, { method: "POST", body: JSON.stringify(data) }),
  updateScript: (episodeId: string, scriptId: string, data: { title?: string; content?: string; status?: string; expected_row_version: number }) => request<Script>(`/scripts/${scriptId}`, { method: "PATCH", body: JSON.stringify(data) }),
  createScriptVersion: (episodeId: string, data: { title?: string; content: string }) => request<Script>(`/episodes/${episodeId}/scripts/versions`, { method: "POST", body: JSON.stringify(data) }),
  listScenes: (episodeId: string) => request<Scene[]>(`/episodes/${episodeId}/scenes`),
  createScene: (episodeId: string, data: CreateSceneInput) => request<Scene>(`/episodes/${episodeId}/scenes`, { method: "POST", body: JSON.stringify(data) }),
  updateScene: (episodeId: string, sceneId: string, data: Partial<Scene>) => request<Scene>(`/scenes/${sceneId}`, { method: "PATCH", body: JSON.stringify(data) }),
  reorderScenes: (episodeId: string, sceneIds: string[]) => request<Scene[]>(`/episodes/${episodeId}/scenes/reorder`, { method: "POST", body: JSON.stringify(sceneIds) }),
  listAssets: (episodeId: string) => request<Asset[]>(`/episodes/${episodeId}/assets`),
  updateAsset: (assetId: string, data: Partial<Asset>) => request<Asset>(`/assets/${assetId}`, { method: "PATCH", body: JSON.stringify(data) }),
  listJobs: () => request<ProcessingJob[]>(`/jobs`),
  createCloudWhisperToken: (episodeId: string, estimated_audio_seconds = 0) => request<{ worker_url: string; token: string; expires_at: number; usage_key: string; warning: boolean; fallback_required: boolean; usage: { audio_minutes: number; estimated_neurons: number; usage_ratio: number; warning: boolean; fallback_required: boolean } }>(`/cloud-processing/whisper-token`, { method: "POST", body: JSON.stringify({ episode_id: episodeId, estimated_audio_seconds }) }),
  recordCloudWhisperUsage: (usage_key: string, audio_seconds: number) => request<{ recorded: boolean; usage: { audio_minutes: number; estimated_neurons: number; usage_ratio: number; warning: boolean; fallback_required: boolean } }>(`/cloud-processing/whisper-usage`, { method: "POST", body: JSON.stringify({ usage_key, audio_seconds }) }),
  getCloudWhisperUsage: () => request<{ audio_minutes: number; estimated_neurons: number; usage_ratio: number; warning: boolean; fallback_required: boolean }>(`/cloud-processing/whisper-usage`),
  importCloudTranscript: (episodeId: string, vtt: string, preset = "burmese_default") => request<Subtitle>(`/episodes/${episodeId}/subtitles/import-cloud-transcript`, { method: "POST", body: JSON.stringify({ vtt, preset }) }),
  createMockJob: (episodeId: string) => idempotentRequest<ProcessingJob>(`nf-idempotency:jobs:mock:${episodeId}`, `/jobs/mock`, { method: "POST", body: JSON.stringify({ episode_id: episodeId }) }),
  createRealJob: (episodeId: string) => idempotentRequest<ProcessingJob>(`nf-idempotency:jobs:real:${episodeId}`, `/jobs/real`, { method: "POST", body: JSON.stringify({ episode_id: episodeId }) }),
  retryJob: (jobId: string) => request<ProcessingJob>(`/jobs/${jobId}/retry`, { method: "POST" }),
  listSubtitles: (episodeId: string) => request<Subtitle[]>(`/episodes/${episodeId}/subtitles`),
  generateSubtitle: (episodeId: string, preset = "burmese_default") => request<Subtitle>(`/episodes/${episodeId}/subtitles/generate`, { method: "POST", body: JSON.stringify({ preset }) }),
  updateSubtitle: (subtitleId: string, data: { cues?: SubtitleCue[]; preset?: string; format?: string }) => request<Subtitle>(`/subtitles/${subtitleId}`, { method: "PATCH", body: JSON.stringify(data) }),
  validateSubtitle: (episodeId: string) => request<{ valid: boolean; errors: Subtitle["validation_errors"]; subtitle_id: string }>(`/episodes/${episodeId}/subtitles/validate`, { method: "POST" }),
  approveSubtitle: (episodeId: string) => request<Subtitle>(`/episodes/${episodeId}/subtitles/approve`, { method: "POST" }),
  exportSubtitle: (subtitleId: string, format: "srt" | "vtt") => `${apiBase}/subtitles/${subtitleId}/export?format=${format}`,
  getThumbnailCandidates: (episodeId: string) => request<{
    episode_id: string;
    total_generated: number;
    candidates: Array<{ id: string; visual_prompt: string; overlay_text: string; composition_style: string; color_mood: string; score: number; reason: string }>;
    shortlisted: Array<{ id: string; visual_prompt: string; overlay_text: string; composition_style: string; color_mood: string; score: number; reason: string }>;
    approved?: { status: string; present: boolean } | null;
  }>(`/episodes/${episodeId}/review/thumbnails`),
  approveThumbnail: (episodeId: string, data: { candidate_id: string; visual_prompt: string; overlay_text: string; notes?: string }) => request<{
    episode_id: string;
    approved_thumbnail: Record<string, unknown>;
    thumbnail_present: boolean;
    message: string;
  }>(`/episodes/${episodeId}/review/thumbnails/approve`, { method: "POST", body: JSON.stringify(data) }),
  batchGenerateEpisodes: (data: { theme: string; category?: string; series_id?: string; target_duration_seconds?: number; commit?: boolean }) => request<{
    committed: boolean;
    plan?: {
      theme: string;
      category: string;
      episodes: Array<{
        episode_number: number;
        title: string;
        hook: string;
        hook_family: string;
        synopsis: string;
        target_duration_seconds: number;
        cliffhanger: string;
        scenes: Array<Record<string, unknown>>;
      }>;
    };
    series?: { id: string; title: string };
    episodes?: Array<{ id: string; public_id: string; episode_number: number; title: string; status: string; current_step: string }>;
    message: string;
  }>("/auto/batch-generate", { method: "POST", body: JSON.stringify(data) }),
  autoPlanEpisode: (episodeId: string, data: { idea: string; category?: string }) => request<{
    episode_id: string;
    script: { id: string; version: number; status: string; content: string };
    scenes: Array<{ id: string; scene_number: number; purpose: string; description: string; dialogue: string; duration_seconds: number }>;
    next_step: string;
    requires_human_review: boolean;
  }>(`/auto/episodes/${episodeId}/plan`, { method: "POST", body: JSON.stringify(data) }),
  uploadAsset: async (episodeId: string, file: File, assetType: string, sceneId?: string) => {
    if (file.size <= 0) throw new Error("Choose a non-empty file to upload");
    const resumeKey = `nf-upload:${episodeId}:${assetType}:${sceneId ?? ""}:${file.name}:${file.size}:${file.lastModified}`;
    const idempotencyStorageKey = `nf-upload-idempotency:${resumeKey}`;
    const checksumFor = async (chunk: Blob) => Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", await chunk.arrayBuffer())),
    ).map(value => value.toString(16).padStart(2, "0")).join("");
    const readResponse = async <T,>(response: Response): Promise<T> => {
      if (!response.ok) {
        let message = "Upload failed";
        try { const body = await response.json(); message = body.detail ?? message; } catch {}
        throw new UploadResponseError(message, response.status);
      }
      return response.json() as Promise<T>;
    };
    const createSession = async () => {
      const idempotencyKey = localStorage.getItem(idempotencyStorageKey) ?? crypto.randomUUID();
      localStorage.setItem(idempotencyStorageKey, idempotencyKey);
      return readResponse<UploadSession>(await fetch(apiBase + "/uploads", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({
          episode_id: episodeId,
          original_filename: file.name,
          mime_type: file.type,
          asset_type: assetType,
          expected_size: file.size,
          scene_id: sceneId ?? null,
        }),
      }));
    };

    let session: UploadSession | undefined;
    const savedSessionId = localStorage.getItem(resumeKey);
    if (savedSessionId) {
      const response = await fetch(apiBase + `/uploads/${encodeURIComponent(savedSessionId)}`, {
        credentials: "include",
      });
      if (response.ok) {
        const existing = await response.json() as UploadSession;
        if (
          existing.episode_id === episodeId
          && existing.asset_type === assetType
          && existing.mime_type === file.type
          && existing.expected_size === file.size
          && (existing.scene_id ?? undefined) === sceneId
        ) {
          if (existing.status === "committed" && existing.asset) {
            let committedPartsMatch = existing.parts.length === Math.ceil(file.size / existing.chunk_size);
            for (const part of existing.parts) {
              if (!committedPartsMatch) break;
              const offset = (part.part_number - 1) * existing.chunk_size;
              const chunk = file.slice(offset, Math.min(file.size, offset + existing.chunk_size));
              committedPartsMatch = chunk.size === part.size_bytes
                && await checksumFor(chunk) === part.checksum_sha256;
            }
            if (committedPartsMatch) {
              localStorage.removeItem(resumeKey);
              return existing.asset;
            }
          } else if (existing.status === "active") {
            session = existing;
          }
        }
        if (!session) {
          const deleted = await fetch(apiBase + `/uploads/${encodeURIComponent(savedSessionId)}`, {
            method: "DELETE",
            credentials: "include",
          });
          if (!deleted.ok && ![404, 409, 410].includes(deleted.status)) await readResponse(deleted);
        }
      } else if (response.status !== 404 && response.status !== 410) {
        await readResponse(response);
      }
      if (!session) {
        localStorage.removeItem(resumeKey);
        localStorage.removeItem(idempotencyStorageKey);
      }
    }

    if (!session) {
      session = await createSession();
      localStorage.setItem(resumeKey, session.id);
    }

    const knownParts = new Map(session.parts.map(part => [part.part_number, part]));
    const partCount = Math.ceil(file.size / session.chunk_size);
    for (let partNumber = 1; partNumber <= partCount; partNumber += 1) {
      const offset = (partNumber - 1) * session.chunk_size;
      const chunk = file.slice(offset, Math.min(file.size, offset + session.chunk_size));
      const checksum = await checksumFor(chunk);
      const known = knownParts.get(partNumber);
      if (known && known.size_bytes === chunk.size && known.checksum_sha256 === checksum) continue;

      let lastError: Error | undefined;
      for (let attempt = 0; attempt < 3; attempt += 1) {
        try {
          const response = await fetch(
            apiBase + `/uploads/${encodeURIComponent(session.id)}/chunks?part_number=${partNumber}&offset=${offset}`,
            {
              method: "PUT",
              credentials: "include",
              headers: { "Content-Type": "application/octet-stream" },
              body: chunk,
            },
          );
          if (response.status >= 400 && response.status < 500) await readResponse(response);
          if (!response.ok) await readResponse(response);
          lastError = undefined;
          break;
        } catch (error) {
          if (error instanceof UploadResponseError && error.status < 500) throw error;
          lastError = error instanceof Error ? error : new Error("Chunk upload failed");
          if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 250 * (2 ** attempt)));
        }
      }
      if (lastError) throw lastError;
    }

    const response = await fetch(apiBase + `/uploads/${encodeURIComponent(session.id)}/commit`, {
      method: "POST",
      credentials: "include",
    });
    const asset = await readResponse<Asset>(response);
    localStorage.removeItem(resumeKey);
    localStorage.removeItem(idempotencyStorageKey);
    return asset;
  },

  // AI Creative Studio Expansion APIs
  studioOverview: () => request<any>("/creative-studio/overview"),
  analyzeReference: (data: { title: string; file_url: string; duration_seconds?: number; user_notes?: string }) =>
    request<any>("/creative-studio/references/analyze", { method: "POST", body: JSON.stringify(data) }),
  listReferences: () => request<any[]>("/creative-studio/references"),
  scanFootage: (data: { filename: string; file_url: string; duration_seconds?: number; resolution?: string }) =>
    request<any>("/creative-studio/footages/scan", { method: "POST", body: JSON.stringify(data) }),
  listFootages: (highlightsOnly?: boolean) =>
    request<any[]>(`/creative-studio/footages${highlightsOnly ? "?highlights_only=true" : ""}`),
  generateConcepts: (data: { episode_title: string; logline: string; target_duration_seconds?: number }) =>
    request<any[]>("/creative-studio/director/generate-concepts", { method: "POST", body: JSON.stringify(data) }),
  listConcepts: () => request<any[]>("/creative-studio/director/concepts"),
  getMusicCatalog: () => request<any[]>("/creative-studio/audio/music-catalog"),
  getSfxCatalog: () => request<any[]>("/creative-studio/audio/sfx-catalog"),
  saveTimeline: (data: { title: string; target_aspect_ratio?: string; tracks: any; duration_seconds?: number }) =>
    request<any>("/creative-studio/timeline/save", { method: "POST", body: JSON.stringify(data) }),
  getTimeline: (id: string) => request<any>(`/creative-studio/timeline/${id}`),
  evaluateQC: (data: { timeline_id?: string; tracks: any }) =>
    request<any>("/creative-studio/qc/evaluate", { method: "POST", body: JSON.stringify(data) }),

  // AI Video Generation APIs
  videoGenStatus: () => request<{
    kling_enabled: boolean;
    kling_configured: boolean;
    aionlabs_enabled: boolean;
    aionlabs_configured: boolean;
    z_ai_enabled: boolean;
    ltx_video_enabled: boolean;
  }>("/video-gen/status"),
  generateLtxVideo: (data: {
    prompt: string;
    negative_prompt?: string;
    duration_seconds?: number;
    height?: number;
    width?: number;
    seed?: number;
    randomize_seed?: boolean;
    guidance_scale?: number;
    improve_texture?: boolean;
  }) => request<{
    video_url: string;
    seed: number;
    duration_seconds: number;
    width: number;
    height: number;
    provider: string;
  }>("/video-gen/ltx/generate", { method: "POST", body: JSON.stringify(data) }),
  generateStoryboardMotion: (data: {
    prompt: string;
    aspect_ratio?: "9:16" | "16:9" | "1:1";
    duration_seconds?: number;
  }) => request<{
    provider: string;
    ai_director: string;
    aspect_ratio: string;
    duration_seconds: number;
    frames: Array<{
      scene_number: number;
      caption: string;
      visual_prompt: string;
      motion_effect: string;
      duration_seconds: number;
      image_url: string;
    }>;
  }>("/video-gen/storyboard-motion", { method: "POST", body: JSON.stringify(data) }),
  generateKlingVideo: (data: {
    prompt: string;
    negative_prompt?: string;
    model_name?: string;
    aspect_ratio?: "16:9" | "9:16" | "1:1";
    duration?: "5" | "10";
    mode?: "std" | "pro";
    cfg_scale?: number;
    image_url?: string;
  }) => request<{
    task_id: string;
    status: string;
    video_url?: string | null;
    cover_url?: string | null;
    error_message?: string | null;
    duration_seconds?: number | null;
  }>("/video-gen/kling/generate", { method: "POST", body: JSON.stringify(data) }),
  pollKlingVideo: (taskId: string) => request<{
    task_id: string;
    status: string;
    video_url?: string | null;
    cover_url?: string | null;
    error_message?: string | null;
    duration_seconds?: number | null;
  }>(`/video-gen/kling/${encodeURIComponent(taskId)}`),
  attachVideoToEpisode: (data: {
    episode_id: string;
    scene_id?: string;
    video_url: string;
    title: string;
    duration_seconds?: number;
    width?: number;
    height?: number;
  }) => request<{
    asset_id: string;
    episode_id: string;
    scene_id?: string | null;
    version: number;
    storage_provider: string;
    file_size_bytes: number;
    original_filename: string;
  }>("/video-gen/attach-to-episode", { method: "POST", body: JSON.stringify(data) }),
  generateVideoForScene: (data: {
    episode_id: string;
    scene_id: string;
    provider?: "auto" | "ltx" | "kling";
    aspect_ratio?: "16:9" | "9:16" | "1:1";
    duration_seconds?: number;
    attach_as_asset?: boolean;
    prompt_override?: string;
  }) => request<{
    provider: string;
    prompt: string;
    video_url: string;
    duration_seconds: number;
    asset?: {
      asset_id: string;
      episode_id: string;
      scene_id?: string | null;
      version: number;
      storage_provider: string;
      file_size_bytes: number;
      original_filename: string;
    } | null;
  }>("/video-gen/generate-for-scene", { method: "POST", body: JSON.stringify(data) }),
};

export type SubtitleCue = { id?: number; start: number; end: number; text: string };
export type Subtitle = { id: string; episode_id: string; version: number; language: string; format: string; preset: string; cues: SubtitleCue[]; status: string; is_current: boolean; validation_errors: { code: string; cue?: number; message: string }[]; created_at: string; updated_at: string };
