import React from "react";
import ReactDOM from "react-dom/client";
import { FluentProvider, webLightTheme } from "@fluentui/react-components";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <FluentProvider theme={webLightTheme} style={{ minHeight: "100vh", background: "#f5f6f8" }}>
      <App />
    </FluentProvider>
  </React.StrictMode>
);
