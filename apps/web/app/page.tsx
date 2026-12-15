import Link from "next/link";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-svh max-w-3xl items-center px-4 py-8 sm:px-10 sm:py-12">
      <section className="w-full border-t-4 border-emerald-800 bg-white px-5 py-8 shadow-sm sm:px-12 sm:py-14">
        <p className="text-base font-semibold text-emerald-900">
          लखनऊ के सफाई निरीक्षकों के लिए
        </p>
        <h1 className="mt-3 text-4xl leading-tight font-bold sm:text-6xl">
          सफाई साथी
        </h1>
        <p className="mt-4 max-w-lg text-lg leading-relaxed sm:text-xl">
          घरों से कूड़ा न उठने की शिकायतों की जाँच और कार्रवाई के लिए।
        </p>

        <div className="mt-7 flex flex-wrap gap-3">
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center justify-center rounded-md bg-emerald-800 px-6 py-3 text-base font-semibold text-white transition hover:bg-emerald-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-900"
          >
            निरीक्षक लॉगिन करें
          </Link>
        </div>

        <p
          role="note"
          className="mt-8 rounded border border-amber-200 bg-amber-50 px-4 py-3 text-base leading-relaxed text-amber-950"
        >
          <strong>अभ्यास के लिए।</strong> यहाँ सिर्फ़ काल्पनिक जानकारी है।
        </p>
      </section>
    </main>
  );
}
