import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { OrderRoute, RiskTag } from "./ui";
import { NEEDS_BUYER, STAGE_OF } from "../lib/api";

describe("order route", () => {
  it("names every stage in Uzbek by default", () => {
    render(<OrderRoute status="awaiting_payment" />);
    for (const s of ["So‘rov", "Ta’minotchilar", "Takliflar", "Shartnoma", "To‘lov", "Yetkazish"]) expect(screen.getByText(s)).toBeTruthy();
  });
  it("maps every buyer-action state to a stage", () => {
    for (const s of NEEDS_BUYER) expect(STAGE_OF[s]).toBeTruthy();
  });
  it("shows risk in plain words", () => {
    render(<RiskTag level="high" />);
    expect(screen.getByText("Xavf yuqori")).toBeTruthy();
  });
});
