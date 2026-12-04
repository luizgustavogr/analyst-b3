import { errorText } from "../lib/errors";

export function ErrorMessage({ error }: { error: unknown }) {
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      {errorText(error)}
    </div>
  );
}
