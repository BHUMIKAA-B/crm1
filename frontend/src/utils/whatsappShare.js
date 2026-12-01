import api from "@/api/client";
import { INR, formatArea, CATEGORY_LABEL } from "@/utils/format";

export const PUBLIC_SITE_URL = (
  process.env.REACT_APP_PUBLIC_SITE_URL || "https://www.visitsarva.com"
).replace(/\/+$/, "");

const DEFAULT_COVER_IMAGE =
  "https://images.pexels.com/photos/36676879/pexels-photo-36676879.jpeg?auto=compress&cs=tinysrgb&w=1200";

const STATUS_DISPLAY = {
  published: "Available (Published)",
  verified: "Verified",
  sold: "Sold",
  rented: "Rented",
};

export function getPublicPropertyUrl(propertyId) {
  return `${PUBLIC_SITE_URL}/properties/${propertyId}`;
}

export function getPropertyOgImageUrl(property) {
  const first = property?.images?.[0];
  const raw = typeof first === "string" ? first : first?.url || "";
  const url = String(raw).trim();
  if (url.startsWith("https://") || url.startsWith("http://")) {
    return url;
  }
  if (url.startsWith("data:image/") && property?.id) {
    return `${PUBLIC_SITE_URL}/api/whatsapp/property-image/${property.id}`;
  }
  return DEFAULT_COVER_IMAGE;
}

export function formatWhatsAppPrice(property) {
  if (!property || property.price === null || property.price === undefined || property.price === "") {
    return "";
  }
  const base = INR(property.price);
  if (!base || base === "—") return "";
  let out = property.category === "rental" ? `${base} /month` : base;
  if (property.price_negotiable) out += " (Negotiable)";
  return out;
}

export function formatPropertyLocation(location) {
  if (!location || typeof location !== "object") return "";
  return [location.address, location.city, location.state, location.pincode]
    .map((v) => String(v || "").trim())
    .filter(Boolean)
    .join(", ");
}

/**
 * Build the official Visit Sarva WhatsApp property message using only fields present in `property`.
 * Truncates very long descriptions cleanly so wa.me URLs stay well within cross-browser limits.
 */
export function formatPropertyShareMessage(property, maxDescriptionChars = 500) {
  if (!property) return "";
  const pid = String(property.id || "").trim();
  const title = String(property.title || "").trim();
  const category = String(property.category || "").trim();
  const subCategory = String(property.sub_category || "").trim();

  let propType = CATEGORY_LABEL[category] || (category ? category.replace(/_/g, " ") : "");
  if (subCategory && !propType.toLowerCase().includes(subCategory.toLowerCase())) {
    propType = propType ? `${propType} (${subCategory})` : subCategory;
  }

  const listingType = category === "rental" ? "Rent" : category ? "Buy" : "";
  const locationStr = formatPropertyLocation(property.location);
  const priceStr = formatWhatsAppPrice(property);
  const bhkStr = property.bedrooms && Number(property.bedrooms) > 0 ? `${Number(property.bedrooms)} BHK` : "";
  const areaStr = property.area && Number(property.area.size) > 0 ? formatArea(property.area) : "";

  let descriptionStr = String(property.description || "").replace(/\s+/g, " ").trim();
  if (maxDescriptionChars && descriptionStr.length > maxDescriptionChars) {
    descriptionStr = `${descriptionStr.slice(0, maxDescriptionChars - 3).trimEnd()}...`;
  }

  const amenitiesList = Array.isArray(property.amenities)
    ? property.amenities.map((a) => String(a || "").trim()).filter(Boolean)
    : [];
  const amenitiesStr = amenitiesList.join(", ");

  const rawStatus = String(property.status || "").trim();
  const statusStr = STATUS_DISPLAY[rawStatus] || (rawStatus ? rawStatus.replace(/_/g, " ") : "");

  const lines = [
    "Hello! I found this property on Visit Sarva.",
    "",
    "PROPERTY DETAILS",
    "",
  ];

  if (title) lines.push(`Property Name: ${title}`);
  if (propType) lines.push(`Property Type: ${propType}`);
  if (listingType) lines.push(`Listing Type: ${listingType}`);
  if (locationStr) lines.push(`Location: ${locationStr}`);
  if (priceStr) lines.push(`Price: ${priceStr}`);
  if (bhkStr) lines.push(`BHK: ${bhkStr}`);
  if (areaStr && areaStr !== "—") lines.push(`Area: ${areaStr}`);
  if (descriptionStr) lines.push(`Property Description: ${descriptionStr}`);
  if (amenitiesStr) lines.push(`Amenities: ${amenitiesStr}`);
  if (statusStr) lines.push(`Property Status: ${statusStr}`);
  if (pid) lines.push(`Property ID: ${pid}`);

  const propertyUrl = pid ? getPublicPropertyUrl(pid) : PUBLIC_SITE_URL;
  lines.push(
    "",
    "View Complete Property Details:",
    propertyUrl,
    "",
    "Visit Sarva",
    PUBLIC_SITE_URL
  );

  return lines.join("\n");
}

export function buildCustomerShareWhatsAppUrl(property, recipientPhone = "") {
  const message = formatPropertyShareMessage(property);
  const encoded = encodeURIComponent(message);
  const digits = String(recipientPhone || "").replace(/\D/g, "");
  if (digits) {
    return `https://wa.me/${digits}?text=${encoded}`;
  }
  return `https://wa.me/?text=${encoded}`;
}

export function openWhatsAppUrl(url) {
  if (!url) return false;
  try {
    const win = window.open(url, "_blank", "noopener,noreferrer");
    if (win) return true;
  } catch {
    // Fallback to programmatic anchor click below
  }
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  return true;
}

/**
 * Customer-initiated WhatsApp sharing:
 * Opens wa.me immediately inside the click gesture (never blocked on iOS/Android/Desktop)
 * and records an analytics share event in the background.
 */
export function sharePropertyOnWhatsApp(property, source = "card") {
  if (!property) return "";
  const url = buildCustomerShareWhatsAppUrl(property);
  openWhatsAppUrl(url);
  if (property.id) {
    api.post("/whatsapp/property-share", { property_id: property.id, source }).catch(() => {});
  }
  return url;
}

export function validateWhatsAppPhone(raw) {
  if (!raw || typeof raw !== "string" || !raw.trim()) {
    return { valid: false, error: "Please enter your WhatsApp mobile number with country code." };
  }
  let cleaned = raw.trim();
  if (cleaned.toLowerCase().startsWith("whatsapp:")) {
    cleaned = cleaned.slice(9).trim();
  }
  if (/[^\d+\s\-().]/.test(cleaned)) {
    return { valid: false, error: "Phone number contains invalid characters." };
  }
  let compact = cleaned.replace(/[\s\-().]+/g, "");
  if (compact.startsWith("00")) {
    compact = `+${compact.slice(2)}`;
  }
  if (!compact.startsWith("+")) {
    if (/^[1-9]\d{10,14}$/.test(compact)) {
      compact = `+${compact}`;
    } else {
      return {
        valid: false,
        error: "Include your country code (for example: +91 9876543210).",
      };
    }
  }
  const digits = compact.slice(1);
  if (!/^[1-9]\d{9,14}$/.test(digits)) {
    return {
      valid: false,
      error: "Enter a valid number with country code (10 to 15 digits, e.g. +91 9876543210).",
    };
  }
  if (new Set(digits).size === 1 || /^0+$/.test(digits.slice(2))) {
    return { valid: false, error: "Please enter a valid WhatsApp mobile number." };
  }
  return { valid: true, normalized: `+${digits}`, error: "" };
}
