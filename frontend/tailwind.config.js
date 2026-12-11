/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Onest", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: {
        lapis: { DEFAULT: "#1B3A6B", dark: "#132A4F", soft: "#E3E9F3" },
        tile: { DEFAULT: "#12807A", soft: "#DDF0EE" },
        saffron: { DEFAULT: "#E3A72F", soft: "#FBF0D9", ink: "#7A5410" },
        mineral: "#EDF0EE",
        ink: { DEFAULT: "#17202E", soft: "#5A6577", faint: "#8A94A3" },
        line: "#D4DAD6",
        danger: { DEFAULT: "#B42318", soft: "#FBE7E5" },
      },
      borderRadius: { panel: "14px" },
    },
  },
  plugins: [],
};
