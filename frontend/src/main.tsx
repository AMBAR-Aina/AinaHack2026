import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Landing } from "./Landing";
import "./index.css";

const rootElement = document.getElementById("root");
if (rootElement === null) {
  throw new Error("index.html must contain an element with id 'root'");
}

function isStudioPath(pathname: string): boolean {
  return pathname === "/studio" || pathname.startsWith("/studio/");
}

createRoot(rootElement).render(
  <StrictMode>
    {isStudioPath(window.location.pathname) ? (
      <QueryClientProvider client={new QueryClient()}>
        <App />
      </QueryClientProvider>
    ) : (
      <Landing />
    )}
  </StrictMode>,
);
