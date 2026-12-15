/**
 * Client-side photo compression for mobile camera/gallery uploads.
 * Keeps uploads well below the 2 MB API cap and Vercel's 4.5 MB limit.
 */

const ALLOWED_INPUT_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const TARGET_MAX_BYTES = 1_400_000;
const MAX_SIDE_PX = 1600;

export async function compressEvidenceImage(file: File): Promise<File> {
  if (!ALLOWED_INPUT_TYPES.has(file.type) && file.type !== "") {
    return file;
  }
  if (typeof document === "undefined" || typeof createImageBitmap === "undefined") {
    return file;
  }

  let bitmap: ImageBitmap | null = null;
  try {
    bitmap = await createImageBitmap(file);
    const { width, height } = bitmap;
    const needsResize = width > MAX_SIDE_PX || height > MAX_SIDE_PX;
    if (!needsResize && file.size <= TARGET_MAX_BYTES) {
      return file;
    }

    const scale = needsResize
      ? Math.min(MAX_SIDE_PX / width, MAX_SIDE_PX / height)
      : 1;
    const targetW = Math.max(120, Math.round(width * scale));
    const targetH = Math.max(120, Math.round(height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return file;
    }
    ctx.drawImage(bitmap, 0, 0, targetW, targetH);

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.84),
    );
    if (!blob) {
      return file;
    }
    const baseName = file.name.replace(/\.[^.]+$/, "") || "evidence";
    return new File([blob], `${baseName}.jpg`, { type: "image/jpeg" });
  } catch {
    return file;
  } finally {
    bitmap?.close();
  }
}
