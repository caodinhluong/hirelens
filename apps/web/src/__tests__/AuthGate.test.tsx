import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import AuthGate from "@/components/AuthGate";
import * as api from "@/lib/api";

describe("AuthGate Component", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("authenticates with 1-click Hiring Manager demo preset", async () => {
    const spy = vi.spyOn(api, "login").mockResolvedValue({
      token: "hl-jwt-123",
      user: {
        id: 1,
        email: "manager@hirelens.dev",
        full_name: "Le Minh Quan",
        role: "HIRING_MANAGER",
      },
    });
    const onAuth = vi.fn();

    render(<AuthGate onAuthenticated={onAuth} />);
    fireEvent.click(screen.getByTestId("demo-login-HIRING_MANAGER"));

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith("manager@hirelens.dev", "Manager@2026");
      expect(onAuth).toHaveBeenCalledWith(
        "hl-jwt-123",
        expect.objectContaining({ role: "HIRING_MANAGER" })
      );
    });
  });

  it("displays authentication error when credentials are rejected", async () => {
    vi.spyOn(api, "login").mockRejectedValue(new Error("Invalid email or password"));
    const onAuth = vi.fn();

    render(<AuthGate onAuthenticated={onAuth} />);
    fireEvent.click(screen.getByRole("button", { name: /Sign In to HireLens Workbench/i }));

    await waitFor(() => {
      expect(screen.getByTestId("auth-error")).toHaveTextContent("Invalid email or password");
      expect(onAuth).not.toHaveBeenCalled();
    });
  });
});
