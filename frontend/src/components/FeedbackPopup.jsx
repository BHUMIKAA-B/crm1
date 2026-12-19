import React, { useEffect, useRef, useState, useCallback } from "react";
import ReactDOM from "react-dom";
import { useLocation } from "react-router-dom";
import { Star, X } from "lucide-react";
import api from "@/api/client";

const BLOCKED = ["/crm", "/admin", "/login", "/register", "/auth"];
const SESSION_DISMISSED = "vs_feedback_popup_dismissed";
const SESSION_APPEARED = "vs_feedback_popup_appeared";
const COMBINATION_KEY = "vs_feedback_last_combination";

function blocked(pathname) {
  return BLOCKED.some((prefix) => pathname.startsWith(prefix));
}

export default function FeedbackPopup() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const openRef = useRef(false);
  const timeoutRef = useRef(null);

  const dismiss = useCallback(() => {
    openRef.current = false;
    setOpen(false);
    try { sessionStorage.setItem(SESSION_DISMISSED, "1"); } catch {}
  }, []);

  useEffect(() => {
    if (blocked(location.pathname)) return undefined;
    let dismissed = false;
    let appeared = false;
    try {
      dismissed = sessionStorage.getItem(SESSION_DISMISSED) === "1";
      appeared = sessionStorage.getItem(SESSION_APPEARED) === "1";
    } catch {}
    if (dismissed || appeared) return undefined;

    timeoutRef.current = window.setTimeout(async () => {
      if (openRef.current || document.hidden) return;
      const otherModal = document.querySelector('[role="dialog"][aria-modal="true"]');
      if (otherModal) return;
      try {
        const { data } = await api.get("/feedback/public?limit=3");
        if (!Array.isArray(data) || data.length < 3) return;

        let last = "";
        try { last = sessionStorage.getItem(COMBINATION_KEY) || ""; } catch {}
        let selected = data.slice(0, 3);
        if (selected.map((item) => item.id).join("|") === last) {
          selected = data.slice().reverse().slice(0, 3);
        }
        const uniqueIds = new Set(selected.map((item) => item.id));
        if (uniqueIds.size < 3) return;

        try { sessionStorage.setItem(COMBINATION_KEY, selected.map((item) => item.id).join("|")); } catch {}
        setItems(selected);
        try { sessionStorage.setItem(SESSION_APPEARED, "1"); } catch {}
        openRef.current = true;
        setOpen(true);
      } catch {}
    }, 90000);

    return () => {
      if (timeoutRef.current) window.clearTimeout(timeoutRef.current);
    };
  }, [location.pathname]);

  if (!open) return null;

  return ReactDOM.createPortal(
    <div className="fixed inset-0 z-[9980] flex items-end justify-center p-3 sm:items-center" role="dialog" aria-modal="true" aria-label="Client feedback" onMouseDown={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
      <div className="absolute inset-0 bg-slate-950/55 backdrop-blur-[2px]" />
      <div className="relative w-full max-w-5xl max-h-[calc(100dvh-1.5rem)] overflow-y-auto rounded-2xl border border-vs-border bg-vs-card shadow-2xl p-5 sm:p-7" style={{ animation: "vsFeedbackEnter 0.28s cubic-bezier(.22,1,.36,1) both" }}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <div className="eyebrow text-vs-gold mb-2">What clients say</div>
            <h2 className="font-display text-xl sm:text-2xl font-semibold text-vs-text-primary">Trusted by VisitSarva clients</h2>
          </div>
          <button type="button" onClick={dismiss} className="shrink-0 p-2 rounded-lg border border-vs-border text-vs-text-secondary hover:text-vs-text-primary" aria-label="Close client feedback">
            <X size={18} />
          </button>
        </div>
        <div className="grid md:grid-cols-3 gap-4">
          {items.map((item) => (
            <article key={item.id} className="rounded-xl border border-vs-border bg-vs-surface p-5">
              <div className="text-vs-gold text-3xl leading-none" aria-hidden="true">“</div>
              <p className="text-sm leading-relaxed text-vs-text-primary mt-2 min-h-[72px]">{item.message}</p>
              {item.rating && (
                <div className="flex items-center gap-1 mt-4" aria-label={`${item.rating} out of 5 stars`}>
                  {[1, 2, 3, 4, 5].map((star) => (
                    <Star key={star} size={14} className={star <= item.rating ? "fill-vs-gold text-vs-gold" : "text-vs-text-muted"} />
                  ))}
                </div>
              )}
              <div className="mt-4 pt-3 border-t border-vs-border">
                <div className="font-semibold text-sm text-vs-text-primary">{item.client_name}</div>
                {(item.location || item.service_category) && (
                  <div className="text-xs text-vs-text-secondary mt-0.5">{[item.location, item.service_category].filter(Boolean).join(" · ")}</div>
                )}
              </div>
            </article>
          ))}
        </div>
        <style>{`
          @keyframes vsFeedbackEnter {
            from { opacity: 0; transform: translateY(18px) scale(.98); }
            to { opacity: 1; transform: translateY(0) scale(1); }
          }
        `}</style>
      </div>
    </div>,
    document.body
  );
}
