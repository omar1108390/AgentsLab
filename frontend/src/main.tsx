import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import Layout from "./components/Layout";
import SourceList from "./pages/SourceList";
import NewSource from "./pages/NewSource";
import SourceDetail from "./pages/SourceDetail";
import "./styles.css";

const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <SourceList /> },
      { path: "new", element: <NewSource /> },
      { path: "sources/:id", element: <SourceDetail /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
