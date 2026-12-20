import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import api from "@/api/client";

const DEMO_PROPERTIES = [
  {
    id: "demo-1",
    title: "Sample Villa 01",
    location: "Bengaluru - demo location",
    property_type: "Demo villa",
    price: "Sample price",
    images: ["https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?w=900&auto=format&fit=crop&q=80"],
  },
  {
    id: "demo-2",
    title: "Sample Apartment 02",
    location: "Bengaluru - demo location",
    property_type: "Demo apartment",
    price: "Sample price",
    images: ["https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=900&auto=format&fit=crop&q=80"],
  },
  {
    id: "demo-3",
    title: "Sample Family Home 03",
    location: "Bengaluru - demo location",
    property_type: "Demo home",
    price: "Sample price",
    images: ["https://images.unsplash.com/photo-1600566753086-00f18fb6b3ea?w=900&auto=format&fit=crop&q=80"],
  },
  {
    id: "demo-4",
    title: "Sample Modern Home 04",
    location: "Bengaluru - demo location",
    property_type: "Demo home",
    price: "Sample price",
    images: ["https://images.unsplash.com/photo-1600585154340-be6161a56a0c?w=900&auto=format&fit=crop&q=80"],
  },
  {
    id: "demo-5",
    title: "Sample Townhouse 05",
    location: "Bengaluru - demo location",
    property_type: "Demo townhouse",
    price: "Sample price",
    images: ["https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=900&auto=format&fit=crop&q=80"],
  },
];

export default function SoldPropertyReel() {
  const [items, setItems] = useState([]);
  const [paused, setPaused] = useState(false);
  const trackRef = useRef(null);
  const isDemoPreview = new URLSearchParams(window.location.search).get("sold-preview") === "demo";

  useEffect(() => {
    if (isDemoPreview) {
      setItems(DEMO_PROPERTIES);
      return undefined;
    }

    let active = true;
    api.get("/sold-properties/public")
      .then(({ data }) => { if (active) setItems(Array.isArray(data) ? data : []); })
      .catch(() => { if (active) setItems([]); });
    return () => { active = false; };
  }, [isDemoPreview]);

  useEffect(() => {
    if (!items.length || paused) return undefined;
    const timer = window.setInterval(() => {
      const track = trackRef.current;
      if (!track) return;
      const max = track.scrollWidth - track.clientWidth;
      if (max <= 0) return;
      const next = track.scrollLeft + Math.max(260, track.clientWidth * 0.32);
      track.scrollTo({ left: next >= max ? 0 : next, behavior: "smooth" });
    }, 3500);
    return () => window.clearInterval(timer);
  }, [items, paused]);

  const move = (direction) => {
    const track = trackRef.current;
    if (!track) return;
    track.scrollBy({ left: direction * Math.max(260, track.clientWidth * 0.75), behavior: "smooth" });
  };

  if (!items.length) return null;

  return (
    <section className="py-16 md:py-20 bg-vs-bg border-y border-vs-border" aria-labelledby="sold-property-reel-heading">
      <div className="max-w-[80rem] mx-auto px-6 lg:px-12">
        <div className="flex items-end justify-between gap-4 mb-8">
          <div>
            <div className="eyebrow text-vs-gold mb-3">{isDemoPreview ? "Preview only - demo content" : "Sold with VisitSarva"}</div>
            <h2 id="sold-property-reel-heading" className="font-display text-3xl md:text-4xl font-semibold text-vs-text-primary">
              {isDemoPreview ? "Sold Property Reel Preview" : "Our Successfully Sold Properties"}
            </h2>
            <p className="mt-3 text-vs-text-secondary">
              {isDemoPreview
                ? "Illustrative sample cards only - these do not represent actual properties or sales."
                : "Another dream home found. Explore properties that are now sold."}
            </p>
          </div>
          <div className="hidden sm:flex gap-2">
            <button type="button" onClick={() => move(-1)} className="w-10 h-10 rounded-full border border-vs-border bg-vs-card flex items-center justify-center" aria-label="Previous sold properties">
              <ChevronLeft size={18} />
            </button>
            <button type="button" onClick={() => move(1)} className="w-10 h-10 rounded-full border border-vs-border bg-vs-card flex items-center justify-center" aria-label="Next sold properties">
              <ChevronRight size={18} />
            </button>
          </div>
        </div>
        <div
          ref={trackRef}
          onMouseEnter={() => setPaused(true)}
          onMouseLeave={() => setPaused(false)}
          className="flex gap-5 overflow-x-auto snap-x snap-mandatory pb-3 scrollbar-hide"
        >
          {items.map((property) => {
            const image = property.images?.find((url) => typeof url === "string" && url);
            return (
              <article key={property.id} className="relative min-w-[280px] sm:min-w-[340px] lg:min-w-[390px] snap-start overflow-hidden rounded-2xl border border-vs-border bg-vs-card shadow-lg">
                <div className="relative h-56 md:h-64 overflow-hidden">
                  {image ? (
                    <img src={image} alt={`${property.title}, ${property.location}`} loading="lazy" className="w-full h-full object-cover transition-transform duration-700 hover:scale-105" />
                  ) : (
                    <div className="w-full h-full bg-gradient-to-br from-slate-700 to-slate-900" />
                  )}
                  <div className="absolute inset-0 bg-gradient-to-t from-slate-950/85 via-slate-950/10 to-transparent" />
                  <div className="absolute top-4 right-0 bg-vs-gold text-slate-950 text-xs font-black tracking-widest px-4 py-2 rounded-l-lg shadow-lg">
                    {isDemoPreview ? "DEMO ONLY" : "SOLD OUT"}
                  </div>
                  <div className="absolute bottom-0 left-0 right-0 p-5 text-white">
                    <h3 className="font-semibold text-lg leading-tight">{property.title}</h3>
                    <p className="text-xs text-slate-200 mt-1">{property.location}</p>
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                      {property.property_type && <span className="text-xs rounded-full border border-white/30 bg-white/10 px-2.5 py-1">{property.property_type}</span>}
                      {property.price && <span className="text-sm font-semibold text-vs-gold">{property.price}</span>}
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
