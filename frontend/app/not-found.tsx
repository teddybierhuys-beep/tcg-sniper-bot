import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Pagina niet gevonden · LootTracker" };

export default function NotFound() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6 text-center">
      <div className="max-w-sm space-y-3">
        <h1 className="text-xl font-semibold">Deze pagina bestaat niet</h1>
        <p className="text-sm text-zinc-500">Misschien klopt de link niet helemaal, of is de pagina verplaatst.</p>
        <Link href="/" className="inline-block rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500">Naar LootTracker</Link>
      </div>
    </main>
  );
}
