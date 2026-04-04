import type { ProviderId } from '../types';
import { PROVIDERS } from '../types';

interface SidebarProps {
  activeView: string;
  onViewChange: (view: 'browse' | 'downloads' | 'settings' | 'tools') => void;
  activeProvider: ProviderId;
  onProviderChange: (provider: ProviderId) => void;
  isProviderLoggedIn: (provider: ProviderId) => boolean;
  activeDownloads: number;
  onToggleDownloads: () => void;
}

const PROVIDER_ORDER: ProviderId[] = ['globoplay', 'mubi', 'filmicca', 'looke', 'spcine'];

export function Sidebar({
  activeView,
  onViewChange,
  activeProvider,
  onProviderChange,
  isProviderLoggedIn,
  activeDownloads,
  onToggleDownloads,
}: SidebarProps) {
  return (
    <div className="w-16 bg-surface-100 border-r border-surface-200 flex flex-col items-center py-4 gap-2">
      {/* Service icons — Discord-style */}
      {PROVIDER_ORDER.map((id) => {
        const p = PROVIDERS[id];
        const isActive = activeProvider === id && activeView === 'browse';
        return (
          <button
            key={id}
            onClick={() => {
              onProviderChange(id);
              onViewChange('browse');
            }}
            title={p.name}
            className={`w-10 h-10 rounded-lg flex items-center justify-center overflow-hidden transition-all duration-150 ${
              isActive
                ? 'ring-2 ring-accent/50 bg-surface-200'
                : 'bg-surface-200 hover:bg-surface-300 opacity-60 hover:opacity-100'
            }`}
          >
            <img src={p.faviconUrl} alt={p.name} className="w-6 h-6" />
          </button>
        );
      })}

      <div className="w-8 h-px bg-surface-300 my-1" />

      {/* Browse */}
      <NavButton
        active={activeView === 'browse'}
        onClick={() => onViewChange('browse')}
        title="Browse"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="10" />
          <line x1="2" y1="12" x2="22" y2="12" />
          <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
        </svg>
      </NavButton>

      {/* Downloads */}
      <div className="relative">
        <NavButton
          active={activeView === 'downloads'}
          onClick={() => {
            if (activeView === 'browse') {
              onToggleDownloads();
            } else {
              onViewChange('downloads');
            }
          }}
          title="Downloads"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="7 10 12 15 17 10" />
            <line x1="12" y1="15" x2="12" y2="3" />
          </svg>
        </NavButton>
        {activeDownloads > 0 && (
          <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-accent text-surface text-[10px] font-bold flex items-center justify-center">
            {activeDownloads}
          </span>
        )}
      </div>

      {/* Spacer */}
      <div className="flex-1" />

      {/* Tools */}
      <NavButton
        active={activeView === 'tools'}
        onClick={() => onViewChange('tools')}
        title="Tools"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="6" cy="6" r="3" />
          <circle cx="6" cy="18" r="3" />
          <line x1="20" y1="4" x2="8.12" y2="15.88" />
          <line x1="14.47" y1="14.48" x2="20" y2="20" />
          <line x1="8.12" y1="8.12" x2="12" y2="12" />
        </svg>
      </NavButton>

      {/* Auth status — shows active provider's login state */}
      <div
        className="w-10 h-10 rounded-lg flex items-center justify-center mb-2"
        title={isProviderLoggedIn(activeProvider) ? `Logged in to ${PROVIDERS[activeProvider].name}` : `Not logged in to ${PROVIDERS[activeProvider].name}`}
      >
        <div className={`w-3 h-3 rounded-full ${isProviderLoggedIn(activeProvider) ? 'bg-accent' : 'bg-surface-300'}`} />
      </div>

      {/* Settings */}
      <NavButton
        active={activeView === 'settings'}
        onClick={() => onViewChange('settings')}
        title="Settings"
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      </NavButton>
    </div>
  );
}

function NavButton({
  active,
  onClick,
  title,
  children,
}: {
  active: boolean;
  onClick: () => void;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      className={`w-10 h-10 rounded-lg flex items-center justify-center transition-all duration-150 ${
        active
          ? 'bg-accent/15 text-accent'
          : 'text-text-secondary hover:text-text-primary hover:bg-surface-200'
      }`}
    >
      {children}
    </button>
  );
}
