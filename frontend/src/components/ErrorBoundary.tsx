import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";
import { Button } from "./Button";
import { Icon } from "./Icon";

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
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-red-200 bg-red-50 text-danger dark:border-red-500/30 dark:bg-red-500/10">
            <Icon name="alert-octagon" size={22} />
          </span>
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">Something went wrong</p>
          <p className="max-w-md text-xs text-slate-500 dark:text-slate-400">{this.state.error.message}</p>
          <Button variant="primary" size="sm" uppercase onClick={this.reset}>
            Retry
          </Button>
        </div>
      );
    }
    return this.props.children;
  }
}
