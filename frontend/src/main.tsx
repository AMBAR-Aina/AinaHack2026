import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Landing } from "./Landing";
import { Privacy } from "./Privacy";
import "./index.css";

const rootElement = document.getElementById("root");
if (rootElement === null) {
  throw new Error("index.html must contain an element with id 'root'");
}

function isUnderPath(pathname: string, root: string): boolean {
  return pathname === root || pathname.startsWith(`${root}/`);
}

function Page({ pathname }: { pathname: string }) {
  if (isUnderPath(pathname, "/studio") || isUnderPath(pathname, "/tauler")) {
    return <App />;
  }
  if (isUnderPath(pathname, "/privacitat")) {
    return <Privacy />;
  }
  return <Landing />;
}

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <Page pathname={window.location.pathname} />
    </QueryClientProvider>
  </StrictMode>,
);
