/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { isRouteErrorResponse, useRouteError } from 'react-router';

/** Last-resort UI when rendering the app throws, instead of a blank page. */
export default function RouteErrorFallback() {
  const error = useRouteError();
  const detail = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : '';

  if (error) {
    console.error('Unhandled application error:', error);
  }

  return (
    <div className="min-h-screen w-full bg-[#FAF9F5] flex items-center justify-center font-sans text-[#141413] p-6">
      <div className="max-w-md text-center space-y-3">
        <h1 className="text-lg font-semibold">Đã xảy ra lỗi không mong muốn</h1>
        <p className="text-sm text-[#5b5950]">
          Ứng dụng gặp sự cố khi hiển thị. Vui lòng tải lại trang để tiếp tục.
        </p>
        {detail && (
          <p className="text-xs text-[#8a8780] break-words font-mono">{detail}</p>
        )}
        <div className="flex items-center justify-center gap-2 pt-2">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="px-4 py-2 rounded-lg bg-[#c96442] text-white text-sm hover:bg-[#b1573a] cursor-pointer"
          >
            Tải lại
          </button>
          <a
            href="/"
            className="px-4 py-2 rounded-lg border border-[#DCD4C2] text-sm hover:bg-[#F0EEE6]"
          >
            Về trang chủ
          </a>
        </div>
      </div>
    </div>
  );
}
