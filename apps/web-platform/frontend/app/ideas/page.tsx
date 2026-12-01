"use client";

import { useEffect, useState } from "react";
import { AppShell } from "../../components/app-shell";
import { ErrorState } from "../../components/domain-forms";
import { api, Idea } from "../../lib/api";

export default function IdeasPage() {
  const [items, setItems] = useState<Idea[]>([]);
  const [title, setTitle] = useState("");
  const [concept, setConcept] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editConcept, setEditConcept] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [brainstormTopic, setBrainstormTopic] = useState("Myanmar Urban Mystery & AI");
  const [brainstorming, setBrainstorming] = useState(false);
  const [suggestions, setSuggestions] = useState<Array<{ title: string; concept: string; category: string; hook: string }>>([]);
  const [aiProvider, setAiProvider] = useState<string>("");

  async function load() {
    setLoading(true);
    try { setError(""); setItems(await api.listIdeas()); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed to load ideas"); }
    finally { setLoading(false); }
  }
  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault(); if (!title.trim()) return; setBusy(true); setError("");
    try { await api.createIdea({ title: title.trim(), concept: concept.trim() || undefined }); setTitle(""); setConcept(""); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed to create idea"); } finally { setBusy(false); }
  }
  async function runBrainstorm() {
    if (!brainstormTopic.trim()) return;
    setBrainstorming(true);
    setError("");
    try {
      const res = await api.brainstormIdeas({ topic: brainstormTopic.trim() });
      setSuggestions(res.ideas || []);
      setAiProvider(res.provider || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "AI brainstorm failed");
    } finally {
      setBrainstorming(false);
    }
  }
  async function saveSuggestion(s: { title: string; concept: string; category: string; hook: string }) {
    setBusy(true);
    setError("");
    try {
      await api.createIdea({ title: s.title, concept: s.concept, category: s.category, hook: s.hook });
      setSuggestions((prev) => prev.filter((item) => item.title !== s.title));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save suggested idea");
    } finally {
      setBusy(false);
    }
  }
  async function removeIdea(id: string) {
    setBusy(true);
    setError("");
    try {
      await api.deleteIdea(id);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to delete idea");
    } finally {
      setBusy(false);
    }
  }
  function startEdit(item: Idea) { setEditing(item.id); setEditTitle(item.title); setEditConcept(item.concept || ""); }
  async function saveEdit() {
    if (!editing || !editTitle.trim()) return; setBusy(true); setError("");
    try { await api.updateIdea(editing, { title: editTitle.trim(), concept: editConcept.trim() || null }); setEditing(null); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed to update idea"); } finally { setBusy(false); }
  }

  return <AppShell title="Ideas">
    <section className="card"><div className="eyebrow">STAGE 1 · IDEAS</div><h2>Capture or Brainstorm the story seed</h2><p className="muted">Topic, concept and hook belong here before structure is created.</p>
      <div className="inline-form" style={{ marginBottom: "14px" }}>
        <input placeholder="AI Brainstorm topic (e.g. Ancient Bagan Mysteries)" value={brainstormTopic} onChange={e => setBrainstormTopic(e.target.value)} />
        <button type="button" className="text-button" disabled={brainstorming || !brainstormTopic.trim()} onClick={runBrainstorm}>
          {brainstorming ? "Brainstorming…" : "✨ Free AI Brainstorm"}
        </button>
      </div>
      {suggestions.length > 0 && (
        <div className="list" style={{ marginBottom: "16px" }}>
          <div className="eyebrow">AI SUGGESTIONS ({aiProvider})</div>
          {suggestions.map((s) => (
            <article className="card list-item" key={s.title}>
              <div>
                <strong>{s.title}</strong>
                <p className="muted">{s.concept}</p>
                {s.hook && <p className="burmese-text" style={{ fontSize: "12px", marginTop: "4px" }}>Hook: {s.hook}</p>}
              </div>
              <button type="button" className="primary" disabled={busy} onClick={() => saveSuggestion(s)}>Save Idea</button>
            </article>
          ))}
        </div>
      )}
      <form className="stack-form" onSubmit={add}><input required maxLength={255} placeholder="Idea title" value={title} onChange={e => setTitle(e.target.value)} /><textarea placeholder="Concept / short premise" value={concept} onChange={e => setConcept(e.target.value)} /><button className="primary" disabled={busy}>{busy ? "Saving…" : "Add idea"}</button></form>
    </section>
    {error && <ErrorState message={error} retry={load} />}
    {!error && loading && <section className="empty-state"><h3>Loading ideas…</h3><p className="muted">Fetching your story seeds.</p></section>}
    {!error && !loading && !items.length && <section className="empty-state"><h3>No ideas yet</h3><p className="muted">Create the first story seed above.</p></section>}
    <div className="list">{items.map(item => editing === item.id
      ? <article className="card" key={item.id}><div className="stack-form"><input value={editTitle} onChange={e => setEditTitle(e.target.value)} /><textarea value={editConcept} onChange={e => setEditConcept(e.target.value)} /><div className="inline-form"><button className="primary" disabled={busy} onClick={saveEdit}>Save</button><button className="text-button" onClick={() => setEditing(null)}>Cancel</button></div></div></article>
      : <article className="card list-item" key={item.id}><div><div className="eyebrow">{item.status}</div><h3>{item.title}</h3><p className="muted">{item.concept || "No concept added yet."}</p></div><div className="inline-form"><span className="pill">{item.category || "Uncategorized"}</span><button className="text-button" onClick={() => startEdit(item)}>Edit</button><button className="text-button" disabled={busy} onClick={() => removeIdea(item.id)}>Delete</button></div></article>)}</div>
  </AppShell>;
}
