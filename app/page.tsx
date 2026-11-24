"use client";

import dynamic from "next/dynamic";

// The whole tool is a client-side app: Plotly and three.js need `window`, and
// the theme switch reads localStorage, so it is never rendered on the server.
const App = dynamic(() => import("./components/App.jsx"), { ssr: false });

export default function Home() {
  return <App />;
}
