export const palette = ['#db9cf2', '#c48cd9', '#8ba6ff'];

export function sectorPath(sector) {
  const span = (sector.end_angle_deg - sector.start_angle_deg + 360) % 360 || 360;
  const steps = Math.max(24, Math.ceil(span / 3));
  const points = Array.from({ length: steps + 1 }, (_, index) => {
    const angle = (sector.start_angle_deg + span * index / steps) * Math.PI / 180;
    return `${50 + 50 * Math.cos(angle)},${50 + 50 * Math.sin(angle)}`;
  });
  return `M 50 50 L ${points.join(' L ')} Z`;
}

export function constrainCursor(point, sector, arena, cursorRadius) {
  const center = arena.center;
  const maxRadius = Math.max(0, arena.radius - cursorRadius);
  let dx = point.x - center.x, dy = point.y - center.y;
  let radius = Math.hypot(dx, dy);
  if (radius > maxRadius) { dx *= maxRadius / radius; dy *= maxRadius / radius; radius = maxRadius; }
  let angle = (Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360;
  const span = (sector.end_angle_deg - sector.start_angle_deg + 360) % 360 || 360;
  const delta = (angle - sector.start_angle_deg + 360) % 360;
  if (delta > span) {
    const toStart = Math.min((angle - sector.start_angle_deg + 360) % 360, (sector.start_angle_deg - angle + 360) % 360);
    const toEnd = Math.min((angle - sector.end_angle_deg + 360) % 360, (sector.end_angle_deg - angle + 360) % 360);
    angle = toStart <= toEnd ? sector.start_angle_deg : sector.end_angle_deg;
  }
  const radians = angle * Math.PI / 180;
  return { x: center.x + radius * Math.cos(radians), y: center.y + radius * Math.sin(radians) };
}
