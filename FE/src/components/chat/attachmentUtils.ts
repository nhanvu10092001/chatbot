/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { ChatAttachment } from '../../types';
import { withAuthUrl } from '../../authClient';

export function isAttachmentImage(att: ChatAttachment): boolean {
  if (att.file_type === 'image') return true;
  if ((att.mime_type || '').startsWith('image/')) return true;
  return /\.(jpg|jpeg|png|webp|gif|bmp|tiff|tif)$/i.test(att.filename || '');
}

export function resolveAttachmentImageUrl(att: ChatAttachment, apiBase: string): string {
  const localBlob = (att as any).local_blob_url;
  if (localBlob && typeof localBlob === 'string' && localBlob.startsWith('blob:')) {
    return localBlob;
  }
  const raw =
    att.thumbnail_url ||
    att.preview_url ||
    att.url ||
    (att.file_id
      ? `/api/files/${att.file_id}/thumbnail`
      : att.minio_key || att.temp_key
        ? `/api/files/temp/${att.minio_key || att.temp_key}`
        : '');
  if (!raw) return '';
  const full = raw.startsWith('http') || raw.startsWith('blob:') ? raw : `${apiBase}${raw}`;
  return full.startsWith('blob:') ? full : withAuthUrl(full);
}
