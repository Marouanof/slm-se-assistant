/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        // Neutral ink scale — replaces the old indigo brand. `brand-600` is the
        // primary action color (#171717); higher steps stay near-black so
        // hover/active states remain subtle. Dark-mode call sites pair these
        // with `dark:` inversions (see Button) where a black fill would blend
        // into the charcoal surface.
        brand: {
          50: "#fafafa",
          100: "#f5f5f5",
          200: "#eaeaea",
          300: "#d9d9d9",
          400: "#a3a3a3",
          500: "#737373",
          600: "#171717",
          700: "#262626",
          800: "#0f0f0f",
          900: "#111111",
          950: "#0a0a0a",
        },
        // True neutral grays (no blue tint) mapped onto the existing `slate-*`
        // utilities used across screens: 50 secondary surface, 100 secondary
        // background, 200 primary border, 400 muted text, 500 secondary text,
        // 800/900/950 charcoal surfaces in dark mode.
        slate: {
          50: "#fafafa",
          100: "#f5f5f5",
          200: "#eaeaea",
          300: "#d9d9d9",
          400: "#999999",
          500: "#666666",
          600: "#525252",
          700: "#404040",
          800: "#262626",
          900: "#171717",
          950: "#0a0a0a",
        },
        // Semantic colors only — small badges/indicators, never surfaces.
        warn: "#d97706",
        danger: "#dc2626",
        dangerSoft: "#fef2f2",
        success: "#059669",
        ink: "#111111",
      },
      boxShadow: {
        // Borders carry separation; shadows are kept to a barely-there lift
        // for floating layers (modal/toast) only.
        card: "0 1px 1px 0 rgb(17 17 17 / 0.03)",
        "card-hover": "0 1px 1px 0 rgb(17 17 17 / 0.03)",
        pop: "0 8px 28px -10px rgb(17 17 17 / 0.22), 0 2px 8px -4px rgb(17 17 17 / 0.10)",
        inset: "inset 0 1px 0 0 rgb(255 255 255 / 0.04)",
      },
      keyframes: {
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
        "fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        "scale-in": {
          from: { opacity: "0", transform: "scale(0.98)" },
          to: { opacity: "1", transform: "scale(1)" },
        },
        "slide-in-right": {
          from: { opacity: "0", transform: "translateX(12px)" },
          to: { opacity: "1", transform: "translateX(0)" },
        },
      },
      animation: {
        shimmer: "shimmer 1.6s infinite",
        "fade-in": "fade-in 160ms ease-out",
        "scale-in": "scale-in 140ms ease-out",
        "slide-in-right": "slide-in-right 180ms ease-out",
      },
    },
  },
  plugins: [],
};
