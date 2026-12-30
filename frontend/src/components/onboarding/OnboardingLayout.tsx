import type { ReactNode } from "react";
import { Icon } from "../Icon";
import { LogoMark } from "../Logo";

export interface OnboardingStepMeta {
  id: string;
  label: string;
}

export function OnboardingLayout({
  steps,
  currentStep,
  onBack,
  backLabel = "Back",
  footer,
  topRight,
  maxWidth = "max-w-[460px]",
  children,
}: {
  steps?: OnboardingStepMeta[];
  currentStep?: number;
  onBack?: () => void;
  backLabel?: string;
  footer?: ReactNode;
  topRight?: ReactNode;
  maxWidth?: string;
  children: ReactNode;
}) {
  return (
    <div className="onboarding-canvas relative flex min-h-screen w-full flex-col overflow-x-hidden overflow-y-auto text-fg">
      {/* Subtle drifting ambient aurora + faint vignette dot matrix */}
      <div
        className="onboarding-orb pointer-events-none fixed left-1/2 top-[-140px] h-[440px] w-[760px] -translate-x-1/2 rounded-full opacity-80 blur-[110px]"
        style={{
          background:
            "conic-gradient(from 210deg at 50% 50%, rgba(201,208,236,0.16), rgba(207,221,204,0.11), rgba(241,240,160,0.10), rgba(201,208,236,0.16))",
        }}
        aria-hidden="true"
      />
      <div className="onboarding-grid pointer-events-none fixed inset-0" aria-hidden="true" />

      {/* Minimal top chrome: subtle brand mark, step indicator, optional action */}
      <header className="relative z-10 flex h-16 shrink-0 items-center justify-between px-6 sm:px-10">
        <div className="flex min-w-[120px] items-center">
          {onBack ? (
            <button
              type="button"
              onClick={onBack}
              className="group inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-400 transition-colors hover:bg-white/[0.05] hover:text-fg"
            >
              <Icon
                name="arrow-left"
                size={14}
                className="transition-transform group-hover:-translate-x-0.5"
              />
              {backLabel}
            </button>
          ) : (
            <div className="inline-flex items-center gap-2.5 opacity-80">
              <LogoMark size={22} />
              <span className="text-[13px] font-semibold tracking-[-0.015em] text-fg">
                Dev<span className="text-slate-500">SLM</span>
              </span>
            </div>
          )}
        </div>

        {steps && typeof currentStep === "number" && (
          <nav aria-label="Onboarding progress" className="flex items-center gap-2">
            {steps.map((step, idx) => {
              const active = idx === currentStep;
              const done = idx < currentStep;
              return (
                <div
                  key={step.id}
                  className="flex items-center gap-2"
                  title={step.label}
                  aria-current={active ? "step" : undefined}
                >
                  <span
                    className={`h-1.5 rounded-full transition-all duration-300 ${
                      active
                        ? "w-7 bg-alav shadow-[0_0_12px_rgba(201,208,236,0.55)]"
                        : done
                          ? "w-3 bg-amint/70"
                          : "w-1.5 bg-white/[0.14]"
                    }`}
                  />
                  <span className="sr-only">
                    {step.label}
                    {active ? " (current)" : done ? " (completed)" : ""}
                  </span>
                </div>
              );
            })}
          </nav>
        )}

        <div className="flex min-w-[120px] items-center justify-end">{topRight}</div>
      </header>

      {/* Centered immersive stage */}
      <main className="relative z-10 flex flex-1 flex-col items-center justify-center px-6 py-10">
        <div className={`w-full ${maxWidth}`}>{children}</div>
      </main>

      {/* Quiet bottom footer */}
      <footer className="relative z-10 flex h-14 shrink-0 items-center justify-center px-6 text-center text-[11px] text-slate-500">
        {footer ?? (
          <span className="inline-flex items-center gap-1.5 tracking-[0.01em]">
            <Icon name="lock" size={11} className="text-slate-500" />
            Local-first workspace · Your credentials never leave this machine
          </span>
        )}
      </footer>
    </div>
  );
}

