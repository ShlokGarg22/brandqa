import type { Metadata } from "next";
import "./globals.css";
import "./workspace.css";

export const metadata: Metadata = { title: "BrandQA — Creative intelligence", description: "A thoughtful review for your creative work." };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
