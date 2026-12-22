"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui";

/** Something on a page broke. The menu keeps working and the rest of the app is not affected. */
export default function PageError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => { console.error(error); }, [error]);
  return (
    <div role="alert" className="mx-auto max-w-md space-y-3 py-16 text-center">
      <h1 className="text-lg font-semibold">Er ging iets mis op deze pagina</h1>
      <p className="text-sm text-zinc-500">Je gegevens zijn veilig. Probeer het opnieuw. Blijft het misgaan, laat het ons dan weten.</p>
      <Button onClick={() => retry()}>Opnieuw proberen</Button>
    </div>
  );
}
