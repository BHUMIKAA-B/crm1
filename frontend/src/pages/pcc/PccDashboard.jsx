import React, { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  LayoutDashboard, CheckSquare, Repeat, Wallet, Briefcase,
  Activity, Target, BookOpen, BarChart3, Settings, LogOut,
  Bell, Sun, Moon, Menu, X, Plus, Trash2, Download,
  CheckCircle2, Clock, AlertTriangle, TrendingUp, ShieldCheck, Pencil,
} from "lucide-react";
import toast from "react-hot-toast";
import pccApi, { PCC_TOKEN_KEY, PCC_USER_KEY } from "@/api/pccClient";

const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "tasks", label: "My Tasks", icon: CheckSquare },
  { id: "routine", label: "Daily Routine", icon: Repeat },
  { id: "finance", label: "Finance Management", icon: Wallet },
  { id: "business", label: "Business Management", icon: Briefcase },
  { id: "tracker", label: "Activity Tracker", icon: Activity },
  { id: "goals", label: "Goals & Progress", icon: Target },
  { id: "journal", label: "Daily Journal", icon: BookOpen },
  { id: "reports", label: "Reports & Analytics", icon: BarChart3 },
  { id: "settings", label: "Settings", icon: Settings },
];

const INR = (n) => `₹ ${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

export default function PccDashboard() {
  const navigate = useNavigate();
  const [section, setSection] = useState("dashboard");
  const [darkMode, setDarkMode] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [now, setNow] = useState(new Date());
  const [dash, setDash] = useState(null);
  const [notifs, setNotifs] = useState({ items: [], alerts: {} });
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifPerm, setNotifPerm] = useState(
    typeof window !== "undefined" && "Notification" in window ? Notification.permission : "unsupported"
  );

  // Live digital clock
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  // Register PWA Service Worker for Command Centre
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/pcc-sw.js").catch(() => {});
    }
  }, []);

  const loadDashboard = useCallback(() => {
    pccApi.get("/dashboard").then(({ data }) => setDash(data)).catch(() => {});
    pccApi.get("/notifications").then(({ data }) => setNotifs(data || { items: [], alerts: {} })).catch(() => {});
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleLogout = async () => {
    try { await pccApi.post("/auth/logout"); } catch {}
    localStorage.removeItem(PCC_TOKEN_KEY);
    localStorage.removeItem(PCC_USER_KEY);
    toast.success("Signed out of Command Centre");
    navigate("/personal-command-centre/login", { replace: true });
  };

  const requestBrowserNotifications = async () => {
    if (!("Notification" in window)) {
      setNotifPerm("unsupported");
      toast.error("Browser notifications are not supported in this browser.");
      return;
    }
    if (Notification.permission === "denied") {
      setNotifPerm("denied");
      return;
    }
    const perm = await Notification.requestPermission();
    setNotifPerm(perm);
    if (perm === "granted") {
      new Notification("Command Centre Alerts Enabled", {
        body: "You will receive reminders for due tasks and financial payments.",
      });
      toast.success("Browser notifications enabled");
    }
  };

  const checkDueReminders = async () => {
    try {
      const { data } = await pccApi.post("/notifications/check-reminders");
      loadDashboard();
      toast.success(
        data?.created > 0
          ? `${data.created} new reminder(s) added`
          : "Reminders are up to date"
      );
    } catch {
      toast.error("Could not refresh reminders");
    }
  };

  const removeNotification = async (id) => {
    if (!window.confirm("Delete this notification?")) return;
    try {
      await pccApi.delete(`/notifications/${id}`);
      loadDashboard();
      toast.success("Notification deleted");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete notification");
    }
  };

  const bgMain = darkMode ? "bg-[#0A192F] text-white" : "bg-slate-50 text-slate-900";
  const bgCard = darkMode ? "bg-[#112240] border-[#1E3A5F]" : "bg-white border-slate-200";
  const bgInput = darkMode
    ? "bg-[#0A192F] border-[#233554] text-white placeholder-slate-500"
    : "bg-white border-slate-300 text-slate-900 placeholder-slate-400";
  const textMuted = darkMode ? "text-slate-400" : "text-slate-500";

  return (
    <div className={`min-h-screen flex ${bgMain} transition-colors duration-200`}>
      {sidebarOpen && (
        <div className="fixed inset-0 bg-black/50 z-30 lg:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 flex flex-col border-r ${bgCard} transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-inherit">
          <div className="flex items-center gap-2.5">
            <ShieldCheck size={20} className="text-[#D4AF37]" />
            <div>
              <div className="font-bold text-sm leading-tight">Command Centre</div>
              <div className="text-[10px] uppercase tracking-widest text-[#D4AF37]">Personal &amp; Business</div>
            </div>
          </div>
          <button className="lg:hidden" onClick={() => setSidebarOpen(false)}>
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = section === id;
            return (
              <button
                key={id}
                onClick={() => { setSection(id); setSidebarOpen(false); }}
                data-testid={`pcc-nav-${id}`}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                  active
                    ? "bg-[#D4AF37]/15 text-[#D4AF37] border border-[#D4AF37]/30"
                    : `${textMuted} hover:bg-[#D4AF37]/5 hover:text-[#D4AF37]`
                }`}
              >
                <Icon size={16} />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-inherit">
          <button
            onClick={handleLogout}
            data-testid="pcc-logout-btn"
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm text-red-400 hover:bg-red-500/10 transition-colors"
          >
            <LogOut size={16} />
            Logout
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className={`h-16 px-5 border-b ${bgCard} flex items-center justify-between gap-4`}>
          <div className="flex items-center gap-3">
            <button className="lg:hidden" onClick={() => setSidebarOpen(true)}>
              <Menu size={20} />
            </button>
            <div>
              <div className="text-xs font-semibold text-[#D4AF37] uppercase tracking-wider">
                {now.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short", year: "numeric" })}
              </div>
              <div className="text-sm font-mono font-semibold">
                {now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 relative">
            <button
              onClick={() => setNotifOpen((o) => !o)}
              title="Notifications & Reminders"
              data-testid="pcc-notif-bell"
              className={`relative p-2 rounded-xl border ${bgCard} hover:border-[#D4AF37] transition-colors`}
            >
              <Bell size={16} />
              {(notifs.alerts?.overdue_tasks > 0 || notifs.alerts?.due_recurring_payments > 0) && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#D4AF37] text-[#0A192F] text-[10px] font-bold flex items-center justify-center">
                  {(notifs.alerts?.overdue_tasks || 0) + (notifs.alerts?.due_recurring_payments || 0)}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className={`absolute right-0 top-12 w-80 sm:w-96 rounded-2xl border shadow-2xl p-4 z-50 space-y-3 ${bgCard}`}>
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm">Notifications &amp; Reminders</span>
                  <button onClick={() => setNotifOpen(false)} className={textMuted}>
                    <X size={15} />
                  </button>
                </div>

                <div className="space-y-1.5 text-xs">
                  <div className="flex justify-between py-1 border-b border-inherit">
                    <span className={textMuted}>Overdue Tasks</span>
                    <span className="font-semibold text-[#D4AF37]">{notifs.alerts?.overdue_tasks || 0}</span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-inherit">
                    <span className={textMuted}>Due Recurring Payments</span>
                    <span className="font-semibold text-[#D4AF37]">{notifs.alerts?.due_recurring_payments || 0}</span>
                  </div>
                </div>

                {notifs.items?.length > 0 && (
                  <div className="max-h-40 overflow-y-auto space-y-1.5 text-xs">
                    {notifs.items.slice(0, 5).map((n) => (
                      <div key={n.id} className="p-2 rounded-lg border border-inherit flex items-center justify-between gap-2">
                        <div>
                          <div className="font-medium">{n.title}</div>
                          <div className={`text-[10px] ${textMuted}`}>{n.date}</div>
                        </div>
                        <button title="Delete notification" onClick={() => removeNotification(n.id)} className="text-red-400 p-1"><Trash2 size={13} /></button>
                      </div>
                    ))}
                  </div>

                )}

                <div className="pt-1 space-y-2">
                  <button
                    onClick={checkDueReminders}
                    className="w-full rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-xs py-2"
                  >
                    Check Due Reminders
                  </button>

                  {notifPerm === "granted" && (
                    <div className="text-[11px] text-emerald-400 text-center">
                      Browser desktop alerts are active.
                    </div>
                  )}
                  {notifPerm === "default" && (
                    <button
                      onClick={requestBrowserNotifications}
                      className={`w-full rounded-xl border text-xs py-2 ${bgCard} hover:border-[#D4AF37]`}
                    >
                      Enable Browser Alerts
                    </button>
                  )}
                  {notifPerm === "denied" && (
                    <div className={`text-[11px] leading-relaxed p-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 ${textMuted}`}>
                      Browser popups are currently blocked in your browser settings. To enable them, click the{" "}
                      <strong className="text-[#D4AF37]">lock/site icon</strong> in the address bar →{" "}
                      <strong className="text-[#D4AF37]">Permissions → Notifications → Allow</strong>. In-app reminders above remain active.
                    </div>
                  )}
                </div>
              </div>
            )}
            <button
              onClick={() => setDarkMode((d) => !d)}
              title="Toggle Theme"
              className={`p-2 rounded-xl border ${bgCard} hover:border-[#D4AF37] transition-colors`}
            >
              {darkMode ? <Sun size={16} className="text-[#D4AF37]" /> : <Moon size={16} />}
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-5 lg:p-8 max-w-[1400px] w-full mx-auto">
          {section === "dashboard" && (
            <OverviewSection dash={dash} onNavigate={setSection} bgCard={bgCard} textMuted={textMuted} />
          )}
          {section === "tasks" && (
            <TasksSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} onChanged={loadDashboard} />
          )}
          {section === "routine" && (
            <RoutineSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} onChanged={loadDashboard} />
          )}
          {section === "finance" && (
            <FinanceSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} onChanged={loadDashboard} />
          )}
          {section === "business" && (
            <BusinessSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} />
          )}
          {section === "tracker" && (
            <ActivityTrackerSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} />
          )}
          {section === "goals" && (
            <GoalsSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} />
          )}
          {section === "journal" && (
            <JournalSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} />
          )}
          {section === "reports" && (
            <ReportsSection bgCard={bgCard} textMuted={textMuted} />
          )}
          {section === "settings" && (
            <SettingsSection bgCard={bgCard} bgInput={bgInput} textMuted={textMuted} />
          )}
        </main>
      </div>
    </div>
  );
}

/* ── 1. Dashboard Overview ───────────────────────────────────────────────── */

function OverviewSection({ dash, onNavigate, bgCard, textMuted }) {
  if (!dash) return <div className={`text-sm ${textMuted}`}>Loading Command Centre metrics…</div>;

  const cards = [
    { label: "Today's Tasks", value: dash.today_total_tasks, icon: CheckSquare },
    { label: "Completed Today", value: dash.today_completed_tasks, icon: CheckCircle2 },
    { label: "Pending Tasks", value: dash.pending_tasks, icon: Clock },
    { label: "Overdue Tasks", value: dash.overdue_tasks, icon: AlertTriangle },
    { label: "Today's Income", value: INR(dash.today_income), icon: TrendingUp },
    { label: "Today's Expenses", value: INR(dash.today_expenses), icon: Wallet },
    { label: "Today's Net Cash Flow", value: INR(dash.today_net_cash_flow), icon: Wallet },
    { label: "Monthly Personal Exp.", value: INR(dash.monthly_personal_expenses), icon: Wallet },
    { label: "Monthly Business Exp.", value: INR(dash.monthly_business_expenses), icon: Briefcase },
    { label: "Daily Discipline Score", value: `${dash.daily_discipline_score}%`, icon: Target },
  ];

  return (
    <div className="space-y-6" data-testid="pcc-dashboard-overview">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Command Centre Overview</h1>
          <p className={`text-sm ${textMuted}`}>Your daily personal &amp; business operations at a glance.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => onNavigate("tasks")} className="px-3.5 py-2 rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-xs flex items-center gap-1.5">
            <Plus size={14} /> Quick Task
          </button>
          <button onClick={() => onNavigate("finance")} className={`px-3.5 py-2 rounded-xl border ${bgCard} text-xs font-medium flex items-center gap-1.5`}>
            <Plus size={14} /> Log Expense
          </button>
          <button onClick={() => onNavigate("journal")} className={`px-3.5 py-2 rounded-xl border ${bgCard} text-xs font-medium`}>
            Daily Review
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {cards.map(({ label, value, icon: Icon }) => (
          <div key={label} className={`rounded-2xl border p-4 ${bgCard}`}>
            <Icon size={16} className="text-[#D4AF37]" />
            <div className="text-2xl font-bold mt-2">{value}</div>
            <div className={`text-xs mt-1 ${textMuted}`}>{label}</div>
          </div>
        ))}
      </div>

      <div className={`rounded-2xl border p-5 ${bgCard}`}>
        <h2 className="font-semibold text-base mb-3">Today&apos;s Schedule</h2>
        {dash.schedule?.length === 0 ? (
          <p className={`text-sm ${textMuted}`}>No tasks or meetings scheduled for today.</p>
        ) : (
          <div className="space-y-2">
            {dash.schedule.map((item) => (
              <div key={item.id} className="flex items-center justify-between text-sm py-2 border-b border-inherit last:border-0">
                <div>
                  <span className="font-medium">{item.title}</span>
                  <span className={`ml-2 text-xs uppercase ${textMuted}`}>({item.kind})</span>
                </div>
                <span className="text-xs text-[#D4AF37] font-mono">{item.time}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ── 2. My Tasks ─────────────────────────────────────────────────────────── */

function TasksSection({ bgCard, bgInput, textMuted, onChanged }) {
  const [tasks, setTasks] = useState([]);
  const [form, setForm] = useState({ title: "", priority: "medium", category: "personal", due_date: "", recurring: "none" });
  const [editing, setEditing] = useState(null);

  const load = () => pccApi.get("/tasks").then(({ data }) => setTasks(data || []));
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    await pccApi.post("/tasks", form);
    setForm({ title: "", priority: "medium", category: "personal", due_date: "", recurring: "none" });
    toast.success("Task added");
    load();
    onChanged();
  };

  const toggle = async (t) => {
    const nextStatus = t.status === "completed" ? "pending" : "completed";
    await pccApi.put(`/tasks/${t.id}`, { status: nextStatus });
    load();
    onChanged();
  };

  const remove = async (id) => {
    if (!window.confirm("Delete this task? This action cannot be undone.")) return;
    try {
    await pccApi.delete(`/tasks/${id}`);
    load();
    onChanged();
      toast.success("Task deleted");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete task");
    }
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/tasks/${editing.id}`, editing);
      setEditing(null);
      toast.success("Task updated");
      load();
      onChanged();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update task");
    }
  };

  return (
    <div className="space-y-5">
      <h2 className="text-xl font-bold">My Tasks</h2>
      <form onSubmit={add} className={`rounded-2xl border p-4 grid sm:grid-cols-5 gap-3 ${bgCard}`}>
        <input className={`rounded-xl border px-3 py-2 text-sm sm:col-span-2 ${bgInput}`} placeholder="New task title…" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="urgent">Urgent</option>
        </select>
        <input type="date" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2 px-4">Add Task</button>
      </form>

      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {tasks.length === 0 && <div className={`p-6 text-sm ${textMuted}`}>No tasks yet.</div>}
        {tasks.map((t) => (
          <div key={t.id} className="p-4">
            {editing?.id === t.id ? (
              <form onSubmit={saveEdit} className="grid sm:grid-cols-6 gap-2">
                <input className={`rounded-xl border px-3 py-2 text-sm sm:col-span-2 ${bgInput}`} value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required />
                <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.priority} onChange={(e) => setEditing({ ...editing, priority: e.target.value })}>
                  {["low", "medium", "high", "urgent"].map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
                <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.status} onChange={(e) => setEditing({ ...editing, status: e.target.value })}>
                  {["pending", "in_progress", "completed"].map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <input type="date" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.due_date || ""} onChange={(e) => setEditing({ ...editing, due_date: e.target.value })} />
                <div className="flex gap-2">
                  <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button>
                  <button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button>
                </div>
              </form>
            ) : (
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <input type="checkbox" checked={t.status === "completed"} onChange={() => toggle(t)} className="h-4 w-4 accent-[#D4AF37]" />
              <div>
                <div className={`text-sm font-medium ${t.status === "completed" ? "line-through opacity-60" : ""}`}>{t.title}</div>
                <div className={`text-xs ${textMuted}`}>{t.category} · {t.priority} · Due {t.due_date || "—"}</div>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button onClick={() => setEditing({ ...t })} title="Edit task" className="text-[#D4AF37] p-1"><Pencil size={15} /></button>
              <button onClick={() => remove(t.id)} title="Delete task" className="text-red-400 hover:text-red-300 p-1"><Trash2 size={15} /></button>
            </div>
          </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ── 3. Daily Routine ────────────────────────────────────────────────────── */

function RoutineSection({ bgCard, bgInput, textMuted, onChanged }) {
  const [items, setItems] = useState([]);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("habit");
  const [editing, setEditing] = useState(null);

  const load = () => pccApi.get("/routines").then(({ data }) => setItems(data || []));
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    if (!title.trim()) return;
    await pccApi.post("/routines", { title, category });
    setTitle("");
    load();
    onChanged();
  };

  const toggle = async (id) => {
    await pccApi.post(`/routines/${id}/toggle`, {});
    load();
    onChanged();
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/routines/${editing.id}`, editing);
      setEditing(null);
      toast.success("Routine updated");
      load();
      onChanged();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update routine");
    }
  };

  const remove = async (id) => {
    if (!window.confirm("Delete this routine and its completed records?")) return;
    try {
      await pccApi.delete(`/routines/${id}`);
      toast.success("Routine deleted");
      load();
      onChanged();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete routine");
    }
  };

  const completed = items.filter((i) => i.completed_today).length;
  const pct = items.length ? Math.round((completed / items.length) * 100) : 0;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold">Daily Routine &amp; Habits</h2>
        <span className="text-sm font-semibold text-[#D4AF37]">Today: {pct}% ({completed}/{items.length})</span>
      </div>
      <form onSubmit={add} className={`rounded-2xl border p-4 flex flex-wrap gap-3 ${bgCard}`}>
        <input className={`flex-1 min-w-[200px] rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Add habit or fitness activity…" value={title} onChange={(e) => setTitle(e.target.value)} required />
        <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="habit">Habit</option>
          <option value="fitness">Fitness</option>
          <option value="daily">Daily Routine</option>
        </select>
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm px-4 py-2">Add</button>
      </form>
      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {items.map((r) => (
          <div key={r.id} className="p-4">
            {editing?.id === r.id ? (
              <form onSubmit={saveEdit} className="grid sm:grid-cols-5 gap-2">
                <input className={`rounded-xl border px-3 py-2 text-sm sm:col-span-2 ${bgInput}`} value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required />
                <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.category} onChange={(e) => setEditing({ ...editing, category: e.target.value })}>
                  <option value="habit">Habit</option><option value="fitness">Fitness</option><option value="daily">Daily Routine</option>
                </select>
                <input type="time" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.target_time || ""} onChange={(e) => setEditing({ ...editing, target_time: e.target.value })} />
                <div className="flex gap-2">
                  <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button>
                  <button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button>
                </div>
              </form>
            ) : (
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <input type="checkbox" checked={!!r.completed_today} onChange={() => toggle(r.id)} className="h-4 w-4 accent-[#D4AF37]" />
              <div>
                <div className="text-sm font-medium">{r.title}</div>
                <div className={`text-xs ${textMuted}`}>{r.category} · Streak: {r.streak || 0} days</div>
              </div>
            </div>
            <div className="flex gap-1">
              <button onClick={() => setEditing({ ...r })} title="Edit routine" className="text-[#D4AF37] p-1"><Pencil size={15} /></button>
              <button onClick={() => remove(r.id)} title="Delete routine" className="text-red-400 p-1"><Trash2 size={15} /></button>
            </div>
          </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ── 4. Finance Management (Personal vs Business) ────────────────────────── */

function FinanceSection({ bgCard, bgInput, textMuted, onChanged }) {
  const [scope, setScope] = useState("personal");
  const [summary, setSummary] = useState(null);
  const [txns, setTxns] = useState([]);
  const [form, setForm] = useState({ type: "expense", amount: "", category: "General", notes: "" });
  const [editing, setEditing] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [budgets, setBudgets] = useState([]);
  const [recurring, setRecurring] = useState([]);
  const [rpItems, setRpItems] = useState([]);
  const [archive, setArchive] = useState([]);
  const [subEditing, setSubEditing] = useState(null);
  const [accountForm, setAccountForm] = useState({ name: "", account_type: "bank", institution: "", balance: "" });
  const [budgetForm, setBudgetForm] = useState({ category: "General", monthly_limit: "", month: "" });
  const [recurringForm, setRecurringForm] = useState({ title: "", amount: "", frequency: "monthly", next_due_date: "", status: "active" });
  const [rpForm, setRpForm] = useState({ kind: "receivable", party_name: "", amount: "", due_date: "", status: "pending", notes: "" });

  const load = useCallback(() => {
    pccApi.get(`/finance/summary?scope=${scope}`).then(({ data }) => setSummary(data));
    pccApi.get(`/finance/transactions?scope=${scope}`).then(({ data }) => setTxns(data || []));
    pccApi.get(`/finance/accounts?scope=${scope}`).then(({ data }) => setAccounts(data || []));
    pccApi.get(`/finance/budgets?scope=${scope}`).then(({ data }) => setBudgets(data || []));
    pccApi.get(`/finance/recurring?scope=${scope}`).then(({ data }) => setRecurring(data || []));
    pccApi.get(`/finance/receivables-payables?scope=${scope}`).then(({ data }) => setRpItems(data || []));
    pccApi.get("/archive").then(({ data }) => setArchive(data || []));
  }, [scope]);

  useEffect(() => { load(); }, [load]);

  const addTxn = async (e) => {
    e.preventDefault();
    if (!form.amount) return;
    await pccApi.post("/finance/transactions", { ...form, scope, amount: Number(form.amount) });
    setForm({ type: "expense", amount: "", category: "General", notes: "" });
    toast.success(`${scope} transaction recorded`);
    load();
    onChanged();
  };

  const downloadExport = async (fmt) => {
    const res = await pccApi.get(`/finance/export/${fmt}?scope=${scope}`, { responseType: "blob" });
    const url = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = `pcc_${scope}_finance.${fmt}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  const removeTxn = async (id) => {
    if (!window.confirm("Delete this financial transaction? Account balances and reports will be recalculated.")) return;
    try {
      await pccApi.delete(`/finance/transactions/${id}`);
      toast.success("Transaction deleted");
      load();
      onChanged();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete transaction");
    }
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/finance/transactions/${editing.id}`, {
        ...editing,
        scope,
        amount: Number(editing.amount),
      });
      setEditing(null);
      toast.success("Transaction updated");
      load();
      onChanged();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update transaction");
    }
  };

  const addAccount = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/finance/accounts", { ...accountForm, scope, balance: Number(accountForm.balance || 0) });
      setAccountForm({ name: "", account_type: "bank", institution: "", balance: "" });
      toast.success("Account saved"); load(); onChanged();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not save account"); }
  };
  const addBudget = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/finance/budgets", { ...budgetForm, scope, monthly_limit: Number(budgetForm.monthly_limit || 0) });
      setBudgetForm({ category: "General", monthly_limit: "", month: "" });
      toast.success("Budget saved"); load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not save budget"); }
  };
  const addRecurring = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/finance/recurring", { ...recurringForm, scope, amount: Number(recurringForm.amount || 0) });
      setRecurringForm({ title: "", amount: "", frequency: "monthly", next_due_date: "", status: "active" });
      toast.success("Recurring payment saved"); load(); onChanged();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not save recurring payment"); }
  };
  const addRp = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/finance/receivables-payables", { ...rpForm, scope, amount: Number(rpForm.amount || 0) });
      setRpForm({ kind: "receivable", party_name: "", amount: "", due_date: "", status: "pending", notes: "" });
      toast.success("Record saved"); load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not save record"); }
  };

  const saveSubRecord = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(subEditing.endpoint, subEditing.value);
      setSubEditing(null);
      toast.success("Record updated");
      load(); onChanged();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not update record"); }
  };
  const removeSubRecord = async (endpoint, label) => {
    if (!window.confirm(`Delete this ${label}?`)) return;
    try { await pccApi.delete(endpoint); toast.success("Record deleted"); load(); onChanged(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not delete record"); }
  };
  const restoreArchived = async (archiveId) => {
    try { await pccApi.post(`/archive/${archiveId}/restore`); toast.success("Transaction restored"); load(); onChanged(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not restore transaction"); }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h2 className="text-xl font-bold">Finance Management</h2>
        <div className="flex items-center gap-2">
          {["personal", "business"].map((s) => (
            <button
              key={s}
              onClick={() => setScope(s)}
              data-testid={`pcc-finance-scope-${s}`}
              className={`px-4 py-2 rounded-xl text-xs font-semibold uppercase tracking-wider border ${
                scope === s ? "bg-[#D4AF37] text-[#0A192F] border-[#D4AF37]" : bgCard
              }`}
            >
              {s} Finance
            </button>
          ))}
          <button onClick={() => downloadExport("csv")} className={`px-3 py-2 rounded-xl border text-xs flex items-center gap-1 ${bgCard}`}>
            <Download size={13} /> Excel/CSV
          </button>
          <button onClick={() => downloadExport("pdf")} className={`px-3 py-2 rounded-xl border text-xs flex items-center gap-1 ${bgCard}`}>
            <Download size={13} /> PDF
          </button>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className={`rounded-2xl border p-4 ${bgCard}`}><div className={`text-xs ${textMuted}`}>Monthly Income</div><div className="text-xl font-bold text-emerald-400 mt-1">{INR(summary.total_income)}</div></div>
          <div className={`rounded-2xl border p-4 ${bgCard}`}><div className={`text-xs ${textMuted}`}>Monthly Expense</div><div className="text-xl font-bold text-rose-400 mt-1">{INR(summary.total_expense)}</div></div>
          <div className={`rounded-2xl border p-4 ${bgCard}`}><div className={`text-xs ${textMuted}`}>Net Savings</div><div className="text-xl font-bold text-[#D4AF37] mt-1">{INR(summary.net_savings)}</div></div>
          <div className={`rounded-2xl border p-4 ${bgCard}`}><div className={`text-xs ${textMuted}`}>Total Balance</div><div className="text-xl font-bold mt-1">{INR(summary.total_balance)}</div></div>
        </div>
      )}

      <form onSubmit={addTxn} className={`rounded-2xl border p-4 grid sm:grid-cols-5 gap-3 ${bgCard}`}>
        <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
          <option value="transfer">Transfer</option>
        </select>
        <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Amount (INR)" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2 px-4">Record</button>
      </form>

      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {txns.length === 0 && <div className={`p-6 text-sm ${textMuted}`}>No {scope} transactions yet.</div>}
        {txns.map((t) => (
          <div key={t.id} className="p-4 text-sm">
            {editing?.id === t.id ? (
              <form onSubmit={saveEdit} className="grid sm:grid-cols-6 gap-2">
                <select className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.type} onChange={(e) => setEditing({ ...editing, type: e.target.value })}>
                  <option value="expense">Expense</option><option value="income">Income</option><option value="transfer">Transfer</option>
                </select>
                <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.amount} onChange={(e) => setEditing({ ...editing, amount: e.target.value })} required />
                <input type="date" className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.date || ""} onChange={(e) => setEditing({ ...editing, date: e.target.value })} />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.category || ""} onChange={(e) => setEditing({ ...editing, category: e.target.value })} />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.notes || ""} onChange={(e) => setEditing({ ...editing, notes: e.target.value })} />
                <div className="flex gap-2">
                  <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button>
                  <button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button>
                </div>
              </form>
            ) : (
          <div className="flex items-center justify-between">
            <div>
              <div className="font-medium">{t.category} <span className={`text-xs ${textMuted}`}>({t.type})</span></div>
              <div className={`text-xs ${textMuted}`}>{t.date} {t.notes ? `· ${t.notes}` : ""}</div>
            </div>
            <div className="flex items-center gap-3">
              <div className={`font-semibold ${t.type === "income" ? "text-emerald-400" : "text-rose-400"}`}>
                {t.type === "income" ? "+" : "-"}{INR(t.amount)}
              </div>
              <button onClick={() => setEditing({ ...t })} title="Edit transaction" className="text-[#D4AF37] p-1"><Pencil size={15} /></button>
              <button onClick={() => removeTxn(t.id)} title="Delete transaction" className="text-red-400 p-1"><Trash2 size={15} /></button>
            </div>
          </div>
            )}
          </div>
        ))}
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <section className={`rounded-2xl border p-4 space-y-3 ${bgCard}`}>
          <h3 className="font-semibold text-sm">Accounts</h3>
          <form onSubmit={addAccount} className="grid sm:grid-cols-3 gap-2">
            <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Account name" value={accountForm.name} onChange={(e) => setAccountForm({ ...accountForm, name: e.target.value })} required />
            <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Balance" value={accountForm.balance} onChange={(e) => setAccountForm({ ...accountForm, balance: e.target.value })} />
            <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold">Add</button>
          </form>
          {accounts.map((a) => (
            subEditing?.kind === "account" && subEditing.id === a.id ? (
              <form key={a.id} onSubmit={saveSubRecord} className="grid grid-cols-3 gap-2">
                <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.name} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, name: e.target.value } })} required />
                <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.balance} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, balance: Number(e.target.value) } })} />
                <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs px-3">Save</button><button type="button" onClick={() => setSubEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
              </form>
            ) : (
              <div key={a.id} className="flex justify-between items-center border-t border-inherit pt-2 text-sm">
                <span className="font-medium">{a.name}</span>
                <div className="flex items-center gap-2"><span>{INR(a.balance)}</span><button title="Edit account" onClick={() => setSubEditing({ kind: "account", id: a.id, endpoint: `/finance/accounts/${a.id}`, value: { ...a } })} className="text-[#D4AF37]"><Pencil size={14} /></button><button title="Delete account" onClick={() => removeSubRecord(`/finance/accounts/${a.id}`, "account")} className="text-red-400"><Trash2 size={14} /></button></div>
              </div>
            )
          ))}
        </section>
        <section className={`rounded-2xl border p-4 space-y-3 ${bgCard}`}>
          <h3 className="font-semibold text-sm">Budgets</h3>
          <form onSubmit={addBudget} className="grid sm:grid-cols-4 gap-2">
            <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Category" value={budgetForm.category} onChange={(e) => setBudgetForm({ ...budgetForm, category: e.target.value })} />
            <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Limit" value={budgetForm.monthly_limit} onChange={(e) => setBudgetForm({ ...budgetForm, monthly_limit: e.target.value })} />
            <input type="month" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={budgetForm.month} onChange={(e) => setBudgetForm({ ...budgetForm, month: e.target.value })} />
            <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold">Add</button>
          </form>
          {budgets.map((b) => subEditing?.kind === "budget" && subEditing.id === b.id ? (
            <form key={b.id} onSubmit={saveSubRecord} className="grid grid-cols-3 gap-2">
              <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.category} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, category: e.target.value } })} />
              <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.monthly_limit} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, monthly_limit: Number(e.target.value) } })} />
              <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs px-3">Save</button><button type="button" onClick={() => setSubEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
            </form>
          ) : (
            <div key={b.id} className="flex justify-between items-center border-t border-inherit pt-2 text-sm">
              <span>{b.category} · {b.month}</span>
              <div className="flex items-center gap-2"><span>{INR(b.monthly_limit)}</span><button title="Edit budget" onClick={() => setSubEditing({ kind: "budget", id: b.id, endpoint: `/finance/budgets/${b.id}`, value: { ...b } })} className="text-[#D4AF37]"><Pencil size={14} /></button><button title="Delete budget" onClick={() => removeSubRecord(`/finance/budgets/${b.id}`, "budget")} className="text-red-400"><Trash2 size={14} /></button></div>
            </div>
          ))}
        </section>
        <section className={`rounded-2xl border p-4 space-y-3 ${bgCard}`}>
          <h3 className="font-semibold text-sm">Recurring Payments</h3>
          <form onSubmit={addRecurring} className="grid sm:grid-cols-4 gap-2">
            <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Title" value={recurringForm.title} onChange={(e) => setRecurringForm({ ...recurringForm, title: e.target.value })} required />
            <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Amount" value={recurringForm.amount} onChange={(e) => setRecurringForm({ ...recurringForm, amount: e.target.value })} required />
            <input type="date" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={recurringForm.next_due_date} onChange={(e) => setRecurringForm({ ...recurringForm, next_due_date: e.target.value })} />
            <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold">Add</button>
          </form>
          {recurring.map((r) => subEditing?.kind === "recurring" && subEditing.id === r.id ? (
            <form key={r.id} onSubmit={saveSubRecord} className="grid grid-cols-4 gap-2">
              <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.title} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, title: e.target.value } })} />
              <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.amount} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, amount: Number(e.target.value) } })} />
              <input type="date" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.next_due_date || ""} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, next_due_date: e.target.value } })} />
              <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs px-3">Save</button><button type="button" onClick={() => setSubEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
            </form>
          ) : (
            <div key={r.id} className="flex justify-between items-center border-t border-inherit pt-2 text-sm">
              <span>{r.title} · Due {r.next_due_date}</span>
              <div className="flex items-center gap-2"><span>{INR(r.amount)}</span><button title="Edit recurring payment" onClick={() => setSubEditing({ kind: "recurring", id: r.id, endpoint: `/finance/recurring/${r.id}`, value: { ...r } })} className="text-[#D4AF37]"><Pencil size={14} /></button><button title="Delete recurring payment" onClick={() => removeSubRecord(`/finance/recurring/${r.id}`, "recurring payment")} className="text-red-400"><Trash2 size={14} /></button></div>
            </div>
          ))}
        </section>
        <section className={`rounded-2xl border p-4 space-y-3 ${bgCard}`}>
          <h3 className="font-semibold text-sm">Receivables &amp; Payables</h3>
          <form onSubmit={addRp} className="grid sm:grid-cols-5 gap-2">
            <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={rpForm.kind} onChange={(e) => setRpForm({ ...rpForm, kind: e.target.value })}><option value="receivable">Receivable</option><option value="payable">Payable</option></select>
            <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Party" value={rpForm.party_name} onChange={(e) => setRpForm({ ...rpForm, party_name: e.target.value })} required />
            <input type="number" step="0.01" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Amount" value={rpForm.amount} onChange={(e) => setRpForm({ ...rpForm, amount: e.target.value })} required />
            <input type="date" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={rpForm.due_date} onChange={(e) => setRpForm({ ...rpForm, due_date: e.target.value })} />
            <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold">Add</button>
          </form>
          {rpItems.map((r) => subEditing?.kind === "rp" && subEditing.id === r.id ? (
            <form key={r.id} onSubmit={saveSubRecord} className="grid grid-cols-4 gap-2">
              <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.party_name} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, party_name: e.target.value } })} />
              <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.amount} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, amount: Number(e.target.value) } })} />
              <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={subEditing.value.status} onChange={(e) => setSubEditing({ ...subEditing, value: { ...subEditing.value, status: e.target.value } })}><option value="pending">Pending</option><option value="paid">Paid</option><option value="overdue">Overdue</option></select>
              <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs px-3">Save</button><button type="button" onClick={() => setSubEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
            </form>
          ) : (
            <div key={r.id} className="flex justify-between items-center border-t border-inherit pt-2 text-sm">
              <span>{r.party_name} · {r.kind} · {r.status}</span>
              <div className="flex items-center gap-2"><span>{INR(r.amount)}</span><button title="Edit record" onClick={() => setSubEditing({ kind: "rp", id: r.id, endpoint: `/finance/receivables-payables/${r.id}`, value: { ...r } })} className="text-[#D4AF37]"><Pencil size={14} /></button><button title="Delete record" onClick={() => removeSubRecord(`/finance/receivables-payables/${r.id}`, "receivable/payable")} className="text-red-400"><Trash2 size={14} /></button></div>
            </div>
          ))}
        </section>
      </div>
      {archive.length > 0 && (
        <section className={`rounded-2xl border p-4 ${bgCard}`}>
          <h3 className="font-semibold text-sm mb-3">Deleted Financial Transactions</h3>
          {archive.map((a) => (
            <div key={a.archive_id} className="py-2 flex justify-between items-center text-sm">
              <span>{a.category} · {a.date} · {INR(a.amount)}</span>
              <button onClick={() => restoreArchived(a.archive_id)} className="text-xs rounded-xl border border-[#D4AF37] text-[#D4AF37] px-3 py-1.5">Restore</button>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

/* ── 5. Business Management ──────────────────────────────────────────────── */

function BusinessSection({ bgCard, bgInput, textMuted }) {
  const [activities, setActivities] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [failures, setFailures] = useState([]);
  const [failureForm, setFailureForm] = useState({ title: "", what_happened: "", lesson_learned: "", action_item: "" });
  const [editingFailure, setEditingFailure] = useState(null);
  const [editingActivity, setEditingActivity] = useState(null);
  const [editingDecision, setEditingDecision] = useState(null);
  const [actForm, setActForm] = useState({ activity_type: "meeting", title: "", client_name: "" });
  const [decForm, setDecForm] = useState({ title: "", decision: "", expected_outcome: "" });

  const load = () => {
    pccApi.get("/business/activities").then(({ data }) => setActivities(data || []));
    pccApi.get("/business/decisions").then(({ data }) => setDecisions(data || []));
    pccApi.get("/business/failures").then(({ data }) => setFailures(data || []));
  };
  useEffect(() => { load(); }, []);

  const addAct = async (e) => {
    e.preventDefault();
    await pccApi.post("/business/activities", actForm);
    setActForm({ activity_type: "meeting", title: "", client_name: "" });
    load();
  };

  const addDec = async (e) => {
    e.preventDefault();
    await pccApi.post("/business/decisions", decForm);
    setDecForm({ title: "", decision: "", expected_outcome: "" });
    load();
  };

  const addFailure = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/business/failures", failureForm);
      setFailureForm({ title: "", what_happened: "", lesson_learned: "", action_item: "" });
      toast.success("Failure/learning entry saved");
      load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not save entry"); }
  };
  const saveFailure = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/business/failures/${editingFailure.id}`, editingFailure);
      setEditingFailure(null);
      toast.success("Entry updated");
      load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not update entry"); }
  };
  const removeFailure = async (id) => {
    if (!window.confirm("Delete this failure and learning log entry?")) return;
    try { await pccApi.delete(`/business/failures/${id}`); toast.success("Entry deleted"); load(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not delete entry"); }
  };

  const saveActivity = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/business/activities/${editingActivity.id}`, editingActivity);
      setEditingActivity(null); toast.success("Activity updated"); load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not update activity"); }
  };
  const removeActivity = async (id) => {
    if (!window.confirm("Delete this business activity?")) return;
    try { await pccApi.delete(`/business/activities/${id}`); toast.success("Activity deleted"); load(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not delete activity"); }
  };
  const saveDecision = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/business/decisions/${editingDecision.id}`, editingDecision);
      setEditingDecision(null); toast.success("Decision updated"); load();
    } catch (err) { toast.error(err?.response?.data?.detail || "Could not update decision"); }
  };
  const removeDecision = async (id) => {
    if (!window.confirm("Delete this founder decision?")) return;
    try { await pccApi.delete(`/business/decisions/${id}`); toast.success("Decision deleted"); load(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not delete decision"); }
  };

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold">Business Management &amp; Founder Decision Log</h2>
      <form onSubmit={addAct} className={`rounded-2xl border p-4 grid sm:grid-cols-4 gap-3 ${bgCard}`}>
        <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={actForm.activity_type} onChange={(e) => setActForm({ ...actForm, activity_type: e.target.value })}>
          <option value="meeting">Meeting</option>
          <option value="site_visit">Site Visit</option>
          <option value="follow_up">Client Follow-up</option>
        </select>
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Activity title" value={actForm.title} onChange={(e) => setActForm({ ...actForm, title: e.target.value })} required />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Client / Partner" value={actForm.client_name} onChange={(e) => setActForm({ ...actForm, client_name: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2">Log Activity</button>
      </form>
      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {activities.map((a) => (
          <div key={a.id} className="p-4 text-sm">
            {editingActivity?.id === a.id ? (
              <form onSubmit={saveActivity} className="grid sm:grid-cols-4 gap-2">
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingActivity.title} onChange={(e) => setEditingActivity({ ...editingActivity, title: e.target.value })} required />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingActivity.client_name || ""} onChange={(e) => setEditingActivity({ ...editingActivity, client_name: e.target.value })} />
                <select className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingActivity.status} onChange={(e) => setEditingActivity({ ...editingActivity, status: e.target.value })}>
                  <option value="scheduled">Scheduled</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option>
                </select>
                <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button><button type="button" onClick={() => setEditingActivity(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
              </form>
            ) : (
          <div className="flex justify-between">
            <div><span className="font-medium">{a.title}</span> <span className={`text-xs ${textMuted}`}>({a.activity_type} · {a.client_name || "Internal"})</span></div>
            <div className="flex items-center gap-2"><span className="text-xs text-[#D4AF37]">{a.status}</span><button onClick={() => setEditingActivity({ ...a })} className="text-[#D4AF37] p-1"><Pencil size={15} /></button><button onClick={() => removeActivity(a.id)} className="text-red-400 p-1"><Trash2 size={15} /></button></div>
          </div>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={addDec} className={`rounded-2xl border p-4 grid sm:grid-cols-4 gap-3 ${bgCard}`}>
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Decision title" value={decForm.title} onChange={(e) => setDecForm({ ...decForm, title: e.target.value })} required />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Decision taken" value={decForm.decision} onChange={(e) => setDecForm({ ...decForm, decision: e.target.value })} required />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Expected outcome" value={decForm.expected_outcome} onChange={(e) => setDecForm({ ...decForm, expected_outcome: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2">Log Decision</button>
      </form>
      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {decisions.map((d) => (
          <div key={d.id} className="p-4 text-sm">
            {editingDecision?.id === d.id ? (
              <form onSubmit={saveDecision} className="grid sm:grid-cols-3 gap-2">
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingDecision.title} onChange={(e) => setEditingDecision({ ...editingDecision, title: e.target.value })} required />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingDecision.decision || ""} onChange={(e) => setEditingDecision({ ...editingDecision, decision: e.target.value })} />
                <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button><button type="button" onClick={() => setEditingDecision(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
              </form>
            ) : (
            <div className="flex justify-between gap-3">
            <div>
            <div className="font-medium">{d.title}</div>
            <div className={`text-xs ${textMuted}`}>{d.decision}</div>
            </div>
            <div className="flex gap-1"><button onClick={() => setEditingDecision({ ...d })} className="text-[#D4AF37] p-1"><Pencil size={15} /></button><button onClick={() => removeDecision(d.id)} className="text-red-400 p-1"><Trash2 size={15} /></button></div>
            </div>
            )}
          </div>
        ))}
      <h3 className="font-semibold">Failure &amp; Learning Log</h3>
      <form onSubmit={addFailure} className={`rounded-2xl border p-4 grid sm:grid-cols-4 gap-3 ${bgCard}`}>
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Title" value={failureForm.title} onChange={(e) => setFailureForm({ ...failureForm, title: e.target.value })} required />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="What happened" value={failureForm.what_happened} onChange={(e) => setFailureForm({ ...failureForm, what_happened: e.target.value })} />
        <input className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Lesson learned" value={failureForm.lesson_learned} onChange={(e) => setFailureForm({ ...failureForm, lesson_learned: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2">Log Entry</button>
      </form>
      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {failures.map((f) => (
          <div key={f.id} className="p-4 text-sm">
            {editingFailure?.id === f.id ? (
              <form onSubmit={saveFailure} className="grid sm:grid-cols-4 gap-2">
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingFailure.title} onChange={(e) => setEditingFailure({ ...editingFailure, title: e.target.value })} required />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingFailure.what_happened || ""} onChange={(e) => setEditingFailure({ ...editingFailure, what_happened: e.target.value })} />
                <input className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editingFailure.lesson_learned || ""} onChange={(e) => setEditingFailure({ ...editingFailure, lesson_learned: e.target.value })} />
                <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs px-3">Save</button><button type="button" onClick={() => setEditingFailure(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
              </form>
            ) : (
              <div className="flex justify-between gap-3">
                <div><div className="font-medium">{f.title}</div><div className={`text-xs ${textMuted}`}>{f.lesson_learned || f.what_happened}</div></div>
                <div className="flex gap-1"><button title="Edit entry" onClick={() => setEditingFailure({ ...f })} className="text-[#D4AF37] p-1"><Pencil size={15} /></button><button title="Delete entry" onClick={() => removeFailure(f.id)} className="text-red-400 p-1"><Trash2 size={15} /></button></div>
              </div>
            )}
          </div>
        ))}
      </div>
      </div>
    </div>
  );
}

/* ── 6. Activity Tracker, 7. Goals, 8. Journal, 9. Reports, 10. Settings ── */

function ActivityTrackerSection({ bgCard, bgInput, textMuted }) {
  const [items, setItems] = useState([]);
  const [form, setForm] = useState({ title: "", duration_minutes: 30, category: "deep_work" });
  const [editing, setEditing] = useState(null);
  const load = () => pccApi.get("/activity-tracker").then(({ data }) => setItems(data || []));
  useEffect(() => { load(); }, []);
  const add = async (e) => {
    e.preventDefault();
    await pccApi.post("/activity-tracker", form);
    setForm({ title: "", duration_minutes: 30, category: "deep_work" });
    load();
  };
  const saveEdit = async (e) => {
    e.preventDefault();
    try { await pccApi.put(`/activity-tracker/${editing.id}`, editing); setEditing(null); toast.success("Activity updated"); load(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not update activity"); }
  };
  const remove = async (id) => {
    if (!window.confirm("Delete this activity record?")) return;
    try { await pccApi.delete(`/activity-tracker/${id}`); toast.success("Activity deleted"); load(); }
    catch (err) { toast.error(err?.response?.data?.detail || "Could not delete activity"); }
  };
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-bold">Activity Tracker</h2>
      <form onSubmit={add} className={`rounded-2xl border p-4 grid sm:grid-cols-4 gap-3 ${bgCard}`}>
        <input className={`rounded-xl border px-3 py-2 text-sm sm:col-span-2 ${bgInput}`} placeholder="Activity / Focus session" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Minutes" value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: Number(e.target.value) })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2">Log Time</button>
      </form>
      <div className={`rounded-2xl border divide-y divide-inherit ${bgCard}`}>
        {items.map((i) => (
          <div key={i.id} className="p-4 text-sm">
            {editing?.id === i.id ? (
              <form onSubmit={saveEdit} className="grid sm:grid-cols-4 gap-2">
                <input className={`rounded-xl border px-3 py-2 sm:col-span-2 ${bgInput}`} value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
                <input type="number" className={`rounded-xl border px-3 py-2 ${bgInput}`} value={editing.duration_minutes} onChange={(e) => setEditing({ ...editing, duration_minutes: Number(e.target.value) })} />
                <div className="flex gap-2"><button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3">Save</button><button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button></div>
              </form>
            ) : (
            <div className="flex justify-between">
              <span>{i.title}</span>
              <div className="flex items-center gap-2"><span className={`text-xs ${textMuted}`}>{i.duration_minutes} mins · {i.date}</span><button onClick={() => setEditing({ ...i })} className="text-[#D4AF37] p-1"><Pencil size={15} /></button><button onClick={() => remove(i.id)} className="text-red-400 p-1"><Trash2 size={15} /></button></div>
            </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function GoalsSection({ bgCard, bgInput, textMuted }) {
  const [goals, setGoals] = useState([]);
  const [form, setForm] = useState({ title: "", goal_type: "personal", target_value: 100, current_value: 0, unit: "%" });
  const [editing, setEditing] = useState(null);
  const load = () => pccApi.get("/goals").then(({ data }) => setGoals(data || []));
  useEffect(() => { load(); }, []);
  const add = async (e) => {
    e.preventDefault();
    await pccApi.post("/goals", form);
    setForm({ title: "", goal_type: "personal", target_value: 100, current_value: 0, unit: "%" });
    load();
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/goals/${editing.id}`, editing);
      setEditing(null);
      toast.success("Goal updated");
      load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update goal");
    }
  };

  const remove = async (id) => {
    if (!window.confirm("Delete this goal? This will not delete unrelated records.")) return;
    try {
      await pccApi.delete(`/goals/${id}`);
      toast.success("Goal deleted");
      load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete goal");
    }
  };
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-bold">Goals &amp; Progress</h2>
      <form onSubmit={add} className={`rounded-2xl border p-4 grid sm:grid-cols-4 gap-3 ${bgCard}`}>
        <input className={`rounded-xl border px-3 py-2 text-sm sm:col-span-2 ${bgInput}`} placeholder="Goal title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <select className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={form.goal_type} onChange={(e) => setForm({ ...form, goal_type: e.target.value })}>
          <option value="personal">Personal</option>
          <option value="business">Business</option>
          <option value="long_term">Long-Term</option>
        </select>
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm py-2">Add Goal</button>
      </form>
      <div className="grid sm:grid-cols-2 gap-4">
        {goals.map((g) => {
          const pct = g.target_value ? Math.min(100, Math.round((g.current_value / g.target_value) * 100)) : 0;
          return (
            <div key={g.id} className={`rounded-2xl border p-4 ${bgCard}`}>
              {editing?.id === g.id ? (
                <form onSubmit={saveEdit} className="space-y-2">
                  <input className={`w-full rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required />
                  <div className="grid grid-cols-2 gap-2">
                    <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.current_value} onChange={(e) => setEditing({ ...editing, current_value: Number(e.target.value) })} />
                    <input type="number" className={`rounded-xl border px-3 py-2 text-sm ${bgInput}`} value={editing.target_value} onChange={(e) => setEditing({ ...editing, target_value: Number(e.target.value) })} />
                  </div>
                  <div className="flex gap-2">
                    <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-3 py-2">Save</button>
                    <button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-3 text-xs ${bgCard}`}>Cancel</button>
                  </div>
                </form>
              ) : (
              <>
              <div className="flex justify-between text-sm font-medium"><span>{g.title}</span><span className="text-[#D4AF37]">{pct}%</span></div>
              <div className={`text-xs mt-1 ${textMuted}`}>{g.goal_type}</div>
              <div className="w-full h-2 rounded-full bg-slate-700/40 mt-3 overflow-hidden">
                <div className="h-full bg-[#D4AF37]" style={{ width: `${pct}%` }} />
              </div>
              <div className="flex justify-end gap-1 mt-2">
                <button onClick={() => setEditing({ ...g })} title="Edit goal" className="text-[#D4AF37] p-1"><Pencil size={15} /></button>
                <button onClick={() => remove(g.id)} title="Delete goal" className="text-red-400 p-1"><Trash2 size={15} /></button>
              </div>
              </>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function JournalSection({ bgCard, bgInput, textMuted }) {
  const [entries, setEntries] = useState([]);
  const [form, setForm] = useState({ completed_summary: "", lessons_learned: "", tomorrow_priorities: "" });
  const [editing, setEditing] = useState(null);
  const load = () => pccApi.get("/journals").then(({ data }) => setEntries(data || []));
  useEffect(() => { load(); }, []);
  const add = async (e) => {
    e.preventDefault();
    await pccApi.post("/journals", form);
    setForm({ completed_summary: "", lessons_learned: "", tomorrow_priorities: "" });
    toast.success("Daily journal saved");
    load();
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    try {
      await pccApi.put(`/journals/${editing.id}`, editing);
      setEditing(null);
      toast.success("Journal entry updated");
      load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update journal");
    }
  };

  const remove = async (id) => {
    if (!window.confirm("Permanently delete this journal entry?")) return;
    try {
      await pccApi.delete(`/journals/${id}`);
      toast.success("Journal entry deleted");
      load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not delete journal");
    }
  };
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-bold">Daily Journal &amp; Review</h2>
      <form onSubmit={add} className={`rounded-2xl border p-4 space-y-3 ${bgCard}`}>
        <textarea className={`w-full rounded-xl border p-3 text-sm ${bgInput}`} placeholder="Completed today…" value={form.completed_summary} onChange={(e) => setForm({ ...form, completed_summary: e.target.value })} />
        <textarea className={`w-full rounded-xl border p-3 text-sm ${bgInput}`} placeholder="Lessons learned…" value={form.lessons_learned} onChange={(e) => setForm({ ...form, lessons_learned: e.target.value })} />
        <textarea className={`w-full rounded-xl border p-3 text-sm ${bgInput}`} placeholder="Tomorrow's top priorities…" value={form.tomorrow_priorities} onChange={(e) => setForm({ ...form, tomorrow_priorities: e.target.value })} />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm px-5 py-2">Save Review</button>
      </form>
      <div className="space-y-3">
        {entries.map((j) => (
          <div key={j.id} className={`rounded-2xl border p-4 text-sm ${bgCard}`}>
            {editing?.id === j.id ? (
              <form onSubmit={saveEdit} className="space-y-2">
                <input type="date" className={`w-full rounded-xl border px-3 py-2 ${bgInput}`} value={editing.date || ""} onChange={(e) => setEditing({ ...editing, date: e.target.value })} />
                <textarea className={`w-full rounded-xl border p-3 ${bgInput}`} value={editing.completed_summary || ""} onChange={(e) => setEditing({ ...editing, completed_summary: e.target.value })} />
                <textarea className={`w-full rounded-xl border p-3 ${bgInput}`} value={editing.lessons_learned || ""} onChange={(e) => setEditing({ ...editing, lessons_learned: e.target.value })} />
                <textarea className={`w-full rounded-xl border p-3 ${bgInput}`} value={editing.tomorrow_priorities || ""} onChange={(e) => setEditing({ ...editing, tomorrow_priorities: e.target.value })} />
                <div className="flex gap-2">
                  <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] text-xs font-semibold px-4 py-2">Save Changes</button>
                  <button type="button" onClick={() => setEditing(null)} className={`rounded-xl border px-4 text-xs ${bgCard}`}>Cancel</button>
                </div>
              </form>
            ) : (
              <>
            <div className="font-semibold text-[#D4AF37] text-xs mb-1">{j.date}</div>
            <div>{j.completed_summary}</div>
            {j.lessons_learned && <div className={`text-xs mt-1 ${textMuted}`}>Lesson: {j.lessons_learned}</div>}
            <div className="flex justify-end gap-1 mt-2">
              <button onClick={() => setEditing({ ...j })} title="Edit journal" className="text-[#D4AF37] p-1"><Pencil size={15} /></button>
              <button onClick={() => remove(j.id)} title="Delete journal" className="text-red-400 p-1"><Trash2 size={15} /></button>
            </div>
              </>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function ReportsSection({ bgCard, textMuted }) {
  const [data, setData] = useState(null);
  useEffect(() => { pccApi.get("/reports/analytics").then(({ data: d }) => setData(d)); }, []);
  if (!data) return <div className={`text-sm ${textMuted}`}>Loading analytics…</div>;
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-bold">Reports &amp; Analytics ({data.month})</h2>
      <div className="grid sm:grid-cols-3 gap-4">
        <div className={`rounded-2xl border p-5 ${bgCard}`}>
          <div className={`text-xs ${textMuted}`}>Task Completion Rate</div>
          <div className="text-3xl font-bold text-[#D4AF37] mt-1">{data.task_completion_rate}%</div>
          <div className={`text-xs mt-1 ${textMuted}`}>{data.tasks_completed} / {data.tasks_total} tasks</div>
        </div>
        <div className={`rounded-2xl border p-5 ${bgCard}`}>
          <div className={`text-xs ${textMuted}`}>Personal Finance (Month)</div>
          <div className="text-sm mt-2">Income: <span className="text-emerald-400 font-semibold">{INR(data.personal_finance?.income)}</span></div>
          <div className="text-sm">Expense: <span className="text-rose-400 font-semibold">{INR(data.personal_finance?.expense)}</span></div>
        </div>
        <div className={`rounded-2xl border p-5 ${bgCard}`}>
          <div className={`text-xs ${textMuted}`}>Business Finance (Month)</div>
          <div className="text-sm mt-2">Income: <span className="text-emerald-400 font-semibold">{INR(data.business_finance?.income)}</span></div>
          <div className="text-sm">Expense: <span className="text-rose-400 font-semibold">{INR(data.business_finance?.expense)}</span></div>
        </div>
      </div>
    </div>
  );
}

function SettingsSection({ bgCard, bgInput, textMuted }) {
  const [pwd, setPwd] = useState({ current_password: "", new_password: "" });

  const changePwd = async (e) => {
    e.preventDefault();
    try {
      await pccApi.post("/auth/change-password", pwd);
      toast.success("Password updated");
      setPwd({ current_password: "", new_password: "" });
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not update password");
    }
  };

  const downloadBackup = async () => {
    const res = await pccApi.get("/backup/export", { responseType: "blob" });
    const url = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = "pcc_backup.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6 max-w-xl">
      <h2 className="text-xl font-bold">Command Centre Settings</h2>
      <form onSubmit={changePwd} className={`rounded-2xl border p-5 space-y-3 ${bgCard}`}>
        <div className="font-semibold text-sm">Change Private Password</div>
        <input type="password" className={`w-full rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="Current password" value={pwd.current_password} onChange={(e) => setPwd({ ...pwd, current_password: e.target.value })} required />
        <input type="password" className={`w-full rounded-xl border px-3 py-2 text-sm ${bgInput}`} placeholder="New password (min 8 chars)" value={pwd.new_password} onChange={(e) => setPwd({ ...pwd, new_password: e.target.value })} required />
        <button type="submit" className="rounded-xl bg-[#D4AF37] text-[#0A192F] font-semibold text-sm px-4 py-2">Update Password</button>
      </form>

      <div className={`rounded-2xl border p-5 space-y-2 ${bgCard}`}>
        <div className="font-semibold text-sm">Full Data Backup</div>
        <p className={`text-xs ${textMuted}`}>Export all personal &amp; business Command Centre records as JSON.</p>
        <button onClick={downloadBackup} className="rounded-xl border border-[#D4AF37] text-[#D4AF37] font-semibold text-xs px-4 py-2 flex items-center gap-2">
          <Download size={14} /> Download JSON Backup
        </button>
      </div>
    </div>
  );
}
