import type { NextRequest } from "next/server";

import { callApi } from "@/lib/server/api-proxy";

export async function POST(request: NextRequest): Promise<Response> {
  let upstream: Response;
  try {
    upstream = await callApi("/api/auth/forgot-password", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: await request.text(),
      token: null,
    });
  } catch (err) {
    console.error("api proxy: POST /api/auth/forgot-password failed", err);
    return Response.json({ detail: "The API is unreachable." }, { status: 502 });
  }
  const body = await upstream.json().catch(() => null);
  return Response.json(body ?? {}, { status: upstream.status });
}
