import { hiddenRoutes, navPages } from '@/routes'

/** The path of every page in the app frame (`/reports/:id` style patterns included): what a link may lead to. */
export const PAGE_PATHS: readonly string[] = [...navPages, ...hiddenRoutes.filter((route) => !route.bare)].map((route) => route.path)
