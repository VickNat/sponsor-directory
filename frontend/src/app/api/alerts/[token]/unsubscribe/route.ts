import { unsubscribeAlert } from "@/lib/unsubscribe";

/** One-click unsubscribe (RFC 8058): mail apps POST here from the List-Unsubscribe header. */
export async function POST(_request: Request, { params }: { params: Promise<{ token: string }> }) {
  const ok = await unsubscribeAlert((await params).token);
  return new Response(ok ? "Unsubscribed" : "Not found", { status: ok ? 200 : 404 });
}
