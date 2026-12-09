import { Html, Head, Main, NextScript } from "next/document";

// Runs before first paint so the saved theme is applied with no light flash.
const themeScript = `(function(){try{var s=localStorage.getItem("snapit_theme");var d=s?s==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark");}catch(e){}})();`;

export default function Document() {
  return (
    <Html lang="en">
      <Head />
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
