"use client";

import dynamic from "next/dynamic";

// The whole tool is a client-side app (canvas drawing, three.js), so it is never rendered on the server.
const App = dynamic(() => import("./components/App"), { ssr: false });

export default function Home() {
  return <App />;
}
