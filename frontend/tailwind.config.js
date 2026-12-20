/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0B0B0D",
        surface: "#141418",
        line: "#24242B",
        accent: "#F5C518",
        fg: "#F4F4F5",
        muted: "#9CA3AF",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      keyframes: {
        pulseDot: {
          "0%": { boxShadow: "0 0 0 0 rgba(34,197,94,.6)" },
          "100%": { boxShadow: "0 0 0 8px rgba(34,197,94,0)" },
        },
        fadeUp: { from: { opacity: 0, transform: "translateY(4px)" }, to: { opacity: 1, transform: "none" } },
      },
      animation: { pulseDot: "pulseDot 1.6s ease-out infinite", fadeUp: "fadeUp .18s ease-out" },
    },
  },
  plugins: [],
};
