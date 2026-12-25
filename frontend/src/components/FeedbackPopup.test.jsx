import React from "react";
import { createRoot } from "react-dom/client";
import { act } from "react-dom/test-utils";
import api from "@/api/client";
import FeedbackPopup from "./FeedbackPopup";

let mockPathname = "/";
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

jest.mock("react-router-dom", () => ({
  useLocation: () => ({ pathname: mockPathname }),
}));

jest.mock("@/api/client", () => ({
  __esModule: true,
  default: { get: jest.fn() },
}));

describe("FeedbackPopup route and load gating", () => {
  let container;
  let root;

  const renderPopup = async (pathname = mockPathname) => {
    mockPathname = pathname;
    await act(async () => {
      root.render(<FeedbackPopup />);
    });
  };

  const advanceTime = async (milliseconds) => {
    await act(async () => {
      jest.advanceTimersByTime(milliseconds);
      await Promise.resolve();
    });
  };

  const addLoadedProperty = async (id) => {
    await act(async () => {
      const property = document.createElement("div");
      property.dataset.propertyDetailId = id;
      property.dataset.propertyDetailLoaded = "true";
      document.body.appendChild(property);
      await Promise.resolve();
    });
  };

  beforeEach(() => {
    jest.useFakeTimers();
    mockPathname = "/";
    window.sessionStorage.clear();
    api.get.mockReset();
    api.get.mockResolvedValue({
      data: [1, 2, 3].map((id) => ({
        id: `feedback-${id}`,
        client_name: `Client ${id}`,
        message: `Feedback ${id}`,
      })),
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    document.body.querySelectorAll("[data-property-detail-id]").forEach((node) => node.remove());
    jest.clearAllTimers();
    jest.useRealTimers();
  });

  it("does not fetch or show feedback on the homepage or property listings", async () => {
    await renderPopup("/");
    await advanceTime(10000);
    expect(api.get).not.toHaveBeenCalled();
    expect(document.body.querySelector('[aria-label="Client feedback"]')).toBeNull();

    await renderPopup("/properties");
    await advanceTime(10000);
    expect(api.get).not.toHaveBeenCalled();
  });

  it("waits for the matching property to load and fetches its own feedback", async () => {
    await renderPopup("/properties/property-a");
    await advanceTime(10000);
    expect(api.get).not.toHaveBeenCalled();

    await addLoadedProperty("property-a");
    await advanceTime(3999);
    expect(api.get).not.toHaveBeenCalled();

    await advanceTime(1);
    expect(api.get).toHaveBeenCalledWith("/feedback/public", {
      params: { limit: 10, property_id: "property-a" },
    });
    expect(document.body.querySelector('[aria-label="Client feedback"]')).not.toBeNull();
  });

  it("uses the new property ID during client-side navigation", async () => {
    await renderPopup("/properties/property-a");
    await addLoadedProperty("property-a");
    await advanceTime(4000);
    expect(api.get).toHaveBeenLastCalledWith("/feedback/public", {
      params: { limit: 10, property_id: "property-a" },
    });

    document.body.querySelector('[data-property-detail-id="property-a"]').remove();
    await renderPopup("/properties/property-b");
    await addLoadedProperty("property-b");
    await advanceTime(4000);
    expect(api.get).toHaveBeenLastCalledWith("/feedback/public", {
      params: { limit: 10, property_id: "property-b" },
    });
  });
});
