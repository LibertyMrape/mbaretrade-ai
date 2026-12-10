// Browser-only PNG rasterization & download helper for Deal Receipt images.
// Uses native SVG -> HTMLImageElement -> HTMLCanvasElement (zero external dependencies).

import {
  buildDealReceiptSvg,
  RECEIPT_HEIGHT,
  RECEIPT_WIDTH,
  receiptFilename,
  type ReceiptImageData,
} from "@/lib/receipt-image";

/** Rasterize a Deal Receipt SVG string onto a crisp 1080x1360 PNG Blob. */
export async function renderReceiptPngBlob(
  svgString: string,
  width = RECEIPT_WIDTH,
  height = RECEIPT_HEIGHT,
): Promise<Blob> {
  const svgBlob = new Blob([svgString], { type: "image/svg+xml;charset=utf-8" });
  const svgUrl = URL.createObjectURL(svgBlob);

  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("Failed to decode receipt SVG"));
      image.src = svgUrl;
    });

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas 2D context unavailable");
    ctx.drawImage(img, 0, 0, width, height);

    const pngBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((blob) => resolve(blob), "image/png"),
    );
    if (!pngBlob) throw new Error("Failed to encode receipt PNG");
    return pngBlob;
  } finally {
    URL.revokeObjectURL(svgUrl);
  }
}

/** Generate and download a high-resolution PNG Deal Receipt image. */
export async function downloadDealReceiptImage(data: ReceiptImageData): Promise<void> {
  const svg = buildDealReceiptSvg(data);
  const blob = await renderReceiptPngBlob(svg);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = receiptFilename(data.scenarioId, data.sessionId);
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Defer revoke slightly so Safari/Firefox finish reading the download stream.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
