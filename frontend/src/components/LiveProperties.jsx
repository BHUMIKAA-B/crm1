import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Loader2, Pause, Play } from "lucide-react";
import api from "@/api/client";
import { CATEGORY_LABEL, INR } from "@/utils/format";

const REFRESH_INTERVAL_MS = 45000;
const SECONDS_PER_PROPERTY = 7;

function propertyImages(property) {
  if (!Array.isArray(property.images)) return [];
  return property.images
    .map((image) => (typeof image === "string" ? image : image?.url))
    .filter((image) => typeof image === "string" && image.trim());
}

function propertyLocation(location) {
  if (typeof location === "string") return location;
  if (!location || typeof location !== "object") return "";
  return [...new Set([location.address, location.city, location.state].filter(Boolean))].join(", ");
}

function prefersReducedMotion() {
  return typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export default function LiveProperties() {
  const [properties, setProperties] = useState([]);
  const [failedIds, setFailedIds] = useState([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [paused, setPaused] = useState(prefersReducedMotion);
  const propertiesRef = useRef([]);

  const loadProperties = useCallback(async () => {
    let items = [];
    let liveRequestError = null;
    try {
      const { data } = await api.get("/properties/live", { params: { limit: 12 } });
      items = Array.isArray(data?.items) ? data.items : [];
    } catch (error) {
      liveRequestError = error;
    }

    if (!items.length) {
      try {
        const { data } = await api.get("/properties", {
          params: { limit: 24, sort_by: "newest" },
        });
        items = Array.isArray(data?.items) ? data.items : [];
        if (liveRequestError) {
          console.warn("Live property endpoint failed; using published listings", liveRequestError);
        }
      } catch (error) {
        console.error("Could not load live or published properties", liveRequestError || error);
        setLoading(false);
        return;
      }
    }

    const eligible = items.filter((property) => (
      property?.id &&
      (!property.status || property.status === "published") &&
      property.is_active !== false &&
      propertyImages(property).length > 0
    ));
    if (JSON.stringify(propertiesRef.current) !== JSON.stringify(eligible)) {
      propertiesRef.current = eligible;
      setProperties(eligible);
      setFailedIds([]);
      setActiveIndex(0);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadProperties();
    const timer = window.setInterval(loadProperties, REFRESH_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [loadProperties]);

  useEffect(() => {
    const preference = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!preference) return undefined;
    const onPreferenceChange = (event) => setPaused(event.matches);
    preference.addEventListener?.("change", onPreferenceChange);
    return () => preference.removeEventListener?.("change", onPreferenceChange);
  }, []);

  const visibleProperties = properties.filter((property) => !failedIds.includes(property.id));
  const activeProperty = visibleProperties[activeIndex % Math.max(1, visibleProperties.length)];

  useEffect(() => {
    if (paused || visibleProperties.length < 2) return undefined;
    const timer = window.setInterval(() => {
      setActiveIndex((index) => (index + 1) % visibleProperties.length);
    }, SECONDS_PER_PROPERTY * 1000);
    return () => window.clearInterval(timer);
  }, [paused, visibleProperties.length]);

  if (!loading && visibleProperties.length === 0) return null;

  return (
    <section className="border-y border-vs-border bg-vs-surface py-14 md:py-18" aria-labelledby="live-properties-heading">
      <div className="mx-auto max-w-[80rem] px-6 lg:px-12">
        <div className="mb-7 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="eyebrow mb-3 text-vs-primary">Available now</div>
            <h2 id="live-properties-heading" className="font-display text-3xl font-semibold text-vs-text-primary md:text-4xl">
              Live Properties
            </h2>
          </div>
          <Link to="/properties" className="inline-flex items-center gap-2 text-sm font-medium text-vs-primary transition-all hover:gap-3">
            Browse all properties <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>

        {loading ? (
          <div className="flex min-h-32 items-center justify-center" aria-label="Loading live properties">
            <Loader2 className="animate-spin text-vs-primary" />
          </div>
        ) : (
          <div className="relative isolate mx-auto aspect-[4/5] max-w-6xl overflow-hidden rounded-[1.75rem] bg-slate-950 shadow-2xl md:aspect-[16/7]">
            {visibleProperties.map((property, index) => {
              const image = propertyImages(property)[0];
              const isActive = property.id === activeProperty?.id;
              return (
                <div
                  key={property.id}
                  className={`live-property-slide absolute inset-0 transition-opacity duration-1000 ${isActive ? "is-active opacity-100" : "opacity-0"}`}
                  aria-hidden={!isActive}
                >
                  <img
                    src={image}
                    alt={property.title}
                    loading={index < 2 ? "eager" : "lazy"}
                    decoding="async"
                    onError={() => setFailedIds((ids) => ids.includes(property.id) ? ids : [...ids, property.id])}
                    style={{ animationPlayState: paused ? "paused" : "running" }}
                    className={`live-property-image absolute inset-0 h-full w-full object-cover ${isActive ? "is-active" : ""}`}
                  />
                </div>
              );
            })}
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/85 via-black/15 to-black/20" />
            {activeProperty && (
              <>
                <div className="absolute left-5 top-5 rounded-full border border-white/40 bg-black/35 px-3 py-1.5 text-xs font-semibold uppercase tracking-[0.16em] text-white backdrop-blur-md md:left-8 md:top-8">
                  Live listing
                </div>
                <div className="absolute inset-x-5 bottom-6 flex items-end justify-between gap-5 text-white md:inset-x-10 md:bottom-10">
                  <div className="min-w-0">
                    {activeProperty.category && (
                      <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-white/75">
                        {CATEGORY_LABEL[activeProperty.category] || activeProperty.category}
                      </p>
                    )}
                    <h3 className="max-w-3xl font-display text-2xl font-semibold leading-tight sm:text-3xl md:text-5xl">
                      {activeProperty.title}
                    </h3>
                    {propertyLocation(activeProperty.location) && (
                      <p className="mt-2 text-sm text-white/80 md:text-base">
                        {propertyLocation(activeProperty.location)}
                      </p>
                    )}
                    {activeProperty.price !== undefined && activeProperty.price !== null && activeProperty.price !== "" && (
                      <p className="mt-3 font-display text-lg font-semibold text-white md:text-xl">
                        {INR(activeProperty.price)}
                      </p>
                    )}
                  </div>
                  <Link
                    to={`/properties/${activeProperty.id}`}
                    className="inline-flex shrink-0 items-center gap-2 rounded-full bg-white px-4 py-3 text-sm font-semibold text-slate-950 transition hover:bg-vs-gold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white md:px-6"
                  >
                    View Property <ArrowRight size={16} aria-hidden="true" />
                  </Link>
                </div>
                <button
                  type="button"
                  onClick={() => setPaused((value) => !value)}
                  aria-label={paused ? "Play live property presentation" : "Pause live property presentation"}
                  aria-pressed={paused}
                  className="absolute right-5 top-5 inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/50 bg-black/40 text-white backdrop-blur-sm hover:bg-black/65 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white md:right-8 md:top-8"
                >
                  {paused ? <Play size={18} aria-hidden="true" /> : <Pause size={18} aria-hidden="true" />}
                </button>
              </>
            )}
          </div>
        )}
      </div>

      <style>{`
        @keyframes livePropertyKenBurns {
          from { transform: scale(1.02) translate3d(0, 0, 0); }
          to { transform: scale(1.09) translate3d(-1%, -1%, 0); }
        }
        .live-property-image.is-active { animation: livePropertyKenBurns ${SECONDS_PER_PROPERTY}s ease-in-out both; }
        @media (prefers-reduced-motion: reduce) {
          .live-property-image.is-active { animation: none; }
        }
      `}</style>
    </section>
  );
}
