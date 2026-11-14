export type Point = { x: number; y: number; angle: number };

/**
 * Samples a gentle quadratic curve across a box, used for the travel-route
 * motif. Each point carries the tangent angle (degrees) so a marker moving
 * along the path can face its direction of travel.
 */
export function routePoints(
  width: number,
  height: number,
  count: number,
): Point[] {
  const p0 = { x: width * 0.1, y: height * 0.82 };
  const p1 = { x: width * 0.38, y: height * -0.05 };
  const p2 = { x: width * 0.88, y: height * 0.36 };
  return Array.from({ length: count }, (_, index) => {
    const t = count === 1 ? 0 : index / (count - 1);
    const u = 1 - t;
    const x = u * u * p0.x + 2 * u * t * p1.x + t * t * p2.x;
    const y = u * u * p0.y + 2 * u * t * p1.y + t * t * p2.y;
    const dx = 2 * u * (p1.x - p0.x) + 2 * t * (p2.x - p1.x);
    const dy = 2 * u * (p1.y - p0.y) + 2 * t * (p2.y - p1.y);
    return { x, y, angle: (Math.atan2(dy, dx) * 180) / Math.PI };
  });
}
