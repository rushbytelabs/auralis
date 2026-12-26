import { useId } from 'react';

interface BrandMarkProps {
  size?: number;
  className?: string;
}

/**
 * The Auralis signal mark: five luminous bars inside an ink tile.
 * Geometry matches brand/auralis-logo.svg and the desktop/installer icons.
 */
export function BrandMark({ size = 34, className = '' }: BrandMarkProps) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  return (
    <span
      className={`brand-mark ${className}`}
      style={{ width: size, height: size, borderRadius: Math.round(size * 0.29) }}
      aria-hidden="true"
    >
      <svg viewBox="0 0 64 64" width="100%" height="100%" fill="none">
        <defs>
          <linearGradient id={`bar-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#f6ffbe" />
            <stop offset="0.5" stopColor="#e8ff6a" />
            <stop offset="1" stopColor="#d6f04a" />
          </linearGradient>
          <radialGradient id={`glow-${uid}`} cx="0.5" cy="0.54" r="0.46">
            <stop offset="0" stopColor="#e8ff6a" stopOpacity="0.16" />
            <stop offset="1" stopColor="#e8ff6a" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect width="64" height="64" rx="18.56" fill="#07080a" />
        <rect width="64" height="64" rx="18.56" fill={`url(#glow-${uid})`} />
        <g fill={`url(#bar-${uid})`}>
          <rect x="13" y="26" width="5" height="12" rx="2.5" />
          <rect x="22" y="18" width="5" height="28" rx="2.5" />
          <rect x="31" y="11" width="5" height="42" rx="2.5" />
          <rect x="40" y="20" width="5" height="24" rx="2.5" />
          <rect x="49" y="27" width="5" height="10" rx="2.5" />
        </g>
      </svg>
    </span>
  );
}
