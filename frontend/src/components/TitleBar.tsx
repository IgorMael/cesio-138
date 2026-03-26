export function TitleBar() {
  return (
    <div className="drag-region flex items-center justify-between h-10 bg-surface-100 border-b border-surface-200 px-4 select-none">
      {/* Left: App name */}
      <div className="flex items-center gap-3">
        <span className="text-sm font-semibold text-accent tracking-wide">
          Cesio-138
        </span>
      </div>

      {/* Right: Window controls */}
      <div className="flex items-center gap-1 no-drag">
        <button
          onClick={() => window.electronAPI?.window.minimize()}
          className="w-8 h-8 flex items-center justify-center rounded hover:bg-surface-200 transition-colors"
          title="Minimize"
        >
          <svg width="12" height="1" viewBox="0 0 12 1" fill="currentColor">
            <rect width="12" height="1" />
          </svg>
        </button>
        <button
          onClick={() => window.electronAPI?.window.maximize()}
          className="w-8 h-8 flex items-center justify-center rounded hover:bg-surface-200 transition-colors"
          title="Maximize"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1">
            <rect x="0.5" y="0.5" width="9" height="9" />
          </svg>
        </button>
        <button
          onClick={() => window.electronAPI?.window.close()}
          className="w-8 h-8 flex items-center justify-center rounded hover:bg-red-500/20 hover:text-red-400 transition-colors"
          title="Close"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5">
            <line x1="1" y1="1" x2="9" y2="9" />
            <line x1="9" y1="1" x2="1" y2="9" />
          </svg>
        </button>
      </div>
    </div>
  );
}
