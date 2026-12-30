import { Outlet, useLocation } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { ToastProvider } from "./Toast";
import { ErrorBoundary } from "./ErrorBoundary";

export function Shell() {
  const { pathname } = useLocation();
  return (
    <ToastProvider>
      <div className="flex h-screen w-full overflow-hidden bg-[#030305] text-fg">
        <Sidebar />
        <div className="app-glow relative flex min-w-0 flex-1 flex-col overflow-hidden">
          <div className="app-grid pointer-events-none absolute inset-0" aria-hidden="true" />
          <Topbar />
          <main className="relative z-0 min-h-0 flex-1 overflow-auto">
            <div
              className={`mx-auto flex w-full max-w-[1408px] flex-col p-4 sm:p-6 ${
                pathname === "/agents" ? "min-h-full lg:h-full" : "min-h-full"
              }`}
            >
              <div
                key={pathname}
                className={`page-enter flex flex-1 flex-col ${
                  pathname === "/agents" ? "lg:min-h-0" : ""
                }`}
              >
                <ErrorBoundary>
                  <Outlet />
                </ErrorBoundary>
              </div>
            </div>
          </main>
        </div>
      </div>
    </ToastProvider>
  );
}
