import React, { useState } from "react";
import ReactDOM from "react-dom";
import {
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  MapPin,
  ShieldCheck,
} from "lucide-react";
import api from "@/api/client";
import { INR, formatArea } from "@/utils/format";
import WhatsAppIcon from "@/components/WhatsAppIcon";
import {
  buildCustomerShareWhatsAppUrl,
  formatPropertyLocation,
  openWhatsAppUrl,
  validateWhatsAppPhone,
} from "@/utils/whatsappShare";

const CONSENT_LABEL =
  "I agree to receive the selected property details and related communication from Visit Sarva through WhatsApp.";

const FALLBACK_IMG =
  "https://images.pexels.com/photos/36676879/pexels-photo-36676879.jpeg?auto=compress&cs=tinysrgb&w=600";

export default function SendWhatsAppModal({ property, onClose }) {
  const [phone, setPhone] = useState("");
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [fieldError, setFieldError] = useState("");
  const [result, setResult] = useState(null);

  if (!property) return null;

  const coverImg = property.images?.[0]?.url || FALLBACK_IMG;
  const locationStr = formatPropertyLocation(property.location);
  const priceStr = INR(property.price);
  const fallbackUrl = buildCustomerShareWhatsAppUrl(property);

  const handleApplyIndiaCode = () => {
    const digits = phone.replace(/\D/g, "");
    if (!phone.trim()) {
      setPhone("+91 ");
    } else if (digits.length === 10 && !phone.trim().startsWith("+")) {
      setPhone(`+91 ${digits}`);
    }
    setFieldError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFieldError("");
    setResult(null);

    const check = validateWhatsAppPhone(phone);
    if (!check.valid) {
      setFieldError(check.error);
      return;
    }
    if (!consent) {
      setFieldError("Please confirm your consent to receive property details on WhatsApp.");
      return;
    }

    setLoading(true);
    try {
      const recipientFallbackUrl = buildCustomerShareWhatsAppUrl(property, check.normalized);
      const { data } = await api.post("/whatsapp/send-property-details", {
        property_id: property.id,
        phone_number: check.normalized,
        consent: true,
      });

      if (data?.sent) {
        setResult({
          type: "success",
          title: "Property Details Sent!",
          message: `WhatsApp accepted delivery to ${data.recipient_masked || check.normalized}.`,
          status: data.status || "sent",
          messageId: data.message_id,
          waMessageId: data.wa_message_id,
        });
      } else {
        setResult({
          type: "fallback",
          title: "Automated Delivery Unavailable",
          message:
            data?.detail ||
            "WhatsApp Cloud API could not send automatically. Use the button below to open WhatsApp with the complete details pre-filled.",
          fallbackUrl: data?.fallback_url || recipientFallbackUrl,
        });
      }
    } catch (err) {
      const errData = err?.response?.data || {};
      const statusCode = err?.response?.status;
      if (statusCode === 400 || statusCode === 422) {
        setFieldError(errData.detail || "Please check your phone number and consent.");
      } else {
        setResult({
          type: "fallback",
          title:
            statusCode === 429
              ? "Sent Recently"
              : "Automated Delivery Unavailable",
          message:
            errData.detail ||
            "Automated WhatsApp delivery is currently unavailable. You can open WhatsApp directly with all property details pre-filled.",
          fallbackUrl: errData.fallback_url || buildCustomerShareWhatsAppUrl(property, check.normalized),
        });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleOpenFallback = () => {
    openWhatsAppUrl(result?.fallbackUrl || fallbackUrl);
  };

  return ReactDOM.createPortal(
    <div
      className="fixed inset-0 bg-black/60 z-[9999] flex items-center justify-center p-4"
      onClick={onClose}
      data-testid="send-whatsapp-modal-backdrop"
    >
      <div
        className="modal-panel w-full max-w-md max-h-[92vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="wa-modal-title"
        data-testid="send-whatsapp-modal"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-vs-border">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-full bg-[#25D366]/15 text-[#16A34A] dark:text-[#25D366] flex items-center justify-center">
              <WhatsAppIcon size={17} />
            </span>
            <div>
              <h3 id="wa-modal-title" className="font-display font-semibold text-vs-text-primary text-base">
                Send Details to My WhatsApp
              </h3>
              <p className="text-[11px] text-vs-text-muted">Official Visit Sarva Property Info</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-vs-text-muted hover:text-vs-text-primary transition-colors p-1"
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        <div className="p-6 space-y-4">
          {/* Selected property confirmation */}
          <div className="flex gap-3 p-3 rounded-xl border border-vs-border bg-vs-surface/70">
            <img
              src={coverImg}
              alt={property.title}
              className="w-20 h-16 rounded-lg object-cover shrink-0 border border-vs-border"
            />
            <div className="min-w-0 flex-1">
              <div className="font-display font-medium text-sm text-vs-text-primary line-clamp-1">
                {property.title}
              </div>
              {locationStr && (
                <div className="flex items-center gap-1 text-xs text-vs-text-secondary mt-0.5 line-clamp-1">
                  <MapPin size={11} className="text-vs-gold shrink-0" />
                  <span className="truncate">{locationStr}</span>
                </div>
              )}
              <div className="flex items-center gap-2 mt-1 text-xs">
                <span className="font-semibold text-vs-primary">{priceStr}</span>
                {property.bedrooms ? (
                  <span className="text-vs-text-muted">· {property.bedrooms} BHK</span>
                ) : null}
                {property.area?.size ? (
                  <span className="text-vs-text-muted">· {formatArea(property.area)}</span>
                ) : null}
              </div>
            </div>
          </div>

          {result?.type === "success" ? (
            <div
              className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 space-y-2"
              data-testid="whatsapp-send-success"
            >
              <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-medium text-sm">
                <CheckCircle2 size={17} />
                {result.title}
              </div>
              <p className="text-xs text-vs-text-secondary leading-relaxed">{result.message}</p>
              <div className="text-[11px] text-vs-text-muted pt-1 space-y-0.5">
                <div>Status: <span className="uppercase font-medium text-emerald-600 dark:text-emerald-400">{result.status}</span></div>
                {result.messageId && <div>Reference ID: {result.messageId}</div>}
              </div>
              <button
                type="button"
                onClick={onClose}
                className="btn-primary w-full justify-center !py-2.5 mt-2"
              >
                Done
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label htmlFor="wa-phone-input" className="label !mb-0">
                    WhatsApp Mobile Number (with country code) *
                  </label>
                  <button
                    type="button"
                    onClick={handleApplyIndiaCode}
                    className="text-[11px] font-medium text-vs-primary hover:underline"
                  >
                    Use +91
                  </button>
                </div>
                <input
                  id="wa-phone-input"
                  type="tel"
                  className="input-field"
                  placeholder="e.g. +91 98765 43210"
                  value={phone}
                  onChange={(e) => {
                    setPhone(e.target.value);
                    if (fieldError) setFieldError("");
                  }}
                  data-testid="whatsapp-phone-input"
                  autoComplete="tel"
                  required
                />
                <p className="text-[11px] text-vs-text-muted mt-1">
                  Include country code (e.g. +91 for India, +1 for US, +971 for UAE).
                </p>
              </div>

              <label className="flex items-start gap-2.5 cursor-pointer select-none p-3 rounded-xl border border-vs-border bg-vs-bg/60 hover:border-vs-primary/50 transition-colors">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => {
                    setConsent(e.target.checked);
                    if (fieldError) setFieldError("");
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-vs-border text-vs-primary focus:ring-vs-primary"
                  data-testid="whatsapp-consent-checkbox"
                />
                <span className="text-xs text-vs-text-secondary leading-relaxed">
                  {CONSENT_LABEL}
                </span>
              </label>

              <div className="flex items-start gap-2 text-[11px] text-vs-text-muted">
                <ShieldCheck size={14} className="text-vs-primary shrink-0 mt-0.5" />
                <span>
                  We only send the requested property details and never send unsolicited promotions.
                </span>
              </div>

              {fieldError && (
                <div
                  className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2.5 text-xs text-red-600 dark:text-red-400"
                  role="alert"
                  data-testid="whatsapp-validation-error"
                >
                  <AlertCircle size={15} className="shrink-0 mt-0.5" />
                  <span>{fieldError}</span>
                </div>
              )}

              {result?.type === "fallback" && (
                <div
                  className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 space-y-2.5"
                  data-testid="whatsapp-fallback-notice"
                >
                  <div className="flex items-start gap-2 text-xs text-amber-800 dark:text-amber-300">
                    <AlertCircle size={15} className="shrink-0 mt-0.5" />
                    <div>
                      <div className="font-semibold">{result.title}</div>
                      <p className="mt-0.5 leading-relaxed">{result.message}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={handleOpenFallback}
                    data-testid="whatsapp-fallback-open-btn"
                    className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#25D366] hover:bg-[#1EB858] text-white font-medium text-xs px-4 py-2.5 transition-colors shadow-sm"
                  >
                    <WhatsAppIcon size={15} />
                    Open in WhatsApp (Pre-filled)
                    <ExternalLink size={13} />
                  </button>
                </div>
              )}

              <div className="flex gap-3 pt-1">
                <button
                  type="button"
                  onClick={onClose}
                  className="btn-outline flex-1 justify-center !py-2.5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  data-testid="whatsapp-send-submit"
                  className="flex-1 inline-flex items-center justify-center gap-2 rounded-[var(--radius-md)] bg-[#25D366] hover:bg-[#1EB858] text-white font-medium text-sm px-4 py-2.5 transition-all disabled:opacity-60 shadow-sm"
                >
                  {loading ? <Loader2 size={15} className="animate-spin" /> : <WhatsAppIcon size={15} />}
                  {loading ? "Sending…" : "Send to WhatsApp"}
                </button>
              </div>
            </form>
          )}

          {!result && (
            <div className="border-t border-vs-border pt-3 text-center">
              <button
                type="button"
                onClick={handleOpenFallback}
                className="text-xs text-vs-text-secondary hover:text-[#16A34A] dark:hover:text-[#25D366] inline-flex items-center gap-1.5 transition-colors"
              >
                <WhatsAppIcon size={13} />
                Or open directly in WhatsApp composer
              </button>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
