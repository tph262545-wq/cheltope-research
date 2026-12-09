import { Settings2 } from 'lucide-react';
import ModelLogo from './ModelLogo';
import { GITHUB_URL, SITE_URL } from '../config';

interface HeaderProps {
  modelName: string;
  modelProvider: string;
  needsSetup: boolean;
  onOpenSettings: () => void;
  description: string;
}

const Header = ({ modelName, modelProvider, needsSetup, onOpenSettings, description }: HeaderProps) => (
  <header>
    <nav className="site-nav" aria-label="Main navigation">
      <a href={SITE_URL} target="_blank" rel="noopener noreferrer" className="brand-link" aria-label="Cheltope">
        <span className="brand-mark" aria-hidden="true">C</span>
        <span className="brand-text">
          <span className="brand-wordmark">Cheltope</span>
          <span className="brand-product">Company Research</span>
        </span>
      </a>
      <div className="nav-actions">
        <button
          type="button"
          className={`model-pill${needsSetup ? ' model-pill--attention' : ''}`}
          onClick={onOpenSettings}
          aria-label={`Settings — current model: ${modelName}`}
        >
          {needsSetup ? (
            <span className="model-pill-label">Add OpenRouter key</span>
          ) : (
            <>
              <ModelLogo provider={modelProvider} size={24} />
              <span className="model-pill-label">{modelName}</span>
            </>
          )}
          <Settings2 size={16} className="model-pill-icon" aria-hidden="true" />
          {needsSetup && <span className="model-pill-dot" aria-hidden="true" />}
        </button>
        <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="nav-link" aria-label="View on GitHub" title="View on GitHub">
          <img src="/github-icon.png" alt="" className="github-logo" width="28" height="28" />
        </a>
      </div>
    </nav>
    <div className="hero">
      <h1>Cheltope Company Research</h1>
      <p className="hero-description">{description}</p>
    </div>
  </header>
);

export default Header;
