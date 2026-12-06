import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, Mail, ShieldCheck, Loader2, Eye, EyeOff } from "lucide-react";
import toast from "react-hot-toast";
import pccApi, { PCC_TOKEN_KEY, PCC_USER_KEY } from "@/api/pccClient";

export default function PccLogin() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem(PCC_TOKEN_KEY);
    if (token) {
      pccApi
        .get("/auth/me")
        .then(() => navigate("/personal-command-centre/dashboard", { replace: true }))
        .catch(() => localStorage.removeItem(PCC_TOKEN_KEY));
    }
  }, [navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      toast.error("Please enter your Command Centre login ID and password.");
      return;
    }
    setLoading(true);
    try {
      const { data } = await pccApi.post("/auth/login", {
        email: email.trim(),
        password,
      });
      localStorage.setItem(PCC_TOKEN_KEY, data.access_token);
      localStorage.setItem(PCC_USER_KEY, JSON.stringify(data.user || {}));
      toast.success("Welcome to your Command Centre");
      navigate("/personal-command-centre/dashboard", { replace: true });
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Invalid login credentials");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0A192F] text-white flex items-center justify-center px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-[#1E3A5F] bg-[#112240] shadow-2xl p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-11 h-11 rounded-xl bg-[#D4AF37]/15 border border-[#D4AF37]/40 flex items-center justify-center text-[#D4AF37]">
            <ShieldCheck size={22} />
          </div>
          <div>
            <div className="text-[11px] uppercase tracking-[0.2em] text-[#D4AF37] font-semibold">
              Private Access
            </div>
            <h1 className="text-xl font-bold tracking-tight text-white">
              Personal &amp; Business Command Centre
            </h1>
          </div>
        </div>

        <p className="text-xs text-slate-300 mb-6 leading-relaxed">
          Authorized owner access only. This dashboard is strictly isolated from Visit Sarva CRM.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">
              Dedicated Login ID
            </label>
            <div className="relative">
              <Mail size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@domain.com"
                data-testid="pcc-login-email"
                className="w-full rounded-xl border border-[#233554] bg-[#0A192F] pl-10 pr-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-[#D4AF37]"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">
              Password
            </label>
            <div className="relative">
              <Lock size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type={showPwd ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                data-testid="pcc-login-password"
                className="w-full rounded-xl border border-[#233554] bg-[#0A192F] pl-10 pr-10 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-[#D4AF37]"
              />
              <button
                type="button"
                onClick={() => setShowPwd((s) => !s)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                aria-label="Toggle password visibility"
              >
                {showPwd ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            data-testid="pcc-login-submit"
            className="w-full mt-2 rounded-xl bg-[#D4AF37] hover:bg-[#C5A028] text-[#0A192F] font-semibold text-sm py-3 transition-colors flex items-center justify-center gap-2 disabled:opacity-60"
          >
            {loading && <Loader2 size={16} className="animate-spin" />}
            {loading ? "Signing In…" : "Access Command Centre"}
          </button>
        </form>
      </div>
    </div>
  );
}
