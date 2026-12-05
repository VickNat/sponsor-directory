import { magicLinkClient } from "better-auth/client/plugins";
import { createAuthClient } from "better-auth/react";

/** Browser-side auth: same origin as the site, so no baseURL is needed. */
export const authClient = createAuthClient({ plugins: [magicLinkClient()] });
