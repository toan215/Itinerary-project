// Turns any failed request into an Error whose message is safe to show.

function describe(status, detail) {
  if (!status) return "Không kết nối được tới máy chủ. Kiểm tra mạng rồi thử lại.";
  if (status >= 500) return "Máy chủ đang gặp lỗi. Vui lòng thử lại sau.";
  if (status === 401) return "Vui lòng đăng nhập để tiếp tục.";
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item.msg || item.message).join(", ");
  }
  return `Yêu cầu không thực hiện được (mã ${status}).`;
}

export function toApiError(error) {
  const status = error.response?.status;
  const apiError = new Error(describe(status, error.response?.data?.detail));
  apiError.status = status;
  apiError.response = error.response;
  return apiError;
}
