import { describe, expect, it } from "vitest";

import { classifyError } from "../../components/error-state";
import { ApiError } from "../api/client";

describe("classifyError", () => {
  it("maps ApiError statuses (401, 403, 404, 503)", () => {
    expect(classifyError(new ApiError(401, "Expired")).title).toBe(
      "Session Expired"
    );
    expect(classifyError(new ApiError(403, "Denied")).title).toBe(
      "Access Forbidden"
    );
    expect(classifyError(new ApiError(404, "Missing")).title).toBe(
      "Resource Not Found"
    );
    expect(classifyError(new ApiError(503, "DB down")).status).toBe(503);
  });

  it("maps standard Error and unknown objects to 500", () => {
    const err = classifyError(new Error("Boom"));
    expect(err.status).toBe(500);
    expect(err.description).toBe("Boom");

    expect(classifyError("unexpected").status).toBe(500);
  });
});
