import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import api from "@/api/client";

const REFRESH_INTERVAL_MS = 45000;
const SECONDS_PER_PROPERTY = 9;

function mediaImages(property) {
  if (!Array.isArray(property.images)) return [];
  return property.images
    .map((image) => (typeof image === "string" ? image : image?.url))
    .filter((image) => typeof image === "string" && image.trim());
}

function PhotoSequence({ images, paused, isNear, propertyId, onNoMedia }) {
  const [activeIndex, setActiveIndex] = useState(0);
  const [failedImages, setFailedImages] = useState([]);
  const usableImages = images.filter((image) => !failedImages.includes(image));
  const imageSignature = images.join("|");

  useEffect(() => {
    if (paused || usableImages.length < 2) return undefined;
    const timer = window.setInterval(() => {
      setActiveIndex((index) => (index + 1) % usableImages.length);
    }, 4200);
    return () => window.clearInterval(timer);
  }, [paused, usableImages.length]);

  useEffect(() => {
    setActiveIndex(0);
    setFailedImages([]);
  }, [imageSignature]);

  useEffect(() => {
    if (images.length > 0 && usableImages.length === 0) onNoMedia(propertyId);
  }, [images.length, onNoMedia, propertyId, usableImages.length]);

  if (!usableImages.length) {
    return null;
  }

  return (
    <div className="absolute inset-0 overflow-hidden bg-slate-900">
      {usableImages.map((image, index) => (
        <img
          key={image}
          src={image}
          alt=""
          aria-hidden="true"
          loading={isNear || index === 0 ? "eager" : "lazy"}
          decoding="async"
          onError={() => setFailedImages((failed) => failed.includes(image) ? failed : [...failed, image])}
          style={{ animationPlayState: paused ? "paused" : "running" }}
          className={`sold-out-photo absolute inset-0 h-full w-full object-cover transition-opacity duration-1000 ${
            index === activeIndex % usableImages.length ? "opacity-100" : "opacity-0"
          }`}
        />
      ))}
    </div>
  );
}

function ReelItem({ property, paused, frameRef, illustrative, onNoMedia }) {
  const images = mediaImages(property);
  const [videoFailed, setVideoFailed] = useState(false);
  const [isNear, setIsNear] = useState(false);
  const itemRef = useRef(null);
  const videoRef = useRef(null);
  const hasVideo = Boolean(property.video_url) && !videoFailed;
  const poster = images[0];

  useEffect(() => {
    if (!itemRef.current || !("IntersectionObserver" in window)) {
      setIsNear(true);
      return undefined;
    }
    const observer = new IntersectionObserver(([entry]) => {
      setIsNear(entry.isIntersecting);
    }, { root: frameRef.current, rootMargin: "1000px 0px", threshold: 0 });
    observer.observe(itemRef.current);
    return () => observer.disconnect();
  }, [frameRef]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    if (isNear && !paused && hasVideo) {
      video.load();
      video.play().catch(() => {});
    } else {
      video.pause();
    }
  }, [hasVideo, isNear, paused]);

  useEffect(() => {
    if (!hasVideo && !images.length) onNoMedia(property.id);
  }, [hasVideo, images.length, onNoMedia, property.id]);

  const noImageForVideo = () => {
    onNoMedia(property.id);
  };
  const badgeLabel = illustrative ? "ILLUSTRATIVE · NOT A VERIFIED SALE" : "SOLD OUT";

  return (
    <article ref={itemRef} className="sold-out-reel-item relative isolate flex-none overflow-hidden bg-slate-900">
      {hasVideo ? (
        <>
          {poster && <img src={poster} alt="" aria-hidden="true" loading="eager" className="absolute inset-0 h-full w-full object-cover" />}
          <video
            ref={videoRef}
            src={property.video_url}
            poster={poster}
            muted
            loop
            playsInline
            preload={isNear ? "auto" : "none"}
            onError={() => {
              setVideoFailed(true);
              if (!images.length) noImageForVideo();
            }}
            className="absolute inset-0 h-full w-full object-cover"
            aria-label={`${property.title} sold property reel`}
          />
        </>
      ) : (
        <PhotoSequence
          images={images}
          paused={paused}
          isNear={isNear}
          propertyId={property.id}
          onNoMedia={onNoMedia}
        />
      )}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/85 via-black/10 to-black/20" />
      <div className="absolute inset-x-5 bottom-5 text-white">
        {property.property_type && <p className="mb-1 text-xs uppercase tracking-[0.18em] text-white/75">{property.property_type}</p>}
        <h3 className="font-display text-xl font-semibold leading-tight sm:text-2xl">{property.title}</h3>
        <p className="mt-2 text-sm text-white/80">{typeof property.location === "string" ? property.location : [property.location?.city, property.location?.state].filter(Boolean).join(", ")}</p>
        <span className={`mt-3 inline-flex rounded-full border px-3 py-1.5 text-[10px] font-bold leading-tight tracking-[0.12em] text-white backdrop-blur-sm sm:text-xs ${
          illustrative ? "border-white/60 bg-black/60" : "border-amber-200/80 bg-amber-500/90"
        }`}>
          {badgeLabel}
        </span>
      </div>
    </article>
  );
}

export default function SoldOutPropertyReel() {
  const [properties, setProperties] = useState([]);
  const [failedIds, setFailedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [illustrative, setIllustrative] = useState(false);
  const [paused, setPaused] = useState(() => (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  ));
  const trackRef = useRef(null);
  const frameRef = useRef(null);
  const propertiesRef = useRef([]);
  const previousCountRef = useRef(0);
  const currentTimeRef = useRef(null);
  const handleNoMedia = useCallback((propertyId) => {
    setFailedIds((ids) => ids.includes(propertyId) ? ids : [...ids, propertyId]);
  }, []);

  const loadProperties = async () => {
    let eligible = [];
    let soldRequestError = null;
    try {
      const { data } = await api.get("/sold-properties/public");
      eligible = Array.isArray(data)
        ? data.filter((property) => property.video_url || mediaImages(property).length)
        : [];
    } catch (error) {
      soldRequestError = error;
    }

    let useIllustrative = false;
    if (!eligible.length) {
      try {
        const { data } = await api.get("/properties/featured");
        const existingListings = Array.isArray(data) ? data : [];
        eligible = existingListings
          .filter((property) => (
            property?.id &&
            property.status === "published" &&
            property.is_active !== false &&
            mediaImages(property).length > 0
          ))
          .map((property) => ({ ...property, is_illustrative: true }));
        useIllustrative = eligible.length > 0;
        if (soldRequestError) {
          console.warn("Sold-property endpoint failed; using published listings as an illustrative reel", soldRequestError);
        }
      } catch (error) {
        console.error("Could not load sold or illustrative property images", soldRequestError || error);
      }
    }

    if (JSON.stringify(eligible) !== JSON.stringify(propertiesRef.current)) {
      const animation = trackRef.current?.getAnimations?.()[0];
      const oldDuration = Math.max(1, previousCountRef.current * SECONDS_PER_PROPERTY * 1000);
      currentTimeRef.current = animation?.currentTime == null
        ? null
        : Number(animation.currentTime) % oldDuration;
      previousCountRef.current = eligible.length;
      propertiesRef.current = eligible;
      setProperties(eligible);
      setFailedIds([]);
    }
    setIllustrative(useIllustrative);
    setLoading(false);
  };

  useEffect(() => {
    loadProperties();
    const timer = window.setInterval(loadProperties, REFRESH_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const preference = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!preference) return undefined;
    const onPreferenceChange = (event) => setPaused(event.matches);
    preference.addEventListener?.("change", onPreferenceChange);
    return () => preference.removeEventListener?.("change", onPreferenceChange);
  }, []);

  const visibleProperties = useMemo(
    () => properties.filter((property) => !failedIds.includes(property.id)),
    [failedIds, properties],
  );
  const items = useMemo(() => [...visibleProperties, ...visibleProperties], [visibleProperties]);
  const durationMs = Math.max(1, visibleProperties.length) * SECONDS_PER_PROPERTY * 1000;

  useLayoutEffect(() => {
    if (currentTimeRef.current === null) return;
    const animation = trackRef.current?.getAnimations?.()[0];
    if (animation) animation.currentTime = currentTimeRef.current;
    currentTimeRef.current = null;
  }, [items.length]);

  useEffect(() => {
    const videos = trackRef.current?.querySelectorAll("video") || [];
    videos.forEach((video) => {
      if (paused) video.pause();
      else video.play().catch(() => {});
    });
  }, [paused, items.length]);

  if (loading || !visibleProperties.length) return null;

  return (
    <section className="border-y border-vs-border bg-vs-bg py-16 md:py-20" aria-labelledby="sold-out-properties-heading">
      <div className="mx-auto max-w-[80rem] px-6 lg:px-12">
        <div className="mb-8 text-center">
          <div className="eyebrow mb-3 text-vs-gold">
            {illustrative ? "Illustrative showcase · not verified as sold" : "Stories of successful sales"}
          </div>
          <h2 id="sold-out-properties-heading" className="font-display text-3xl font-semibold text-vs-text-primary md:text-4xl">
            Sold Out Properties
          </h2>
        </div>

      <div className="mx-auto w-full max-w-[360px]">
        <div ref={frameRef} className="relative isolate aspect-[9/16] overflow-hidden rounded-3xl bg-slate-950 shadow-2xl">
          <div
            ref={trackRef}
            className={`sold-out-reel-track absolute inset-x-0 top-0 flex flex-col ${paused ? "is-paused" : ""}`}
            style={{
              "--reel-item-count": items.length,
              "--reel-duration": `${durationMs}ms`,
            }}
          >
            {items.map((property, index) => (
              <ReelItem
                key={`${property.id}-${index}`}
                property={property}
                paused={paused}
                frameRef={frameRef}
                illustrative={Boolean(property.is_illustrative)}
                onNoMedia={handleNoMedia}
              />
            ))}
          </div>
          <button
            type="button"
            onClick={() => setPaused((value) => !value)}
            aria-label={paused ? "Play sold-out property reel" : "Pause sold-out property reel"}
            aria-pressed={paused}
            className="absolute right-4 top-4 z-10 inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/50 bg-black/40 text-white backdrop-blur-sm hover:bg-black/65 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
          >
            {paused ? <Play size={18} aria-hidden="true" /> : <Pause size={18} aria-hidden="true" />}
          </button>
        </div>
      </div>
      </div>

      <style>{`
        @keyframes vsSoldOutVerticalFlow {
          from { transform: translateY(0); }
          to { transform: translateY(-50%); }
        }
        .sold-out-reel-track {
          height: calc(var(--reel-item-count) * 100%);
          animation: vsSoldOutVerticalFlow var(--reel-duration) linear infinite;
        }
        .sold-out-reel-track.is-paused { animation-play-state: paused; }
        .sold-out-reel-item {
          width: 100%;
          aspect-ratio: 9 / 16;
          flex-basis: calc(100% / var(--reel-item-count));
          height: calc(100% / var(--reel-item-count));
        }
        .sold-out-photo { animation: vsSoldOutKenBurns 8s ease-in-out infinite alternate; }
        @keyframes vsSoldOutKenBurns {
          from { transform: scale(1.02); }
          to { transform: scale(1.1) translate3d(-1%, -1%, 0); }
        }
      `}</style>
    </section>
  );
}
