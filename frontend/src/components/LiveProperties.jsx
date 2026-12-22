import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Loader2 } from "lucide-react";
import api from "@/api/client";
import PropertyCard from "@/components/PropertyCard";

const REFRESH_INTERVAL_MS = 45000;

export default function LiveProperties() {
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const propertiesRef = useRef([]);

  const loadProperties = useCallback(async () => {
    try {
      const { data } = await api.get("/properties/live", { params: { limit: 8 } });
      const items = Array.isArray(data?.items) ? data.items : [];
      if (JSON.stringify(items) !== JSON.stringify(propertiesRef.current)) {
        propertiesRef.current = items;
        setProperties(items);
      }
      setLoadError(false);
    } catch (error) {
      console.error("Could not load live properties", error);
      setLoadError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProperties();
    const timer = window.setInterval(loadProperties, REFRESH_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [loadProperties]);

  return (
    <section className="py-16 md:py-20 bg-vs-surface border-y border-vs-border" aria-labelledby="live-properties-heading">
      <div className="max-w-[80rem] mx-auto px-6 lg:px-12">
        <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="eyebrow text-vs-primary mb-3">Available now</div>
            <h2 id="live-properties-heading" className="font-display text-3xl md:text-4xl font-semibold text-vs-text-primary">
              Live Properties
            </h2>
          </div>
          <Link to="/properties" className="inline-flex items-center gap-2 text-sm font-medium text-vs-primary hover:gap-3 transition-all">
            Browse all properties <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>

        {loading && (
          <div className="flex justify-center py-12" aria-label="Loading live properties">
            <Loader2 className="animate-spin text-vs-primary" />
          </div>
        )}
        {!loading && loadError && properties.length === 0 && (
          <p className="py-8 text-center text-sm text-vs-text-secondary" role="alert">
            Live properties are temporarily unavailable. Please browse all listings.
          </p>
        )}
        {!loading && !loadError && properties.length === 0 && (
          <p className="py-8 text-center text-sm text-vs-text-secondary">
            There are no live property listings to show right now.
          </p>
        )}
        {!loading && loadError && properties.length > 0 && (
          <p className="mb-4 text-center text-xs text-vs-text-secondary" role="status">
            Showing the latest available listings; a refresh is temporarily unavailable.
          </p>
        )}
        {!loading && properties.length > 0 && (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {properties.map((property) => (
              <PropertyCard key={property.id} property={property} />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
