import { mockApiPlugin } from "@oyivolt/shared/mock/vite-mock-plugin";
import { reactRouter } from "@react-router/dev/vite";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig, type ProxyOptions } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const useMockApi = process.env.VITE_MOCK_API === "true";
const apiTarget = process.env.VITE_API_TARGET ?? "http://127.0.0.1:8000";

const proxyConfig: ProxyOptions = {
  target: apiTarget,
  changeOrigin: true,
  configure: (proxy) => {
    proxy.on("error", (_err, _req, res) => {
      if ("writeHead" in res && !res.headersSent) {
        res.writeHead(503, { "Content-Type": "application/json" });
        res.end(
          JSON.stringify({
            detail: "Backend service is offline or unreachable",
          })
        );
      }
    });
  },
};

export default defineConfig({
  plugins: [
    tailwindcss(),
    reactRouter(),
    ...(useMockApi
      ? [mockApiPlugin({ site: "place1", buildingId: "BLDG-01" })]
      : []),
    VitePWA({
      registerType: "autoUpdate",
      outDir: "build/client",
      includeAssets: [
        "favicon.ico",
        "icons/icon.svg",
        "icons/apple-touch-icon.png",
      ],
      manifest: {
        name: "OyiVolt On-Site — Building Energy Monitor",
        short_name: "OyiVolt Site",
        description: "Local building LAN PWA for Place 1 PZEM-004T monitoring.",
        theme_color: "#0f172a",
        background_color: "#ffffff",
        display: "standalone",
        start_url: "/",
        scope: "/",
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
          {
            src: "/icons/icon-512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        globDirectory: "build/client",
        globPatterns: ["**/*.{js,css,html,ico,png,svg,woff2}"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api/, /^\/health/],
        runtimeCaching: [
          {
            urlPattern: ({ url }) =>
              url.pathname.startsWith("/api") ||
              url.pathname.startsWith("/health"),
            handler: "NetworkOnly",
          },
        ],
      },
    }),
  ],
  resolve: {
    tsconfigPaths: true,
  },
  server: useMockApi
    ? undefined
    : {
        proxy: {
          "/api": proxyConfig,
          "/health": proxyConfig,
        },
      },
});
