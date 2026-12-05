import { authConfigured } from "@/lib/auth-config";

// Accounts may not be configured yet (production before its database URL and secret are set):
// answer 404 then, and only load Better Auth (which opens the database) when they are.
async function handler(request: Request) {
  if (!authConfigured) return Response.json({ error: "accounts aren't available yet" }, { status: 404 });
  const [{ toNextJsHandler }, { auth }] = await Promise.all([import("better-auth/next-js"), import("@/lib/auth")]);
  const h = toNextJsHandler(auth);
  return request.method === "POST" ? h.POST(request) : h.GET(request);
}

export { handler as GET, handler as POST };
