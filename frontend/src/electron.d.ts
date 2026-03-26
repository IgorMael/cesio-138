// Extend JSX for Electron's <webview> tag
declare namespace JSX {
  interface IntrinsicElements {
    webview: React.DetailedHTMLProps<
      React.HTMLAttributes<HTMLElement> & {
        src?: string;
        partition?: string;
        allowpopups?: string;
        preload?: string;
        nodeintegration?: string;
        useragent?: string;
      },
      HTMLElement
    >;
  }
}

// Webview element type for refs
interface HTMLWebViewElement extends HTMLElement {
  canGoBack(): boolean;
  canGoForward(): boolean;
  goBack(): void;
  goForward(): void;
  reload(): void;
  loadURL(url: string): void;
  getURL(): string;
  getTitle(): string;
  src: string;
}
