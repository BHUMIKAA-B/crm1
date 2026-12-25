import React, { useEffect, useState } from "react";
import { Loader2, Plus, Pencil, Trash2, Upload, Star } from "lucide-react";
import api from "@/api/client";
import toast from "react-hot-toast";

const EMPTY_PROPERTY = {
  title: "", description: "", location: "", property_id: "",
  property_type: "", price: "", images: [], video_url: "",
  sold_date: "", display_order: 0, is_active: true,
};
const EMPTY_FEEDBACK = {
  client_name: "", message: "", rating: 5, location: "",
  service_category: "", property_id: "", property_title: "", feedback_date: "",
  is_sample: false, display_order: 0, is_active: true, is_approved: false,
};

export default function AdminShowcase() {
  const [tab, setTab] = useState("sold");
  const [properties, setProperties] = useState([]);
  const [existingSoldProperties, setExistingSoldProperties] = useState([]);
  const [propertyOptions, setPropertyOptions] = useState([]);
  const [feedback, setFeedback] = useState([]);
  const [feedbackFilters, setFeedbackFilters] = useState({
    property_id: "", is_sample: "", is_approved: "", is_active: "", search: "",
  });
  const [loading, setLoading] = useState(true);
  const [editingProperty, setEditingProperty] = useState(null);
  const [editingFeedback, setEditingFeedback] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const [propertyRes, feedbackRes, existingRes, allPropertyRes] = await Promise.all([
        api.get("/admin/sold-properties"),
        api.get("/admin/feedback"),
        api.get("/admin/properties", { params: { status: "sold" } }),
        api.get("/admin/properties"),
      ]);
      setProperties(propertyRes.data || []);
      setFeedback(feedbackRes.data || []);
      setExistingSoldProperties((existingRes.data || []).filter(
        (property) => property.status === "sold" && property.is_active !== false
      ));
      setPropertyOptions(allPropertyRes.data || []);
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not load showcase records");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const uploadPropertyImage = async (event) => {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    const existingCount = editingProperty.images?.length || 0;
    if (existingCount + files.length > 20) {
      toast.error("A sold property can have up to 20 photographs");
      event.target.value = "";
      return;
    }

    const uploaded = [];
    const failures = [];
    try {
      for (const file of files) {
        if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
          failures.push(`${file.name}: use JPEG, PNG, or WebP`);
          continue;
        }
        if (file.size > 8 * 1024 * 1024) {
          failures.push(`${file.name}: maximum size is 8 MB`);
          continue;
        }
        const form = new FormData();
        form.append("file", file);
        try {
          const { data } = await api.post("/admin/sold-property-images", form, {
            headers: { "Content-Type": "multipart/form-data" },
          });
          uploaded.push(data.url);
        } catch (error) {
          failures.push(error?.response?.data?.detail || `${file.name}: image upload failed`);
        }
      }

      if (uploaded.length) {
        setEditingProperty((current) => ({
          ...current,
          images: [...(current.images || []).filter(Boolean), ...uploaded],
        }));
      }
      if (failures.length) toast.error(failures.join(". "));
      if (uploaded.length) toast.success(`${uploaded.length} property photograph${uploaded.length === 1 ? "" : "s"} uploaded`);
    } finally {
      event.target.value = "";
    }
  };

  const uploadPropertyVideo = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["video/mp4", "video/webm", "video/quicktime"].includes(file.type)) {
      toast.error("Upload an MP4, WebM, or QuickTime video");
      event.target.value = "";
      return;
    }
    if (file.size > 100 * 1024 * 1024) {
      toast.error("Maximum video size is 100 MB");
      event.target.value = "";
      return;
    }
    let uploadId;
    const uploadToast = toast.loading("Uploading video…");
    try {
      const { data: session } = await api.post("/admin/sold-property-videos/uploads", {
        filename: file.name,
        content_type: file.type,
        size: file.size,
      });
      uploadId = session.upload_id;
      for (let index = 0; index < session.chunk_count; index += 1) {
        const start = index * session.chunk_size;
        const chunk = file.slice(start, Math.min(start + session.chunk_size, file.size));
        await api.put(`/admin/sold-property-videos/uploads/${uploadId}/chunks/${index}`, chunk, {
          headers: { "Content-Type": "application/octet-stream" },
        });
      }
      const { data } = await api.post(`/admin/sold-property-videos/uploads/${uploadId}/complete`);
      setEditingProperty((current) => ({ ...current, video_url: data.url }));
      toast.success("Sold-out property video uploaded", { id: uploadToast });
    } catch (error) {
      if (uploadId) {
        try {
          await api.delete(`/admin/sold-property-videos/uploads/${uploadId}`);
        } catch (cleanupError) {
          console.error("Could not clear the failed sold-property video upload", cleanupError);
        }
      }
      toast.error(error?.response?.data?.detail || "Could not upload video", { id: uploadToast });
    } finally {
      event.target.value = "";
    }
  };

  const selectExistingProperty = (propertyId) => {
    const existing = existingSoldProperties.find((property) => property.id === propertyId);
    if (!existing) {
      setEditingProperty((current) => ({ ...current, property_id: "" }));
      return;
    }
    const location = existing.location || {};
    setEditingProperty((current) => ({
      ...current,
      property_id: existing.id,
      title: existing.title || current.title,
      location: typeof location === "string"
        ? location
        : [location.address, location.city, location.state].filter(Boolean).join(", "),
      property_type: existing.category || current.property_type,
      price: existing.price == null ? current.price : String(existing.price),
      images: (existing.images || [])
        .map((image) => (typeof image === "string" ? image : image?.url))
        .filter(Boolean),
    }));
  };

  const saveProperty = async () => {
    if (!editingProperty?.title?.trim() || !editingProperty?.location?.trim()) {
      toast.error("Title and location are required");
      return;
    }
    if (!editingProperty.video_url && !editingProperty.images?.length) {
      toast.error("Upload a property video or at least one property photograph");
      return;
    }
    try {
      if (editingProperty.id) await api.put(`/admin/sold-properties/${editingProperty.id}`, editingProperty);
      else await api.post("/admin/sold-properties", editingProperty);
      toast.success("Sold property saved");
      setEditingProperty(null);
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not save sold property");
    }
  };

  const removeProperty = async (property) => {
    if (!window.confirm(`Delete sold property "${property.title}"?`)) return;
    try {
      await api.delete(`/admin/sold-properties/${property.id}`);
      toast.success("Sold property deleted");
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not delete sold property");
    }
  };

  const toggleProperty = async (property) => {
    try {
      await api.patch(`/admin/sold-properties/${property.id}/active`, { is_active: !property.is_active });
      await load();
      toast.success(property.is_active ? "Property deactivated" : "Property activated");
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not update property");
    }
  };

  const saveFeedback = async () => {
    if (!editingFeedback?.client_name?.trim() || !editingFeedback?.message?.trim()) {
      toast.error("Client name and feedback message are required");
      return;
    }
    try {
      if (editingFeedback.id) await api.put(`/admin/feedback/${editingFeedback.id}`, editingFeedback);
      else await api.post("/admin/feedback", editingFeedback);
      toast.success("Feedback saved");
      setEditingFeedback(null);
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not save feedback");
    }
  };

  const removeFeedback = async (record) => {
    if (!window.confirm(`Delete feedback from "${record.client_name}"?`)) return;
    try {
      await api.delete(`/admin/feedback/${record.id}`);
      toast.success("Feedback deleted");
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not delete feedback");
    }
  };

  const toggleFeedbackStatus = async (record, field) => {
    try {
      await api.patch(`/admin/feedback/${record.id}/status`, { [field]: !record[field] });
      await load();
      toast.success(field === "is_active" ? "Feedback visibility updated" : "Feedback approval updated");
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not update feedback");
    }
  };

  const selectFeedbackProperty = (propertyId) => {
    const property = propertyOptions.find((item) => item.id === propertyId);
    if (!property) {
      setEditingFeedback((current) => ({ ...current, property_id: "", property_title: "" }));
      return;
    }
    const location = property.location || {};
    setEditingFeedback((current) => ({
      ...current,
      property_id: property.id,
      property_title: property.title || "",
      location: typeof location === "string"
        ? location
        : [location.address, location.city, location.state].filter(Boolean).join(", "),
    }));
  };

  const generateSamples = async () => {
    try {
      const propertyId = feedbackFilters.property_id || undefined;
      const { data } = await api.post("/admin/feedback/generate-samples", { property_id: propertyId });
      toast.success(`${data.generated} sample feedback record${data.generated === 1 ? "" : "s"} generated`);
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not generate sample feedback");
    }
  };

  const generateSamplesForAllProperties = async () => {
    if (!window.confirm("Generate clearly labelled sample feedback for every existing published property?")) return;
    try {
      const { data } = await api.post("/admin/feedback/generate-samples/all-properties");
      toast.success(`Generated ${data.generated} sample records across ${data.properties} properties`);
      await load();
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Could not generate sample feedback");
    }
  };

  const normalizedSearch = feedbackFilters.search.trim().toLowerCase();
  const filteredFeedback = feedback.filter((record) => {
    if (feedbackFilters.property_id && record.property_id !== feedbackFilters.property_id) return false;
    if (feedbackFilters.is_sample !== "" && Boolean(record.is_sample) !== (feedbackFilters.is_sample === "true")) return false;
    if (feedbackFilters.is_approved !== "" && Boolean(record.is_approved) !== (feedbackFilters.is_approved === "true")) return false;
    if (feedbackFilters.is_active !== "" && Boolean(record.is_active) !== (feedbackFilters.is_active === "true")) return false;
    if (normalizedSearch) {
      const searchable = `${record.client_name || ""} ${record.property_title || ""} ${record.location || ""}`.toLowerCase();
      if (!searchable.includes(normalizedSearch)) return false;
    }
    return true;
  });
  const approvedGenuineCount = feedback.filter((record) => record.is_approved && record.is_active && !record.is_sample).length;
  const sampleCount = feedback.filter((record) => record.is_sample).length;

  if (loading) return <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-vs-gold" /></div>;

  if (editingProperty) {
    return (
      <div>
        <div className="flex items-center justify-between mb-5">
          <h1 className="text-xl font-semibold">{editingProperty.id ? "Edit sold-out reel" : "Add sold-out reel"}</h1>
          <button className="text-sm text-vs-text-secondary" onClick={() => setEditingProperty(null)}>Back</button>
        </div>
        <div className="grid lg:grid-cols-2 gap-4">
          <select className="input-field lg:col-span-2" value={editingProperty.property_id || ""} onChange={(e) => selectExistingProperty(e.target.value)}>
            <option value="">Create a reel entry without linking a property record</option>
            {existingSoldProperties.map((property) => (
              <option key={property.id} value={property.id}>{property.title} — {[property.location?.city, property.location?.state].filter(Boolean).join(", ")}</option>
            ))}
          </select>
          <input className="input-field" placeholder="Property title *" value={editingProperty.title} onChange={(e) => setEditingProperty({ ...editingProperty, title: e.target.value })} />
          <input className="input-field" placeholder="Location *" value={editingProperty.location} onChange={(e) => setEditingProperty({ ...editingProperty, location: e.target.value })} />
          <input className="input-field" placeholder="Property type" value={editingProperty.property_type} onChange={(e) => setEditingProperty({ ...editingProperty, property_type: e.target.value })} />
          <input className="input-field" placeholder="Price (optional)" value={editingProperty.price} onChange={(e) => setEditingProperty({ ...editingProperty, price: e.target.value })} />
          <input type="date" className="input-field" value={editingProperty.sold_date || ""} onChange={(e) => setEditingProperty({ ...editingProperty, sold_date: e.target.value })} />
          <input type="number" className="input-field" placeholder="Display order" value={editingProperty.display_order} onChange={(e) => setEditingProperty({ ...editingProperty, display_order: Number(e.target.value) })} />
          <textarea className="input-field lg:col-span-2 min-h-24" placeholder="Description (optional)" value={editingProperty.description} onChange={(e) => setEditingProperty({ ...editingProperty, description: e.target.value })} />
          <label className="lg:col-span-2 rounded-xl border border-vs-border p-4 flex items-center justify-between gap-3">
            <span className="text-sm text-vs-text-secondary">Property photographs</span>
            <span className="btn-secondary inline-flex items-center gap-2 cursor-pointer"><Upload size={15} /> Upload photographs<input type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden" onChange={uploadPropertyImage} /></span>
          </label>
          {editingProperty.images?.length > 0 && (
            <div className="lg:col-span-2 grid grid-cols-2 sm:grid-cols-4 gap-3">
              {editingProperty.images.map((url, index) => (
                <div key={url} className="relative rounded-lg overflow-hidden border border-vs-border">
                  <img src={url} alt={`Sold property ${index + 1}`} className="h-28 w-full object-cover" />
                  <button type="button" className="absolute top-1 right-1 bg-slate-950/80 text-white p-1 rounded" onClick={() => setEditingProperty({ ...editingProperty, images: editingProperty.images.filter((_, i) => i !== index) })} aria-label="Remove image"><Trash2 size={13} /></button>
                </div>
              ))}
            </div>
          )}
          <label className="lg:col-span-2 rounded-xl border border-vs-border p-4 flex flex-wrap items-center justify-between gap-3">
            <span className="text-sm text-vs-text-secondary">Vertical property video (MP4, WebM, or QuickTime; max 100 MB)</span>
            <span className="btn-secondary inline-flex items-center gap-2 cursor-pointer"><Upload size={15} /> Upload video<input type="file" accept="video/mp4,video/webm,video/quicktime" className="hidden" onChange={uploadPropertyVideo} /></span>
            {editingProperty.video_url && (
              <div className="flex w-full items-center justify-between gap-3 rounded-lg bg-vs-surface p-3 text-sm">
                <span className="truncate">Video uploaded</span>
                <button type="button" className="text-red-500" onClick={() => setEditingProperty({ ...editingProperty, video_url: "" })} aria-label="Remove video">Remove</button>
              </div>
            )}
          </label>
          <label className="lg:col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={editingProperty.is_active} onChange={(e) => setEditingProperty({ ...editingProperty, is_active: e.target.checked })} /> Active / visible publicly</label>
          <div className="lg:col-span-2 flex gap-3"><button className="btn-primary" onClick={saveProperty}>Save Changes</button><button className="btn-outline" onClick={() => setEditingProperty(null)}>Cancel</button></div>
        </div>
      </div>
    );
  }

  if (editingFeedback) {
    return (
      <div>
        <div className="flex items-center justify-between mb-5">
          <h1 className="text-xl font-semibold">{editingFeedback.id ? "Edit client feedback" : "Add client feedback"}</h1>
          <button className="text-sm text-vs-text-secondary" onClick={() => setEditingFeedback(null)}>Back</button>
        </div>
        <div className="grid lg:grid-cols-2 gap-4">
          <input className="input-field" placeholder="Client name *" value={editingFeedback.client_name} onChange={(e) => setEditingFeedback({ ...editingFeedback, client_name: e.target.value })} />
          <select className="input-field" value={editingFeedback.property_id || ""} onChange={(e) => selectFeedbackProperty(e.target.value)}>
            <option value="">General feedback / no associated property</option>
            {propertyOptions.map((property) => (
              <option key={property.id} value={property.id}>{property.title} — {[property.location?.city, property.location?.state].filter(Boolean).join(", ")}</option>
            ))}
          </select>
          <input className="input-field" placeholder="Location (optional)" value={editingFeedback.location} onChange={(e) => setEditingFeedback({ ...editingFeedback, location: e.target.value })} />
          <input className="input-field" placeholder="Service category (optional)" value={editingFeedback.service_category} onChange={(e) => setEditingFeedback({ ...editingFeedback, service_category: e.target.value })} />
          <select className="input-field" value={editingFeedback.rating || ""} onChange={(e) => setEditingFeedback({ ...editingFeedback, rating: e.target.value ? Number(e.target.value) : null })}>
            <option value="">No rating</option>{[1, 2, 3, 4, 5].map((rating) => <option key={rating} value={rating}>{rating} stars</option>)}
          </select>
          <input type="date" className="input-field" value={editingFeedback.feedback_date || ""} onChange={(e) => setEditingFeedback({ ...editingFeedback, feedback_date: e.target.value })} />
          <textarea className="input-field lg:col-span-2 min-h-28" placeholder="Feedback message *" value={editingFeedback.message} onChange={(e) => setEditingFeedback({ ...editingFeedback, message: e.target.value })} />
          <input type="number" className="input-field" placeholder="Display priority / order" value={editingFeedback.display_order} onChange={(e) => setEditingFeedback({ ...editingFeedback, display_order: Number(e.target.value) })} />
          <div className="flex flex-wrap items-center gap-5">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={editingFeedback.is_active} onChange={(e) => setEditingFeedback({ ...editingFeedback, is_active: e.target.checked })} /> Active</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={editingFeedback.is_approved} onChange={(e) => setEditingFeedback({ ...editingFeedback, is_approved: e.target.checked })} /> Approved</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={Boolean(editingFeedback.is_sample)} onChange={(e) => setEditingFeedback({ ...editingFeedback, is_sample: e.target.checked })} /> Sample feedback</label>
          </div>
          <div className="lg:col-span-2 flex gap-3"><button className="btn-primary" onClick={saveFeedback}>Save Changes</button><button className="btn-outline" onClick={() => setEditingFeedback(null)}>Cancel</button></div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div>
          <h1 className="text-xl font-semibold">{tab === "sold" ? "Sold Out Properties Management" : "Client Feedback Management"}</h1>
          <p className="text-sm text-vs-text-secondary mt-1">Manage sold-out reel content and approved client feedback.</p>
        </div>
        <button className="btn-primary inline-flex items-center gap-2" onClick={() => tab === "sold" ? setEditingProperty({ ...EMPTY_PROPERTY }) : setEditingFeedback({ ...EMPTY_FEEDBACK })}>
          <Plus size={16} /> {tab === "sold" ? "Add Sold-Out Reel" : "Add Feedback"}
        </button>
      </div>
      <div className="flex gap-2 mb-5">
        <button className={`px-4 py-2 rounded-lg text-sm ${tab === "sold" ? "bg-vs-gold text-slate-950" : "border border-vs-border"}`} onClick={() => setTab("sold")}>Sold-Out Reel</button>
        <button className={`px-4 py-2 rounded-lg text-sm ${tab === "feedback" ? "bg-vs-gold text-slate-950" : "border border-vs-border"}`} onClick={() => setTab("feedback")}>Client Feedback</button>
      </div>

      {tab === "feedback" && (
        <div className="mb-5 space-y-3">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="card p-3"><div className="text-xs text-vs-text-secondary">Total feedback</div><div className="text-xl font-semibold">{feedback.length}</div></div>
            <div className="card p-3"><div className="text-xs text-vs-text-secondary">Approved genuine</div><div className="text-xl font-semibold">{approvedGenuineCount}</div></div>
            <div className="card p-3"><div className="text-xs text-vs-text-secondary">Sample feedback</div><div className="text-xl font-semibold">{sampleCount}</div></div>
            <div className="flex flex-col gap-2">
              <button type="button" className="btn-outline justify-center" onClick={generateSamples}>Generate for Selected Property</button>
              <button type="button" className="btn-primary justify-center" onClick={generateSamplesForAllProperties}>Generate for All Properties</button>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <input className="input-field" placeholder="Search client or property" value={feedbackFilters.search} onChange={(e) => setFeedbackFilters({ ...feedbackFilters, search: e.target.value })} />
            <select className="input-field" value={feedbackFilters.property_id} onChange={(e) => setFeedbackFilters({ ...feedbackFilters, property_id: e.target.value })}>
              <option value="">All properties</option>
              {propertyOptions.map((property) => <option key={property.id} value={property.id}>{property.title}</option>)}
            </select>
            <select className="input-field" value={feedbackFilters.is_sample} onChange={(e) => setFeedbackFilters({ ...feedbackFilters, is_sample: e.target.value })}>
              <option value="">Genuine & sample</option><option value="false">Genuine</option><option value="true">Sample</option>
            </select>
            <select className="input-field" value={feedbackFilters.is_approved} onChange={(e) => setFeedbackFilters({ ...feedbackFilters, is_approved: e.target.value })}>
              <option value="">All approval states</option><option value="true">Approved</option><option value="false">Unapproved</option>
            </select>
            <select className="input-field" value={feedbackFilters.is_active} onChange={(e) => setFeedbackFilters({ ...feedbackFilters, is_active: e.target.value })}>
              <option value="">All active states</option><option value="true">Active</option><option value="false">Inactive</option>
            </select>
          </div>
        </div>
      )}

      {tab === "sold" ? (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {properties.map((property) => (
            <article key={property.id} className="card p-4">
              {property.video_url
                ? <video src={property.video_url} poster={property.images?.[0]} controls muted playsInline className="w-full h-36 object-cover rounded-lg mb-3" />
                : property.images?.[0] && <img src={property.images[0]} alt="" className="w-full h-36 object-cover rounded-lg mb-3" />}
              <div className="flex justify-between gap-3"><h2 className="font-semibold">{property.title}</h2><span className={`text-xs ${property.is_active ? "text-emerald-500" : "text-vs-text-muted"}`}>{property.is_active ? "Active" : "Inactive"}</span></div>
              <div className="text-xs text-vs-text-secondary mt-1">{property.location} · {property.property_type || "Property"}{property.property_id ? " · Linked property" : ""}</div>
              <div className="flex justify-end gap-1 mt-4">
                <button title="Edit" onClick={() => setEditingProperty({ ...property })} className="p-2 text-vs-gold"><Pencil size={15} /></button>
                <button title={property.is_active ? "Deactivate" : "Activate"} onClick={() => toggleProperty(property)} className="px-2 text-xs border border-vs-border rounded-lg">{property.is_active ? "Deactivate" : "Activate"}</button>
                <button title="Delete" onClick={() => removeProperty(property)} className="p-2 text-red-500"><Trash2 size={15} /></button>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredFeedback.map((record) => (
            <article key={record.id} className="card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2"><h2 className="font-semibold">{record.client_name}</h2>{record.rating && <span className="text-xs text-vs-gold flex items-center gap-1"><Star size={12} className="fill-vs-gold" /> {record.rating}</span>}</div>
                <p className="text-sm text-vs-text-secondary mt-1 line-clamp-2">{record.message}</p>
                <div className="text-xs mt-2 text-vs-text-muted">
                  {[record.property_title, record.location, record.feedback_date].filter(Boolean).join(" · ") || "General feedback"}
                  {" · "}{record.is_sample ? "Sample" : "Genuine"}
                  {" · "}{record.is_active ? "Active" : "Inactive"}
                  {" · "}{record.is_approved ? "Approved" : "Unapproved"}
                  {" · Order "}{record.display_order}
                </div>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button title="Edit" onClick={() => setEditingFeedback({ ...record })} className="p-2 text-vs-gold"><Pencil size={15} /></button>
                <button title={record.is_active ? "Deactivate" : "Activate"} onClick={() => toggleFeedbackStatus(record, "is_active")} className="px-2 py-1 text-xs border border-vs-border rounded-lg">{record.is_active ? "Deactivate" : "Activate"}</button>
                <button title={record.is_approved ? "Unapprove" : "Approve"} onClick={() => toggleFeedbackStatus(record, "is_approved")} className="px-2 py-1 text-xs border border-vs-border rounded-lg">{record.is_approved ? "Unapprove" : "Approve"}</button>
                <button title="Delete" onClick={() => removeFeedback(record)} className="p-2 text-red-500"><Trash2 size={15} /></button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
