"use client";

import { useEffect, useState, use } from "react";
import Link from "next/link";
import { AppShell } from "../../components/app-shell";
import { api, Episode } from "../../lib/api";
import {
  FileText,
  BookOpen,
  Film,
  Clapperboard,
  Folder,
  MessageSquare,
  Search,
  Send,
} from "lucide-react";

const studioIcons: Record<string, React.ComponentType<{ size?: number; className?: string; style?: React.CSSProperties }>> = {
  "script-studio": FileText,
  "manga-studio": BookOpen,
  "video-composer": Film,
  "scene-breakdown": Clapperboard,
  "assets": Folder,
  "subtitles": MessageSquare,
  "review": Search,
  "export": Send,
};

const studioMappings: Record<string, { title: string; subpath: string; iconKey: string; desc: string }> = {
  "script-studio": { title: "Script Studio", subpath: "script", iconKey: "script-studio", desc: "Write, generate with Gemini/Groq, and edit Burmese video scripts." },
  "manga-studio": { title: "Manga & Webtoon AI Studio", subpath: "manga", iconKey: "manga-studio", desc: "Create 4-Koma, vertical webtoons, anime speech bubbles, and export motion comics." },
  "video-composer": { title: "Multi-Track Video Composer", subpath: "composer", iconKey: "video-composer", desc: "Import Runway/Kling AI clips, assemble video tracks, dubbing, BGM auto-ducking, and SFX." },
  "scene-breakdown": { title: "Scene Breakdown Studio", subpath: "scenes", iconKey: "scene-breakdown", desc: "Visual prompts, B-roll timing, and audio cues per scene." },
  "assets": { title: "Asset Library", subpath: "assets", iconKey: "assets", desc: "Audio voiceovers, video cuts, and media attachments for episodes." },
  "subtitles": { title: "Subtitle Studio", subpath: "subtitle", iconKey: "subtitles", desc: "AI Speech-to-Text transcription with Groq Whisper & Cloudflare." },
  "review": { title: "Review Center", subpath: "review", iconKey: "review", desc: "Editorial approval, QA checklist, and final render sign-off." },
  "export": { title: "Drive Export", subpath: "export", iconKey: "export", desc: "Package and export finished assets directly to Google Drive." },
};

const MODULE_ALIAS_MAP: Record<string, string> = {
  "episode-export-page": "export",
  "episode-export": "export",
  "drive-export": "export",
};

export default function ModulePage({ params }: { params: Promise<{ module: string[] }> }) {
  const resolvedParams = use(params);
  const rawKey = resolvedParams.module.join("/");
  const normalizedKey = rawKey.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const aliasKey = MODULE_ALIAS_MAP[normalizedKey];
  const studio =
    studioMappings[rawKey] ||
    (aliasKey ? studioMappings[aliasKey] : undefined) ||
    studioMappings[resolvedParams.module[0]];

  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.listEpisodes()
      .then(setEpisodes)
      .catch(() => setEpisodes([]))
      .finally(() => setLoading(false));
  }, []);

  const pageTitle = studio ? studio.title : resolvedParams.module.map(x => x.replace(/-/g, " ")).join(" / ").replace(/\b\w/g, c => c.toUpperCase());

  return (
    <AppShell title={pageTitle}>
      <div className="ds-stack" style={{ gap: "24px" }}>
        {studio ? (
          <>
            <div className="ds-card" style={{ padding: "26px", border: "1px solid var(--border)", background: "linear-gradient(135deg, rgba(15, 22, 38, 0.95), rgba(22, 32, 52, 0.6))" }}>
              <div style={{ display: "flex", gap: "16px", alignItems: "flex-start" }}>
                {(() => {
                  const Icon = studio ? studioIcons[studio.iconKey] || Clapperboard : Clapperboard;
                  return (
                    <div style={{ display: "grid", placeItems: "center", width: "48px", height: "48px", borderRadius: "12px", background: "rgba(56, 189, 248, 0.12)", border: "1px solid rgba(56, 189, 248, 0.25)", color: "#38bdf8", flexShrink: 0 }}>
                      <Icon size={24} />
                    </div>
                  );
                })()}
                <div>
                  <div className="eyebrow">PRODUCTION LAUNCHER</div>
                  <h2 style={{ fontSize: "22px", fontWeight: 700, marginTop: "4px", color: "#f8fafc" }}>
                    {studio.title}
                  </h2>
                  <p style={{ fontSize: "14px", color: "#94a3b8", marginTop: "6px" }}>
                    {studio.desc}
                  </p>
                </div>
              </div>
            </div>

            <div className="ds-card" style={{ padding: "24px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px" }}>
                <div>
                  <div className="eyebrow">EPISODE SELECTION</div>
                  <h3 style={{ fontSize: "16px", fontWeight: 600, color: "#f8fafc", marginTop: "4px" }}>
                    Select an episode to launch {studio.title}
                  </h3>
                </div>
                <Link href="/episodes" className="ds-button" style={{ padding: "6px 14px", fontSize: "12px", textDecoration: "none" }}>
                  + Create New Episode
                </Link>
              </div>

              {loading ? (
                <div style={{ padding: "30px", textAlign: "center", color: "#94a3b8", fontSize: "14px" }}>
                  Loading studio episodes…
                </div>
              ) : episodes.length === 0 ? (
                <div style={{ padding: "40px 20px", textAlign: "center", border: "1px dashed #1e293b", borderRadius: "12px" }}>
                  <div style={{ display: "flex", justifyContent: "center", marginBottom: "8px", color: "#38bdf8" }}><Clapperboard size={28} /></div>
                  <h4 style={{ fontSize: "15px", fontWeight: 600, color: "#f8fafc" }}>No Episodes Created Yet</h4>
                  <p style={{ fontSize: "13px", color: "#64748b", marginTop: "4px", maxWidth: "340px", margin: "4px auto 16px" }}>
                    To use {studio.title}, first create an episode or generate a batch from the Episodes manager.
                  </p>
                  <Link href="/episodes" className="ds-button primary" style={{ padding: "8px 18px", fontSize: "13px", textDecoration: "none" }}>
                    Go to Episodes Manager
                  </Link>
                </div>
              ) : (
                <div style={{ display: "grid", gap: "10px" }}>
                  {episodes.map((ep) => (
                    <div
                      key={ep.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        padding: "14px 18px",
                        backgroundColor: "#0b1424",
                        border: "1px solid #1e293b",
                        borderRadius: "12px",
                        gap: "16px",
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                          <span style={{ fontSize: "11px", fontWeight: 700, padding: "2px 8px", borderRadius: "6px", backgroundColor: "#1e293b", color: "#38bdf8", whiteSpace: "nowrap", flexShrink: 0 }}>
                            EP {ep.episode_number}
                          </span>
                          <span style={{ fontSize: "14px", fontWeight: 600, color: "#f8fafc", overflowWrap: "anywhere" }}>
                            {ep.title}
                          </span>
                        </div>
                        <div style={{ fontSize: "12px", color: "#64748b", marginTop: "4px" }}>
                          Status: <span style={{ color: "#94a3b8", textTransform: "capitalize" }}>{ep.status}</span> · Duration: {ep.target_duration_seconds}s
                        </div>
                      </div>

                      <Link
                        href={`/episodes/${ep.id}/${studio.subpath}`}
                        className="ds-button primary"
                        style={{
                          padding: "8px 18px",
                          fontSize: "12px",
                          fontWeight: 600,
                          textDecoration: "none",
                          whiteSpace: "nowrap",
                        }}
                      >
                        Open Studio &rarr;
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : (
          <section className="ds-card" style={{ padding: "24px" }}>
            <div className="eyebrow">STUDIO MODULE</div>
            <h2 style={{ fontSize: "20px", fontWeight: 700, marginTop: "6px", color: "#f8fafc" }}>{pageTitle}</h2>
            <p style={{ fontSize: "14px", color: "#94a3b8", marginTop: "8px" }}>
              Active studio module in Narrativ-Forge production workspace.
            </p>
          </section>
        )}
      </div>
    </AppShell>
  );
}
