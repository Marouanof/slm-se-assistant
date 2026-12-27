/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Geist",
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
          "Geist Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        // Accent — a mint-teal used sparingly for active nav, charts, focus
        // and selection. `brand-600` (#0e9f7e) is the light-theme accent and
        // `brand-400` (#34d3a8) the dark-theme accent. Primary actions and the
        // logo stay monochrome (`slate`), matching the reference design.
        brand: {
          50: "#e9faf4",
          100: "#cdf3e6",
          200: "#a5e9d3",
          300: "#6fdcc0",
          400: "#34d3a8",
          500: "#15b189",
          600: "#0e9f7e",
          700: "#0b7f66",
          800: "#0a6653",
          900: "#0a5345",
          950: "#03302a",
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
        warn: "#b57a12",
        danger: "#d6403d",
        dangerSoft: "#fef2f2",
        success: "#0e9f7e",
        ink: "#0a0a0a",
      },
      boxShadow: {
        // Borders carry separation; shadows are kept to a barely-there lift
        // for cards and floating layers (modal/toast).
        card: "0 1px 2px rgba(16,24,24,0.04)",
        "card-hover": "0 1px 2px rgba(16,24,24,0.06)",
        pop: "0 8px 28px -10px rgb(17 17 17 / 0.22), 0 2px 8px -4px rgb(17 17 17 / 0.10)",
        inset: "inset 0 1px 0 0 rgb(255 255 255 / 0.04)",
      },
      keyframes: {
        shimmer: {
          "0%": { transform: "translateX(-100%)" },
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
