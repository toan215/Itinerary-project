// The API runs on Vercel, which refuses request bodies over 4.5MB without a readable
// error, so a large photo is stopped here with one.
export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

export function assertUploadable(file) {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error("Ảnh quá lớn. Vui lòng chọn ảnh tối đa 4MB.");
  }
}
