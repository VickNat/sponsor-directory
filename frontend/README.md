# Sponsor Directory: frontend

Next.js 16 (App Router, Cache Components) + TypeScript + Tailwind 4. One page that searches the
backend's sponsor directory. See the [root README](../README.md) for the full setup.

```bash
pnpm install
pnpm dev            # http://localhost:3000, expects the API at API_URL (default http://127.0.0.1:8000)
pnpm lint
pnpm build && pnpm start
```

- `src/app/page.tsx`: the page. Its static shell (header, scope banner, footer) is prerendered,
  and the live counts and results stream in inside `<Suspense>`.
- `src/components/FilterBar.tsx`: debounced search plus country and route filters, all kept in
  the URL.
- `src/components/Results.tsx`: results table, pagination, and empty, error and loading states.
- `src/components/ThemeToggle.tsx`: light/dark toggle. `globals.css` holds the colour tokens and
  the `dark:` variant.
- `src/lib/api.ts`: typed API client, server-side only.
