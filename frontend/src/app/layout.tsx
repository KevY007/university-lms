import type { Metadata } from "next";
import { Playfair_Display, Inter } from "next/font/google";
import "./css/main.css";
import StoreProvider from "./_stores/StoreProvider";
import DarkModeInitializer from "./_components/DarkModeInitializer";
import Script from "next/script";

const playfair = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const title = `University LMS`;

const description = "University LMS - The future of education";

const url = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

const image = `${url}/logo-wordmark.png`;

const imageWidth = "1920";

const imageHeight = "960";

export const metadata: Metadata = {
  title,
  description,
  twitter: {
    card: "summary_large_image",
    title,
    description,
    images: {
      url: image,
      width: imageWidth,
      height: imageHeight,
    },
  },
  openGraph: {
    url,
    title,
    images: {
      url: image,
      width: imageWidth,
      height: imageHeight,
    },
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`style-basic ${playfair.variable} ${inter.variable}`} suppressHydrationWarning>
      <head>
        <Script
          id="dark-mode-init"
          strategy="beforeInteractive"
          dangerouslySetInnerHTML={{
            __html: `
              (function() {
                try {
                  const darkMode = localStorage.getItem('darkMode');
                  if (darkMode === 'true' || (!darkMode && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
                    document.documentElement.classList.add('dark', 'dark-scrollbars-compat');
                    document.body.classList.add('dark-scrollbars');
                  }
                } catch (e) {}
              })();
            `,
          }}
        />
      </head>
      <body className="bg-gray-50 antialiased dark:bg-slate-800 dark:text-slate-100 font-sans" suppressHydrationWarning>
        <StoreProvider>
          <DarkModeInitializer />
          {children}
        </StoreProvider>
      </body>
    </html>
  );
}
