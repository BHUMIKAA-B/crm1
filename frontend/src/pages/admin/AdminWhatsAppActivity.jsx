import React, { useEffect, useState } from "react";
import { Search, Loader2, RefreshCw, CheckCircle2, AlertTriangle } from "lucide-react";
import api from "@/api/client";
import toast from "react-hot-toast";
import WhatsAppIcon from "@/components/WhatsAppIcon";

const STATUS_BADGES = {
  pending: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
  sent: "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30",
  delivered: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  read: "bg-green-600/15 text-green-700 dark:text-green-300 border-green-600/30",
  failed: "bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/30",
};

const STATUS_LABEL = {
  pending: "Pending",
  sent: "Sent",
  delivered: "Delivered",
  read: "Read",
  failed: "Failed",
};

export default function AdminWhatsAppActivity() {
  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState(null);
  const [config, setConfig] = useState(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");

  const load = () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter !== "all") params.set("status", statusFilter);
    if (search.trim()) params.set("search", search.trim());
    api
      .get(`/admin/whatsapp/messages?${params.toString()}`)
      .then(({ data }) => {
        setItems(data?.items || []);
        setCounts(data?.counts || null);
        setConfig(data?.config || null);
      })
      .catch(() => toast.error("Could not load WhatsApp activity"))
      .finally(() => setLoading(false));
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [statusFilter]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-lg bg-[#25D366]/15 text-[#16A34A] dark:text-[#25D366] flex items-center justify-center">
            <WhatsAppIcon size={17} />
          </span>
          <div>
            <h2 className="font-display font-semibold text-vs-text-primary text-xl">
              WhatsApp Message Activity
            </h2>
            <p className="text-xs text-vs-text-secondary">
              Automated Cloud API delivery status and opt-in consent logs (phone numbers masked).
            </p>
          </div>
        </div>

        <button
          onClick={load}
          className="flex items-center gap-2 px-3.5 py-2 rounded-lg border border-vs-border text-sm text-vs-text-secondary hover:text-vs-gold hover:border-vs-gold transition-colors"
        >
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {/* Cloud API Config Status Banner */}
      {config && (
        <div
          className={`rounded-xl border p-4 flex items-start gap-3 ${
            config.sending_configured
              ? "border-emerald-500/30 bg-emerald-500/5"
              : "border-amber-500/30 bg-amber-500/5"
          }`}
        >
          {config.sending_configured ? (
            <CheckCircle2 size={18} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle size={18} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          )}
          <div className="text-xs space-y-1">
            <div className="font-semibold text-vs-text-primary">
              {config.sending_configured
                ? "Meta WhatsApp Business Cloud API Connected"
                : "Meta WhatsApp Cloud API Pending Configuration"}
            </div>
            <div className="text-vs-text-secondary">
              Customer-initiated click-to-chat sharing is active on all property cards and detail pages.
              {!config.sending_configured && config.missing_env_vars?.length > 0 && (
                <span>
                  {" "}
                  Missing server environment variables:{" "}
                  <span className="font-mono text-vs-text-primary">
                    {config.missing_env_vars.join(", ")}
                  </span>
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Summary Counts */}
      {counts && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { key: "total", label: "Total" },
            { key: "pending", label: "Pending" },
            { key: "sent", label: "Sent" },
            { key: "delivered", label: "Delivered" },
            { key: "read", label: "Read" },
            { key: "failed", label: "Failed" },
          ].map((c) => (
            <div key={c.key} className="card p-3.5">
              <div className="text-[11px] uppercase tracking-wider text-vs-text-muted">{c.label}</div>
              <div className="font-display text-2xl font-bold text-vs-text-primary mt-1">
                {counts[c.key] ?? 0}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Filters */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-1.5 flex-wrap">
          {["all", "pending", "sent", "delivered", "read", "failed"].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                statusFilter === st
                  ? "border-vs-gold bg-vs-gold/10 text-vs-gold"
                  : "border-vs-border text-vs-text-secondary hover:text-vs-text-primary"
              }`}
            >
              {st === "all" ? "All" : STATUS_LABEL[st]}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="relative"
        >
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-vs-text-secondary" />
          <input
            className="input-field !pl-8 !py-2 !text-sm w-64"
            placeholder="Search property or ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </form>
      </div>

      {/* Table */}
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-vs-bg">
            <tr>
              {[
                "Property ID",
                "Property Title",
                "Date & Time",
                "Recipient",
                "Consent",
                "Status",
              ].map((h) => (
                <th
                  key={h}
                  className="px-4 py-3 text-left text-xs uppercase tracking-wider font-medium text-vs-text-secondary whitespace-nowrap"
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={6} className="py-14 text-center">
                  <Loader2 className="animate-spin text-vs-gold mx-auto" size={22} />
                </td>
              </tr>
            )}
            {!loading && items.length === 0 && (
              <tr>
                <td colSpan={6} className="py-14 text-center text-vs-text-secondary text-sm">
                  No automated WhatsApp messages recorded yet.
                </td>
              </tr>
            )}
            {!loading &&
              items.map((item) => {
                const st = item.status || "pending";
                return (
                  <tr
                    key={item.id}
                    className="border-t border-vs-border hover:bg-vs-bg/50 transition-colors"
                  >
                    <td className="px-4 py-3 font-mono text-xs text-vs-text-muted whitespace-nowrap">
                      {item.property_id}
                    </td>
                    <td className="px-4 py-3 font-medium text-vs-text-primary max-w-[240px]">
                      <div className="truncate">{item.property_title || "—"}</div>
                      {st === "failed" && item.error_reason && (
                        <div className="text-[11px] text-red-500 truncate" title={item.error_reason}>
                          {item.error_reason}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-vs-text-secondary whitespace-nowrap text-xs">
                      {item.created_at
                        ? new Date(item.created_at).toLocaleString("en-IN")
                        : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-vs-text-secondary whitespace-nowrap">
                      {item.recipient_masked || "—"}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                          item.consent_given
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/30"
                            : "bg-red-500/10 text-red-600 border-red-500/30"
                        }`}
                      >
                        {item.consent_given ? "Consented" : "Missing"}
                      </span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                          STATUS_BADGES[st] || STATUS_BADGES.pending
                        }`}
                      >
                        {STATUS_LABEL[st] || st}
                      </span>
                    </td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
