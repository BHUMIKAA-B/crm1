import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import api from "@/api/client";

export default function SoldPropertyReel() {
  const [items, setItems] = useState([]);
  const [paused, setPaused] = useState(false);
  const trackRef = useRef(null);

  useEffect(() => {
    let active = true;
    api.get("/sold-properties/public")
      .then(({ data }) => { if (active) setItems(Array.isArray(data) ? data : []); })
      .catch(() => { if (active) setItems([]); });
    return () => { active = false; };
  }, []);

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
            <div className="eyebrow text-vs-gold mb-3">Sold with VisitSarva</div>
            <h2 id="sold-property-reel-heading" className="font-display text-3xl md:text-4xl font-semibold text-vs-text-primary">
              Our Successfully Sold Properties
            </h2>
            <p className="mt-3 text-vs-text-secondary">Another dream home found. Explore properties that are now sold.</p>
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
                  <div className="absolute top-4 right-0 bg-vs-gold text-slate-950 text-xs font-black tracking-widest px-4 py-2 rounded-l-lg shadow-lg">SOLD OUT</div>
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
