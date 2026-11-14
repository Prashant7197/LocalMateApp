/** Typed hrefs for dynamic routes (Expo Router typed routes need the object form). */
export const destinationHref = (slug: string) =>
  ({ pathname: '/destinations/[slug]', params: { slug } }) as const;

export const guideHref = (id: string) =>
  ({ pathname: '/guides/[id]', params: { id } }) as const;

export const stayHref = (id: string) =>
  ({ pathname: '/property/[id]', params: { id } }) as const;
