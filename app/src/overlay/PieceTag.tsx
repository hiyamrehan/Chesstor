// Tap-a-piece label: shows the plain-English name of the piece on the square the player tapped
// ("White king's knight · g1"). Plain HTML over the video, placed just above the tapped square.
// Overlay.tsx owns the tap target and the selection; this file only draws the label.
import type { Projection } from "./projection";

export interface PieceTagProps {
  info: { square: string; name: string } | null;
  projection: Projection;
}

/** a label centred on a square this close to the side of the picture would run off the screen */
const EDGE_PX = 90;

export default function PieceTag({ info, projection }: PieceTagProps) {
  if (!info) return null;
  const c = projection.squareCenter(info.square);
  const s = projection.squareSize(info.square);
  if (!Number.isFinite(c.x) || !Number.isFinite(c.y)) return null;
  // above the square, unless that would run off the top (rank 8 / the far edge): then below it
  const below = c.y - s * 0.6 < 56;
  // centred on the square, except near the left / right edge, where it lines up with the square's edge instead
  const { x: left, w } = projection.rect;
  const align = c.x - left < EDGE_PX ? "start" : left + w - c.x < EDGE_PX ? "end" : "mid";
  const x = align === "start" ? c.x - s / 2 : align === "end" ? c.x + s / 2 : c.x;
  const shiftX = align === "start" ? "0" : align === "end" ? "-100%" : "-50%";
  return (
    <div
      className="ov-piece-tag"
      data-testid="piece-tag"
      data-align={align}
      role="status"
      style={{
        left: `${x}px`,
        top: `${below ? c.y + s * 0.6 : c.y - s * 0.6}px`,
        transform: `translate(${shiftX}, ${below ? "0" : "-100%"})`,
      }}
    >
      <strong>{info.name}</strong>
      <span>{info.square}</span>
    </div>
  );
}
