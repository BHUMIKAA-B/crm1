import React, { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import pccApi, { PCC_TOKEN_KEY } from "@/api/pccClient";

export default function RequirePccAuth({ children }) {
  const token = localStorage.getItem(PCC_TOKEN_KEY);
  const [status, setStatus] = useState(token ? "checking" : "unauth");

  useEffect(() => {
    if (!token) {
      setStatus("unauth");
      return;
    }
    let active = true;
    pccApi
      .get("/auth/me")
      .then(() => {
        if (active) setStatus("auth");
      })
      .catch(() => {
        localStorage.removeItem(PCC_TOKEN_KEY);
        if (active) setStatus("unauth");
      });
    return () => {
      active = false;
    };
  }, [token]);

  if (status === "unauth") {
    return <Navigate to="/personal-command-centre/login" replace />;
  }
  if (status === "checking") {
    return (
      <div className="min-h-screen bg-[#0A192F] text-white flex items-center justify-center">
        <div className="text-sm tracking-wider uppercase text-[#D4AF37]">
          Verifying Command Centre Session…
        </div>
      </div>
    );
  }
  return children;
}
