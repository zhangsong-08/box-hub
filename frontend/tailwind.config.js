/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#2563eb",
          500: "#2563eb",
          600: "#2563eb",
          primary: "#2563eb",
          light: "#3b82f6",
        },
        primary: {
          DEFAULT: "#2563eb",
          500: "#2563eb",
          600: "#3b82f6",
        },
        sidebar: {
          DEFAULT: "#0f172a",
        },
        card: {
          files: "#eff6ff", // blue-50
          pdf: "#fef2f2", // red-50
          media: "#faf5ff", // purple-50
          images: "#ecfdf5", // emerald-50
          compress: "#fffbeb", // amber-50
          system: "#f8fafc", // slate-50
          network: "#f0f9ff", // sky-50
          dev: "#f5f3ff", // violet-50
        },
      },
      borderRadius: {
        card: "12px",
        pill: "9999px",
      },
    },
  },
  plugins: [],
};
