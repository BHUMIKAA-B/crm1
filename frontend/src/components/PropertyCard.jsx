import React, { useState } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { MapPin, Bed, Maximize2, BadgeCheck, Heart, FileDown } from "lucide-react";
import { INR, formatArea, CATEGORY_LABEL } from "@/utils/format";
import BrochureModal from "@/components/BrochureModal";
import WhatsAppIcon from "@/components/WhatsAppIcon";
import { sharePropertyOnWhatsApp } from "@/utils/whatsappShare";
import { useWishlist } from "@/store/wishlistStore";

const fallbackImg =
  "https://images.pexels.com/photos/36676879/pexels-photo-36676879.jpeg?auto=compress&cs=tinysrgb&w=900";

const PropertyCard = ({ property, onSave, isSaved, showBrochure = true }) => {
  const wishlist = useWishlist();
  const saved = typeof isSaved === "boolean" ? isSaved : wishlist.isSaved(property.id);
  const saveProperty = onSave || wishlist.toggle;
  const [brochureOpen, setBrochureOpen] = useState(false);
  const img = property.images?.[0]?.url || fallbackImg;
  const loc = property.location || {};
  return (
    <motion.article
      data-testid={`property-card-${property.id}`}
      className="group overflow-hidden rounded-[1.75rem] border border-vs-border bg-vs-bg shadow-premium-sm transition-all duration-300 hover:-translate-y-1 hover:border-vs-primary"
      whileHover={{ y: -4, transition: { duration: 0.25, ease: "easeOut" } }}
    >
      <Link
        to={`/properties/${property.id}`}
        className="block relative overflow-hidden rounded-t-[1.5rem] bg-vs-surface"
      >
        <div className="aspect-[4/3] overflow-hidden">
          <img
            src={img}
            alt={property.title}
            className="w-full h-full object-cover transition-transform duration-700 group-hover:scale-105"
            loading="lazy"
          />
        </div>
        <div className="absolute inset-0 bg-gradient-to-t from-vs-bg/80 via-transparent to-transparent" />
        <div className="absolute top-4 left-4 flex items-center gap-2 rounded-full bg-vs-bg/90 px-3 py-2 text-[11px] font-medium text-vs-text-primary shadow-sm backdrop-blur border border-vs-border/30">
          {CATEGORY_LABEL[property.category] || property.category}
        </div>
        {property.is_featured && (
          <div className="absolute top-4 right-4 flex items-center gap-1 rounded-full bg-vs-primary text-vs-bg px-3 py-2 text-[11px] font-semibold shadow-sm">
            <BadgeCheck size={12} /> Verified
          </div>
        )}
      </Link>
      <div className="p-5 flex flex-col gap-3">
        <div className="flex items-start justify-between gap-3">
          <h3 className="font-display text-lg font-semibold text-vs-text-primary leading-snug line-clamp-2">
            <Link
              to={`/properties/${property.id}`}
              className="hover:text-vs-primary transition-colors duration-300"
            >
              {property.title}
            </Link>
          </h3>
          {saveProperty && (
            <button
              data-testid={`property-save-${property.id}`}
              onClick={() => saveProperty(property.id)}
              className={`rounded-2xl p-2 transition-all duration-300 ${
                saved
                  ? "bg-vs-primary/10 text-vs-primary"
                  : "text-vs-text-muted hover:bg-vs-primary/10 hover:text-vs-primary"
              }`}
              aria-label={saved ? "Remove property from wishlist" : "Save property to wishlist"}
            >
              <Heart size={18} fill={saved ? "currentColor" : "none"} />
            </button>
          )}
        </div>
        <div className="flex flex-wrap gap-3 text-xs text-vs-text-secondary">
          <span className="flex items-center gap-2">
            <MapPin size={14} className="text-vs-primary" />
            {loc.city || loc.address || "—"}{loc.state ? `, ${loc.state}` : ""}
          </span>
          {property.bedrooms ? (
            <span className="flex items-center gap-2">
              <Bed size={14} className="text-vs-primary" /> {property.bedrooms} BHK
            </span>
          ) : null}
          <span className="flex items-center gap-2">
            <Maximize2 size={14} className="text-vs-primary" /> {formatArea(property.area)}
          </span>
        </div>
        <div className="border-t border-vs-border pt-3 mt-1">
          <div className="text-[10px] uppercase tracking-[0.2em] text-vs-text-muted mb-0.5">Price</div>
          <div className="font-display text-xl font-semibold text-vs-primary mb-2">
              {INR(property.price)}
              {property.category === "rental" && (
                <span className="text-xs font-normal text-vs-text-muted ml-1">/mo</span>
            )}
          </div>
          {/* flex-wrap prevents overflow on narrow carousel cards */}
          <div className="flex flex-wrap items-center gap-2">
            {showBrochure && (
              <button
                onClick={(e) => { e.preventDefault(); setBrochureOpen(true); }}
                className="btn-primary text-xs px-3 py-2 flex-1 min-w-[90px] justify-center"
                title="Download Brochure"
              >
                <FileDown size={13} /> Brochure
              </button>
            )}
            <Link
              to={`/properties/${property.id}`}
              data-testid={`property-view-${property.id}`}
              className="btn-secondary text-xs px-4 py-2 flex-1 min-w-[90px] justify-center"
            >
              View Details
            </Link>
          </div>
          <button
            type="button"
            data-testid={`property-whatsapp-share-${property.id}`}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              sharePropertyOnWhatsApp(property, "card");
            }}
            className="mt-2 w-full inline-flex items-center justify-center gap-2 rounded-[var(--radius-md)] border border-emerald-600/30 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-700 dark:text-emerald-400 transition-all duration-300 hover:-translate-y-0.5 hover:bg-[#25D366] hover:text-white hover:border-[#25D366] hover:shadow-sm"
            aria-label={`Share ${property.title} on WhatsApp`}
          >
            <WhatsAppIcon size={14} />
            Share on WhatsApp
          </button>
        </div>
      </div>

      {brochureOpen && (
        <BrochureModal property={property} onClose={() => setBrochureOpen(false)} />
      )}
    </motion.article>
  );
};

export default PropertyCard;
