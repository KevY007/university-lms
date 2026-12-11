import type { Metadata } from "next";
import { Literata, Public_Sans } from "next/font/google";
import "./css/main.css";
import StoreProvider from "./_stores/StoreProvider";

const literata = Literata({
  subsets: ["latin"],
  variable: "--font-literata",
  display: "swap",
});

const publicSans = Public_Sans({
  subsets: ["latin"],
  variable: "--font-public-sans",
  display: "swap",
});

const title = `UniLMS`;

const description = "UniLMS: courses, timetables, assessments and a course-grounded AI tutor for schools, academies and tutors.";

const url = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

const image = `${url}/og-image.png`;

const imageWidth = "1200";

const imageHeight = "630";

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
    <html lang="en" className={`style-basic ${literata.variable} ${publicSans.variable}`} suppressHydrationWarning>
      <body className="bg-paper font-sans text-ink antialiased" suppressHydrationWarning>
        <StoreProvider>
          {children}
        </StoreProvider>
      </body>
    </html>
  );
}
