import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

/**
 * Catches render errors in a route subtree and offers a retry. Keying the
 * boundary by pathname (see Shell) resets it on navigation.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("route error:", error, info.componentStack);
  }

  reset = () => this.setState({ error: null });

  render() {
    if (this.state.error) {
      return (
        <div className="flex flex-col items-center gap-3 py-20 text-center">
          <p className="text-sm font-semibold">Something went wrong</p>
          <p className="max-w-md text-xs text-neutral-500">{this.state.error.message}</p>
          <button
            className="rounded-lg bg-neutral-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-neutral-800"
            onClick={this.reset}
          >
            RETRY
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
