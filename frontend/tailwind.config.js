const forest = {
  50: '#f0f4eb', 100: '#e0ead9', 200: '#c6d9c4', 300: '#a4c4ae', 400: '#70a18c',
  500: '#437e69', 600: '#28614f', 700: '#174b41', 800: '#153f37', 900: '#12352e', 950: '#0b2923',
}
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter Variable', 'system-ui', 'sans-serif'],
      },
      colors: {
        primary: forest,
        violet: forest,
        indigo: forest,
        slate: { 50: '#f7f6ef', 100: '#edf0e7', 200: '#d5dcd0', 600: '#51665c', 900: '#203b35' },
      },
    },
  },
  plugins: [],
}
