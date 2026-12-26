/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ivory: '#FAF7F2',
        forest: '#1B3B2B',
        forestLight: '#2A5540',
        citrus: '#C5D86D',
        charcoal: '#1F2421',
        beige: '#F0EAE1',
        warmGray: '#6B6E6A',
        accentOrange: '#E76F51',
      },
      fontFamily: {
        display: ['Georgia', 'Cambria', 'serif'],
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
