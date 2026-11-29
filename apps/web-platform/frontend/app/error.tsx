"use client";

import { useEffect } from "react";
import Link from "next/link";

export default function Error({
  error,
  reset,
}: Readonly<{
  error: Error & { digest?: string };
  reset: () => void;
}>) {
  useEffect(() => {
    console.error("Narrativ Forge route error:", error);
  }, [error]);

  return (
    <main className="center-state">
      <div className="ds-card ds-stack" style={{ maxWidth: 480, width: "100%", textAlign: "center" }}>
        <span className="ds-badge" data-tone="danger" style={{ margin: "0 auto" }}>
          Runtime Error
        </span>
        <h1 style={{ margin: 0, fontSize: 22 }}>Something went wrong</h1>
        <p className="muted" style={{ margin: 0 }}>
          An unexpected error interrupted this studio view. You can retry the view or return to your dashboard.
        </p>
        {process.env.NODE_ENV === "development" && error.message ? (
          <pre
            style={{
              textAlign: "left",
              fontSize: 12,
              padding: 12,
              borderRadius: 8,
              background: "var(--color-bg-inset)",
              border: "1px solid var(--border)",
              color: "var(--danger)",
              overflowX: "auto",
              margin: 0,
            }}
          >
            {error.message}
          </pre>
        ) : null}
        <div className="ds-row" style={{ justifyContent: "center", marginTop: 8 }}>
          <button type="button" onClick={() => reset()} className="ds-button" data-variant="primary">
            Try Again
          </button>
          <Link href="/dashboard" className="ds-button">
            Back to Dashboard
          </Link>
        </div>
      </div>
    </main>
  );
}
