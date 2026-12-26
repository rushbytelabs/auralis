import { AlertTriangle, RefreshCw } from 'lucide-react';
import { BrandMark } from './BrandMark';

interface BootScreenProps {
  error: string | null;
  onRetry: () => void;
}

export function BootScreen({ error, onRetry }: BootScreenProps) {
  return (
    <div className="boot-screen">
      <div className="boot-glow" aria-hidden="true" />
      <div className="boot-card">
        <div className="boot-brand">
          <BrandMark size={54} />
          <span className="boot-wordmark">auralis</span>
        </div>
        {error ? (
          <>
            <div className="boot-error-icon">
              <AlertTriangle size={22} />
            </div>
            <h1>The studio couldn't open.</h1>
            <p>{error}</p>
            <button type="button" className="btn-primary" onClick={onRetry}>
              <RefreshCw size={16} /> Try again
            </button>
          </>
        ) : (
          <>
            <div className="boot-bars" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
            </div>
            <h1>Warming up the studio</h1>
            <p>Loading voice templates and your local library…</p>
          </>
        )}
      </div>
    </div>
  );
}
