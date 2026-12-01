import React from "react";
import { createRoot } from "react-dom/client";
import { act } from "react-dom/test-utils";
import api from "@/api/client";
import PropertyCard from "@/components/PropertyCard";
import SendWhatsAppModal from "@/components/SendWhatsAppModal";
import {
  buildCustomerShareWhatsAppUrl,
  formatPropertyShareMessage,
  validateWhatsAppPhone,
} from "./whatsappShare";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

jest.mock("react-router-dom", () => ({
  Link: ({ children, to, ...props }) => <a href={to} {...props}>{children}</a>,
}));

jest.mock("framer-motion", () => ({
  motion: {
    article: ({ children, whileHover, ...props }) => <article {...props}>{children}</article>,
  },
}));

jest.mock("@/store/wishlistStore", () => ({
  useWishlist: () => ({
    isSaved: () => false,
    toggle: jest.fn(),
  }),
}));

jest.mock("@/api/client", () => ({
  __esModule: true,
  default: { post: jest.fn(), get: jest.fn() },
}));

const SAMPLE_PROPERTY = {
  id: "prop-123",
  title: "3 BHK Sky Villa & Garden",
  category: "apartment",
  sub_category: "3 BHK",
  price: 14500000,
  price_negotiable: true,
  bedrooms: 3,
  area: { size: 1850, unit: "sqft" },
  location: {
    address: "Whitefield Main Road",
    city: "Bengaluru",
    state: "Karnataka",
    pincode: "560066",
  },
  description: "Spacious corner flat with 24/7 power backup & park view.",
  amenities: ["Swimming Pool", "Gym", "Clubhouse"],
  status: "published",
  images: [{ url: "https://images.pexels.com/photos/36676879/pexels-photo-36676879.jpeg" }],
};

describe("whatsappShare utilities", () => {
  it("formats complete property details and omits missing optional fields", () => {
    const msg = formatPropertyShareMessage(SAMPLE_PROPERTY);
    expect(msg).toContain("Hello! I found this property on Visit Sarva.");
    expect(msg).toContain("Property Name: 3 BHK Sky Villa & Garden");
    expect(msg).toContain("Property Type: Apartments (3 BHK)");
    expect(msg).toContain("Listing Type: Buy");
    expect(msg).toContain("Location: Whitefield Main Road, Bengaluru, Karnataka, 560066");
    expect(msg).toContain("Price: ₹ 1.45 Cr (Negotiable)");
    expect(msg).toContain("BHK: 3 BHK");
    expect(msg).toContain("Area: 1,850 sqft");
    expect(msg).toContain("Amenities: Swimming Pool, Gym, Clubhouse");
    expect(msg).toContain("Property ID: prop-123");
    expect(msg).toContain("https://www.visitsarva.com/properties/prop-123");

    const minimal = formatPropertyShareMessage({
      id: "prop-min",
      title: "Open Plot",
      category: "plot",
      price: 5000000,
      location: { city: "Mysuru" },
      area: { size: 1200, unit: "sqft" },
      status: "published",
    });
    expect(minimal).not.toContain("BHK:");
    expect(minimal).not.toContain("Amenities:");
    expect(minimal).not.toContain("Property Description:");
  });

  it("URL-encodes special characters and truncates very long descriptions cleanly", () => {
    const longProp = {
      ...SAMPLE_PROPERTY,
      description: "Great views & amenities! ".repeat(80),
    };
    const url = buildCustomerShareWhatsAppUrl(longProp);
    expect(url.startsWith("https://wa.me/?text=")).toBe(true);
    expect(url).toContain("%26");
    expect(url).toContain("...");
    expect(url.length).toBeLessThan(3500);
  });

  it("validates international phone numbers with country code", () => {
    expect(validateWhatsAppPhone("+91 98765 43210").valid).toBe(true);
    expect(validateWhatsAppPhone("+1 415 555 2671").valid).toBe(true);
    expect(validateWhatsAppPhone("9876543210").valid).toBe(false);
    expect(validateWhatsAppPhone("12345").valid).toBe(false);
    expect(validateWhatsAppPhone("not-a-phone").valid).toBe(false);
  });
});

describe("PropertyCard & SendWhatsAppModal UI", () => {
  let container;
  let root;

  beforeEach(() => {
    api.post.mockReset();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("renders Share on WhatsApp button on PropertyCard and opens wa.me", async () => {
    const openSpy = jest.spyOn(window, "open").mockImplementation(() => ({}));
    api.post.mockResolvedValueOnce({ data: { ok: true } });

    await act(async () => {
      root.render(<PropertyCard property={SAMPLE_PROPERTY} />);
    });

    const btn = container.querySelector('[data-testid="property-whatsapp-share-prop-123"]');
    expect(btn).not.toBeNull();
    expect(btn.textContent).toContain("Share on WhatsApp");

    await act(async () => {
      btn.click();
    });

    expect(openSpy).toHaveBeenCalledTimes(1);
    expect(openSpy.mock.calls[0][0]).toContain("https://wa.me/?text=");
    expect(openSpy.mock.calls[0][0]).toContain("prop-123");
    openSpy.mockRestore();
  });

  it("validates phone, consent, and displays fallback when Cloud API is unavailable", async () => {
    const onClose = jest.fn();
    await act(async () => {
      root.render(<SendWhatsAppModal property={SAMPLE_PROPERTY} onClose={onClose} />);
    });

    const submitBtn = document.body.querySelector('[data-testid="whatsapp-send-submit"]');
    const phoneInput = document.body.querySelector('[data-testid="whatsapp-phone-input"]');
    const consentBox = document.body.querySelector('[data-testid="whatsapp-consent-checkbox"]');

    // Submit empty -> validation error
    await act(async () => {
      submitBtn.click();
    });
    expect(document.body.querySelector('[data-testid="whatsapp-validation-error"]')).not.toBeNull();

    // Enter valid phone without consent -> validation error
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(phoneInput), "value").set;
      setter.call(phoneInput, "+919876543210");
      phoneInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      submitBtn.click();
    });
    expect(document.body.querySelector('[data-testid="whatsapp-validation-error"]').textContent).toContain("consent");

    // Check consent and mock 503 unconfigured response -> shows honest fallback
    api.post.mockRejectedValueOnce({
      response: {
        status: 503,
        data: {
          sent: false,
          detail: "WhatsApp Cloud API credentials are not configured.",
          fallback_url: "https://wa.me/?text=fallback",
        },
      },
    });
    await act(async () => {
      consentBox.click();
    });
    await act(async () => {
      submitBtn.click();
      await Promise.resolve();
    });

    expect(document.body.querySelector('[data-testid="whatsapp-send-success"]')).toBeNull();
    expect(document.body.querySelector('[data-testid="whatsapp-fallback-notice"]')).not.toBeNull();
    expect(document.body.querySelector('[data-testid="whatsapp-fallback-open-btn"]')).not.toBeNull();
  });
});
