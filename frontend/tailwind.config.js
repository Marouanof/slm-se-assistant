/** @type {import('tailwindcss').Config} */
export default {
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
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        // Dark-only design tokens (wireframe palette). Surfaces layer from
        // pure black up through hairline-raised charcoal; the pastel accents
        // are used sparingly for charts, KPI rings and status, never as
        // large fills (except the logomark gradient and primary actions).
        bg: "#000000",
        side: "#070708",
        surface: "#0d0d0f",
        raised: "#151518",
        hover: "#1a1a1e",
        press: "#232328",
        line: "rgba(255, 255, 255, 0.09)",
        fg: "#f5f5f4",
        muted: "#9d9da6",
        ink: "#1a1a1a",
        ayellow: "#f1f0a0",
        amint: "#cfddcc",
        alav: "#c9d0ec",
        apink: "#eccce1",
        // Accent — lavender, the wireframe's primary accent (active states,
        // focus-adjacent highlights, the trend line). `brand-400` is the
        // default accent on dark; darker steps are for tinted backgrounds.
        brand: {
          50: "rgba(201, 208, 236, 0.08)",
          100: "rgba(201, 208, 236, 0.14)",
          200: "#d8def3",
          300: "#c9d0ec",
          400: "#c9d0ec",
          500: "#aebadd",
          600: "#8fa0d8",
          700: "#7288c8",
          800: "#5a6cb0",
          900: "#46548e",
          950: "#2c3560",
        },
        // Neutral scale remapped onto the dark surface ladder so the many
        // `slate-*` utilities read as layered charcoal + wireframe text
        // tones: 950 page bg, 900 surface, 800 raised/hover, 700 pressed,
        // 600 faint, 500 muted-dim, 400 muted, 300 secondary text,
        // 200 prominent secondary text, 100 primary text.
        slate: {
          50: "#f5f5f4",
          100: "#f5f5f4",
          200: "#dcdce0",
          300: "#b9b9c1",
          400: "#9d9da6",
          500: "#85858f",
          600: "#6f6f79",
          700: "#232328",
          800: "#1a1a1e",
          900: "#0d0d0f",
          950: "#000000",
        },
        // Semantic colors (wireframe): small badges/indicators only.
        warn: "#ffa23a",
        danger: "#ff6b6b",
        dangerSoft: "rgba(255, 107, 107, 0.10)",
        success: "#3ddc84",
        info: "#57a8ff",
      },
      boxShadow: {
        // Borders carry separation; the "sheen" inset top-light replaces
        // drop shadows on dark surfaces.
        card: "inset 0 1px 0 0 rgba(255, 255, 255, 0.05)",
        "card-hover": "inset 0 1px 0 0 rgba(255, 255, 255, 0.05)",
        pop: "0 18px 48px -12px rgba(0, 0, 0, 0.72), 0 4px 16px -4px rgba(0, 0, 0, 0.5), inset 0 1px 0 0 rgba(255, 255, 255, 0.06)",
        inset: "inset 0 1px 0 0 rgba(255, 255, 255, 0.05)",
        glow: "0 0 18px rgba(201, 208, 236, 0.25)",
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
