import type { MetadataRoute } from "next";

// Lets people put LootTracker on the home screen of their phone, where it opens like an app.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "LootTracker",
    short_name: "LootTracker",
    description: "Voorraadmeldingen, voorraadbeheer en winst voor verkopers van verzamelkaarten",
    lang: "nl",
    start_url: "/",
    display: "standalone",
    background_color: "#09090b",
    theme_color: "#09090b",
    // Android: "Delen" in the shop's app or browser shows LootTracker, once it is on the home screen.
    share_target: { action: "/volgen", method: "GET", params: { title: "title", text: "text", url: "url" } },
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
