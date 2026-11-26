import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { WeatherCard } from "../components/WeatherCard";
import { CopilotPanel } from "../components/CopilotPanel";
import type { CopilotResponse, WeeklyWeatherCard } from "../types/cashcast";

describe("WeatherCard", () => {
  it("renders week range, closing cash, shortfall risk, and accessible label", () => {
    const week: WeeklyWeatherCard = {
      week_number: 4,
      start_date: "2026-12-17",
      end_date: "2026-12-23",
      projected_closing_balance: 17250,
      closing_p10: -1200,
      closing_p90: 29400,
      shortfall_probability: 0.488,
      weather_condition: "rainy",
      weather_label: "Rainy",
      risk_badge: "High Risk",
      primary_risk: "Committed outflow pressure: Biweekly Team Payroll (-$9,400)",
    };

    render(<WeatherCard week={week} />);
    expect(screen.getByText(/Week 4/i)).toBeInTheDocument();
    expect(screen.getByText(/Rainy · High Risk/i)).toBeInTheDocument();
    expect(screen.getByText(/48\.8%/)).toBeInTheDocument();
    expect(screen.getByText(/Biweekly Team Payroll/i)).toBeInTheDocument();
  });
});

describe("CopilotPanel", () => {
  it("displays clarification warning and fallback badge when parameters are missing", () => {
    const mockResp: CopilotResponse = {
      mode: "rule_based_fallback",
      answer: "Right now your cash balance is CAD 17,200.",
      key_drivers: ["Week 4 payroll pressure"],
      recommended_actions: ["Follow up on overdue invoice"],
      suggested_scenarios: [],
      needs_clarification: true,
      clarification_question: "What is the employee's pay amount in CAD?",
      disclaimer: "Informational only.",
    };

    render(
      <CopilotPanel
        response={mockResp}
        isLoading={false}
        onAsk={async () => {}}
        onApplyScenarios={() => {}}
      />
    );

    expect(screen.getByText("Rule-Based Fallback")).toBeInTheDocument();
    expect(screen.getByText("Missing Scenario Parameter")).toBeInTheDocument();
    expect(
      screen.getByText("What is the employee's pay amount in CAD?")
    ).toBeInTheDocument();
  });
});
