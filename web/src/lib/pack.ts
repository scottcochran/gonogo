// pack.ts: what the Download section needs beside the api (ADR 0037): a
// size in words, and handing a fetched file to the browser to save.

// In the units a device's own file list uses, where a megabyte is a million.
export function size(bytes: number): string {
  if (bytes < 1_000_000) return `${Math.max(1, Math.round(bytes / 1000))} KB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

// Saves a file under a name. The address is let go after a minute: a browser
// reads it after the click, and letting go at once can stop the download.
export function save(file: Blob, name: string): void {
  const address = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(address), 60_000);
}
