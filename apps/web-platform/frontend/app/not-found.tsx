import Link from "next/link";

export default function NotFound() {
  return (
    <main style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: "24px", background: "#090c10", color: "#f4f7f8", textAlign: "center" }}>
      <div style={{ maxWidth: 420 }}>
        <p style={{ fontSize: 12, letterSpacing: "0.14em", textTransform: "uppercase", color: "#d8ff4f", fontWeight: 700 }}>404</p>
        <h1 style={{ fontSize: 28, margin: "10px 0 8px" }}>Page not found</h1>
        <p style={{ color: "#9aa9b5", fontSize: 14, marginBottom: 24 }}>The page you requested does not exist in Narrativ Forge.</p>
        <Link href="/dashboard" style={{ display: "inline-block", padding: "10px 20px", borderRadius: 10, background: "#d8ff4f", color: "#11170a", fontWeight: 700, fontSize: 14 }}>
          Back to Dashboard
        </Link>
      </div>
    </main>
  );
}
