import React, { useEffect, useRef, useState, useCallback } from "react";
import ReactDOM from "react-dom";
import { useLocation } from "react-router-dom";
import { Star, X } from "lucide-react";
import api from "@/api/client";

const PROPERTY_DETAIL_ROUTE = /^\/properties\/([^/]+)\/?$/;

export default function FeedbackPopup() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const openRef = useRef(false);
  const timeoutRef = useRef(null);
  const activeDismissKeyRef = useRef(null);
  const closeButtonRef = useRef(null);
  const dialogRef = useRef(null);

  const dismiss = useCallback(() => {
    openRef.current = false;
    setOpen(false);
    try {
      if (activeDismissKeyRef.current) {
        sessionStorage.setItem(activeDismissKeyRef.current, "1");
      }
    } catch {}
  }, []);

  useEffect(() => {
    const propertyMatch = location.pathname.match(PROPERTY_DETAIL_ROUTE);
    if (!propertyMatch) {
      openRef.current = false;
      setOpen(false);
      setItems([]);
      activeDismissKeyRef.current = null;
      return undefined;
    }
    openRef.current = false;
    setOpen(false);
    setItems([]);
    activeDismissKeyRef.current = null;
    let propertyId;
    try {
      propertyId = decodeURIComponent(propertyMatch[1]);
    } catch {
      return undefined;
    }
    const dismissedKey = `vs_feedback_popup_dismissed:${propertyId}`;
    const appearedKey = `vs_feedback_popup_appeared:${propertyId}`;
    const combinationKey = `vs_feedback_last_combination:${propertyId}`;
    activeDismissKeyRef.current = dismissedKey;

    let alreadyHandled = false;
    try {
      alreadyHandled =
        sessionStorage.getItem(dismissedKey) === "1" ||
        sessionStorage.getItem(appearedKey) === "1";
    } catch {}
    if (alreadyHandled) return undefined;

    let active = true;
    let waitingForVisibility = false;
    let delayStarted = false;
    const scheduleAttempt = (delay) => {
      if (!active) return;
      window.clearTimeout(timeoutRef.current);
      timeoutRef.current = window.setTimeout(showPopup, delay);
    };
    const propertyLoaded = () => {
      const detail = document.querySelector('[data-property-detail-loaded="true"]');
      return detail?.getAttribute("data-property-detail-id") === propertyId;
    };
    const showPopup = async () => {
      if (!active || openRef.current || !propertyLoaded()) return;
      if (document.hidden) {
        waitingForVisibility = true;
        scheduleAttempt(5000);
        return;
      }
      const otherModal = document.querySelector('[role="dialog"][aria-modal="true"]');
      if (otherModal) {
        waitingForVisibility = true;
        scheduleAttempt(3000);
        return;
      }
      waitingForVisibility = false;
      try {
        const { data } = await api.get("/feedback/public", {
          params: { limit: 10, property_id: propertyId },
        });
        if (!active || !propertyLoaded()) return;
        if (!Array.isArray(data) || data.length < 3) {
          scheduleAttempt(60000);
          return;
        }

        let last = "";
        try { last = sessionStorage.getItem(combinationKey) || ""; } catch {}
        const eligible = [];
        const seenNames = new Set();
        const seenMessages = new Set();
        for (const item of data) {
          const name = item?.client_name?.trim().toLowerCase();
          const message = item?.message?.trim().toLowerCase();
          if (!item?.id || !name || !message || seenNames.has(name) || seenMessages.has(message)) continue;
          seenNames.add(name);
          seenMessages.add(message);
          eligible.push(item);
        }
        let selected = eligible.slice(0, 3);
        if (selected.length < 3) {
          scheduleAttempt(60000);
          return;
        }
        const combination = selected.map((item) => item.id).sort().join("|");
        if (combination === last && eligible.length > 3) {
          const replacement = eligible.find((item) => !selected.some((current) => current.id === item.id));
          if (replacement) selected = [selected[1], selected[2], replacement];
        }
        const uniqueIds = new Set(selected.map((item) => item.id));
        if (selected.length !== 3 || uniqueIds.size !== 3) {
          scheduleAttempt(60000);
          return;
        }

        try {
          sessionStorage.setItem(combinationKey, selected.map((item) => item.id).sort().join("|"));
          sessionStorage.setItem(appearedKey, "1");
        } catch {}
        setItems(selected);
        openRef.current = true;
        setOpen(true);
      } catch (error) {
        console.error("Could not load client feedback", error);
        scheduleAttempt(60000);
      }
    };

    const startDelayWhenLoaded = () => {
      if (!active || delayStarted || !propertyLoaded()) return;
      delayStarted = true;
      scheduleAttempt(4000);
    };
    const observer = new MutationObserver(startDelayWhenLoaded);
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["data-property-detail-id", "data-property-detail-loaded"],
    });
    startDelayWhenLoaded();
    const handleVisibilityChange = () => {
      if (waitingForVisibility && !document.hidden) {
        window.clearTimeout(timeoutRef.current);
        waitingForVisibility = false;
        showPopup();
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      active = false;
      observer.disconnect();
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      if (timeoutRef.current) window.clearTimeout(timeoutRef.current);
    };
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return undefined;
    closeButtonRef.current?.focus();
    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        dismiss();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = dialogRef.current?.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
      );
      if (!focusable?.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, dismiss]);

  if (!open) return null;

  return ReactDOM.createPortal(
    <div className="fixed inset-0 z-[9980] flex items-end justify-center p-3 sm:items-center" role="dialog" aria-modal="true" aria-label="Client feedback" onMouseDown={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
      <div className="absolute inset-0 bg-slate-950/55 backdrop-blur-[2px]" />
      <div ref={dialogRef} className="relative w-full max-w-5xl max-h-[calc(100dvh-1.5rem)] overflow-y-auto rounded-2xl border border-vs-border bg-vs-card shadow-2xl p-5 sm:p-7" style={{ animation: "vsFeedbackEnter 0.28s cubic-bezier(.22,1,.36,1) both" }}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <div className="eyebrow text-vs-gold mb-2">What clients say</div>
            <h2 className="font-display text-xl sm:text-2xl font-semibold text-vs-text-primary">Trusted by VisitSarva clients</h2>
          </div>
          <button ref={closeButtonRef} type="button" onClick={dismiss} className="shrink-0 p-2 rounded-lg border border-vs-border text-vs-text-secondary hover:text-vs-text-primary" aria-label="Close client feedback">
            <X size={18} />
          </button>
        </div>
        <div className="grid md:grid-cols-3 gap-4">
          {items.map((item) => (
            <article key={item.id} className="rounded-xl border border-vs-border bg-vs-surface p-5">
              <div className="text-vs-gold text-3xl leading-none" aria-hidden="true">“</div>
              <p className="text-sm leading-relaxed text-vs-text-primary mt-2 min-h-[72px]">{item.message}</p>
              {item.is_sample && (
                <div className="mt-3 inline-flex rounded-full border border-vs-gold/30 bg-vs-gold/10 px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-vs-gold">
                  Sample Feedback
                </div>
              )}
              {item.rating && (
                <div className="flex items-center gap-1 mt-4" aria-label={`${item.rating} out of 5 stars`}>
                  {[1, 2, 3, 4, 5].map((star) => (
                    <Star key={star} size={14} className={star <= item.rating ? "fill-vs-gold text-vs-gold" : "text-vs-text-muted"} />
                  ))}
                </div>
              )}
              <div className="mt-4 pt-3 border-t border-vs-border">
                <div className="font-semibold text-sm text-vs-text-primary">{item.client_name}</div>
                {(item.property_title || item.location || item.service_category) && (
                  <div className="text-xs text-vs-text-secondary mt-0.5">{[item.property_title, item.location, item.service_category].filter(Boolean).join(" · ")}</div>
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
