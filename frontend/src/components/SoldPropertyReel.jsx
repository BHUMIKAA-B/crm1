import React, { useEffect, useMemo, useState } from "react";
import { Pause, Play } from "lucide-react";
import api from "@/api/client";

const DISPLAY_TIME_MS = 8000;
const CROSSFADE_TIME_MS = 1400;
const PREVIEW_SLIDES = [
  {
    id: "placeholder-1",
    title: "Premium residence preview",
    location: "Whitefield, Bengaluru",
    property_type: "Preview only",
    price: "Sample presentation",
    image: "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?auto=format&fit=crop&w=1800&q=85",
  },
  {
    id: "placeholder-2",
    title: "Modern villa preview",
    location: "Indiranagar, Bengaluru",
    property_type: "Preview only",
    price: "Sample presentation",
    image: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=1800&q=85",
  },
  {
    id: "placeholder-3",
    title: "Contemporary apartment preview",
    location: "Sarjapur Road, Bengaluru",
    property_type: "Preview only",
    price: "Sample presentation",
    image: "https://images.unsplash.com/photo-1600566753086-00f18fb6b3ea?auto=format&fit=crop&w=1800&q=85",
  },
];

function getImages(property) {
  return Array.isArray(property.images)
    ? property.images.filter((image) => typeof image === "string" && image.trim())
    : [];
}

export default function SoldPropertyReel() {
  const [properties, setProperties] = useState([]);
  const [activeIndex, setActiveIndex] = useState(0);
  const [previousIndex, setPreviousIndex] = useState(null);
  const [paused, setPaused] = useState(() => (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  ));
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);

  useEffect(() => {
    let active = true;
    api.get("/sold-properties/public")
      .then(({ data }) => {
        if (active) setProperties(Array.isArray(data) ? data : []);
      })
      .catch((error) => {
        console.error("Could not load sold properties", error);
        if (active) setLoadError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => { active = false; };
  }, []);

  const slides = useMemo(() => {
    if (!properties.length) {
      return PREVIEW_SLIDES.map((property) => ({
        property,
        image: property.image,
        key: property.id,
      }));
    }
    const imageRounds = Math.max(1, ...properties.map((property) => getImages(property).length));
    return Array.from({ length: imageRounds }, (_, imageIndex) =>
      properties.map((property) => {
        const images = getImages(property);
        return {
          property,
          image: images.length ? images[imageIndex % images.length] : "",
          key: `${property.id}-${imageIndex}`,
        };
      })
    ).flat();
  }, [properties]);

  useEffect(() => {
    setActiveIndex(0);
    setPreviousIndex(null);
  }, [slides.length]);

  useEffect(() => {
    if (paused || slides.length < 2) return undefined;
    const timer = window.setTimeout(() => {
      setPreviousIndex(activeIndex);
      setActiveIndex((activeIndex + 1) % slides.length);
    }, DISPLAY_TIME_MS);
    return () => window.clearTimeout(timer);
  }, [activeIndex, paused, slides.length]);

  useEffect(() => {
    if (previousIndex === null) return undefined;
    const timer = window.setTimeout(() => setPreviousIndex(null), CROSSFADE_TIME_MS);
    return () => window.clearTimeout(timer);
  }, [previousIndex]);

  useEffect(() => {
    if (!slides.length) return;
    const nextImage = slides[(activeIndex + 1) % slides.length].image;
    if (!nextImage) return;
    const next = new Image();
    next.src = nextImage;
  }, [activeIndex, slides]);

  const visibleSlides = slides
    .map((slide, index) => ({ ...slide, index }))
    .filter(({ index }) => index === activeIndex || index === previousIndex);
  const activeSlide = slides[activeIndex];

  return (
    <section className="py-16 md:py-20 bg-vs-bg border-y border-vs-border" aria-labelledby="sold-property-heading">
      <div className="max-w-[80rem] mx-auto px-6 lg:px-12">
        <div className="mb-7 md:mb-9">
          <div className="eyebrow text-vs-gold mb-3">VisitSarva property stories</div>
          <h2 id="sold-property-heading" className="font-display text-3xl md:text-4xl font-semibold text-vs-text-primary">
            Sold Property
          </h2>
        </div>

        <div className="relative isolate overflow-hidden rounded-2xl md:rounded-3xl bg-slate-950 shadow-2xl aspect-[4/3] sm:aspect-video">
          {visibleSlides.map((slide) => {
            const isCurrent = slide.index === activeIndex;
            return slide.image ? (
              <img
                key={slide.key}
                src={slide.image}
                alt={isCurrent ? `${slide.property.title}, ${slide.property.location}` : ""}
                aria-hidden={!isCurrent}
                loading={isCurrent ? "eager" : "lazy"}
                decoding="async"
                className={`sold-reel-motion absolute inset-0 h-full w-full object-cover transition-opacity duration-1000 ease-in-out ${
                  isCurrent ? "opacity-100" : "opacity-0"
                }`}
                style={{
                  transitionDuration: `${CROSSFADE_TIME_MS}ms`,
                  animation: isCurrent ? "vsSoldKenBurns 8s ease-in-out infinite alternate" : "none",
                  animationPlayState: paused ? "paused" : "running",
                }}
              />
            ) : null;
          })}

          <div className="absolute inset-0 bg-gradient-to-t from-slate-950/85 via-slate-950/15 to-slate-950/15 pointer-events-none" />

          {activeSlide && (
            <>
              <div className="absolute left-5 top-5 md:left-8 md:top-8 rounded-full border border-white/50 bg-black/25 px-4 py-2 text-xs md:text-sm font-bold tracking-[0.24em] text-white backdrop-blur-sm">
                {properties.length ? "SOLD" : "PREVIEW"}
              </div>
              <div className="absolute bottom-5 left-5 right-5 md:bottom-9 md:left-9 md:right-9 text-white">
                <p className="text-sm md:text-base text-white/80">{activeSlide.property.location}</p>
                <h3 className="mt-1 max-w-3xl font-display text-2xl md:text-4xl font-semibold leading-tight">
                  {activeSlide.property.title}
                </h3>
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-white/80">
                  {activeSlide.property.property_type && <span>{activeSlide.property.property_type}</span>}
                  {activeSlide.property.price && <span>{activeSlide.property.price}</span>}
                </div>
              </div>
            </>
          )}

          <div className="absolute bottom-5 right-5 md:bottom-8 md:right-8">
            <button
              type="button"
              onClick={() => setPaused((value) => !value)}
              aria-label={paused ? "Play sold property reel" : "Pause sold property reel"}
              aria-pressed={paused}
              className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/50 bg-black/35 text-white backdrop-blur-sm transition hover:bg-black/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              {paused ? <Play size={18} aria-hidden="true" /> : <Pause size={18} aria-hidden="true" />}
            </button>
          </div>
        </div>

        {!properties.length && !loading && (
          <p className="sr-only" role={loadError ? "alert" : undefined}>
            {loadError
              ? "Live sold properties are temporarily unavailable. Visual preview slides are displayed."
              : "Visual preview slides are displayed until approved sold properties are available."}
          </p>
        )}

        <style>{`
          @keyframes vsSoldKenBurns {
            from { transform: scale(1.02) translate3d(0, 0, 0); }
            to { transform: scale(1.1) translate3d(-1%, -1%, 0); }
          }
          @media (prefers-reduced-motion: reduce) {
            .sold-reel-motion { animation: none !important; }
          }
        `}</style>
      </div>
    </section>
  );
}
